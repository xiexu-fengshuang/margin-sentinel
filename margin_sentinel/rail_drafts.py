"""Suggest possible voltages without applying them to electrical checks."""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from .rules import named_rail

SCHEMA_VERSION = "1.0"

GROUND_NETS = {"GND", "AGND", "DGND", "VSS", "0V", "0"}
OUTPUT_VOLTAGE_ALIASES = (
    "Output Voltage",
    "输出电压",
    "Vout",
    "VOUT",
    "Output Voltage (V)",
)
POWER_SYMBOL_VOLTAGE_ALIASES = (
    "Voltage",
    "Voltage Rating",
    "Rated Voltage",
    "Net Voltage",
    "Value",
)
POWER_SYMBOL_TYPES = {"电源符号", "电源", "power", "power symbol", "power flag"}

CONFIDENCE_NET_NAME = 0.90
CONFIDENCE_DOMAIN_NAME = 0.65
CONFIDENCE_OUTPUT_PROPERTY = 0.95
CONFIDENCE_POWER_SYMBOL = 0.80

SOURCE_ORDER = {
    "net_name": 0,
    "component_output_voltage": 1,
    "power_symbol": 2,
    "domain_name": 3,
}


def _canonical_key(name: Any) -> str:
    return re.sub(r"[\s()（）_\-/]", "", str(name)).lower()


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _is_ground(net: str) -> bool:
    return net.strip().upper().replace(" ", "") in GROUND_NETS


def _is_output_pin(name: str) -> bool:
    token = re.sub(r"[^A-Z0-9]", "", name.upper())
    if token in {"VOUT", "OUT", "OUTPUT", "VO"}:
        return True
    return bool(re.fullmatch(r"(?:VOUT|OUT|OUTPUT|VO)\d+", token))


def _pin_rows(comp: dict[str, Any]) -> list[tuple[str, str, str]]:
    pins: list[tuple[str, str, str]] = []
    for number, pin in (comp.get("pinInfoMap") or {}).items():
        if not isinstance(pin, dict):
            continue
        net = pin.get("net")
        connected = net if isinstance(net, str) and net.strip() and net != "<unconnected>" else ""
        pins.append((str(number), _text(pin.get("name")), connected))
    return pins


def _pins(comp: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(number, name, net) for number, name, net in _pin_rows(comp) if net]


def _components(
    data: dict[str, Any], warnings: list[str]
) -> list[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    components = data.get("components")
    if not isinstance(components, dict):
        raise ValueError("not a JLCEDA JSON netlist (missing components)")
    out: list[tuple[str, str, dict[str, Any], dict[str, Any]]] = []
    for cid, comp in components.items():
        if not isinstance(comp, dict):
            warnings.append(f"component {cid} is not an object; skipped")
            continue
        props = comp.get("props")
        if not isinstance(props, dict):
            warnings.append(f"component {cid} has no props object; using empty properties")
            props = {}
        designator = _text(props.get("Designator")) or str(cid)
        out.append((designator, str(cid), props, comp))
    out.sort(key=lambda item: (item[0], item[1]))
    return out


def _name_candidate(
    net: str, patterns: list[Any]
) -> tuple[float, int, str] | None:
    upper = net.strip().upper().replace(" ", "")
    if not upper or upper in GROUND_NETS:
        return None
    candidate = named_rail(net, patterns)
    return candidate if candidate and candidate[0] != 0 else None


# Domain hints are opt-in and deliberately narrower than a numeric search.
# Accept the entire name or nothing. In particular +3V3_AUX_PGD is a signal.
_DOMAINS = {"AUX", "STBY", "STANDBY", "DUAL", "SYS", "MAIN", "ALW", "RTC",
            "IO", "ANA", "DIG", "CORE", "CPU", "PROC", "PLL", "LC", "LDO"}
_SUPPLIES = {"VCC", "VDD", "VCCPRIM", "VCCA", "VCCIO", "VDDIO", "AVDD", "DVDD",
             "VIN", "VBUS", "VOUT", "VSYS"}
_VOLTS = re.compile(r"([0-9]{1,3})(?:V([0-9]{1,4})|(?:[.P]([0-9]{1,4}))?V)")
_EMBEDDED = re.compile(r"(VCC|VDD|VCCA|VDDIO|VCCIO)([0-9]{1,3})P([0-9]{1,4})")


def domain_voltage(net: str) -> float | None:
    """Extract only a complete voltage token and whitelisted domain qualifiers."""
    if not net.isascii() or len(net) > 64:
        return None
    name = net.strip().upper()
    sign = -1 if name.startswith("-") else 1
    fields = name.removeprefix("+").removeprefix("-").split("_")
    if name.startswith("+-") or not 1 <= len(fields) <= 4:
        return None
    supply = fields[0] in _SUPPLIES
    if supply:
        fields = fields[1:]
    if not fields:
        return None
    token, *qualifiers = fields
    if any(q not in _DOMAINS for q in qualifiers):
        return None
    if match := _VOLTS.fullmatch(token):
        whole, fraction, decimal = match.groups()
        value = float(whole + "." + (fraction or decimal or "0"))
    elif not supply and (match := _EMBEDDED.fullmatch(token)):
        value = float(match[2] + "." + match[3])
    else:
        return None
    return sign * value if value else None


def _setpoint(raw: Any) -> float | None:
    """An output range does not identify the actual selected voltage."""
    if isinstance(raw, str):
        match = re.fullmatch(r"([+−-]?)\s*(\d+(?:\.\d+)?)\s*([uµmkM]?)V", raw.strip())
        if not match:
            return None
        scales = {"u": -6, "µ": -6, "m": -3, "": 0, "k": 3, "M": 6}
        value = float(match[2] + "e" + str(scales[match[3]]))
        if match[1] in ("-", "−"):
            value = -value
    elif type(raw) in (int, float):
        try:
            value = float(raw)
        except OverflowError:
            return None
    else:
        return None
    return value if value and math.isfinite(value) else None


def _property_hits(
    props: dict[str, Any], aliases: tuple[str, ...]
) -> list[tuple[str, Any, float | None]]:
    wanted = {_canonical_key(alias) for alias in aliases}
    hits: list[tuple[str, Any, float | None]] = []
    for key in sorted(props, key=lambda item: str(item)):
        if _canonical_key(key) not in wanted:
            continue
        raw = props[key]
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        hits.append((str(key), raw, _setpoint(raw)))
    return hits


def _is_power_symbol(designator: str, props: dict[str, Any]) -> bool:
    if designator.strip().startswith("#"):
        return True
    for field in ("Type", "DeviceName"):
        value = _text(props.get(field)).lower()
        if value in POWER_SYMBOL_TYPES:
            return True
    return False


def _add_candidate(
    candidates: dict[str, list[dict[str, Any]]],
    net: str,
    voltage: float,
    confidence: float,
    evidence: dict[str, Any],
) -> None:
    for existing in candidates.get(net, []):
        if existing["voltage_v"] == voltage and existing["evidence"] == [evidence]:
            return
    candidates.setdefault(net, []).append(
        {"voltage_v": voltage, "confidence": confidence, "evidence": [evidence]}
    )


def _infer_output_voltage(
    designator: str,
    props: dict[str, Any],
    comp: dict[str, Any],
    candidates: dict[str, list[dict[str, Any]]],
    warnings: list[str],
) -> None:
    hits = _property_hits(props, OUTPUT_VOLTAGE_ALIASES)
    if not hits:
        return
    pins = _pin_rows(comp)
    output_pins = [(number, name, net) for number, name, net in pins if _is_output_pin(name)]
    output_nets = sorted({net for _, _, net in output_pins if net})
    pin_label = ", ".join(f"{number} ({name or '?'})" for number, name, _ in output_pins)

    for key, raw, voltage in hits:
        if voltage is None:
            warnings.append(f"{designator} 的 {key}={raw!r} 无法解析为电压，未推断")
            continue
        if not output_pins:
            warnings.append(
                f"{designator} 的 {key}={raw!r} 找不到输出引脚（VOUT/OUT/OUTPUT），未推断"
            )
            continue
        if not output_nets:
            warnings.append(f"{designator} 的输出引脚未连接网络，未推断 {key}={raw!r}")
            continue
        if len(output_nets) > 1:
            warnings.append(
                f"{designator} 的 {key}={raw!r} 对应多个输出网络 "
                f"{', '.join(output_nets)}，未自动映射"
            )
            continue
        net = output_nets[0]
        if _is_ground(net):
            warnings.append(f"{designator} 的输出网络 {net} 是地，未推断电源轨")
            continue
        evidence = {
            "source": "component_output_voltage",
            "confidence": CONFIDENCE_OUTPUT_PROPERTY,
            "designator": designator,
            "property": key,
            "pin": pin_label,
            "detail": f"{designator} 的 {key}={raw}；输出引脚 {pin_label} 连接到网络 {net}",
        }
        _add_candidate(candidates, net, voltage, CONFIDENCE_OUTPUT_PROPERTY, evidence)


def _infer_power_symbol(
    designator: str,
    props: dict[str, Any],
    comp: dict[str, Any],
    candidates: dict[str, list[dict[str, Any]]],
    warnings: list[str],
) -> None:
    hits = _property_hits(props, POWER_SYMBOL_VOLTAGE_ALIASES)
    explicit = [hit for hit in hits if _canonical_key(hit[0]) != "value"]
    if explicit:
        hits = explicit
    if not hits:
        return
    nets = sorted({net for _, _, net in _pins(comp)})
    if not nets:
        warnings.append(f"电源符号 {designator} 未连接网络，未推断")
        return
    if len(nets) > 1:
        warnings.append(
            f"电源符号 {designator} 连接到多个网络 {', '.join(nets)}，未自动映射"
        )
        return
    net = nets[0]
    if _is_ground(net):
        warnings.append(f"电源符号 {designator} 位于地网络 {net}，未推断电源轨")
        return
    for key, raw, voltage in hits:
        if voltage is None:
            warnings.append(f"电源符号 {designator} 的 {key}={raw!r} 无法解析为电压，未推断")
            continue
        evidence = {
            "source": "power_symbol",
            "confidence": CONFIDENCE_POWER_SYMBOL,
            "designator": designator,
            "property": key,
            "detail": f"电源符号 {designator} 的 {key}={raw} 位于网络 {net}",
        }
        _add_candidate(candidates, net, voltage, CONFIDENCE_POWER_SYMBOL, evidence)


def _sorted_evidence(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for item in evidence:
        unique[json.dumps(item, ensure_ascii=False, sort_keys=True)] = item
    return sorted(
        unique.values(),
        key=lambda item: (
            SOURCE_ORDER.get(str(item.get("source")), 99),
            str(item.get("designator", "")),
            str(item.get("property", "")),
            str(item.get("pin", "")),
            str(item.get("detail", "")),
        ),
    )


def _resolve(
    candidates: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rails: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    for net in sorted(candidates):
        groups: dict[float, list[dict[str, Any]]] = {}
        for candidate in candidates[net]:
            key = float(candidate["voltage_v"])
            groups.setdefault(key, []).append(candidate)
        if len(groups) == 1:
            key, group = next(iter(groups.items()))
            evidence = _sorted_evidence(
                [item for candidate in group for item in candidate["evidence"]]
            )
            rails[net] = {
                "voltage_v": key,
                "confidence": max(float(candidate["confidence"]) for candidate in group),
                "evidence": evidence,
            }
            continue
        conflict_candidates = []
        for key in sorted(groups):
            group = groups[key]
            evidence = _sorted_evidence(
                [item for candidate in group for item in candidate["evidence"]]
            )
            conflict_candidates.append(
                {
                    "voltage_v": key,
                    "confidence": max(float(candidate["confidence"]) for candidate in group),
                    "evidence": evidence,
                }
            )
        conflicts.append({"net": net, "candidates": conflict_candidates})
    return rails, conflicts


def infer_rails(
    data: dict[str, Any],
    cfg: dict[str, Any],
    *,
    source_netlist: str = "",
    domain_hints: bool = False,
) -> dict[str, Any]:
    """Return a deterministic draft rail map for ``data``.

    ``cfg`` supplies ``rail_name_patterns``. No network access or file writes
    happen here; the caller decides where to save the draft.
    """
    warnings: list[str] = []
    components = _components(data, warnings)
    nets = sorted({net for _, _, _, comp in components for _, _, net in _pins(comp)})
    candidates: dict[str, list[dict[str, Any]]] = {}

    patterns = list(cfg.get("rail_name_patterns") or [])
    for net in nets:
        hit = _name_candidate(net, patterns)
        if hit is None:
            voltage = domain_voltage(net) if domain_hints else None
            if voltage is not None:
                evidence = {
                    "source": "domain_name",
                    "confidence": CONFIDENCE_DOMAIN_NAME,
                    "detail": f"分域网名 {net} 含电压标记，推测 {voltage:g} V，需核对供电定义",
                }
                _add_candidate(candidates, net, voltage, CONFIDENCE_DOMAIN_NAME, evidence)
            continue
        voltage, index, pattern = hit
        evidence = {
            "source": "net_name",
            "confidence": CONFIDENCE_NET_NAME,
            "detail": f"网络名 {net} 匹配 rail_name_patterns[{index}]={pattern!r}",
        }
        _add_candidate(candidates, net, voltage, CONFIDENCE_NET_NAME, evidence)

    for designator, _cid, props, comp in components:
        if _is_power_symbol(designator, props):
            _infer_power_symbol(designator, props, comp, candidates, warnings)
        else:
            _infer_output_voltage(designator, props, comp, candidates, warnings)

    rails, conflicts = _resolve(candidates)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_netlist": source_netlist,
        "rails": rails,
        "conflicts": conflicts,
        "warnings": sorted(warnings),
    }


def build_config_snippet(result: dict[str, Any]) -> dict[str, Any]:
    """Return a paste-ready ``{"rails": {...}}`` draft (not confirmed)."""
    rails = result.get("rails") or {}
    return {"rails": {net: rail["voltage_v"] for net, rail in rails.items()}}


def draft_warnings(drafts: dict, bounds: dict) -> dict:
    """Disprove individual proposals using the current necessary bounds.

    Keep the exact decimal boundary if the JSON float rounded away from it.
    Absence of a warning is not evidence that a proposal is correct or that
    several proposals are simultaneously feasible.
    """
    index = {r["net"]: r for r in bounds["intervals"]}
    result = {}
    for net, item in drafts.items():
        if net not in index:
            continue
        voltage = Decimal(str(item["voltage_v"]))
        for side in ("lower", "upper"):
            limit = index[net][side]
            if limit is None:
                continue
            boundary = Decimal(str(limit.get("v_decimal", limit["v"])))
            outside = voltage > boundary if side == "upper" else voltage < boundary
            if not (outside or (limit["strict"] and voltage == boundary)):
                continue
            # Walk only the relevant bound. The path can cross several parts.
            node, refs = net, []
            while node in index:
                edge = bounds["edges"][index[node][side]["edge"]]
                refs.append(edge["ref"])
                node = edge["start" if side == "upper" else "end"]
                if len(refs) > len(index):
                    raise ValueError("cycle in draft evidence")
            result[net] = {"side": side, "strict": limit["strict"], "boundary_v": str(boundary),
                           "steps": len(refs), "refs": refs[:8]}
            break
    return result
