"""Derating rules: voltage, power and current margin checks."""

from __future__ import annotations

import re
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


def classify(ratio: float, cfg: dict[str, Any]) -> str:
    severity = cfg.get("severity") or {}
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
        "parameter": parameter,
        "measured": value_text,
        "measured_source": value_source,
        "limit": limit_text,
        "limit_source": limit_source,
        "ratio": None if ratio is None else round(ratio, 4),
        "ratio_text": None if ratio is None else _fmt_ratio(ratio),
        "severity": severity,
        "severity_label": SEVERITY_LABEL[severity],
        "basis": basis,
        "suggestion": suggestion,
        "suggestion_source": "rule-template",
    }


def _pin_voltages(comp: Component, cfg: dict[str, Any]) -> tuple[dict[str, float], list[str]]:
    known: dict[str, float] = {}
    unknown: list[str] = []
    for number, net in comp.pins.items():
        voltage = parse_rail_voltage(net, cfg)
        if voltage is None:
            unknown.append(f"pin {number} net {net or '<unconnected>'}")
        else:
            known[number] = voltage
    return known, unknown


def _stress(comp: Component, cfg: dict[str, Any]) -> tuple[float | None, str, str]:
    known, unknown = _pin_voltages(comp, cfg)
    if unknown:
        return None, "无法确定施加电压", "；".join(unknown) + " 未配置 rail 电压"
    if len(known) < 2:
        return None, "引脚信息不足", "至少需要两个已知电压的引脚"
    values = list(known.values())
    stress = max(values) - min(values)
    nets = {n: v for n, v in ((comp.pins[k], known[k]) for k in known)}
    detail = ", ".join(f"{net}={_fmt_v(v)}" for net, v in nets.items())
    return stress, detail, ""


def evaluate(components: dict[str, Component], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    checks = cfg.get("checks") or {}
    critical_at = float((cfg.get("severity") or {}).get("critical_at", 0.8))
    findings: list[dict[str, Any]] = []

    for comp in sorted(components.values(), key=lambda c: (c.designator, c.component_id)):
        stress, stress_detail, stress_problem = _stress(comp, cfg)

        # ---- voltage derating -------------------------------------------------
        if checks.get("voltage", True):
            if comp.voltage_limit_v is None or comp.voltage_limit_v <= 0:
                findings.append(
                    _finding(
                        "voltage",
                        comp,
                        "最大额定电压",
                        "未知",
                        stress_detail or "无",
                        "缺失",
                        "器件属性中未找到耐压字段",
                        None,
                        "unknown",
                        "器件缺少最大额定电压属性，无法计算耐压裕量。",
                        "补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。",
                    )
                )
            elif stress is None:
                findings.append(
                    _finding(
                        "voltage",
                        comp,
                        "最大额定电压",
                        "无法判定",
                        stress_problem,
                        _fmt_v(comp.voltage_limit_v),
                        comp.voltage_limit_source,
                        None,
                        "unknown",
                        stress_problem,
                        "补充网络电压映射或器件引脚连接信息后复核。",
                    )
                )
            else:
                ratio = stress / comp.voltage_limit_v
                severity = classify(ratio, cfg)
                findings.append(
                    _finding(
                        "voltage",
                        comp,
                        "最大额定电压",
                        _fmt_v(stress),
                        stress_detail,
                        _fmt_v(comp.voltage_limit_v),
                        comp.voltage_limit_source,
                        ratio,
                        severity,
                        f"施加电压 {_fmt_v(stress)} / 额定 {_fmt_v(comp.voltage_limit_v)} = {_fmt_ratio(ratio)}，阈值 {critical_at * 100:.0f}%",
                        _suggestion("voltage", severity, "耐压", stress, critical_at),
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
                    )
                )
            elif stress is None or comp.resistance_ohm is None:
                reason = stress_problem or "电阻值无法解析"
                findings.append(
                    _finding(
                        "power",
                        comp,
                        "额定功率",
                        "无法判定",
                        reason,
                        _fmt_w(comp.power_limit_w),
                        comp.power_limit_source,
                        None,
                        "unknown",
                        reason,
                        "补充网络电压映射或电阻值后复核。",
                    )
                )
            else:
                power = stress * stress / comp.resistance_ohm
                ratio = power / comp.power_limit_w
                severity = classify(ratio, cfg)
                findings.append(
                    _finding(
                        "power",
                        comp,
                        "额定功率",
                        _fmt_w(power),
                        f"P = U²/R = {_fmt_v(stress)}² / {comp.resistance_ohm:g} Ω",
                        _fmt_w(comp.power_limit_w),
                        comp.power_limit_source,
                        ratio,
                        severity,
                        f"估算功耗 {_fmt_w(power)} / 额定 {_fmt_w(comp.power_limit_w)} = {_fmt_ratio(ratio)}，阈值 {critical_at * 100:.0f}%",
                        _suggestion("power", severity, "额定功率", power, critical_at),
                    )
                )

        # ---- current derating (only when a rating is available) --------------
        if checks.get("current", True) and comp.current_limit_a is not None:
            if stress is None or comp.resistance_ohm is None:
                reason = stress_problem or "电阻值无法解析"
                findings.append(
                    _finding(
                        "current",
                        comp,
                        "额定电流",
                        "无法判定",
                        reason,
                        _fmt_a(comp.current_limit_a),
                        comp.current_limit_source,
                        None,
                        "unknown",
                        reason,
                        "补充网络电压映射或电阻值后复核。",
                    )
                )
            else:
                current = stress / comp.resistance_ohm
                ratio = current / comp.current_limit_a
                severity = classify(ratio, cfg)
                findings.append(
                    _finding(
                        "current",
                        comp,
                        "额定电流",
                        _fmt_a(current),
                        f"I = U/R = {_fmt_v(stress)} / {comp.resistance_ohm:g} Ω",
                        _fmt_a(comp.current_limit_a),
                        comp.current_limit_source,
                        ratio,
                        severity,
                        f"估算电流 {_fmt_a(current)} / 额定 {_fmt_a(comp.current_limit_a)} = {_fmt_ratio(ratio)}，阈值 {critical_at * 100:.0f}%",
                        _suggestion("current", severity, "额定电流", current, critical_at),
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
