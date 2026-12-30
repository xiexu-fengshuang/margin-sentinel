"""Re-evaluate named DC conditions and hypothetical rating changes on one export."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from . import __version__
from .ui import page_template
from .config import _finite_number
from .corners import expand, overview, validate_axes
from .normalize import Component
from .pin_limits import bind_pin_limits
from .review import capture, digest, priorities
from .rules import evaluate, summarize
from .topology import apply_current_estimates

RATINGS = {
    "voltage_max_v": ("voltage", "voltage_limit_v"),
    "power_w": ("power", "power_limit_w"),
    "current_rating_a": ("current", "current_limit_a"),
}
BASE = "基准"
PRIORITY = {"violation": 3, "critical": 2, "unknown": 1, "pass": 0}


def _unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"duplicate study key: {key}")
        data[key] = value
    return data


def load_study(path: Path | None, redact: bool) -> dict | None:
    if path is None:
        return None
    if redact:
        raise ValueError("--study contains network details and cannot be used with --redact")
    plan = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    return validate_plan(plan)


def validate_plan(plan: dict) -> dict:
    if not isinstance(plan, dict) or set(plan) - {"conditions", "candidate", "corners"}:
        raise ValueError("study expects conditions or corners and optional candidate")
    conditions = plan.setdefault("conditions", {})
    if not isinstance(conditions, dict) or len(conditions) > 32 or (not conditions and "corners" not in plan):
        raise ValueError("study needs 1–32 conditions including generated corners")
    if "corners" in plan:
        validate_axes(plan["corners"], conditions)
    for name, rails in conditions.items():
        if not name.strip() or name.strip() != name or name == BASE or not isinstance(rails, dict) or not rails:
            raise ValueError(f"invalid study condition: {name!r}")
        for net, volts in rails.items():
            if not net.strip():
                raise ValueError("blank network name in study")
            _finite_number(volts, f"{name}.{net}", positive=False)
    if "candidate" in plan:
        candidate = plan["candidate"]
        if not isinstance(candidate, dict) or not candidate:
            raise ValueError("candidate must map designators to ratings")
        for ref, ratings in candidate.items():
            if not ref.strip() or not isinstance(ratings, dict) or not ratings or set(ratings) - RATINGS.keys():
                raise ValueError(f"invalid candidate ratings for {ref}")
            for key, value in ratings.items():
                _finite_number(value, f"{ref}.{key}", positive=True)
    return plan


def validate_targets(plan: dict | None, components: dict[str, Component], cfg: dict, netlists=(), boms=()) -> None:
    bind_pin_limits(components, cfg, netlists, boms)
    if plan is None:
        return
    if "corners" in plan:
        validate_axes(plan["corners"], plan["conditions"])
        expand(plan["corners"], components)
    nets = {net for comp in components.values() for net in comp.pins.values() if net and net != "<unconnected>"}
    for name, rails in plan["conditions"].items():
        missing = set(rails) - nets
        if missing:
            raise ValueError(f"{name}: unknown nets {sorted(missing)}")
    for ref, ratings in plan.get("candidate", {}).items():
        matches = [comp for comp in components.values() if comp.designator == ref]
        if len(matches) != 1:
            raise ValueError(f"candidate must match exactly one component: {ref}")
        for key in ratings:
            rule, attr = RATINGS[key]
            if not cfg["checks"].get(rule, True) or (rule == "power" and matches[0].kind != "resistor"):
                raise ValueError(f"{ref}: no enabled check for {key}")
            # Keep the check set comparable. An absent current rating creates
            # no check in the original scan, unlike missing voltage or power.
            if rule == "current" and getattr(matches[0], attr) is None:
                raise ValueError(f"{ref}: no baseline current rating")


def scenario(components, cfg, rails, candidate, resistors):
    """Prepare exactly one condition for forward checks and inverse limits."""
    local = deepcopy(components)
    resistors = resistors or {}
    for comp in local.values():
        if comp.designator in resistors:
            comp.resistance_ohm = resistors[comp.designator]["ohm"]
        for field, value in candidate.get(comp.designator, {}).items():
            rule, attr = RATINGS[field]
            setattr(comp, attr, value)
            setattr(comp, rule + "_limit_source", f"candidate:{comp.designator}.{field}")
    settings = {**cfg, "rails": {**cfg["rails"], **rails}, "_corner_resistors": resistors}
    apply_current_estimates(local, settings)
    return local, settings


def _variant(components, cfg, conditions, candidate, corners):
    runs = []
    worst = {}
    unknown = {}
    for name, rails in conditions.items():
        local, settings = scenario(components, cfg, rails, candidate, corners.get(name, {}).get("resistors"))
        findings = evaluate(local, settings)
        runs.append({"name": name, "summary": summarize(findings), "findings": findings})
        for item in findings:
            key = item["id"]
            if item["severity"] == "unknown":
                unknown.setdefault(key, []).append(name)
            # Compare severity before ratio. A rounded display ratio near a
            # threshold must never mask a violation or an unresolved check.
            # A two-sided operating window is ranked by *least* signed headroom.
            margin = item["inputs"].get("margin_v")
            rank = (PRIORITY[item["severity"]], -margin if margin is not None else item["ratio"] or 0)
            if key not in worst or rank > worst[key][0]:
                worst[key] = rank, name, item
    envelope = [{**item, "condition": name, "unknown_in": unknown.get(item["id"], [])}
                for _, name, item in sorted(worst.values(), key=lambda v: v[0], reverse=True)]
    summary = summarize(envelope)
    summary["unresolved_checks"] = len(unknown)
    return {"summary": summary, "envelope": envelope, "runs": runs}


def run_study(plan: dict, components: dict[str, Component], cfg: dict) -> dict[str, Any]:
    """Run before the baseline topology pass. No EDA or model calls here."""
    corners = expand(plan.get("corners", {}), components)
    conditions = {BASE: {}, **plan["conditions"], **{k: c["rails"] for k, c in corners.items()}}
    data = {
        "schema_version": "1.1", "version": __version__, "plan": plan,
        "plan_sha256": hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest(),
        "original": _variant(components, cfg, conditions, {}, corners),
    }
    if corners:
        data["corners"] = corners
        data["corner_axes"] = {k: sorted(plan["corners"].get(k, {})) for k in ("rails", "resistors")}
        data["corner_summary"] = overview(data["original"], corners)
    data["snapshot"] = capture(components, cfg)
    data["priorities"] = priorities(components, cfg, data["original"]["runs"][0]["findings"])
    if "candidate" in plan:
        data["candidate"] = _variant(components, cfg, conditions, plan["candidate"], corners)
    return data


def export_study(data: dict, report: dict, out: Path, name: str) -> dict:
    data.update(project=report["project"]["name"], config=report["config"],
                warnings=report["warnings"], extractions=report["llm"]["extractions"])
    data.pop("review_sha256", None)
    data["review_sha256"] = digest(data)
    json_path = out / f"{name}.study.json"
    html_path = out / f"{name}.study.html"
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    template = page_template(Path(__file__).with_name("study.html"))
    html_path.write_text(template.replace("/*STUDY_DATA*/", raw.replace("<", r"\u003c")), encoding="utf-8")
    json_path.write_text(raw + "\n", encoding="utf-8")
    extra = {"review_sha256": data["review_sha256"]}
    if "corner_summary" in data:
        extra["corners"] = data["corner_summary"]
    if data.get("priorities"):
        extra["unmapped"] = {"count": len(data["priorities"]), "top": data["priorities"][:5]}
    if "schematic" in data:
        index = data["schematic"]
        extra["schematic"] = {
            "targets": len(index["targets"]),
            "symbols": sum(len(t.get("units", [t])) for t in index["targets"].values()),
            "pages": len(index["pages"]),
            "previews": sum("svg" in p for p in index["pages"].values()),
        }
    return {
        **extra,
        "json": str(json_path), "html": str(html_path),
        **{key: data[key]["summary"] for key in ("original", "candidate") if key in data},
    }
