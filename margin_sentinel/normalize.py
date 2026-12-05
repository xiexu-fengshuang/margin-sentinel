"""Normalisation of JLCEDA netlist components and library attribute aliases."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Attribute names differ between library parts. Ordered by preference.
VOLTAGE_ALIASES = [
    "Voltage-Supply(Max)",
    "Absolute Maximum Voltage",
    "Max Voltage",
    "Maximum Voltage",
    "Rated Voltage",
    "Voltage Rating",
    "Working Voltage",
    "Vmax",
    "Voltage",
]
POWER_ALIASES = [
    "Power(Watts)",
    "Power Rating",
    "Rated Power",
    "Power Dissipation",
    "Wattage",
    "Power",
]
CURRENT_ALIASES = [
    "Current Rating",
    "Rated Current",
    "Max Current",
    "Maximum Current",
    "Current",
]
SUPPLIER_ALIASES = ["Supplier Part", "LCSC Part", "LCSC", "LCSC Part #"]
MANUFACTURER_ALIASES = ["Manufacturer", "Mfr", "Brand"]

_SCALES = {
    "p": 1e-12,
    "n": 1e-9,
    "u": 1e-6,
    "µ": 1e-6,
    "m": 1e-3,
    "k": 1e3,
    "K": 1e3,
    "M": 1e6,
    "G": 1e9,
    "": 1.0,
}

_RE_RESISTOR = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([pnuµmkKMGR]?)Ω$")
_RE_RESISTOR_CODE = re.compile(r"^([0-9]+)([kKmMrR])([0-9]+)$")
_RE_CAPACITOR = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([pnuµm]?)F$")
_RE_CAPACITOR_CODE = re.compile(r"^([0-9]+)([pnuµm])([0-9]+)F$")
_RE_VOLTAGE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)V$")
_RE_POWER = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)W$")
_RE_CURRENT = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)A$")


def _scale(prefix: str) -> float:
    return _SCALES.get(prefix, 1.0)


def parse_resistance(text: str | None) -> float | None:
    if not text:
        return None
    value = str(text).strip()
    match = _RE_RESISTOR.match(value)
    if match:
        return float(match.group(1)) * _scale(match.group(2))
    match = _RE_RESISTOR_CODE.match(value)
    if match:
        return float(f"{match.group(1)}.{match.group(3)}") * _scale(match.group(2))
    return None


def parse_capacitance(text: str | None) -> float | None:
    if not text:
        return None
    value = str(text).strip()
    match = _RE_CAPACITOR.match(value)
    if match:
        return float(match.group(1)) * _scale(match.group(2))
    match = _RE_CAPACITOR_CODE.match(value)
    if match:
        return float(f"{match.group(1)}.{match.group(3)}") * _scale(match.group(2))
    return None


def parse_voltage(text: Any) -> float | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    match = _RE_VOLTAGE.match(str(text).strip())
    if match:
        return float(match.group(1)) * _scale(match.group(2))
    return None


def parse_power(text: Any) -> float | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    match = _RE_POWER.match(str(text).strip())
    if match:
        return float(match.group(1)) * _scale(match.group(2))
    return None


def parse_current(text: Any) -> float | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    match = _RE_CURRENT.match(str(text).strip())
    if match:
        return float(match.group(1)) * _scale(match.group(2))
    return None


def _canonical_key(name: str) -> str:
    return re.sub(r"[\s()（）_\-/]", "", str(name)).lower()


def lookup_prop(props: dict[str, Any], aliases: list[str]) -> tuple[str | None, Any]:
    """Return (original key, value) for the first matching alias."""
    if not props:
        return None, None
    canon = {_canonical_key(k): (k, v) for k, v in props.items()}
    for alias in aliases:
        hit = canon.get(_canonical_key(alias))
        if hit:
            return hit
    return None, None


@dataclass
class Component:
    component_id: str
    designator: str
    part: str = ""
    value: str = ""
    footprint: str = ""
    manufacturer: str = ""
    supplier_part: str = ""
    voltage_limit_v: float | None = None
    voltage_limit_source: str = ""
    power_limit_w: float | None = None
    power_limit_source: str = ""
    current_limit_a: float | None = None
    current_limit_source: str = ""
    resistance_ohm: float | None = None
    capacitance_f: float | None = None
    pins: dict[str, str | None] = field(default_factory=dict)
    props: dict[str, Any] = field(default_factory=dict)
    kind: str = "other"

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "designator": self.designator,
            "part": self.part,
            "value": self.value,
            "footprint": self.footprint,
            "manufacturer": self.manufacturer,
            "supplier_part": self.supplier_part,
            "kind": self.kind,
            "voltage_limit_v": self.voltage_limit_v,
            "voltage_limit_source": self.voltage_limit_source,
            "power_limit_w": self.power_limit_w,
            "power_limit_source": self.power_limit_source,
            "current_limit_a": self.current_limit_a,
            "current_limit_source": self.current_limit_source,
            "resistance_ohm": self.resistance_ohm,
            "capacitance_f": self.capacitance_f,
            "pins": self.pins,
        }


def normalize_components(
    raw_components: dict[str, dict[str, Any]],
    bom_rows: list[dict[str, str]],
    part_ratings: dict[str, dict[str, Any]],
) -> dict[str, Component]:
    bom_by_designator: dict[str, dict[str, str]] = {}
    for row in bom_rows:
        for designator in re.split(r"[,\s]+", row.get("Designator", "")):
            if designator:
                bom_by_designator[designator] = row

    out: dict[str, Component] = {}
    for cid, raw in raw_components.items():
        props = raw.get("props") or {}
        designator = str(props.get("Designator") or cid)
        bom = bom_by_designator.get(designator, {})

        value = str(props.get("Value") or bom.get("Value") or "")
        part = str(bom.get("Manufacturer Part") or props.get("Device") or "")
        footprint = str(bom.get("Footprint") or props.get("Footprint") or "")
        manufacturer = str(bom.get("Manufacturer") or "")
        supplier_part = str(
            bom.get("Supplier Part") or props.get("Supplier Part") or ""
        )

        voltage_key, voltage_raw = lookup_prop(props, VOLTAGE_ALIASES)
        power_key, power_raw = lookup_prop(props, POWER_ALIASES)
        current_key, current_raw = lookup_prop(props, CURRENT_ALIASES)

        comp = Component(
            component_id=cid,
            designator=designator,
            part=part,
            value=value,
            footprint=footprint,
            manufacturer=manufacturer,
            supplier_part=supplier_part,
            props=props,
        )

        if voltage_raw is not None:
            comp.voltage_limit_v = parse_voltage(voltage_raw)
            if comp.voltage_limit_v is not None:
                comp.voltage_limit_source = f"property {voltage_key}={voltage_raw}"
        if power_raw is not None:
            comp.power_limit_w = parse_power(power_raw)
            if comp.power_limit_w is not None:
                comp.power_limit_source = f"property {power_key}={power_raw}"
        if current_raw is not None:
            comp.current_limit_a = parse_current(current_raw)
            if comp.current_limit_a is not None:
                comp.current_limit_source = f"property {current_key}={current_raw}"

        override = part_ratings.get(supplier_part) or {}
        if comp.voltage_limit_v is None and override.get("voltage_max_v") is not None:
            comp.voltage_limit_v = float(override["voltage_max_v"])
            comp.voltage_limit_source = f"config part_ratings[{supplier_part}]"
        if comp.power_limit_w is None and override.get("power_w") is not None:
            comp.power_limit_w = float(override["power_w"])
            comp.power_limit_source = f"config part_ratings[{supplier_part}]"
        if comp.current_limit_a is None and override.get("current_rating_a") is not None:
            comp.current_limit_a = float(override["current_rating_a"])
            comp.current_limit_source = f"config part_ratings[{supplier_part}]"

        comp.resistance_ohm = parse_resistance(value)
        comp.capacitance_f = parse_capacitance(value)
        if comp.resistance_ohm is not None:
            comp.kind = "resistor"
        elif comp.capacitance_f is not None:
            comp.kind = "capacitor"

        for number, pin in (raw.get("pinInfoMap") or {}).items():
            net = pin.get("net") if isinstance(pin, dict) else None
            comp.pins[str(number)] = net or None

        out[cid] = comp
    return out
