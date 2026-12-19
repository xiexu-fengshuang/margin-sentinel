"""Opt-in absolute limits and operating ranges bound to identified terminal pairs."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import math
import re

from .config import PIN_IDENTITY, validate_pin_limits
from .normalize import Component, MANUFACTURER_ALIASES, SUPPLIER_ALIASES, lookup_prop


def _check_source(ref: str, target: dict, props: dict, *, native=False) -> None:
    # A matching BOM may have overwritten a stale or different library part.
    # Compare all explicit identity fields before relying on the merged record.
    raw_id = str(props.get("Footprint") or "")
    library_id = native and re.fullmatch(r"[0-9a-fA-F]{16}(?:[0-9a-fA-F]{16})?", raw_id)
    keys = ["FootprintName"] if library_id else ["Footprint", "FootprintName"]
    for attr, names in (("part", ["Manufacturer Part"]), ("footprint", keys),
                        ("manufacturer", MANUFACTURER_ALIASES), ("supplier_part", SUPPLIER_ALIASES)):
        for name in names:
            _, value = lookup_prop(props, [name])
            if value is not None and str(value).strip() and str(value).strip() != target[attr]:
                raise ValueError(f"pin_limits[{ref}] {attr} conflicts with source data")


def bind_pin_limits(components: dict[str, Component], cfg: dict, netlists=(), boms=()) -> dict:
    """Fail closed on a stale BOM, ambiguous reference or changed symbol.

    Source exports are checked before the first scan. Frozen reviews only have
    normalized records, which must independently satisfy the same binding.
    """
    targets = validate_pin_limits(cfg)
    if not targets:
        return {}
    by_ref = defaultdict(list)
    for comp in components.values():
        by_ref[comp.designator].append(comp)
    for bom in boms:
        for row in bom:
            ref = row.get("Designator")
            if ref in targets:
                _check_source(ref, targets[ref], row)
    for ref, target in targets.items():
        if len(by_ref[ref]) != 1:
            raise ValueError(f"pin_limits must match exactly one component: {ref}")
        comp = by_ref[ref][0]
        for attr in PIN_IDENTITY:
            if getattr(comp, attr) != target[attr]:
                raise ValueError(f"pin_limits[{ref}] {attr} mismatch")
        exports = [data["components"][comp.component_id] for data in netlists
                   if comp.component_id in data["components"]]
        for raw in exports:
            props = raw.get("props") or {}
            if props.get("Designator", ref) != ref:
                raise ValueError(f"pin_limits[{ref}] inconsistent designator in export")
            _check_source(ref, target, props, native=True)
        for limit in target["limits"].values():
            for number, name in (limit["positive"], limit["negative"]):
                if number not in comp.pins or comp.pin_names.get(number) != name:
                    raise ValueError(f"pin_limits[{ref}] expected pin {number} named {name}")
                for raw in exports:
                    info = (raw.get("pinInfoMap") or {}).get(number)
                    if info is None:
                        continue
                    if (str(info.get("number", number)) != number or info.get("name") != name
                            or (info.get("net") or None) != comp.pins[number]):
                        raise ValueError(f"pin_limits[{ref}] inconsistent export for pin {number}")
    return targets


def operating_margin(positive_v: float, negative_v: float, low_v: float, high_v: float) -> dict:
    """Distances to both inclusive endpoints. Preserve the sign and the limiting side."""
    signed = Decimal(str(positive_v)) - Decimal(str(negative_v))
    low = signed - Decimal(str(low_v))
    high = Decimal(str(high_v)) - signed
    if not all(math.isfinite(float(v)) for v in (signed, low, high)):
        raise ValueError("pin operating margin is outside the numeric range")
    return {"signed_v": float(signed), "lower_margin_v": float(low), "upper_margin_v": float(high),
            "margin_v": float(min(low, high)),
            "nearest": "lower" if low < high else "upper" if high < low else "both"}


def pin_stress(positive_v: float, negative_v: float, mode: str) -> tuple[float, float | None, str]:
    """Return signed difference, nonnegative stress and possible abstention.

    Decimal rail subtraction keeps e.g. 5.3 - 5.0 on the 300 mV boundary.
    An upper-only constraint models V(A) <= V(B) + limit. A complementary
    lower bound requires its own check, potentially against another pin.
    """
    if mode not in {"upper", "forward", "magnitude"}:
        raise ValueError("pin_stress only handles single-sided limits or magnitude")
    signed = float(Decimal(str(positive_v)) - Decimal(str(negative_v)))
    if not math.isfinite(signed):
        raise ValueError("pin voltage difference is outside the numeric range")
    if mode == "upper":
        return signed, max(0.0, signed), ""
    if signed == 0:
        return signed, None, "zero_voltage_differential"
    if mode == "forward" and signed < 0:
        return signed, None, "reverse_pin_polarity"
    return signed, abs(signed), ""
