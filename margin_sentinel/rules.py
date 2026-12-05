"""Derating rules: voltage, power and current margin checks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .normalize import Component

SEVERITY_ORDER = {"violation": 3, "critical": 2, "pass": 1, "unknown": 0}
SEVERITY_LABEL = {
    "violation": "违规",
    "critical": "临界",
    "pass": "通过",
    "unknown": "待确认",
}
RULE_LABEL = {"voltage": "耐压裕量", "power": "功率裕量", "current": "电流裕量"}
UNKNOWN_REASON_LABEL = {
    "missing_voltage_rating": "缺少最大额定电压属性",
    "missing_power_rating": "缺少额定功率属性",
    "rail_unmapped": "网络电压未映射",
    "insufficient_pins": "已连接引脚不足",
    "missing_resistance": "电阻值无法解析",
    "current_stress_unavailable": "无法推算工作电流",
}


@dataclass
class StressResult:
    value: float | None
    detail: str
    reason: str = ""
    reason_text: str = ""
    pins: dict[str, float] = field(default_factory=dict)
    unmapped: list[str] = field(default_factory=list)

    @property
    def inputs(self) -> dict[str, Any]:
        data: dict[str, Any] = {"pins": self.pins}
        if self.unmapped:
            data["unmapped_nets"] = self.unmapped
        return data


def parse_rail_voltage(net: str | None, cfg: dict[str, Any]) -> float | None:
    if not net:
        return None
    rails = cfg.get("rails") or {}
    if net in rails:
        try:
            return float(rails[net])
        except (TypeError, ValueError):
            return None
    upper = net.strip().upper().replace(" ", "")
    if upper in {"GND", "AGND", "DGND", "VSS", "0V", "0"}:
        return 0.0
    for pattern in cfg.get("rail_name_patterns") or []:
        match = re.match(pattern, upper)
        if not match:
            continue
        groups = match.groups()
        if len(groups) == 2:
            return float(f"{groups[0]}.{groups[1]}")
        return float(groups[0])
    return None


def classify(ratio: float, cfg: dict[str, Any], limit_class: str = "absolute") -> str:
    severity = cfg.get("severity") or {}
    if limit_class == "operating":
        return "violation" if ratio > 1.0 else "pass"
    if ratio >= float(severity.get("violation_at", 1.0)):
        return "violation"
    if ratio >= float(severity.get("critical_at", 0.8)):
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


def _suggestion(rule: str, severity: str, parameter: str, stress: float, critical_at: float) -> str:
    if severity == "pass":
        return "无需整改；建议在高温或批次波动场景下复核降额。"
    needed = stress / critical_at if critical_at else stress
    unit = {"voltage": "V", "power": "W", "current": "A"}[rule]
    need_text = f"{needed:.3g} {unit}"
    if severity == "critical":
        return f"裕量低于目标，建议将{parameter}提升到至少 {need_text}，或降低该网络电压/负载。"
    return f"已超出额定值，必须更换{parameter}不低于 {need_text} 的器件，或降低网络电压/负载。"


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
) -> dict[str, Any]:
    return {
        "id": f"{rule}:{comp.designator}",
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
        "suggestion": suggestion,
        "suggestion_source": "rule-template",
    }


def _pin_voltages(comp: Component, cfg: dict[str, Any]) -> tuple[dict[str, float], list[str], int]:
    known: dict[str, float] = {}
    unknown: list[str] = []
    connected = 0
    for number, net in comp.pins.items():
        if not net or net == "<unconnected>":
            continue
        connected += 1
        voltage = parse_rail_voltage(net, cfg)
        if voltage is None:
            unknown.append(f"pin {number} net {net}")
        else:
            known[number] = voltage
    return known, unknown, connected


def _stress(comp: Component, cfg: dict[str, Any]) -> StressResult:
    known, unknown, connected = _pin_voltages(comp, cfg)
    pins = {comp.pins[k] or k: v for k, v in known.items()}
    if unknown:
        return StressResult(
            None,
            "无法确定施加电压",
            "rail_unmapped",
            "；".join(unknown) + " 未配置 rail 电压",
            pins,
            unknown,
        )
    if len(known) < 2:
        return StressResult(
            None,
            "引脚信息不足",
            "insufficient_pins",
            f"已连接 {connected} 个引脚，其中仅 {len(known)} 个可解析电压；至少需要两个",
            pins,
        )
    values = list(known.values())
    stress = max(values) - min(values)
    detail = ", ".join(f"{net}={_fmt_v(v)}" for net, v in pins.items())
    return StressResult(stress, detail, pins=pins)


def _current_stress(comp: Component, stress: StressResult) -> tuple[float | None, str, str, str]:
    if stress.value is not None and comp.resistance_ohm:
        current = stress.value / comp.resistance_ohm
        return (
            current,
            f"I = U/R = {_fmt_v(stress.value)} / {comp.resistance_ohm:g} Ω",
            "",
            "",
        )
    if comp.current_estimate_a is not None:
        return (
            comp.current_estimate_a,
            f"配置电流估算 {comp.current_estimate_source} = {_fmt_a(comp.current_estimate_a)}",
            "",
            "",
        )
    if stress.value is None:
        return None, stress.detail, stress.reason, stress.reason_text
    return (
        None,
        "无法由网络电压推算该器件电流",
        "current_stress_unavailable",
        f"{comp.kind} 器件无电阻值且未配置 current_estimates",
    )


def evaluate(components: dict[str, Component], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    checks = cfg.get("checks") or {}
    critical_at = float((cfg.get("severity") or {}).get("critical_at", 0.8))
    findings: list[dict[str, Any]] = []

    for comp in sorted(components.values(), key=lambda c: (c.designator, c.component_id)):
        stress = _stress(comp, cfg)
        limit_class = comp.voltage_limit_class or "absolute"
        threshold_text = (
            "工作电压上限，超出 100% 才判违规"
            if limit_class == "operating"
            else f"阈值 {critical_at * 100:.0f}%"
        )

        # ---- voltage derating -------------------------------------------------
        if checks.get("voltage", True):
            if comp.voltage_limit_v is None or comp.voltage_limit_v <= 0:
                findings.append(
                    _finding(
                        "voltage",
                        comp,
                        "最大额定电压",
                        "未知",
                        stress.detail or "无",
                        "缺失",
                        "器件属性中未找到耐压字段",
                        None,
                        "unknown",
                        "器件缺少最大额定电压属性，无法计算耐压裕量。",
                        "补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。",
                        unknown_reason="missing_voltage_rating",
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
            else:
                ratio = stress.value / comp.voltage_limit_v
                severity = classify(ratio, cfg, limit_class)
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
                        f"施加电压 {_fmt_v(stress.value)} / 额定 {_fmt_v(comp.voltage_limit_v)} = {_fmt_ratio(ratio)}，{threshold_text}",
                        _suggestion(
                            "voltage",
                            severity,
                            "耐压",
                            stress.value,
                            1.0 if limit_class == "operating" else critical_at,
                        ),
                        inputs=stress.inputs,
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
            elif stress.value is None or comp.resistance_ohm is None:
                if stress.value is None:
                    reason, reason_text = stress.reason, stress.reason_text
                else:
                    reason, reason_text = "missing_resistance", "电阻值无法解析"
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
                        "补充网络电压映射或电阻值后复核。",
                        unknown_reason=reason,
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
                findings.append(
                    _finding(
                        "current",
                        comp,
                        "额定电流",
                        _fmt_a(current),
                        detail,
                        _fmt_a(comp.current_limit_a),
                        comp.current_limit_source,
                        ratio,
                        severity,
                        f"估算电流 {_fmt_a(current)} / 额定 {_fmt_a(comp.current_limit_a)} = {_fmt_ratio(ratio)}，阈值 {critical_at * 100:.0f}%",
                        _suggestion("current", severity, "额定电流", current, critical_at),
                        inputs={
                            "voltage_v": stress.value,
                            "resistance_ohm": comp.resistance_ohm,
                            "current_estimate_a": comp.current_estimate_a,
                            **stress.inputs,
                        },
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
        "verdict": "fail" if by_severity["violation"] else ("warn" if by_severity["critical"] or by_severity["unknown"] else "pass"),
    }
