"""Conservative current estimates for unambiguous series circuits.

Only two topologies are handled:

* an LED with exactly one series resistor between two nets whose voltages are
  known, with LED ``A``/``K`` pin names available so forward bias is provable;
* a resistor whose two terminal nets both have known voltages.

The pass never invents a path when the branch is open, when the middle net has
more than the two series pins, when there are several candidate resistors, or
when a rail voltage is missing. It also never overrides an explicit
``current_estimates`` entry.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .normalize import Component, lookup_prop, parse_voltage
from .rules import _fmt_a, _fmt_v, rail_voltage

LED_SERIES_SOURCE = "topology:led_series"
DIVIDER_SOURCE = "topology:divider"
DEFAULT_LED_VF_V = 2.0
# The assumed Vf only matters when the datasheet value is missing. The current
# error it causes grows as the headroom (supply voltage minus Vf) shrinks, so
# no single percentage describes it; the note says so instead of quoting one.
_VF_UNCERTAINTY = (
    "；常见 LED 的 Vf 约在 1.8–3.4 V 之间，Vf 越低电流越大，"
    "偏差随电源余量（电源电压减 Vf）减小而放大，临界结论需按器件手册的 Vf 范围复核"
)
_ACTIVE_DRIVER_WARNING = (
    "假设两端都是硬源。若其中一端由有源器件（GPIO、驱动器输出、被拉低的信号网）驱动，"
    "实际电流取决于该器件状态，可能明显高于此估算值；上拉、下拉电阻属于这一类，"
    "请按最坏情况（另一端被拉到相反电位）复核"
)

LED_FORWARD_VOLTAGE_ALIASES = (
    "Forward Voltage (Typ)",
    "Forward Voltage",
    "Forward Voltage (Vf)",
    "Vf",
    "VF",
    "正向电压",
    "正向压降",
)

_ANODE_NAMES = {"A", "ANODE", "AN", "POSITIVE", "POS", "+", "正", "阳极"}
_CATHODE_NAMES = {"K", "CATHODE", "CATH", "NEGATIVE", "NEG", "-", "负", "阴极"}
_UNCONNECTED = {"", "<UNCONNECTED>"}
_VF_RANGE = re.compile(
    r"^\s*[-+]?([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)V?\s*"
    r"(?:~|～|—|–|-|to)\s*"
    r"([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?)V\s*$",
    re.I,
)
_VF_SCALE = {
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


def _is_connected(net: Any) -> bool:
    return bool(net) and str(net).strip().upper() not in _UNCONNECTED


def _connected_pins(comp: Component) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for number, net in comp.pins.items():
        if not _is_connected(net):
            continue
        number = str(number)
        rows.append((number, comp.pin_names.get(number, ""), str(net).strip()))
    return rows


def _pin_name(name: str) -> str:
    return re.sub(r"\s+", "", str(name)).upper()


def _led_terminals(comp: Component) -> tuple[tuple[str, str, str], tuple[str, str, str]] | None:
    pins = _connected_pins(comp)
    if len(pins) != 2:
        return None
    anodes = [pin for pin in pins if _pin_name(pin[1]) in _ANODE_NAMES]
    cathodes = [pin for pin in pins if _pin_name(pin[1]) in _CATHODE_NAMES]
    if len(anodes) != 1 or len(cathodes) != 1:
        return None
    return anodes[0], cathodes[0]


def _parse_vf(raw: Any) -> tuple[float | None, bool]:
    """Return (value, is_range). A range uses its lower bound for max current."""
    text = str(raw).strip()
    match = _VF_RANGE.match(text)
    if match:
        prefix = match.group(2) or match.group(4) or ""
        return float(match.group(1)) * _VF_SCALE.get(prefix, 1.0), True
    return parse_voltage(raw), False


def _led_forward_voltage(comp: Component) -> tuple[float, str, bool]:
    key, raw = lookup_prop(comp.props, LED_FORWARD_VOLTAGE_ALIASES)
    if key is not None and raw not in (None, ""):
        value, is_range = _parse_vf(raw)
        if value is not None and math.isfinite(value) and value > 0:
            note = f"Vf={raw} 来自器件属性「{key}」"
            if is_range:
                note += "；属性为区间，取较低值以估算最大正向电流"
            return value, note, True
        return (
            DEFAULT_LED_VF_V,
            f"器件属性「{key}」={raw!r} 无法解析为有效正向电压，"
            f"按 {DEFAULT_LED_VF_V:g} V 典型值假设（estimated）" + _VF_UNCERTAINTY,
            False,
        )
    return (
        DEFAULT_LED_VF_V,
        f"器件属性未提供正向电压，按 {DEFAULT_LED_VF_V:g} V 典型值假设"
        "（estimated）" + _VF_UNCERTAINTY,
        False,
    )


def _set_estimate(
    comp: Component,
    *,
    current: float,
    source: str,
    detail: str,
    assumptions: list[str],
    evidence: dict[str, Any],
) -> bool:
    if comp.current_estimate_a is not None:
        return False
    if comp.current_limit_a is None:
        return False
    if not math.isfinite(current) or current <= 0:
        return False
    comp.current_estimate_a = float(current)
    comp.current_estimate_source = source
    comp.current_estimate_estimated = True
    comp.current_estimate_assumptions = list(assumptions)
    comp.current_estimate_detail = detail
    comp.current_estimate_evidence = dict(evidence)
    return True


def _resistors(components: dict[str, Component]) -> list[Component]:
    return [
        comp
        for comp in sorted(components.values(), key=lambda c: (c.designator, c.component_id))
        if comp.kind == "resistor"
        and comp.resistance_ohm is not None
        and math.isfinite(comp.resistance_ohm)
        and comp.resistance_ohm > 0
    ]


def _net_pin_counts(components: dict[str, Component]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for comp in components.values():
        for _, _, net in _connected_pins(comp):
            counts[net] = counts.get(net, 0) + 1
    return counts


def _led_series_candidates(
    anode_net: str,
    cathode_net: str,
    resistors: list[Component],
) -> list[tuple[Component, str, str]]:
    candidates: list[tuple[Component, str, str]] = []
    for resistor in resistors:
        pins = _connected_pins(resistor)
        if len(pins) != 2:
            continue
        nets = {pin[2] for pin in pins}
        if len(nets) != 2:
            continue
        on_anode = anode_net in nets
        on_cathode = cathode_net in nets
        if on_anode == on_cathode:
            # Both nets means the resistor is parallel to the LED; neither
            # means it is not part of this branch.
            continue
        shared = anode_net if on_anode else cathode_net
        far = next(net for net in nets if net != shared)
        candidates.append((resistor, shared, far))
    return candidates


def _has_parallel_path(
    components: dict[str, Component],
    led: Component,
    anode_net: str,
    cathode_net: str,
) -> bool:
    for comp in components.values():
        if comp.component_id == led.component_id:
            continue
        nets = {pin[2] for pin in _connected_pins(comp)}
        if anode_net in nets and cathode_net in nets:
            return True
    return False


def _infer_led_series(
    components: dict[str, Component],
    cfg: dict[str, Any],
    resistors: list[Component],
    net_counts: dict[str, int],
) -> int:
    inferred = 0
    leds = [
        comp
        for comp in sorted(components.values(), key=lambda c: (c.designator, c.component_id))
        if comp.kind == "led"
    ]
    for led in leds:
        terminals = _led_terminals(led)
        if terminals is None:
            continue
        _, _, anode_net = terminals[0]
        _, _, cathode_net = terminals[1]
        if anode_net == cathode_net:
            continue
        if _has_parallel_path(components, led, anode_net, cathode_net):
            # A bypass across the LED changes its operating point; the series
            # resistor current is no longer the LED current.
            continue

        candidates = _led_series_candidates(anode_net, cathode_net, resistors)
        if len(candidates) != 1:
            continue
        resistor, shared_net, far_net = candidates[0]
        other_led_net = cathode_net if shared_net == anode_net else anode_net
        if far_net == other_led_net:
            # The resistor is connected across the LED, not in series.
            continue
        if net_counts.get(shared_net, 0) != 2:
            # Extra pins on the middle node mean the branch current splits.
            continue

        if shared_net == anode_net:
            supply_net, return_net = far_net, cathode_net
        else:
            supply_net, return_net = anode_net, far_net
        supply_v, supply_source = rail_voltage(supply_net, cfg)
        return_v, return_source = rail_voltage(return_net, cfg)
        if supply_v is None or return_v is None or supply_v <= return_v:
            continue

        vf, vf_note, vf_from_property = _led_forward_voltage(led)
        if vf >= supply_v - return_v:
            continue
        current = (supply_v - return_v - vf) / resistor.resistance_ohm
        if not math.isfinite(current) or current <= 0:
            continue

        detail = (
            f"拓扑估算 {LED_SERIES_SOURCE}（estimated）："
            f"路径 {supply_net} → {resistor.designator} → {shared_net} → "
            f"{led.designator} → {return_net}，"
            f"I = (V_supply − V_return − Vf) / R = "
            f"({_fmt_v(supply_v)} − {_fmt_v(return_v)} − {_fmt_v(vf)}) / "
            f"{resistor.resistance_ohm:g} Ω = {_fmt_a(current)}"
        )
        assumptions = [
            vf_note,
            f"仅在 {led.designator} 与 {resistor.designator} 构成的串联支路唯一、"
            f"且中间网络 {shared_net} 仅连接这两个引脚时估算",
            "电源与返回网络电压来自配置映射或网络名推断，是声明值而非实测值",
            ("采用工况指定的边界阻值，未考虑 LED Vf 批次、温度差异及驱动方式"
             if resistor.designator in cfg.get("_corner_resistors", {}) else
             "未考虑电阻容差、LED Vf 批次/温度差异及驱动方式，估算值需人工复核"),
        ]
        evidence = {
            "topology": "led_series",
            "led": led.designator,
            "resistor": resistor.designator,
            "middle_net": shared_net,
            "supply_net": supply_net,
            "supply_v": supply_v,
            "supply_source": supply_source,
            "return_net": return_net,
            "return_v": return_v,
            "return_source": return_source,
            "vf_v": vf,
            "vf_source": "property" if vf_from_property else "assumed_default",
            "resistance_ohm": resistor.resistance_ohm,
        }
        led_set = _set_estimate(
            led,
            current=current,
            source=LED_SERIES_SOURCE,
            detail=detail,
            assumptions=assumptions,
            evidence=evidence,
        )
        resistor_set = _set_estimate(
            resistor,
            current=current,
            source=LED_SERIES_SOURCE,
            detail=detail,
            assumptions=assumptions,
            evidence=evidence,
        )
        if led_set or resistor_set:
            inferred += 1
    return inferred


def _infer_dividers(
    components: dict[str, Component],
    cfg: dict[str, Any],
    resistors: list[Component],
) -> int:
    inferred = 0
    for resistor in resistors:
        if resistor.current_estimate_a is not None:
            continue
        pins = _connected_pins(resistor)
        if len(pins) != 2:
            continue
        net_a, net_b = pins[0][2], pins[1][2]
        if net_a == net_b:
            continue
        voltage_a, source_a = rail_voltage(net_a, cfg)
        voltage_b, source_b = rail_voltage(net_b, cfg)
        if voltage_a is None or voltage_b is None:
            continue
        difference = abs(voltage_a - voltage_b)
        if difference <= 0:
            continue
        current = difference / resistor.resistance_ohm
        detail = (
            f"拓扑估算 {DIVIDER_SOURCE}（estimated）："
            f"{resistor.designator} 两端 {net_a}={_fmt_v(voltage_a)}、"
            f"{net_b}={_fmt_v(voltage_b)}，"
            f"I = |V1 − V2| / R = {_fmt_v(difference)} / "
            f"{resistor.resistance_ohm:g} Ω = {_fmt_a(current)}"
        )
        assumptions = [
            f"仅按 {resistor.designator} 两端已知网络电压计算该电阻自身电流，"
            "不推断分压中点负载电流",
            _ACTIVE_DRIVER_WARNING,
            "网络电压来自配置映射或网络名推断，是声明值而非实测值",
            ("采用工况指定的边界阻值，未考虑温度及并联支路"
             if resistor.designator in cfg.get("_corner_resistors", {}) else
             "未考虑电阻容差、温度及并联支路，估算值需人工复核"),
        ]
        evidence = {
            "topology": "divider",
            "nets": [net_a, net_b],
            "voltages_v": [voltage_a, voltage_b],
            "voltage_sources": [source_a, source_b],
            "resistance_ohm": resistor.resistance_ohm,
        }
        if _set_estimate(
            resistor,
            current=current,
            source=DIVIDER_SOURCE,
            detail=detail,
            assumptions=assumptions,
            evidence=evidence,
        ):
            inferred += 1
    return inferred


def apply_current_estimates(
    components: dict[str, Component], cfg: dict[str, Any]
) -> dict[str, int]:
    """Fill topology current estimates without overriding explicit config.

    Components that already carry ``current_estimates`` from config keep their
    source. Only components with a current rating are populated, because the
    rule engine would not emit a current finding for the others.

    ``cfg["topology"]`` switches the pass off: ``enabled`` for everything,
    ``led_series`` / ``divider`` for one kind. Disabling never touches explicit
    ``current_estimates`` from the config.
    """
    opts = cfg.get("topology") or {}
    if not opts.get("enabled", True):
        return {"led_series": 0, "divider": 0}
    if not opts.get("led_series", True) and not opts.get("divider", True):
        return {"led_series": 0, "divider": 0}
    resistors = _resistors(components)
    led_series = 0
    if opts.get("led_series", True):
        led_series = _infer_led_series(
            components, cfg, resistors, _net_pin_counts(components)
        )
    divider = 0
    if opts.get("divider", True):
        divider = _infer_dividers(components, cfg, resistors)
    return {"led_series": led_series, "divider": divider}
