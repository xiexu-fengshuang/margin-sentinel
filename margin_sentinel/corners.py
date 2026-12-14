"""Bounded DC cases for independent rail endpoints and resistor tolerances."""
from __future__ import annotations

from itertools import product
import math

from .config import _finite_number
from .normalize import Component


def validate_axes(spec: dict, conditions: dict) -> None:
    """Reject invalid ranges before opening an editor or requesting a model."""
    if not isinstance(spec, dict) or set(spec) - {"rails", "resistors"}:
        raise ValueError("corners accepts rails and/or resistors")
    rails, resistors = spec.get("rails", {}), spec.get("resistors", {})
    if not isinstance(rails, dict) or not isinstance(resistors, dict):
        raise ValueError("corners.rails and corners.resistors must be objects")
    dimensions = len(rails) + len(resistors)
    if not 1 <= dimensions <= 5 or 2 ** dimensions + len(conditions) > 32:
        raise ValueError("corners needs 1–5 axes and at most 32 cases including named conditions")
    if any(f"边界 {i+1}" in conditions for i in range(2 ** dimensions)):
        raise ValueError("named condition collides with a generated corner")
    for net, values in rails.items():
        if not net.strip() or not isinstance(values, list) or len(values) != 2:
            raise ValueError(f"corners.rails[{net}] expects [minimum, maximum] in V")
        low, high = (_finite_number(v, f"corners.rails[{net}]", positive=False) for v in values)
        if low >= high:
            raise ValueError(f"corners.rails[{net}] must be strictly increasing")
    for ref, value in resistors.items():
        if not ref.strip():
            raise ValueError("blank designator in corners.resistors")
        if value != "property" and _finite_number(value, f"corners.resistors[{ref}]", positive=True) >= 100:
            raise ValueError(f"corners.resistors[{ref}] tolerance must be below 100 percent")


def expand(spec: dict, components: dict[str, Component]) -> dict:
    """Produce the Cartesian product in stable order. No inference of signal ranges."""
    if not spec:
        return {}
    rails, resistors = spec.get("rails", {}), spec.get("resistors", {})
    nets = {net for c in components.values() for net in c.pins.values() if net and net != "<unconnected>"}
    if missing := rails.keys() - nets:
        raise ValueError(f"corners: unknown nets {sorted(missing)}")
    options = {}
    for ref, value in sorted(resistors.items()):
        matches = [c for c in components.values() if c.designator == ref]
        if len(matches) != 1 or matches[0].kind != "resistor":
            raise ValueError(f"corners: expected one resistor with designator {ref}")
        c = matches[0]
        nominal = c.resistance_ohm
        if not nominal or nominal <= 0 or not math.isfinite(nominal):
            raise ValueError(f"corners: {ref} needs a positive nominal resistance")
        source = "plan"
        if value == "property":
            source = c.tolerance_source
            if "±" not in source or "%" not in source or not c.tolerance_pct or not 0 < c.tolerance_pct < 100:
                raise ValueError(f"corners: {ref} requires an explicit symmetric ± tolerance property")
            value = c.tolerance_pct
        options[ref] = []
        for pct in (-value, value):
            actual = nominal * (1 + pct / 100)
            if not math.isfinite(actual) or actual <= 0 or actual == nominal:
                raise ValueError(f"corners: invalid resistance range for {ref}")
            options[ref].append({"nominal_ohm": nominal, "change_pct": pct, "ohm": actual, "source": source})
    voltages = sorted(rails)
    axes = [rails[net] for net in voltages] + list(options.values())
    return {
        f"边界 {i}": {"rails": dict(zip(voltages, values[:len(voltages)])),
                     "resistors": dict(zip(options, values[len(voltages):]))}
        for i, values in enumerate(product(*axes), start=1)
    }


def overview(original: dict, scenarios: dict) -> dict:
    """Report violations exposed only by expansion, retaining uncertainty elsewhere."""
    known = {f["id"] for run in original["runs"] if run["name"] not in scenarios
             for f in run["findings"] if f["severity"] == "violation"}
    exposed = [f for f in original["envelope"] if f["severity"] == "violation" and f["id"] not in known]
    return {
        "count": len(scenarios), "additional_violations": len(exposed),
        "examples": [{k: f[k] for k in ("id", "designator", "rule", "ratio", "condition")}
                     for f in exposed[:5]],
    }
