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


def priorities(components, cfg: dict, baseline: list[dict]) -> list[dict]:
    """Rank actual blockers. Count checks once per net, even on repeated pins."""
    missing = {}
    for uid, comp in components.items():
        missing[uid] = {net for net in comp.pins.values()
                        if net and net != "<unconnected>" and rail_voltage(net, cfg)[0] is None}
    rows = defaultdict(lambda: {"sole": 0, "affected": 0, "examples": []})
    for f in baseline:
        if f["severity"] != "unknown" or f["unknown_reason"] not in (
                "rail_unmapped", "current_stress_unavailable"):
            continue
        uid = f["id"].partition(":")[2]
        comp = components[uid]
        # A current check on an IC cannot be resolved from voltages alone.
        if f["rule"] == "current" and not (comp.resistance_ohm and comp.resistance_ohm > 0):
            continue
        nets = missing[uid]
        if f["rule"] == "pin_voltage":
            nets = nets.intersection(comp.pins[n] for n in f["inputs"]["pin_pair"])
        connected = {n for n in comp.pins.values() if n and n != "<unconnected>"}
        if len(connected) < 2:
            continue
        for net in nets:
            row = rows[net]
            row["affected"] += 1
            row["sole"] += int(len(nets) == 1)
            if len(row["examples"]) < 3:
                row["examples"].append(f["id"])
    result = [{"net": net, **entry} for net, entry in rows.items()]
    return sorted(result, key=lambda r: (-r["sole"], -r["affected"], r["net"]))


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
