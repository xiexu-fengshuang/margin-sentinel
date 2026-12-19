"""Derating rules: voltage, power and current margin checks."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from .normalize import Component
from .pin_limits import bind_pin_limits, operating_margin, pin_stress

SEVERITY_ORDER = {"violation": 3, "critical": 2, "pass": 1, "unknown": 0}
SEVERITY_LABEL = {
    "violation": "违规",
    "critical": "临界",
    "pass": "通过",
    "unknown": "待确认",
}
RULE_LABEL = {"voltage": "耐压裕量", "power": "功率裕量", "current": "电流裕量", "pin_voltage": "引脚间电压"}
UNKNOWN_REASON_LABEL = {
    "reverse_pin_polarity": "端子电位反向，正向额定值不适用",
    "overload_only": "只有短时过载电压，缺少连续工作电压",
    "missing_voltage_rating": "缺少最大额定电压属性",
    "missing_power_rating": "缺少额定功率属性",
    "rail_unmapped": "网络电压未映射",
    "insufficient_pins": "已连接引脚不足",
    "missing_resistance": "电阻值无法解析",
    "zero_resistance": "电阻值为 0 或无效",
    "zero_voltage_differential": "引脚间电位差为 0",
    "unconfirmed_supply": "手册输入供电上限与实际连接或极性不一致",
    "multi_rail_ambiguous": "多个电源域，单一额定值无法判定",
    "multi_rail_understated": "多电源域，单一额定值可能低估应力",
    "current_stress_unavailable": "无法推算工作电流",
}

# A two-terminal load is stressed by the voltage across the two pins that are
# actually connected; devices with more connected pins are referenced to
# ground, because max-min on an IC would mix unrelated supply/signal domains.
# Unused package lands do not change that; only connected pins count. Connectors
# and switches are contact devices: one voltage rating covers any
# contact/terminal potential, not just the difference between two pins in this
# netlist. Buzzers and fuses are two-terminal loads, so their rating is still
# the voltage across their own terminals.
CONTACT_KINDS = {"connector", "switch"}

# IC / module / MOSFET pin voltages are referenced to their own supply-domain
# ground, not to the difference between two pins. With only two connected pins
# (e.g. VDD + a signal, IN + OUT) differential mode would turn real ground
# overstress into a small delta and pass it; these kinds always use to_ground
# and rely on the multi-rail guard.
SUPPLY_DOMAIN_KINDS = {"ic", "module", "mosfet"}

# A single voltage rating on these kinds may describe one supply domain rather
# than every pin. Connectors, switches, fuses and buzzers normally apply one
# rating to all contacts/terminals, so they are not guarded here.
MULTI_DOMAIN_GUARD_KINDS = {"ic", "module", "mosfet", "other"}

# Only guard the band between half of the pass boundary and the boundary.
# Clearly low stress (e.g. 5 V on a 30 V part) stays a pass instead of
# inflating the unknown list for every multi-pin IC.
MULTI_RAIL_GUARD_FLOOR = 0.5


@dataclass
class StressResult:
    value: float | None
    detail: str
    reason: str = ""
    reason_text: str = ""
    pins: dict[str, float] = field(default_factory=dict)
    unmapped: list[str] = field(default_factory=list)
    rail_sources: dict[str, str] = field(default_factory=dict)
    stress_mode: str = "differential"
    distinct_potentials: int = 0

    @property
    def inputs(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "pins": self.pins,
            "rail_sources": self.rail_sources,
            "stress_mode": self.stress_mode,
        }
        if self.unmapped:
            data["unmapped_nets"] = self.unmapped
        if self.distinct_potentials:
            data["distinct_potentials"] = self.distinct_potentials
        return data


def named_rail(net: str, patterns: list[str]) -> tuple[float, int, str] | None:
    """Parse an explicitly encoded voltage and preserve a leading negative sign."""
    upper = net.strip().upper().replace(" ", "").replace("−", "-")
    for index, pattern in enumerate(patterns):
        if not isinstance(pattern, str):
            continue
        try:
            match = re.match(pattern, upper)
        except re.error:
            continue
        if not match or len(match.groups()) not in (1, 2):
            continue
        groups = match.groups()
        try:
            volts = float(groups[0]) if len(groups) == 1 else float(f"{groups[0]}.{groups[1]}")
        except (ValueError, TypeError):
            continue
        if math.isfinite(volts):
            # In legacy patterns the sign may be matched as a separator,
            # outside the groups containing the numeric part.
            return (-abs(volts) if upper.startswith("-") else volts), index, pattern
    return None


def rail_voltage(net: str | None, cfg: dict[str, Any]) -> tuple[float | None, str]:
    """Return (voltage, source) for a net.

    ``source`` is one of ``config rails``, ``ground alias``, ``rail name`` or
    ``""``. A rail value is a declared upper bound, not a measurement; reports
    keep the source so a reviewer can tell explicit mappings from name guesses.
    """
    if not net:
        return None, ""
    rails = cfg.get("rails") or {}
    if net in rails:
        try:
            return float(rails[net]), "config rails"
        except (TypeError, ValueError):
            return None, ""
    if "_review_defaults" in cfg:
        # Replay already-resolved aliases, never run patterns from a report.
        value, source = cfg["_review_defaults"].get(net, (None, ""))
        return value, source
    upper = net.strip().upper().replace(" ", "")
    if upper in {"GND", "AGND", "DGND", "VSS", "0V", "0"}:
        return 0.0, "ground alias"
    match = named_rail(net, cfg.get("rail_name_patterns") or [])
    return (match[0], "rail name") if match else (None, "")


def parse_rail_voltage(net: str | None, cfg: dict[str, Any]) -> float | None:
    return rail_voltage(net, cfg)[0]


CAPACITOR_PROFILE_LABEL = {
    "aluminum_electrolytic": "铝电解电容",
    "tantalum": "钽电容",
    "ceramic_class2": "二类陶瓷电容",
}


def voltage_critical_at(
    comp: Component, cfg: dict[str, Any], limit_class: str
) -> tuple[float, str]:
    """Return (critical threshold, profile) for one component's voltage check.

    The generic ``severity.critical_at`` applies unless the component is a
    capacitor whose family has an entry in the optional ``capacitor_derating``
    config section. A family threshold only ever tightens the check
    (``min`` of the two), and ``operating`` limits never get the 80% band, so
    an unconfigured or mis-detected profile cannot change a verdict.
    """
    default = float((cfg.get("severity") or {}).get("critical_at", 0.8))
    if limit_class != "absolute" or comp.kind != "capacitor" or not comp.capacitor_profile:
        return default, ""
    profile = (cfg.get("capacitor_derating") or {}).get(comp.capacitor_profile)
    if not isinstance(profile, dict):
        return default, ""
    try:
        threshold = float(profile.get("critical_at"))
    except (TypeError, ValueError):
        return default, ""
    if not math.isfinite(threshold) or threshold <= 0:
        return default, ""
    return min(default, threshold), comp.capacitor_profile


def classify(
    ratio: float, cfg: dict[str, Any], limit_class: str = "absolute", critical_at: float | None = None
) -> str:
    severity = cfg.get("severity") or {}
    if limit_class == "operating":
        return "violation" if ratio > 1.0 else "pass"
    # U²/R and SI scaling can land a few ulps below an inclusive
    # threshold (e.g. (52²/10000)/0.338). Never compare display rounding.
    violation = float(severity.get("violation_at", 1.0))
    if ratio >= violation or math.isclose(ratio, violation, rel_tol=1e-14):
        return "violation"
    threshold = float(severity.get("critical_at", 0.8)) if critical_at is None else critical_at
    if ratio >= threshold or math.isclose(ratio, threshold, rel_tol=1e-14):
        return "critical"
    return "pass"


def _fmt_v(value: float) -> str:
    if abs(value) >= 1:
        return f"{value:.3g} V"
    return f"{value * 1000:.3g} mV"


def _fmt_w(value: float) -> str:
    if abs(value) >= 1:
        return f"{value:.3g} W"
    if abs(value) >= 1e-3:
        return f"{value * 1000:.3g} mW"
    return f"{value * 1e6:.3g} uW"


def _fmt_a(value: float) -> str:
    if abs(value) >= 1:
        return f"{value:.3g} A"
    if abs(value) >= 1e-3:
        return f"{value * 1000:.3g} mA"
    return f"{value * 1e6:.3g} uA"


def _fmt_ratio(ratio: float) -> str:
    return f"{ratio * 100:.1f}%"


def _suggestion(rule: str, severity: str, parameter: str, stress: float, critical_at: float, *, operating: bool = False) -> str:
    if severity == "pass":
        return "无需整改；建议在高温或批次波动场景下复核降额。"
    needed = stress / critical_at if critical_at else stress
    unit = {"voltage": "V", "power": "W", "current": "A"}[rule]
    need_text = f"{needed:.12g} {unit}"
    if operating:
        return f"超出工作范围，请核实工作电压上限至少为 {need_text}，或降低输入电压。"
    # classify() includes equality in the critical band.
    reason = "达到临界阈值" if severity == "critical" else "达到违规阈值"
    return f"{reason}，建议选择{parameter}严格大于 {need_text} 的器件，或降低应力并复验。"


def _finding(
    rule: str,
    comp: Component,
    parameter: str,
    value_text: str,
    value_source: str,
    limit_text: str,
    limit_source: str,
    ratio: float | None,
    severity: str,
    basis: str,
    suggestion: str,
    unknown_reason: str | None = None,
    inputs: dict[str, Any] | None = None,
    limit_class: str = "absolute",
    estimated: bool = False,
    assumptions: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": f"{rule}:{comp.component_id}",
        "rule": rule,
        "rule_label": RULE_LABEL[rule],
        "designator": comp.designator,
        "part": comp.part,
        "value": comp.value,
        "footprint": comp.footprint,
        "supplier_part": comp.supplier_part,
        "kind": comp.kind,
        "parameter": parameter,
        "measured": value_text,
        "measured_source": value_source,
        "limit": limit_text,
        "limit_source": limit_source,
        "limit_class": limit_class,
        "ratio": None if ratio is None else round(ratio, 4),
        "ratio_text": None if ratio is None else _fmt_ratio(ratio),
        "severity": severity,
        "severity_label": SEVERITY_LABEL[severity],
        "basis": basis,
        "unknown_reason": unknown_reason,
        "unknown_reason_label": UNKNOWN_REASON_LABEL.get(unknown_reason or ""),
        "inputs": inputs or {},
        "estimated": estimated,
        "assumptions": list(assumptions or []),
        "suggestion": suggestion,
        "suggestion_source": "rule-template",
    }


def _pin_voltages(
    comp: Component, cfg: dict[str, Any]
) -> tuple[dict[str, float], list[str], int, dict[str, str]]:
    known: dict[str, float] = {}
    sources: dict[str, str] = {}
    unknown: list[str] = []
    connected = 0
    for number, net in comp.pins.items():
        if not net or net == "<unconnected>":
            continue
        connected += 1
        voltage, source = rail_voltage(net, cfg)
        if voltage is None:
            unknown.append(f"pin {number} net {net}")
        else:
            known[number] = voltage
            sources[number] = source
    return known, unknown, connected, sources


def _stress(comp: Component, cfg: dict[str, Any]) -> StressResult:
    known, unknown, connected, sources = _pin_voltages(comp, cfg)
    pins = {comp.pins[k] or k: v for k, v in known.items()}
    rail_sources = {
        comp.pins[k] or k: sources[k] for k in known if k in sources
    }
    two_pin_load = (
        connected == 2
        and len(known) == 2
        and not unknown
        and comp.kind not in CONTACT_KINDS
        and comp.kind not in SUPPLY_DOMAIN_KINDS
    )
    mode = "differential" if two_pin_load else "to_ground"
    if unknown:
        return StressResult(
            None,
            "无法确定施加电压",
            "rail_unmapped",
            "；".join(unknown) + " 未配置 rail 电压",
            pins,
            unknown,
            rail_sources,
            mode,
        )
    if len(known) < 2:
        return StressResult(
            None,
            "引脚信息不足",
            "insufficient_pins",
            f"已连接 {connected} 个引脚，其中仅 {len(known)} 个可解析电压；至少需要两个",
            pins,
            rail_sources=rail_sources,
            stress_mode=mode,
        )

    values = list(known.values())
    nets = [comp.pins[k] or k for k in known]
    distinct_nets = len(set(nets))
    distinct_potentials = len({round(v, 9) for v in values if v != 0})
    detail = ", ".join(f"{net}={_fmt_v(v)}" for net, v in pins.items())

    if distinct_nets < 2:
        return StressResult(
            None,
            detail,
            "zero_voltage_differential",
            f"所有已连接引脚都在同一网络 {nets[0]}；无法据此确定器件承受的电压",
            pins,
            rail_sources=rail_sources,
            stress_mode=mode,
            distinct_potentials=distinct_potentials,
        )

    differential = max(values) - min(values)
    if mode == "differential" and differential == 0:
        return StressResult(
            None,
            detail,
            "zero_voltage_differential",
            "不同网络的声明电压相同，电位差为 0；若该器件是串联元件，"
            "需要工作电流或实际压降才能判定",
            pins,
            rail_sources=rail_sources,
            stress_mode=mode,
            distinct_potentials=distinct_potentials,
        )

    stress = differential if mode == "differential" else max(abs(v) for v in values)
    if stress == 0:
        return StressResult(
            None,
            detail,
            "zero_voltage_differential",
            "所有已连接引脚的声明电压均为 0；无法确定器件是否真的无应力",
            pins,
            rail_sources=rail_sources,
            stress_mode=mode,
            distinct_potentials=distinct_potentials,
        )
    return StressResult(
        stress,
        detail,
        pins=pins,
        rail_sources=rail_sources,
        stress_mode=mode,
        distinct_potentials=distinct_potentials,
    )


_SUPPLY_PIN = re.compile(r"(?:P?V_?IN|[ADP]?V_?(?:DD|CC)|供电|电源输入)", re.I)
_REFERENCE_PIN = re.compile(r"(?:[ADPS]?GND|[ADP]?VSS|地)", re.I)


def _unconfirmed_supply(comp: Component, stress: StressResult, target: dict | None) -> bool:
    """Never apply an extracted positive VIN limit to other IC domains.

    A numeric-only two-pin export retains the simple positive-rail-to-ground
    approximation. An explicit pin name, when available, must agree with it.
    Re-evaluate on every condition, including offline rechecks.
    """
    if comp.kind not in {"ic", "module"} or comp.voltage_limit_source != "llm extraction":
        return False
    if len(stress.pins) != 2 or sorted(stress.pins.values())[0] != 0:
        return True
    for number, net in comp.pins.items():
        if not net or net == "<unconnected>":
            continue
        name = comp.pin_names.get(number, "").strip()
        ground = stress.pins[net] == 0
        if not name or name.isdecimal():
            if ground and not (_REFERENCE_PIN.fullmatch(net) or stress.rail_sources.get(net) == "ground alias"):
                return True
        elif (ground and name.casefold() in {"powerpad", "epad", "exposed pad", "ep"}
              and _REFERENCE_PIN.fullmatch(net) and target and any(
                spec["mode"] == "operating" and spec["negative"] == [number, name]
                and _SUPPLY_PIN.fullmatch(spec["positive"][1])
                and (comp.pins.get(spec["positive"][0]) or "") in stress.pins
                and stress.pins[comp.pins[spec["positive"][0]]] > 0
                for spec in target["limits"].values())):
            # A terminal such as an exposed pad needs a documented supply
            # pair, exact part identity and a named ground net.
            continue
        elif not (_REFERENCE_PIN if ground else _SUPPLY_PIN).fullmatch(name):
            return True
    return False


def _current_stress(comp: Component, stress: StressResult) -> tuple[float | None, str, str, str]:
    if comp.current_estimate_a is not None:
        if comp.current_estimate_estimated:
            detail = comp.current_estimate_detail or (
                f"{comp.current_estimate_source or 'topology'} 估算（estimated）"
                f" = {_fmt_a(comp.current_estimate_a)}"
            )
            return comp.current_estimate_a, detail, "", ""
        return (
            comp.current_estimate_a,
            f"配置电流估算 {comp.current_estimate_source} = {_fmt_a(comp.current_estimate_a)}",
            "",
            "",
        )
    if stress.value is None:
        detail = stress.reason_text or stress.detail
        reason = (
            "current_stress_unavailable"
            if stress.reason in {"rail_unmapped", "insufficient_pins"}
            else stress.reason
        )
        return (
            None,
            stress.detail,
            reason,
            f"{detail}；无法推算工作电流",
        )
    if comp.resistance_ohm is None:
        return (
            None,
            "无法由网络电压推算该器件电流",
            "current_stress_unavailable",
            f"{comp.kind} 器件无电阻值且未配置 current_estimates",
        )
    if comp.resistance_ohm <= 0:
        return (
            None,
            "电阻值为 0 或无效，无法由 U/R 推算电流",
            "zero_resistance",
            f"配置电阻值 {comp.resistance_ohm:g} Ω，不能作为电流推算的分母",
        )
    current = stress.value / comp.resistance_ohm
    return (
        current,
        f"I = U/R = {_fmt_v(stress.value)} / {comp.resistance_ohm:g} Ω",
        "",
        "",
    )


def _pin_finding(comp: Component, cfg: dict, target: dict, key: str, spec: dict) -> dict:
    """Evaluate just the requested pair. Other pins cannot hide its stress."""
    pos, neg = spec["positive"], spec["negative"]
    mode, limit = spec["mode"], float(spec["max_v"])
    pair = [pos[0], neg[0]]
    expression = f"{pos[1]}({pos[0]}) − {neg[1]}({neg[0]})"
    formula = {"magnitude": f"|{expression}|", "forward": expression, "operating": expression,
               "upper": f"max(0, {expression})"}[mode]
    inputs = {"stress_mode": mode, "pin_pair": pair, "pins": {}, "rail_sources": {}, "max_v": limit}
    missing, values, detail = [], [], []
    reason = None
    for number, name in (pos, neg):
        net = comp.pins[number]
        if not net or net == "<unconnected>":
            reason = "insufficient_pins"
            continue
        value, source = rail_voltage(net, cfg)
        if value is None:
            missing.append(f"pin {number} net {net}")
            continue
        inputs["pins"][net] = value
        inputs["rail_sources"][net] = source
        values.append(value)
        detail.append(f"{name}({number}) · {net} = {_fmt_v(value)}")
    if missing:
        inputs["unmapped_nets"] = missing
        reason = reason or "rail_unmapped"

    if mode == "operating":
        inputs["min_v"] = low = float(spec["min_v"])
        interval = f"[{low}, {limit}] V"
        measured = "无法判定"
        severity, display = "unknown", None
        basis = f"{expression} 的工作范围为 {interval}。"
        if reason:
            basis += UNKNOWN_REASON_LABEL[reason] + "。"
        else:
            inputs.update(operating_margin(*values, low, limit))
            margin = inputs["margin_v"]
            side = {"lower": "下限", "upper": "上限", "both": "两端"}[inputs["nearest"]]
            measured = f"{inputs['signed_v']} V"
            if margin < 0:
                direction = "低于" if inputs["nearest"] == "lower" else "高于"
                severity, display = "violation", direction[0] + " " + _fmt_v(-margin)
                basis += f"计算压差 {measured}，{direction}{side} {_fmt_v(-margin)}。"
            elif margin == 0:
                severity, display = "critical", "余 0 mV"
                basis += f"计算压差 {measured}，正好位于{side}，未留余量。"
            else:
                severity, display = "pass", "余 " + _fmt_v(margin)
                basis += f"计算压差 {measured}，距{side} {_fmt_v(margin)}。"
        result = _finding(
            "pin_voltage", comp, expression, measured, " / ".join(detail + missing), interval,
            f"config:pin_limits · {target['section']} · {target['source']}", None, severity, basis,
            "按实际工作状态核对两端电位、供电容差和压降。工作范围与绝对极限须分别检查。",
            unknown_reason=reason, inputs=inputs, limit_class="operating",
        )
        result.update(id=f"pin.{key}:{comp.component_id}", rule_label=f"工作范围 · {key}", ratio_text=display)
        return result

    ratio = None
    measured = "无法判定"
    basis = formula
    if not reason:
        signed, stress, issue = pin_stress(*values, mode)
        inputs.update(signed_v=signed, stress_v=stress)
        reason = issue or None
        basis = f"{expression} = {_fmt_v(signed)}。"
        if stress is not None:
            measured = _fmt_v(stress)
            ratio = stress / limit
            if not math.isfinite(ratio):
                raise ValueError(f"pin_limits[{comp.designator}] {key} ratio is outside the numeric range")
            basis += f"按{formula}计算，占上限 {_fmt_ratio(ratio)}。"
    if reason:
        basis += f" {UNKNOWN_REASON_LABEL[reason]}。"
    if mode == "upper":
        basis += "只检查该方向的上限。"
    severity = "unknown" if ratio is None else classify(ratio, cfg)
    suggestion = {
        "unknown": "核对端子连接、对应工况电位及手册适用方向。",
        "violation": "核对两脚同时出现的电位与上电、掉电顺序，复核钳位或隔离。",
        "critical": "复核两脚电位容差与切换尖峰，确认是否留有足够裕量。",
        "pass": "仅覆盖已声明的静态电位，仍需核对工作条件和瞬态。",
    }[severity]
    result = _finding(
        "pin_voltage", comp, expression, measured, " / ".join(detail + missing),
        _fmt_v(limit), f"config:pin_limits · {target['section']} · {target['source']}",
        ratio, severity, basis, suggestion, unknown_reason=reason, inputs=inputs,
    )
    result["id"] = f"pin.{key}:{comp.component_id}"
    result["rule_label"] = f"引脚间电压 · {key}"
    return result


def evaluate(components: dict[str, Component], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    checks = cfg.get("checks") or {}
    critical_at = float((cfg.get("severity") or {}).get("critical_at", 0.8))
    findings: list[dict[str, Any]] = []
    targets = bind_pin_limits(components, cfg)

    for comp in sorted(components.values(), key=lambda c: (c.designator, c.component_id)):
        if target := targets.get(comp.designator):
            for key, spec in target["limits"].items():
                findings.append(_pin_finding(comp, cfg, target, key, spec))
        stress = _stress(comp, cfg)
        limit_class = comp.voltage_limit_class or "absolute"
        critical_at_comp, profile = voltage_critical_at(comp, cfg, limit_class)
        threshold_text = (
            "工作电压上限，超出 100% 才判违规"
            if limit_class == "operating"
            else f"阈值 {critical_at_comp * 100:.0f}%"
            + (f"（{CAPACITOR_PROFILE_LABEL.get(profile, profile)}）" if profile else "")
        )
        voltage_inputs = dict(stress.inputs)
        if profile:
            voltage_inputs["derating_profile"] = profile
            voltage_inputs["voltage_critical_at"] = critical_at_comp

        # ---- voltage derating -------------------------------------------------
        if checks.get("voltage", True):
            if comp.voltage_limit_v is None or comp.voltage_limit_v <= 0:
                overload = comp.kind == "resistor" and comp.overload_voltage_v is not None
                findings.append(
                    _finding(
                        "voltage",
                        comp,
                        "最大额定电压",
                        "未知",
                        stress.detail or "无",
                        "缺失",
                        "缺少连续工作电压" if overload else "器件属性中未找到耐压字段",
                        None,
                        "unknown",
                        (f"短时过载电压 {_fmt_v(comp.overload_voltage_v)} 不能用于连续直流耐压判断。"
                         if overload else "器件缺少最大额定电压属性，无法计算耐压裕量。"),
                        ("请按料号和封装核对手册的最大连续工作电压，再补入配置。"
                         if overload else "补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。"),
                        unknown_reason="overload_only" if overload else "missing_voltage_rating",
                        inputs=stress.inputs,
                    )
                )
            elif stress.value is None:
                findings.append(
                    _finding(
                        "voltage",
                        comp,
                        "最大额定电压",
                        "无法判定",
                        stress.reason_text,
                        _fmt_v(comp.voltage_limit_v),
                        comp.voltage_limit_source,
                        None,
                        "unknown",
                        stress.reason_text,
                        "补充网络电压映射或器件引脚连接信息后复核。",
                        unknown_reason=stress.reason,
                        inputs=stress.inputs,
                        limit_class=limit_class,
                    )
                )
            elif _unconfirmed_supply(comp, stress, targets.get(comp.designator)):
                findings.append(
                    _finding(
                        "voltage", comp, "输入供电上限", "无法判定", stress.detail,
                        _fmt_v(comp.voltage_limit_v), comp.voltage_limit_source, None, "unknown",
                        "手册只提供正向输入供电上限，当前连接无法确认为单一正电源与零电位参考。"
                        "其他引脚的耐压需另行核对。",
                        "核对供电引脚与参考地。多电位、反向或偏置地场景请提供逐引脚限值。",
                        unknown_reason="unconfirmed_supply", inputs=stress.inputs, limit_class=limit_class,
                    )
                )
            else:
                ratio = stress.value / comp.voltage_limit_v
                severity = classify(ratio, cfg, limit_class, critical_at_comp)
                multi_domain = (
                    stress.stress_mode == "to_ground"
                    and stress.distinct_potentials > 1
                    and comp.kind in MULTI_DOMAIN_GUARD_KINDS
                )
                pass_boundary = critical_at if limit_class == "absolute" else 1.0
                lower_bound = pass_boundary * MULTI_RAIL_GUARD_FLOOR
                if multi_domain and ratio > 1.0:
                    findings.append(
                        _finding(
                            "voltage",
                            comp,
                            "最大额定电压",
                            _fmt_v(stress.value),
                            stress.detail,
                            _fmt_v(comp.voltage_limit_v),
                            comp.voltage_limit_source,
                            None,
                            "unknown",
                            f"器件存在 {stress.distinct_potentials} 个不同电位，"
                            f"最高 {_fmt_v(stress.value)} 超过单一额定值 {_fmt_v(comp.voltage_limit_v)}；"
                            "无法确认该额定值适用于哪个引脚，不能据此判违规。",
                            "按引脚分别提供额定值，或确认最高电位引脚对应的手册限值后复核。",
                            unknown_reason="multi_rail_ambiguous",
                            inputs=stress.inputs,
                            limit_class=limit_class,
                        )
                    )
                elif multi_domain and severity == "pass" and lower_bound <= ratio < pass_boundary:
                    findings.append(
                        _finding(
                            "voltage",
                            comp,
                            "最大额定电压",
                            _fmt_v(stress.value),
                            stress.detail,
                            _fmt_v(comp.voltage_limit_v),
                            comp.voltage_limit_source,
                            None,
                            "unknown",
                            f"器件存在 {stress.distinct_potentials} 个不同电位，"
                            f"最高 {_fmt_v(stress.value)} / 单一额定值 {_fmt_v(comp.voltage_limit_v)} "
                            f"= {_fmt_ratio(ratio)}；无法确认该额定值适用于最低电位引脚，"
                            "不能据此判定通过。",
                            "按引脚/电源域分别提供额定值，或确认该单一额定值覆盖所有引脚后复核。",
                            unknown_reason="multi_rail_understated",
                            inputs=stress.inputs,
                            limit_class=limit_class,
                        )
                    )
                else:
                    findings.append(
                        _finding(
                            "voltage",
                            comp,
                            "最大额定电压",
                            _fmt_v(stress.value),
                            stress.detail,
                            _fmt_v(comp.voltage_limit_v),
                            comp.voltage_limit_source,
                            ratio,
                            severity,
                            f"施加电压 {_fmt_v(stress.value)} / 额定 {_fmt_v(comp.voltage_limit_v)} = {_fmt_ratio(ratio)}，"
                            f"{threshold_text}；应力模式 {stress.stress_mode}",
                            _suggestion(
                                "voltage",
                                severity,
                                "耐压",
                                stress.value,
                                1.0 if limit_class == "operating" else critical_at_comp,
                                operating=limit_class == "operating",
                            ),
                            inputs=voltage_inputs,
                            limit_class=limit_class,
                        )
                    )

        # ---- power derating (resistors only) ----------------------------------
        if checks.get("power", True) and comp.kind == "resistor":
            if comp.power_limit_w is None or comp.power_limit_w <= 0:
                findings.append(
                    _finding(
                        "power",
                        comp,
                        "额定功率",
                        "未知",
                        "无",
                        "缺失",
                        "器件属性中未找到功率字段",
                        None,
                        "unknown",
                        "电阻缺少额定功率属性，无法计算功率裕量。",
                        "补充额定功率属性或提供手册数据后复核。",
                        unknown_reason="missing_power_rating",
                        inputs=stress.inputs,
                    )
                )
            elif comp.resistance_ohm is None or comp.resistance_ohm <= 0:
                reason = "missing_resistance" if comp.resistance_ohm is None else "zero_resistance"
                reason_text = (
                    "电阻值无法解析"
                    if comp.resistance_ohm is None
                    else f"电阻值为 {comp.resistance_ohm:g} Ω，不能作为功率计算的分母"
                )
                findings.append(
                    _finding(
                        "power",
                        comp,
                        "额定功率",
                        "无法判定",
                        reason_text,
                        _fmt_w(comp.power_limit_w),
                        comp.power_limit_source,
                        None,
                        "unknown",
                        reason_text,
                        "补充可解析且大于 0 的电阻值后复核。",
                        unknown_reason=reason,
                        inputs={**stress.inputs, "resistance_ohm": comp.resistance_ohm},
                    )
                )
            elif stress.value is None:
                findings.append(
                    _finding(
                        "power",
                        comp,
                        "额定功率",
                        "无法判定",
                        stress.reason_text,
                        _fmt_w(comp.power_limit_w),
                        comp.power_limit_source,
                        None,
                        "unknown",
                        stress.reason_text,
                        "补充网络电压映射或确认串联元件的实际压降后复核。",
                        unknown_reason=stress.reason,
                        inputs={**stress.inputs, "resistance_ohm": comp.resistance_ohm},
                    )
                )
            else:
                power = stress.value * stress.value / comp.resistance_ohm
                ratio = power / comp.power_limit_w
                severity = classify(ratio, cfg)
                findings.append(
                    _finding(
                        "power",
                        comp,
                        "额定功率",
                        _fmt_w(power),
                        f"P = U²/R = {_fmt_v(stress.value)}² / {comp.resistance_ohm:g} Ω",
                        _fmt_w(comp.power_limit_w),
                        comp.power_limit_source,
                        ratio,
                        severity,
                        f"估算功耗 {_fmt_w(power)} / 额定 {_fmt_w(comp.power_limit_w)} = {_fmt_ratio(ratio)}，阈值 {critical_at * 100:.0f}%",
                        _suggestion("power", severity, "额定功率", power, critical_at),
                        inputs={
                            "voltage_v": stress.value,
                            "resistance_ohm": comp.resistance_ohm,
                            **stress.inputs,
                        },
                    )
                )

        # ---- current derating (only when a rating is available) --------------
        if checks.get("current", True) and comp.current_limit_a is not None:
            current, detail, reason, reason_text = _current_stress(comp, stress)
            if current is None:
                findings.append(
                    _finding(
                        "current",
                        comp,
                        "额定电流",
                        "无法判定",
                        reason_text,
                        _fmt_a(comp.current_limit_a),
                        comp.current_limit_source,
                        None,
                        "unknown",
                        reason_text,
                        "提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。",
                        unknown_reason=reason,
                        inputs={
                            **stress.inputs,
                            "resistance_ohm": comp.resistance_ohm,
                            "current_estimate_a": comp.current_estimate_a,
                        },
                    )
                )
            else:
                ratio = current / comp.current_limit_a
                severity = classify(ratio, cfg)
                estimated = comp.current_estimate_estimated
                assumptions = comp.current_estimate_assumptions if estimated else []
                measured = _fmt_a(current) + ("（估算）" if estimated else "")
                basis = (
                    f"估算电流 {_fmt_a(current)} / 额定 {_fmt_a(comp.current_limit_a)} "
                    f"= {_fmt_ratio(ratio)}，阈值 {critical_at * 100:.0f}%"
                )
                if estimated:
                    basis += f"；来源 {comp.current_estimate_source}"
                inputs: dict[str, Any] = {
                    "voltage_v": stress.value,
                    "resistance_ohm": comp.resistance_ohm,
                    "current_estimate_a": comp.current_estimate_a,
                    **stress.inputs,
                }
                if comp.current_estimate_a is not None:
                    inputs.update(
                        {
                            "current_estimate_source": comp.current_estimate_source,
                            "estimated": estimated,
                            "assumptions": assumptions,
                            "topology": comp.current_estimate_evidence,
                        }
                    )
                findings.append(
                    _finding(
                        "current",
                        comp,
                        "额定电流",
                        measured,
                        detail,
                        _fmt_a(comp.current_limit_a),
                        comp.current_limit_source,
                        ratio,
                        severity,
                        basis,
                        _suggestion("current", severity, "额定电流", current, critical_at),
                        inputs=inputs,
                        estimated=estimated,
                        assumptions=assumptions,
                    )
                )

    findings.sort(key=lambda f: (-SEVERITY_ORDER[f["severity"]], f["designator"], f["rule"]))
    return findings


def summarize(findings: list[dict[str, Any]]) -> dict[str, Any]:
    by_severity = {key: 0 for key in SEVERITY_LABEL}
    by_rule: dict[str, dict[str, int]] = {}
    for finding in findings:
        by_severity[finding["severity"]] += 1
        rule = finding["rule"]
        by_rule.setdefault(rule, {key: 0 for key in SEVERITY_LABEL})
        by_rule[rule][finding["severity"]] += 1
    return {
        "total": len(findings),
        "by_severity": by_severity,
        "by_rule": by_rule,
        "verdict": (
            "fail"
            if by_severity["violation"]
            else (
                "warn"
                if by_severity["critical"]
                else ("incomplete" if not findings or by_severity["unknown"] else "pass")
            )
        ),
    }
