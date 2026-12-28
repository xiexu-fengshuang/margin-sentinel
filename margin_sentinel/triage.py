"""Plan evidence collection and invert the enabled two-terminal R/C checks."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from urllib.parse import quote

from . import __version__
from .ui import page_template
from .bounds import network_bounds
from .normalize import Component
from .recheck import restore_components, verified_review
from .review import digest, plan_two_rails, rail_dependencies, rank_rails
from .rules import evaluate, rail_voltage, summarize, voltage_critical_at
from .study import BASE, scenario

RATING_GAPS = {"overload_only", "missing_voltage_rating", "missing_power_rating"}
SCOPE = ("按本工况的固定电位，核对两端阻容和指定引脚的直流约束。请确认各电位可同时出现。"
         "推导区间仅为避免违规的必要条件，不代表推荐供电。未补写电压，原判定不变。")


def rating_groups(components: dict[str, Component], findings: list[dict]) -> list[dict]:
    """Group work, never ratings. A label alone cannot establish part equivalence."""
    groups = {}
    for f in findings:
        reason = f["unknown_reason"]
        if f["severity"] != "unknown" or reason not in RATING_GAPS:
            continue
        uid = f["id"].partition(":")[2]
        c = components[uid]
        # Without a reliable catalogue identifier leave each position separate.
        individual = "" if c.supplier_part or (c.part and c.manufacturer) else uid
        key = (reason, c.kind, c.supplier_part, c.manufacturer, c.part,
               c.value, c.resistance_ohm, individual)
        group = groups.setdefault(key, {
            "reason": reason, "label": f["unknown_reason_label"], "kind": c.kind,
            "supplier_part": c.supplier_part, "manufacturer": c.manufacturer, "part": c.part,
            "value": c.value, "footprints": [], "resistance_ohm": c.resistance_ohm,
            "checks": 0, "refs": [], "ids": [],
        })
        if c.footprint and c.footprint not in group["footprints"]:
            group["footprints"].append(c.footprint)
        group["checks"] += 1
        group["refs"].append(c.designator)
        group["ids"].append(f["id"])
    return sorted(groups.values(), key=lambda g: (
        -g["checks"], g["supplier_part"], g["part"], g["reason"], g["refs"][0]))


def _positive(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value > 0)


def _constraint(c: Component, f: dict, cfg: dict) -> dict | None:
    """Inverse of rules.evaluate for one enabled differential check."""
    rule = f["rule"]
    critical = cfg["severity"]["critical_at"]
    violation = cfg["severity"]["violation_at"]
    operating = False
    profile = ""
    resistance = c.resistance_ohm
    if rule == "voltage":
        limit = c.voltage_limit_v
        critical, profile = voltage_critical_at(c, cfg, c.voltage_limit_class)
        operating = c.voltage_limit_class == "operating"
        formula = "V"
    elif rule == "power" and c.kind == "resistor" and _positive(resistance):
        limit = c.power_limit_w
        formula = "sqrt(P*R)"
    elif (rule == "current" and c.kind == "resistor" and _positive(resistance)
          and c.current_estimate_a is None):
        limit = c.current_limit_a
        formula = "I*R"
    else:
        return None
    if not _positive(limit):
        return None

    def boundary(ratio):
        value = limit * ratio
        if rule == "power":
            value = math.sqrt(value * resistance)
        if rule == "current":
            value *= resistance
        if not _positive(value):
            raise ValueError(f"unrepresentable voltage boundary for {c.designator}")
        return value

    return {
        "id": f["id"], "ref": c.designator, "rule": rule, "rule_label": f["rule_label"],
        "severity": f["severity"], "limit": limit, "limit_source": getattr(c, rule + "_limit_source"),
        "formula": formula, "resistance_ohm": resistance if rule != "voltage" else None,
        "profile": profile, "critical_at": None if operating else critical,
        "violation_at": 1.0 if operating else violation,
        "critical_v": None if operating else boundary(critical),
        "violation_v": boundary(1.0 if operating else violation),
        "violation_operator": ">" if operating else ">=",
    }


def differential_limits(components: dict[str, Component], cfg: dict, findings: list[dict]) -> list[dict]:
    """Group by unordered node pair. Neither node is assumed to be ground."""
    grouped = defaultdict(list)
    for f in findings:
        c = components[f["id"].partition(":")[2]]
        if c.kind not in ("resistor", "capacitor"):
            continue
        pins = [n for n in c.pins.values() if n and n != "<unconnected>"]
        if len(pins) != 2 or pins[0] == pins[1]:
            continue
        bound = _constraint(c, f, cfg)
        if bound:
            grouped[tuple(sorted(pins))].append(bound)
    results = []
    for nets, rows in grouped.items():
        rows.sort(key=lambda x: (x["violation_v"], x["violation_operator"] != ">=", x["id"]))
        rails = [rail_voltage(n, cfg) for n in nets]
        known = all(v is not None for v, _ in rails)
        voltage = abs(rails[0][0] - rails[1][0]) if known else None
        results.append({
            "nets": list(nets), "voltages_v": [v for v, _ in rails],
            "sources": [source for _, source in rails], "delta_v": voltage,
            "checks": len(rows), "constraints": rows,
            "critical_v": min((r["critical_v"] for r in rows if r["critical_v"] is not None), default=None),
            "violation_v": rows[0]["violation_v"], "violation_operator": rows[0]["violation_operator"],
        })
    return sorted(results, key=lambda g: (-g["checks"], g["nets"]))


def analyze(components, cfg, *, net=None):
    """Keep the original rule severity even for equal potentials and missing rails."""
    findings = evaluate(components, cfg)
    unknown = Counter(f["unknown_reason"] for f in findings if f["severity"] == "unknown")
    pairs = differential_limits(components, cfg, findings)
    ratings = rating_groups(components, findings)
    dependencies = list(rail_dependencies(components, cfg, findings))
    missing = rank_rails(dependencies)
    count = sum(p["checks"] for p in pairs)
    eligible = {check for check, _ in dependencies}
    result = {
        "input_labels": {f["id"]: f'{f["designator"]} · {f["rule_label"]}'
                         for f in findings if f["id"] in eligible},
        "summary": summarize(findings), "unresolved_by_reason": dict(sorted(unknown.items())),
        "coverage": {"checks": len(findings), "inverted": count, "not_inverted": len(findings) - count,
                     "pairs": len(pairs), "missing_rails": len(missing), "rating_groups": len(ratings),
                     "missing_ratings": sum(g["checks"] for g in ratings)},
        "rails": missing, "ratings": ratings, "pairs": pairs,
        "rail_plan": plan_two_rails(dependencies, missing),
        "bounds": network_bounds(components, cfg, findings, pairs),
    }
    if net is not None:
        result["focus"] = _net_focus(result, components, cfg, net, findings)
    return result


def _read_case(document, condition, candidate, net):
    plan = document["plan"]
    if candidate and "candidate" not in plan:
        raise ValueError("this study contains no candidate")
    corner = document.get("corners", {}).get(condition, {})
    if condition == BASE:
        rails = {}
    elif corner:
        rails = corner["rails"]
    elif condition in plan["conditions"]:
        rails = plan["conditions"][condition]
    else:
        raise ValueError(f"unknown study condition: {condition}")
    snapshot = document["snapshot"]
    components = restore_components(snapshot)
    cfg = {**document["config"], "_review_defaults": snapshot["defaults"]}
    local, settings = scenario(components, cfg, rails, plan["candidate"] if candidate else {},
                               corner.get("resistors"))
    result = analyze(local, settings, net=net)
    saved = document["candidate" if candidate else "original"]["runs"]
    matches = [run for run in saved if run["name"] == condition]
    if len(matches) != 1 or matches[0]["summary"] != result["summary"]:
        raise ValueError("condition differs from the saved study; rescan")
    return result


def _focused_path(edges, path):
    """Use report indices to recover longer paths without flooding a tool response."""
    return {"steps": len(path), "truncated": len(path) > 12,
            "path": [{"index": i, **edges[i]} for i in path[:12]]}


def _connected_checks(components, findings, net):
    """Describe checks on connected parts, without implying the net caused each one."""
    rows = []
    for f in findings:
        c = components[f["id"].partition(":")[2]]
        pins = f["inputs"]["pin_pair"] if f["rule"] == "pin_voltage" else c.pins
        if any(c.pins[k] == net for k in pins):
            rows.append(f)
    counts = summarize(rows)
    order = {"violation": 0, "unknown": 1, "critical": 2, "pass": 3}
    rows.sort(key=lambda f: (order[f["severity"]], f["designator"], f["id"]))
    fields = ("id", "designator", "rule_label", "severity", "unknown_reason", "measured",
              "limit", "ratio_text", "limit_source")
    return {"total": len(rows), "by_severity": counts["by_severity"], "truncated": len(rows) > 5,
            "examples": [{k: r[k] for k in fields} for r in rows[:5]]}


def _net_focus(data, components, settings, net, findings):
    if (not isinstance(net, str) or not net.strip() or net == "<unconnected>"
            or not any(net in c.pins.values() for c in components.values())):
        raise ValueError(f"unknown connected net (exact name required): {net}")
    voltage, source = rail_voltage(net, settings)
    graph = data["bounds"]
    edges = graph["edges"]
    pairs = [g for g in data["pairs"] if net in g["nets"]]
    pairs.sort(key=lambda g: (g["violation_v"], g["violation_operator"] != ">=", g["nets"]))
    result = {"net": net, "voltage_v": voltage, "source": source, "pair_count": len(pairs),
              "connected_checks": _connected_checks(components, findings, net),
              "first_limits": [{"nets": g["nets"], "first_violation": g["constraints"][0]}
                               for g in pairs[:3]],
              "missing": next((r for r in data["rails"] if r["net"] == net), None)}
    if result["missing"]:
        result["companion"] = next((c for c in data["rail_plan"]["companions"] if c["first"] == net), None)
    hits = [c for c in graph["conflicts"] if net in c["nets"] or net in (c["start"], c["end"])]
    if hits:
        witness = hits[0]
        result["conflicting_groups"] = len(hits)
        result["first_conflict"] = {k: v for k, v in witness.items() if k not in {"path", "nets"}}
        result["first_conflict"].update(_focused_path(edges, witness["path"]))
        result["on_witness"] = any(net in (edges[i]["start"], edges[i]["end"]) for i in witness["path"])
    if voltage is not None:
        return {**result, "status": "given"}
    if hits:
        return {**result, "status": "conflict_group"}
    if any(net in row["nets"] for row in graph["skipped"]):
        return {**result, "status": "incomplete"}
    index = {row["net"]: row for row in graph["intervals"]}
    if net not in index:
        return {**result, "status": "no_constraints"}
    for side in ("lower", "upper"):
        endpoint = index[net][side]
        if endpoint is None:
            result[side] = None
            continue
        path, node = [], net
        while node in index:
            edge = index[node][side]["edge"]
            path.append(edge)
            node = edges[edge]["start" if side == "upper" else "end"]
            if len(path) > len(index):
                raise ValueError("cycle in DC bound evidence")
        if side == "upper":
            path.reverse()
        result[side] = {k: v for k, v in endpoint.items() if k != "edge"}
        result[side].update(_focused_path(edges, path))
    sides = sum(result[k] is not None for k in ("lower", "upper"))
    return {**result, "status": ("unbounded", "one_sided", "bounded")[sides]}


def render_sheet(data: dict) -> str:
    """Render one sheet, or a collection of local example runs in the same viewer."""
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    safe = encoded.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    template = page_template(Path(__file__).with_name("triage.html"))
    return template.replace("<!--PAYLOAD-->", safe)


def triage(report: Path, out: Path, *, condition: str = BASE, candidate: bool = False,
           net: str | None = None) -> dict:
    """Return a short agent summary and write a local, stand-alone audit sheet."""
    document, parent = verified_review(report)
    try:
        data = _read_case(document, condition, candidate, net)
        focus = data.pop("focus", None)
        data.update(version=__version__, review_sha256=parent, project=document["project"],
                    condition=condition, candidate=candidate, scope=SCOPE, warnings=document["warnings"])
    except (KeyError, IndexError, AttributeError, TypeError, ArithmeticError) as exc:
        raise ValueError(f"invalid review snapshot: {exc}") from exc
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    name = "triage-" + digest([parent, condition, candidate])[:16]
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    paths = {ext: out / f"{name}.{ext}" for ext in ("json", "html")}
    for target in paths.values():
        if target.is_symlink() or (target.exists() and target.samefile(report)):
            raise ValueError("refusing to overwrite a linked file or review input")
    paths["json"].write_text(encoded + "\n", encoding="utf-8", newline="\n")
    paths["html"].write_text(render_sheet(data), encoding="utf-8", newline="\n")
    base = {"ok": True, **{k: v for k, v in data.items() if k not in {"rails", "ratings", "pairs", "bounds", "rail_plan", "input_labels"}},
            "bound_summary": data["bounds"]["summary"], **{k: str(v) for k, v in paths.items()}}
    if focus is not None:
        if focus["pair_count"] or focus["missing"] or focus["status"] not in ("given", "no_constraints") or focus.get("on_witness"):
            focus["view"] = paths["html"].as_uri() + "#net=" + quote(net, safe="")
        if focus["missing"]:
            focus["rail_view"] = paths["html"].as_uri() + "#rail=" + quote(net, safe="")
        return {**base, "focus": focus}
    top_parts = [{k: v for k, v in g.items() if k not in {"ids", "refs"}} | {"examples": g["refs"][:3]}
                 for g in data["ratings"][:5]]
    top_pairs = [{k: v for k, v in g.items() if k != "constraints"} |
                 {"first_violation": g["constraints"][0]} for g in data["pairs"][:5]]
    bounds = data["bounds"]
    conflicts = [{k: v for k, v in c.items() if k not in {"path", "nets"}} |
                 {"steps": len(c["path"]), "refs": [bounds["edges"][i]["ref"] for i in c["path"][:10]]}
                 for c in bounds["conflicts"][:5]]
    intervals = []
    for r in bounds["intervals"][:5]:
        item = {"net": r["net"]}
        for key in ("lower", "upper"):
            item[key] = {k: v for k, v in r[key].items() if k != "edge"} if r[key] else None
        intervals.append(item)
    plan = {k: v for k, v in data["rail_plan"].items() if k not in {"joint_checks", "companions"}}
    return {**base, "rail_plan": plan, "top_conflicts": conflicts, "top_intervals": intervals,
            "top_rails": data["rails"][:5], "top_ratings": top_parts, "top_pairs": top_pairs}
