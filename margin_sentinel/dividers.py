"""Read-only DC divider screening on a verified EDA export. Never fills a rail."""
from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
from itertools import product
import math
from pathlib import Path

from .recheck import restore_components, verified_review
from .rules import rail_voltage


def _positive(number):
    return type(number) in (int, float) and math.isfinite(number) and number > 0


def _pairs(components):
    """Only treat an identified two-pin capacitor as open in the ideal DC model."""
    nodes = defaultdict(list)
    for comp in components.values():
        for number, net in comp.pins.items():
            if net and net != "<unconnected>":
                nodes[net].append((comp, number))
    for net, pins in sorted(nodes.items()):
        arms, others, caps = [], [], []
        for comp, number in pins:
            ends = set(comp.pins.values()) if len(comp.pins) == 2 else set()
            two = len(ends) == 2 and all(ends) and "<unconnected>" not in ends
            if comp.kind == "resistor":
                if not two or not _positive(comp.resistance_ohm):
                    break
                other, = ends - {net}
                arms.append({"ref": comp.designator, "net": other, "ohm": comp.resistance_ohm,
                             "tolerance_pct": comp.tolerance_pct, "power_limit_w": comp.power_limit_w})
            elif two and comp.kind == "capacitor" and _positive(comp.capacitance_f):
                caps.append(comp.designator)
            else:
                others.append({"ref": comp.designator, "kind": comp.kind,
                               "number": number, "pin": comp.pin_names.get(number, "")})
        else:
            if len(arms) != 2 or arms[0]["net"] == arms[1]["net"]:
                continue
            if not all(a["ref"] for a in arms) or arms[0]["ref"] == arms[1]["ref"]:
                continue
            if len(others) > 2:
                continue  # Highly shared nets are not useful isolated-divider candidates.
            yield {"net": net, "arms": sorted(arms, key=lambda a: a["ref"]),
                   "capacitors": sorted(caps), "other_pins": sorted(others, key=lambda p: (p["ref"], p["number"]))}


def screen(report: Path) -> dict:
    doc, sha = verified_review(report)
    return {"review_sha256": sha, "candidates": candidates(doc), "warnings": doc["warnings"]}


def candidates(doc):
    """Use only a previously verified report, including its frozen defaults."""
    cfg = {**doc["config"], "_review_defaults": doc["snapshot"]["defaults"]}
    rows = []
    for row in _pairs(restore_components(doc["snapshot"])):
        for arm in row["arms"]:
            arm["volts"], arm["source"] = rail_voltage(arm["net"], cfg)
        row["mapped_v"], row["source"] = rail_voltage(row["net"], cfg)
        row["scope"] = "external" if row["other_pins"] else "passive"
        rows.append(row)
    return rows


def solve(high_v, low_v, upper, lower, load=None):
    """Load is an optional independent resistance from midpoint to the lower rail."""
    if (not all(type(v) in (int, float) and math.isfinite(v) for v in (high_v, low_v))
            or high_v <= low_v or not all(_positive(r) for r in (upper, lower))
            or (load is not None and not _positive(load))):
        raise ValueError("expected two ordered finite voltages and positive finite resistances")
    down = lower if load is None else 1 / (1/lower + 1/load)
    current = (high_v - low_v) / (upper + down)
    mid = low_v + current * down
    result = {"mid_v": mid, "upper_a": current, "lower_a": (mid-low_v)/lower,
              "upper_w": current*current*upper, "lower_w": (mid-low_v)*(mid-low_v)/lower}
    if not low_v < mid < high_v or not all(math.isfinite(v) for v in result.values()):
        raise ValueError("divider is outside the supported numerical range")
    return result


def experiment(row, rails=None, loads=(None,)):
    """Evaluate the two arms only, preserving all external-load warnings and input provenance."""
    rails = rails or {}
    arms = [{**a, **({"volts": rails[a["net"]], "source": "trial input"} if a["net"] in rails else {})}
            for a in row["arms"]]
    if any(a["volts"] is None for a in arms):
        raise ValueError("need a voltage for each outer net")
    top, bottom = sorted(arms, key=lambda a: -a["volts"])
    t, b = top["ohm"], bottom["ohm"]
    corners = [("nominal", t, b)]
    if all(_positive(a["tolerance_pct"]) and a["tolerance_pct"] < 100 for a in arms):
        for u, v in product((-1, 1), repeat=2):
            corners.append((f"{u:+d}/{v:+d}", t*(1+u*top["tolerance_pct"]/100),
                            b*(1+v*bottom["tolerance_pct"]/100)))
    rows = []
    for load in loads:
        for label, upper, lower in corners:
            result = solve(top["volts"], bottom["volts"], upper, lower, load)
            rows.append({"corner": label, "load_ohm": load, "upper_ohm": upper, "lower_ohm": lower,
                         **result})
    return {"upper": top, "lower": bottom, "trials": rows}


def load_limit(exp, target_v):
    """Minimum resistance to the low rail. Extra current always lowers the midpoint."""
    low, high = exp["lower"]["volts"], exp["upper"]["volts"]
    if type(target_v) not in (float, int) or not low < target_v < high:
        raise ValueError("minimum midpoint voltage must lie strictly between the outer voltages")
    # The least available current occurs at maximum upper / minimum lower resistance.
    baseline = [t for t in exp["trials"] if t["load_ohm"] is None]
    if not baseline:
        raise ValueError("an unloaded baseline is required")
    worst = max(baseline, key=lambda t: (t["upper_ohm"], -t["lower_ohm"]))
    # Use the decimal inputs as exact rationals at equality. Rounding a voltage
    # first can turn an open-only case into an impossible or finite solution.
    hi, lo, floor, upper, lower = (Fraction(str(x)) for x in (
        high, low, target_v, worst["upper_ohm"], worst["lower_ohm"]))
    open_v = float(lo + (hi-lo)*lower/(upper+lower))
    budget = (hi-floor)/upper - (floor-lo)/lower
    result = {"target_v": target_v, "corner": worst["corner"], "open_v": open_v,
              "minimum_ohm": None, "sink_at_target_a": None}
    if budget < 0:
        return {**result, "status": "below_at_open"}
    if budget == 0:
        return {**result, "status": "open_only", "sink_at_target_a": 0.0}
    available, minimum = float(budget), float((floor-lo)/budget)
    if not _positive(available) or not _positive(minimum):
        raise ValueError("load limit is outside the supported numerical range")
    return {**result, "status": "finite", "minimum_ohm": minimum,
            "sink_at_target_a": available}


def trial(candidates, net, rails, loads, assume_high_z, min_v=None):
    """Shared CLI and workbench path. A what-if trial cannot alter the review."""
    row = next((item for item in candidates if item["net"] == net), None)
    if row is None:
        raise ValueError(f"no divider candidate for --net {net!r}")
    if type(assume_high_z) is not bool:
        raise ValueError("expected a boolean for the high-impedance assumption")
    if row["other_pins"] and not assume_high_z:
        raise ValueError("external pins connected to midpoint; use --assume-high-z only for a hypothetical high-impedance input")
    if not isinstance(rails, dict) or not rails.keys() <= {arm["net"] for arm in row["arms"]}:
        raise ValueError("--rail may only supply the selected divider's two outer nets")
    if any(not _positive(r) for r in loads) or len(set(loads)) != len(loads):
        raise ValueError("--load-ohm must be positive, finite and unique")
    exp = experiment(row, rails, [None, *loads])
    exp.update(net=net, mapped_v=row["mapped_v"], mapped_source=row["source"],
               assume_high_z=assume_high_z, dc_open_capacitors=row["capacitors"],
               ignored_pins=row["other_pins"], load_to=exp["lower"]["net"],
               tolerance_corners=any(t["corner"] != "nominal" for t in exp["trials"]))
    for t in exp["trials"]:
        t["delta_from_mapped_v"] = t["mid_v"] - row["mapped_v"] if row["mapped_v"] is not None else None
    if min_v is not None:
        exp["load_limit"] = load_limit(exp, min_v)
    return exp


def spice_cases(exp):
    return [{"high_v": exp["upper"]["volts"], "low_v": exp["lower"]["volts"],
             **{key: trial[key] for key in ("upper_ohm", "lower_ohm", "load_ohm")}}
            for trial in exp["trials"]]
