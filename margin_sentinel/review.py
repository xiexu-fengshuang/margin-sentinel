"""Reproducible inputs and missing network dependencies for an offline review."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json

from .normalize import lookup_prop
from .rules import rail_voltage
from .topology import LED_FORWARD_VOLTAGE_ALIASES


def digest(data: dict | list) -> str:
    canonical = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def capture(components, cfg: dict) -> dict:
    """Freeze before topology estimation. Never include arbitrary library metadata."""
    records = []
    nets = set()
    for comp in components.values():
        record = comp.to_dict()
        # This is the only library attribute used by topology after normalization.
        if comp.kind == "led":
            key, raw = lookup_prop(comp.props, LED_FORWARD_VOLTAGE_ALIASES)
            if key:
                record["props"] = {key: raw}
        records.append(record)
        nets.update(n for n in comp.pins.values() if n and n != "<unconnected>")
    defaults = {}
    for net in sorted(nets - cfg["rails"].keys()):
        volts, source = rail_voltage(net, cfg)
        if volts is not None:
            defaults[net] = [volts, source]
    return {"components": records, "defaults": defaults}


def rail_dependencies(components, cfg: dict, baseline: list[dict]):
    """Yield each eligible check once with its distinct missing voltage inputs."""
    missing = {}
    for uid, comp in components.items():
        connected = {n for n in comp.pins.values() if n and n != "<unconnected>"}
        if len(connected) >= 2:
            missing[uid] = {n for n in connected if rail_voltage(n, cfg)[0] is None}
    for f in baseline:
        if f["severity"] != "unknown" or f["unknown_reason"] not in (
                "rail_unmapped", "current_stress_unavailable"):
            continue
        uid = f["id"].partition(":")[2]
        comp = components[uid]
        if f["rule"] == "current" and not (comp.resistance_ohm and comp.resistance_ohm > 0):
            continue
        nets = missing.get(uid)
        if not nets:
            continue
        if f["rule"] == "pin_voltage":
            nets = nets.intersection(comp.pins[n] for n in f["inputs"]["pin_pair"])
        if nets:
            yield f["id"], nets


def rank_rails(dependencies) -> list[dict]:
    rows = defaultdict(lambda: {"sole": 0, "affected": 0, "examples": []})
    for check, nets in dependencies:
        for net in nets:
            row = rows[net]
            row["affected"] += 1
            row["sole"] += int(len(nets) == 1)
            if len(row["examples"]) < 3:
                row["examples"].append(check)
    result = [{"net": net, **entry} for net, entry in rows.items()]
    return sorted(result, key=lambda r: (-r["sole"], -r["affected"], r["net"]))


def priorities(components, cfg: dict, baseline: list[dict]) -> list[dict]:
    """Rank actual blockers. Count checks once per net, even on repeated pins."""
    return rank_rails(rail_dependencies(components, cfg, baseline))


def plan_two_rails(dependencies, ranked: list[dict]) -> dict:
    """Maximize covered voltage dependencies, without predicting any verdict.

    Every pair scores sole[a] + sole[b] + joint[a,b]. A pair without
    joint checks cannot beat the two leaders unless a tie is broken in
    its favour. Prefer the existing order on ties, so only the leaders
    and actual joint edges are candidates. Never build an N x N table.
    """
    index = {r["net"]: i for i, r in enumerate(ranked)}
    joint = defaultdict(list)
    one = two = larger = 0
    for check, nets in dependencies:
        if len(nets) == 1:
            one += 1
        elif len(nets) == 2:
            two += 1
            joint[tuple(sorted(index[net] for net in nets))].append(check)
        else:
            larger += 1

    def describe(pair):
        nets = [ranked[i]["net"] for i in pair]
        sole = [ranked[i]["sole"] for i in pair]
        ids = joint.get(pair, ())
        return {"nets": nets, "sole": sole, "joint": len(ids),
                "covered": sum(sole) + len(ids), "examples": sorted(ids)[:3]}

    first = tuple(range(min(2, len(ranked))))
    best = first
    score = sum(ranked[i]["sole"] for i in first)
    # With the first net fixed, a partner contributes its own singletons
    # and all checks needing exactly this pair. Initialize each shortlist
    # with the best distinct singleton, then visit both ends of every edge.
    partners = [0 if i else 1 for i in range(len(ranked))] if len(ranked) > 1 else []

    def extra(i, j):
        return ranked[j]["sole"] + len(joint.get((min(i, j), max(i, j)), ()))

    for (a, b), ids in joint.items():
        for i, j in ((a, b), (b, a)):
            other = partners[i]
            if (extra(i, j), -j) > (extra(i, other), -other):
                partners[i] = j
        count = ranked[a]["sole"] + ranked[b]["sole"] + len(ids)
        if count > score or (count == score and (a, b) < best):
            score, best = count, (a, b)
    companions = []
    for i, j in enumerate(partners):
        if extra(i, j):
            pair = (min(i, j), max(i, j))
            companions.append({"first": ranked[i]["net"], "next": ranked[j]["net"],
                               "sole": ranked[j]["sole"], "joint": len(joint.get(pair, ())),
                               "added": extra(i, j), "covered": ranked[i]["sole"] + extra(i, j),
                               "gain": extra(i, j) - extra(i, 0 if i else 1)})
    direct = describe(first)
    optimum = describe(best)
    # Do not suggest an unrelated second net, or any net with no coverage.
    if not optimum["joint"]:
        optimum = describe(tuple(i for i in best if ranked[i]["sole"]))
    return {"one_missing": one, "two_missing": two, "more_missing": larger,
            "first_two": direct, "best": optimum, "gain": score - direct["covered"],
            "companions": companions,
            "joint_checks": [{"nets": [ranked[i]["net"] for i in pair], "ids": sorted(ids)}
                             for pair, ids in sorted(joint.items())]}


def comparison(before: dict, after: dict) -> dict:
    """Compare like-for-like checks. A resolved unknown can be a violation."""
    previous = {f["id"]: f for f in before["envelope"]}
    resolved = new_unknown = new_violations = 0
    changes = []
    for f in after["envelope"]:
        old = previous[f["id"]]
        was_open, now_open = bool(old["unknown_in"]), bool(f["unknown_in"])
        resolved += int(was_open and not now_open)
        new_unknown += int(now_open and not was_open)
        new_violations += int(f["severity"] == "violation" and old["severity"] != "violation")
        if f["severity"] != old["severity"] or was_open != now_open:
            changes.append({"id": f["id"], "before": old["severity"], "after": f["severity"],
                            "was_unresolved": was_open, "is_unresolved": now_open})
    return {"resolved": resolved, "new_unknown": new_unknown,
            "new_violations": new_violations, "changes": changes}
