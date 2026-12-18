"""Normalisation of JLCEDA netlist components and library attribute aliases."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

# Attribute names differ between library parts and between device types. Each
# entry is (attribute name, limit class). "absolute" limits get the full 80%
# derating; "operating" limits are recommended operating ceilings, where a
# component at exactly its ceiling is normal (no 80% derating is applied).
RatingAlias = tuple[str, str]

VOLTAGE_ALIASES: dict[str, list[RatingAlias]] = {
    "capacitor": [
        ("Voltage Rating", "absolute"),
        ("Voltage Rated", "absolute"),
        ("Rated Voltage", "absolute"),
        ("Voltage - Rated", "absolute"),
        ("Withstanding Voltage", "absolute"),
        ("Voltage", "absolute"),
    ],
    "resistor": [
        # Never substitute a short-time overload test for a DC working limit.
        ("Operating Voltage (Max)", "absolute"),
        ("Operating Voltage", "absolute"),
        ("Max. Working Voltage", "absolute"),
        ("Max Working Voltage", "absolute"),
        ("Working Voltage", "absolute"),
        ("Rated Voltage", "absolute"),
        ("Voltage - Rated", "absolute"),
        ("Voltage Rating", "absolute"),
        ("Voltage-Supply(Max)", "absolute"),
    ],
    "inductor": [
        ("Voltage Rating", "absolute"),
        ("Rated Voltage", "absolute"),
    ],
    "mosfet": [
        ("Drain Source Voltage (Vdss)", "absolute"),
        ("Drain-Source Voltage", "absolute"),
        ("Vds", "absolute"),
        ("Voltage - DC Reverse (Vr) (Max)", "absolute"),
    ],
    "diode": [
        ("Reverse Voltage", "absolute"),
        ("Reverse Voltage (Vr)", "absolute"),
        ("Voltage - DC Reverse (Vr) (Max)", "absolute"),
        ("DC Reverse Voltage", "absolute"),
        ("Voltage Rating", "absolute"),
    ],
    "led": [
        ("Reverse Voltage", "absolute"),
        ("Reverse Voltage (Vr)", "absolute"),
        ("Voltage - DC Reverse (Vr) (Max)", "absolute"),
    ],
    "ic": [
        ("Absolute Maximum Voltage", "absolute"),
        ("Supply Voltage (Max)", "absolute"),
        ("VCC Max", "absolute"),
        ("Voltage - Supply", "operating"),
        ("Input Voltage", "operating"),
    ],
    "module": [
        ("Absolute Maximum Voltage", "absolute"),
        ("Supply Voltage (Max)", "absolute"),
        ("Voltage - Supply", "operating"),
        ("Input Voltage", "operating"),
    ],
    "connector": [
        ("Voltage Rating", "operating"),
        ("Voltage Rating (DC)", "operating"),
        ("Voltage Rating (AC)", "operating"),
        ("Rated Voltage", "operating"),
    ],
    "switch": [
        ("Voltage Rating", "operating"),
        ("Voltage Rating (DC)", "operating"),
        ("Voltage Rating (AC)", "operating"),
        ("Rated Voltage", "operating"),
    ],
    "buzzer": [
        ("Voltage - Supply", "operating"),
        ("Voltage Rating", "operating"),
    ],
    "fuse": [
        ("Voltage Rating", "absolute"),
    ],
    "testpoint": [],
    "other": [
        ("Absolute Maximum Voltage", "absolute"),
        ("Max Voltage", "absolute"),
        ("Maximum Voltage", "absolute"),
        ("Voltage Rating", "absolute"),
        ("Voltage Rating (DC)", "absolute"),
        ("Rated Voltage", "absolute"),
        ("Voltage-Supply(Max)", "absolute"),
        ("Working Voltage", "absolute"),
        ("Vmax", "absolute"),
        ("Voltage", "absolute"),
    ],
}

POWER_ALIASES: dict[str, list[RatingAlias]] = {
    "resistor": [
        ("Power(Watts)", "absolute"),
        ("Power Rating", "absolute"),
        ("Rated Power", "absolute"),
        ("Wattage", "absolute"),
        ("Power", "absolute"),
    ],
    "mosfet": [
        ("Power Dissipation (Pd)", "absolute"),
        ("Power Dissipation (Max)", "absolute"),
        ("Power Dissipation", "absolute"),
    ],
    "diode": [
        ("Power Dissipation", "absolute"),
        ("Power Dissipation (Max)", "absolute"),
    ],
    "other": [
        ("Power(Watts)", "absolute"),
        ("Power Rating", "absolute"),
        ("Rated Power", "absolute"),
        ("Power Dissipation", "absolute"),
        ("Wattage", "absolute"),
    ],
}

CURRENT_ALIASES: dict[str, list[RatingAlias]] = {
    "resistor": [
        ("Current Rating", "absolute"),
        ("Rated Current", "absolute"),
        ("Max Current", "absolute"),
    ],
    "inductor": [
        ("Rated Current", "absolute"),
        ("Current Rating", "absolute"),
        ("Irms", "absolute"),
        ("RMS Current", "absolute"),
    ],
    "mosfet": [
        ("Continuous Drain Current (Id)", "absolute"),
        ("Current - Continuous Drain (Id)", "absolute"),
    ],
    "diode": [
        ("Current - DC Forward (If) (Max)", "absolute"),
        ("Forward Current", "absolute"),
        ("Current Rating", "absolute"),
    ],
    "led": [
        ("Current - DC Forward (If) (Max)", "absolute"),
        ("Forward Current", "absolute"),
    ],
    "connector": [
        ("Current Rating-Power", "absolute"),
        ("Current Rating", "absolute"),
        ("Rated Current", "absolute"),
    ],
    "switch": [
        ("Contact Current", "absolute"),
        ("Current Rating", "absolute"),
        ("Rated Current", "absolute"),
    ],
    "fuse": [
        ("Current Rating", "absolute"),
        ("Rated Current", "absolute"),
    ],
    "other": [
        ("Current Rating", "absolute"),
        ("Rated Current", "absolute"),
        ("Contact Current", "absolute"),
        ("Max Current", "absolute"),
    ],
}

TOLERANCE_ALIASES = ["Tolerance", "Tolerance(%)", "Tolerance (%)", "Tol"]
SUPPLIER_ALIASES = ["Supplier Part", "LCSC Part", "LCSC", "LCSC Part #"]
MANUFACTURER_ALIASES = ["Manufacturer", "Mfr", "Brand"]

# Capacitor families whose voltage derating differs from the generic threshold.
# The profile is only a label: which threshold (if any) applies is decided by
# the optional ``capacitor_derating`` config section, so an unconfigured
# profile never changes a verdict. Detection looks at the library's type /
# description text and, when present, the dielectric (temperature
# coefficient) field.
CAPACITOR_PROFILE_LABEL = {
    "aluminum_electrolytic": "铝电解电容",
    "tantalum": "钽电容",
    "ceramic_class2": "二类陶瓷电容（X5R/X7R 等）",
}
_CAPACITOR_PROFILE_PATTERNS: dict[str, list[str]] = {
    "aluminum_electrolytic": [r"铝电解|Alumin[i]?um"],
    "tantalum": [r"钽|Tantalum"],
    # Class-2 MLCC dielectrics (X5R, X6S, X7R, X7S, X7T, Y5V, Z5U ...).
    # Class-1 C0G/NP0 keeps the generic threshold.
    "ceramic_class2": [r"(?<![A-Za-z0-9])(?:X[5-8][RSTV]|Y5V|Z5U)(?![A-Za-z0-9])"],
}
_CAPACITOR_TEXT_KEYS = (
    "Type",
    "Capacitor Type",
    "Dielectric",
    "Temperature Coefficient",
    "温度系数",
    "LCSC Part Name",
    "DeviceName",
    "Description",
)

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
_RE_INDUCTOR = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([pnuµm]?)H$")
_RE_INDUCTOR_CODE = re.compile(r"^([0-9]+)([pnuµmR])([0-9]+)H$")
_RE_VOLTAGE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)V$")
_RE_VOLTAGE_RANGE = re.compile(
    r"^\s*[-+]?([0-9]+(?:\.[0-9]+)?)\s*(?:[uµmkM]?V)?\s*(?:~|～|—|–|-|to)\s*([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)V\s*$",
    re.I,
)
_RE_POWER = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)W$")
_RE_CURRENT = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)A$")
_RE_TOLERANCE = re.compile(r"^[±+\-]?\s*([0-9]+(?:\.[0-9]+)?)\s*%?$")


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


def parse_inductance(text: str | None) -> float | None:
    if not text:
        return None
    value = str(text).strip()
    match = _RE_INDUCTOR.match(value)
    if match:
        return float(match.group(1)) * _scale(match.group(2))
    match = _RE_INDUCTOR_CODE.match(value)
    if match:
        return float(f"{match.group(1)}.{match.group(3)}") * _scale(match.group(2))
    return None


def parse_voltage(text: Any) -> float | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    value = str(text).strip()
    match = _RE_VOLTAGE_RANGE.match(value)
    if match:
        return float(match.group(2)) * _scale(match.group(3))
    match = _RE_VOLTAGE.match(value)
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


def parse_tolerance(text: Any) -> float | None:
    """Return tolerance in percent, e.g. ``±10%`` -> 10.0."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    match = _RE_TOLERANCE.match(str(text).strip())
    if match:
        return float(match.group(1))
    return None


class RatingInputError(ValueError):
    """A rating supplied by config or a model is not a positive number."""

    def __init__(self, field_name: str, value: Any, part: str = ""):
        self.field_name = field_name
        self.value = value
        self.part = part
        where = f"{part} 的 " if part else ""
        super().__init__(
            f"{where}{field_name}={value!r} 不是有效的正数；额定值必须大于 0，"
            "无法确认时请返回 null"
        )


def parse_positive_rating(value: Any, field_name: str, part: str = "") -> float | None:
    """Parse a rating and reject zero, negative, NaN or non-numeric input.

    ``null`` / ``None`` means "unknown" and stays ``None``. Unit suffixes such
    as ``6 V`` are accepted so a host model returning a quoted value does not
    crash the pipeline. Anything else raises a structured ``RatingInputError``.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        raise RatingInputError(field_name, value, part)
    parser = {"voltage_max_v": parse_voltage, "power_w": parse_power, "current_rating_a": parse_current}.get(
        field_name
    )
    if parser is None:
        raise RatingInputError(field_name, value, part)
    try:
        parsed = parser(value)
    except OverflowError as exc:
        raise RatingInputError(field_name, value, part) from exc
    if parsed is None and isinstance(value, str):
        try:
            parsed = float(value.strip())
        except ValueError:
            parsed = None
    if parsed is None or not math.isfinite(parsed) or parsed <= 0:
        raise RatingInputError(field_name, value, part)
    return parsed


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


def _alias_text(props: dict[str, Any], aliases: list[str]) -> str:
    """Return the first non-empty aliased text value, or ``""``."""
    if not props:
        return ""
    canon = {_canonical_key(k): v for k, v in props.items()}
    for alias in aliases:
        value = canon.get(_canonical_key(alias))
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def lookup_rating(props: dict[str, Any], aliases: list[RatingAlias]) -> tuple[str | None, Any, str]:
    """Return (original key, value, limit class) for the first matching alias."""
    if not props:
        return None, None, "absolute"
    canon = {_canonical_key(k): (k, v) for k, v in props.items()}
    for alias, limit_class in aliases:
        hit = canon.get(_canonical_key(alias))
        if hit:
            return hit[0], hit[1], limit_class
    return None, None, "absolute"


def detect_kind(
    props: dict[str, Any],
    value: str,
    footprint: str = "",
    designator: str = "",
) -> str:
    """Best-effort device kind from value, library attributes and designator.

    The kind selects the rating alias table. Misclassification only changes
    which attribute names are tried; it never invents a rating.
    """
    text = " ".join(
        str(props.get(key) or "")
        for key in ("Type", "LCSC Part Name", "DeviceName", "Description", "Value")
    )
    ref = (designator or "").upper()

    # Multi-letter EDA references are not necessarily the single-letter
    # passive prefix. High pin count does not imply a specific function either.
    if re.fullmatch(r"(?:CPU|PCH|MCU|FPGA|SoC)\d+[A-Z]?", ref, re.I):
        return "ic"
    if re.fullmatch(r"(?:DIMM[A-Z]*|RJ45|LAN|HDMI|PCIE[A-Z0-9]*|ATXPWR)\d*(?:_\d+)?", ref):
        return "connector"
    if parse_resistance(value) is not None:
        return "resistor"
    if parse_capacitance(value) is not None:
        return "capacitor"
    if parse_inductance(value) is not None:
        return "inductor"

    if re.search(r"Test-Point|测试点", text, re.I) or ref.startswith("TP"):
        return "testpoint"
    if any(k in props for k in ("Drain Source Voltage (Vdss)", "Continuous Drain Current (Id)")):
        return "mosfet"
    if re.search(r"N\s*沟道|P\s*沟道|MOSFET|\bMOS\b", text, re.I):
        return "mosfet"
    if re.search(r"LED|发光二极管|翠绿|普绿|灯珠|贴片灯|19-\d{3}", text, re.I):
        return "led"
    if any(k in props for k in ("Reverse Voltage", "Voltage - DC Reverse (Vr) (Max)")):
        return "diode"
    if re.search(r"二极管|Diode|Schottky|肖特基|稳压管|TVS", text, re.I):
        return "diode"
    if re.search(r"蜂鸣|Buzzer", text, re.I):
        return "buzzer"
    if re.search(r"保险丝|Fuse", text, re.I):
        return "fuse"
    if re.search(r"轻触开关|按键|按钮|Switch|Button", text, re.I):
        return "switch"
    if re.search(r"Type-C|USB|连接器|Connector|卡座|插座|排针|排母|Header|IPEX|端子", text, re.I):
        return "connector"
    if any(k in props for k in ("Voltage - Supply", "Output Current", "Supply Voltage (Max)")):
        return "module"
    if ref.startswith(("USB", "CARD", "RF", "J", "CN", "P")):
        return "connector"
    if ref.startswith(("U", "IC")):
        return "ic"
    if ref.startswith("SW"):
        return "switch"
    if ref.startswith("LED"):
        return "led"
    if ref.startswith("D"):
        return "diode"
    if ref.startswith(("Q", "T")):
        return "mosfet"
    if ref.startswith("L"):
        return "inductor"
    if ref.startswith("C"):
        return "capacitor"
    if ref.startswith("R"):
        return "resistor"
    return "other"


def detect_capacitor_profile(props: dict[str, Any]) -> str:
    """Return the capacitor family key for ``props``, or ``""`` when unknown.

    Every configured pattern is checked in a fixed order so the result does not
    depend on which attribute happened to be listed first. A part that matches
    nothing keeps the generic threshold.
    """
    if not props:
        return ""
    canon = {_canonical_key(k): v for k, v in props.items()}
    texts: list[str] = []
    for key in _CAPACITOR_TEXT_KEYS:
        value = canon.get(_canonical_key(key))
        if value is not None and str(value).strip():
            texts.append(str(value))
    if not texts:
        return ""
    text = " | ".join(texts)
    for profile in ("aluminum_electrolytic", "tantalum", "ceramic_class2"):
        for pattern in _CAPACITOR_PROFILE_PATTERNS[profile]:
            if re.search(pattern, text, re.I):
                return profile
    return ""


@dataclass
class Component:
    component_id: str
    designator: str
    part: str = ""
    value: str = ""
    footprint: str = ""
    manufacturer: str = ""
    supplier_part: str = ""
    tolerance_pct: float | None = None
    tolerance_source: str = ""
    voltage_limit_v: float | None = None
    voltage_limit_source: str = ""
    voltage_limit_class: str = "absolute"
    power_limit_w: float | None = None
    power_limit_source: str = ""
    current_limit_a: float | None = None
    current_limit_source: str = ""
    current_estimate_a: float | None = None
    current_estimate_source: str = ""
    current_estimate_estimated: bool = False
    current_estimate_assumptions: list[str] = field(default_factory=list)
    current_estimate_detail: str = ""
    current_estimate_evidence: dict[str, Any] = field(default_factory=dict)
    resistance_ohm: float | None = None
    capacitance_f: float | None = None
    inductance_h: float | None = None
    pins: dict[str, str | None] = field(default_factory=dict)
    pin_names: dict[str, str] = field(default_factory=dict)
    props: dict[str, Any] = field(default_factory=dict)
    kind: str = "other"
    capacitor_profile: str = ""
    overload_voltage_v: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "designator": self.designator,
            "part": self.part,
            "value": self.value,
            "footprint": self.footprint,
            "manufacturer": self.manufacturer,
            "supplier_part": self.supplier_part,
            "tolerance_pct": self.tolerance_pct,
            "tolerance_source": self.tolerance_source,
            "kind": self.kind,
            "capacitor_profile": self.capacitor_profile,
            "voltage_limit_v": self.voltage_limit_v,
            **({"overload_voltage_v": self.overload_voltage_v} if self.overload_voltage_v is not None else {}),
            "voltage_limit_source": self.voltage_limit_source,
            "voltage_limit_class": self.voltage_limit_class,
            "power_limit_w": self.power_limit_w,
            "power_limit_source": self.power_limit_source,
            "current_limit_a": self.current_limit_a,
            "current_limit_source": self.current_limit_source,
            "current_estimate_a": self.current_estimate_a,
            "current_estimate_source": self.current_estimate_source,
            "current_estimate_estimated": self.current_estimate_estimated,
            "current_estimate_assumptions": self.current_estimate_assumptions,
            "current_estimate_detail": self.current_estimate_detail,
            "current_estimate_evidence": self.current_estimate_evidence,
            "resistance_ohm": self.resistance_ohm,
            "capacitance_f": self.capacitance_f,
            "inductance_h": self.inductance_h,
            "pins": self.pins,
            "pin_names": self.pin_names,
        }


def normalize_components(
    raw_components: dict[str, dict[str, Any]],
    bom_rows: list[dict[str, str]],
    part_ratings: dict[str, dict[str, Any]],
    current_estimates: dict[str, float] | None = None,
    cache_ratings: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Component]:
    bom_by_designator: dict[str, dict[str, str]] = {}
    for row in bom_rows:
        for designator in re.split(r"[,\s]+", row.get("Designator", "")):
            if designator:
                bom_by_designator.setdefault(designator, row)

    estimates = current_estimates or {}
    cached_parts = cache_ratings or {}
    out: dict[str, Component] = {}
    for cid, raw in raw_components.items():
        props = raw.get("props") or {}
        designator = str(props.get("Designator") or cid)
        bom = bom_by_designator.get(designator, {})

        value = str(props.get("Value") or bom.get("Value") or "")
        part = _alias_text(bom, ["Manufacturer Part"]) or _alias_text(
            props, ["Manufacturer Part"]
        ) or _alias_text(props, ["Device"])
        # Native .enet exports use Footprint for a library ID, while the
        # human-readable package is in FootprintName and the BOM Footprint.
        footprint = str(bom.get("Footprint") or props.get("FootprintName")
                        or props.get("Footprint Name") or props.get("Footprint") or "")
        manufacturer = _alias_text(bom, MANUFACTURER_ALIASES) or _alias_text(
            props, MANUFACTURER_ALIASES
        )
        supplier_part = _alias_text(bom, SUPPLIER_ALIASES) or _alias_text(
            props, SUPPLIER_ALIASES
        )

        kind = detect_kind(props, value, footprint, designator)
        tolerance_key, tolerance_raw = lookup_prop(props, TOLERANCE_ALIASES)
        voltage_key, voltage_raw, voltage_class = lookup_rating(
            props, VOLTAGE_ALIASES.get(kind) or VOLTAGE_ALIASES["other"]
        )
        power_key, power_raw, _ = lookup_rating(
            props, POWER_ALIASES.get(kind) or POWER_ALIASES["other"]
        )
        current_key, current_raw, _ = lookup_rating(
            props, CURRENT_ALIASES.get(kind) or CURRENT_ALIASES["other"]
        )

        comp = Component(
            component_id=cid,
            designator=designator,
            part=part,
            value=value,
            footprint=footprint,
            manufacturer=manufacturer,
            supplier_part=supplier_part,
            props=props,
            kind=kind,
            capacitor_profile=detect_capacitor_profile(props) if kind == "capacitor" else "",
        )

        if kind == "resistor":
            _, overload_raw = lookup_prop(props, ["Overload Voltage (Max)", "Max Overload Voltage"])
            comp.overload_voltage_v = parse_voltage(overload_raw)
        if tolerance_raw is not None:
            comp.tolerance_pct = parse_tolerance(tolerance_raw)
            if comp.tolerance_pct is not None:
                comp.tolerance_source = f"property {tolerance_key}={tolerance_raw}"
        if voltage_raw is not None:
            comp.voltage_limit_v = parse_voltage(voltage_raw)
            if comp.voltage_limit_v is not None:
                comp.voltage_limit_source = f"property {voltage_key}={voltage_raw}"
                comp.voltage_limit_class = voltage_class
        if power_raw is not None:
            comp.power_limit_w = parse_power(power_raw)
            if comp.power_limit_w is not None:
                comp.power_limit_source = f"property {power_key}={power_raw}"
        if current_raw is not None:
            comp.current_limit_a = parse_current(current_raw)
            if comp.current_limit_a is not None:
                comp.current_limit_source = f"property {current_key}={current_raw}"

        override = part_ratings.get(supplier_part) or {}
        voltage_override = parse_positive_rating(
            override.get("voltage_max_v"), "voltage_max_v", supplier_part
        )
        power_override = parse_positive_rating(override.get("power_w"), "power_w", supplier_part)
        current_override = parse_positive_rating(
            override.get("current_rating_a"), "current_rating_a", supplier_part
        )
        if comp.voltage_limit_v is None and voltage_override is not None:
            comp.voltage_limit_v = voltage_override
            comp.voltage_limit_source = f"config:part_ratings[{supplier_part}]"
            comp.voltage_limit_class = str(override.get("voltage_class") or "absolute")
        if comp.power_limit_w is None and power_override is not None:
            comp.power_limit_w = power_override
            comp.power_limit_source = f"config:part_ratings[{supplier_part}]"
        if comp.current_limit_a is None and current_override is not None:
            comp.current_limit_a = current_override
            comp.current_limit_source = f"config:part_ratings[{supplier_part}]"

        comp.resistance_ohm = parse_resistance(value)
        cached = cached_parts.get(supplier_part) or {}
        if cached.get("working_voltage_rule") == "min_vmax_sqrt_pr" and (
            kind != "resistor" or cached["manufacturer_part"] != part
            or comp.resistance_ohm != cached["resistance_ohm"]
            or not comp.power_limit_w or not 0 < comp.power_limit_w <= cached["max_applicable_power_w"]
        ):
            cached = {}
        cached_voltage = parse_positive_rating(
            cached.get("voltage_max_v"), "voltage_max_v", supplier_part
        )
        cached_power = parse_positive_rating(cached.get("power_w"), "power_w", supplier_part)
        cached_current = parse_positive_rating(
            cached.get("current_rating_a"), "current_rating_a", supplier_part
        )
        if comp.voltage_limit_v is None and cached_voltage is not None:
            comp.voltage_limit_v = cached_voltage
            comp.voltage_limit_source = f"cache:{supplier_part}"
            if cached.get("working_voltage_rule") == "min_vmax_sqrt_pr":
                # Apply the continuous rating only to this matched part, using
                # the power declared on the board at the nominal resistance.
                comp.voltage_limit_v = min(cached_voltage, math.sqrt(comp.power_limit_w * comp.resistance_ohm))
                comp.voltage_limit_source += (
                    f" · min({cached_voltage:g} V, √({comp.power_limit_w:g} W × {comp.resistance_ohm:g} Ω))"
                )
            comp.voltage_limit_class = "absolute"
        if comp.power_limit_w is None and cached_power is not None:
            comp.power_limit_w = cached_power
            comp.power_limit_source = f"cache:{supplier_part}"
        if comp.current_limit_a is None and cached_current is not None:
            comp.current_limit_a = cached_current
            comp.current_limit_source = f"cache:{supplier_part}"

        estimated = estimates.get(designator)
        if estimated is None:
            estimated = estimates.get(supplier_part)
        if estimated is not None:
            comp.current_estimate_a = float(estimated)
            comp.current_estimate_source = "config current_estimates"

        comp.capacitance_f = parse_capacitance(value)
        comp.inductance_h = parse_inductance(value)

        for number, pin in (raw.get("pinInfoMap") or {}).items():
            net = pin.get("net") if isinstance(pin, dict) else None
            comp.pins[str(number)] = net or None
            name = pin.get("name") if isinstance(pin, dict) else None
            comp.pin_names[str(number)] = str(name or "")

        out[cid] = comp
    return out
