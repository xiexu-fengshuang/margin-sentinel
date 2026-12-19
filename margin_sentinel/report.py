"""JSON and Markdown report generation."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .rules import MULTI_RAIL_GUARD_FLOOR, UNKNOWN_REASON_LABEL, summarize

UNKNOWN_REMEDIATION = {
    "reverse_pin_polarity": "输入极性与正向额定值相反，请核对反向条件。",
    "overload_only": "查手册中的连续工作电压，短时过载值不可代替。",
    "missing_voltage_rating": "补充器件耐压属性，或用 host LLM 从手册抽取 voltage_max_v。",
    "missing_power_rating": "补充额定功率属性或提供手册数据。",
    "rail_unmapped": "用 `--rail NET=VOLT` 或配置 `rails` 映射网络；`$1Nx` 自动网络名需按原理图确定电压上限。",
    "insufficient_pins": "检查网表引脚连接；至少需要两个已连接且可解析的引脚。",
    "missing_resistance": "检查器件 Value 是否为可解析的电阻值。",
    "zero_resistance": "0Ω/0 值电阻不能做 U²/R 或 U/R 计算；请按实际工作电流或压降人工确认。",
    "zero_voltage_differential": "确认器件是否真的无电位差；若是串联元件，请提供工作电流或实际压降，不要用上游轨电压代替测量。",
    "multi_rail_ambiguous": "按引脚提供各自的手册限值，或确认最高电位引脚对应的额定值后复核。",
    "unconfirmed_supply": "核对正向输入与参考地，按手册为其他电位分别提供引脚限值。",
    "multi_rail_understated": "按引脚/电源域分别提供额定值，或确认该单一额定值覆盖所有引脚后复核。",
    "current_stress_unavailable": "在配置 `current_estimates` 中按位号提供工作电流，或补充可解析电阻值。",
}

VERDICT_LABEL = {
    "fail": "不通过",
    "warn": "需复核",
    "incomplete": "数据不全",
    "pass": "通过",
}


def _escape(text: Any) -> str:
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def _source_class(source: str) -> str:
    source = source or "缺失"
    if source == "缺失" or "未找到" in source:
        return "缺失"
    if source.startswith("property "):
        return "器件属性"
    if source.startswith("config:"):
        return "规则配置"
    if source.startswith("cache:"):
        return "料号缓存"
    if source.startswith("llm"):
        return "LLM 抽取"
    return source


def _diagnostics(findings: list[dict[str, Any]]) -> dict[str, Any]:
    unknown_reasons: dict[str, dict[str, Any]] = {}
    source_counts: dict[str, int] = {}
    limit_class_counts: dict[str, int] = {}
    unmapped: dict[str, dict[str, Any]] = {}
    for item in findings:
        reason = item.get("unknown_reason")
        if item["severity"] == "unknown" and reason:
            bucket = unknown_reasons.setdefault(
                reason,
                {"label": UNKNOWN_REASON_LABEL.get(reason, reason), "count": 0, "designators": []},
            )
            bucket["count"] += 1
            if item["designator"] not in bucket["designators"]:
                bucket["designators"].append(item["designator"])
        source_counts[_source_class(item.get("limit_source", ""))] = (
            source_counts.get(_source_class(item.get("limit_source", "")), 0) + 1
        )
        cls = item.get("limit_class") or "absolute"
        limit_class_counts[cls] = limit_class_counts.get(cls, 0) + 1
        for text in (item.get("inputs") or {}).get("unmapped_nets") or []:
            match = re.search(r"net (\S+)$", str(text))
            net = match.group(1) if match else str(text)
            bucket = unmapped.setdefault(net, {"net": net, "count": 0, "designators": []})
            bucket["count"] += 1
            if item["designator"] not in bucket["designators"]:
                bucket["designators"].append(item["designator"])
    return {
        "unknown_reasons": unknown_reasons,
        "limit_source_counts": source_counts,
        "limit_class_counts": limit_class_counts,
        "unmapped_nets": dict(sorted(unmapped.items())),
    }


def _finding_net_names(item: dict[str, Any]) -> set[str]:
    inputs = item.get("inputs") or {}
    names = {str(name) for name in (inputs.get("pins") or {})}
    for text in inputs.get("unmapped_nets") or []:
        match = re.search(r"net (\S+)$", str(text))
        if match:
            names.add(match.group(1))
    return {name for name in names if name}


def _redact_finding(item: dict[str, Any]) -> dict[str, Any]:
    net_names = _finding_net_names(item)
    clean = dict(item)
    inputs = dict(clean.get("inputs") or {})
    for key in ("pins", "unmapped_nets", "rail_sources", "topology", "assumptions"):
        inputs.pop(key, None)
    if (clean.get("inputs") or {}).get("assumptions"):
        inputs["assumptions"] = ["（估算假设中的网络明细已脱敏）"]
    if clean.get("rule") == "pin_voltage":
        inputs.pop("pin_pair", None)
        clean["limit_source"] = "config:pin_limits（来源已脱敏）"
        clean["parameter"] = "引脚间电压"
        clean["basis"] = "仅检查声明的端子压差（引脚信息已脱敏）"
    clean["inputs"] = inputs
    if clean.get("assumptions"):
        clean["assumptions"] = ["（估算假设中的网络明细已脱敏）"]
    if clean.get("measured_source"):
        clean["measured_source"] = "（输入网络明细已脱敏）"
    reason = clean.get("unknown_reason")
    if clean.get("basis"):
        basis = str(clean["basis"]).split("；应力模式")[0]
        leaks_net = any(name in basis for name in net_names)
        if reason == "rail_unmapped":
            basis = "存在未映射电压的网络（网络名已脱敏）"
        elif leaks_net and reason == "current_stress_unavailable":
            basis = "输入网络电压无法确定（网络名已脱敏）；无法推算工作电流"
        elif leaks_net and reason == "zero_voltage_differential":
            basis = "引脚所在网络无法确定电位差（网络名已脱敏）"
        clean["basis"] = basis
    return clean


def build_report(
    project_path: Path,
    project_meta: dict[str, Any],
    pages: list[dict[str, Any]],
    components: dict[str, Any],
    findings: list[dict[str, Any]],
    cfg: dict[str, Any],
    eda_version: str,
    llm_meta: dict[str, Any],
    warnings: list[str],
    net_index: dict[str, list[dict[str, str]]],
    redact: bool = False,
) -> dict[str, Any]:
    summary = summarize(findings)
    component_list = [comp.to_dict() for comp in components.values()]
    report = {
        "schema_version": "1.1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": {
            "path": "（已脱敏）" if redact else str(project_path),
            "name": project_meta.get("friendlyName") or project_path.stem,
            "boards": project_meta.get("boards", []),
            "pages": [
                {
                    "board": page.get("board"),
                    "page": page.get("page"),
                    "skipped": page.get("skipped"),
                }
                for page in pages
            ],
        },
        "eda": {"version": eda_version},
        "config": (
            {**cfg, "rails": {}, "part_ratings": {}, "current_estimates": {}}
            if redact
            else cfg
        ),
        "llm": llm_meta,
        "summary": summary,
        "diagnostics": _diagnostics(findings),
        "components": [] if redact else component_list,
        "nets": {} if redact else {name: pins for name, pins in sorted(net_index.items())},
        "findings": [_redact_finding(item) for item in findings] if redact else findings,
        "warnings": warnings,
    }
    if redact:
        report["config"].pop("pin_limits", None)
        report["diagnostics"]["unmapped_nets"] = {}
        report["redaction"] = {
            "components_omitted": len(component_list),
            "nets_omitted": len(net_index),
            "rails_omitted": len((cfg.get("rails") or {})),
            "note": "上游工程禁止转载：只保留结论、统计与 findings，省略完整器件表、网络引脚、未映射网络清单和配置中的 rail 映射。",
        }
    return report


def write_json(report: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def _table_rows(findings: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| 位号 | 器件 | 检查项 | 实测/推断 | 限额 | 裕量 | 级别 | 依据 | 建议 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in findings:
        lines.append(
            "| {d} | {part} | {rule} | {measured} | {limit} | {ratio} | {sev} | {basis} | {sug} |".format(
                d=_escape(item["designator"]),
                part=_escape(f'{item.get("value") or ""} {item.get("part") or ""}'.strip()),
                rule=_escape(item["rule_label"]),
                measured=_escape(item["measured"]),
                limit=_escape(item["limit"]),
                ratio=_escape(item.get("ratio_text") or "—"),
                sev=_escape(item["severity_label"]),
                basis=_escape(item["basis"]),
                sug=_escape(item["suggestion"]),
            )
        )
    return lines


def render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    sev = summary["by_severity"]
    project = report["project"]
    critical_pct = report["config"]["severity"]["critical_at"] * 100
    violation_pct = report["config"]["severity"].get("violation_at", 1.0) * 100
    llm = report.get("llm") or {}
    llm_line = f"- LLM 模式：{llm.get('mode')}"
    if llm.get("mode") != "none" and (llm.get("vendor") or llm.get("model")):
        llm_line += f"（{llm.get('vendor') or 'n/a'} / {llm.get('model') or 'n/a'}"
        protocol = llm.get("protocol")
        if protocol in ("openai_compat", "anthropic", "google", "cohere"):
            llm_line += f" / 协议 {protocol}"
        llm_line += "）"
    if llm.get("matched_components"):
        llm_line += f" · {llm['matched_components']} 个器件匹配手册 · {llm['extraction_requests']} 条抽取请求"
    lines = [
        f"# 裕量哨兵审查报告：{project['name']}",
        "",
        f"- 工程：`{project['path']}`",
        f"- 生成时间：{report['generated_at']}",
        f"- EDA 版本：{report['eda']['version']}",
        f"- 规则配置：{report['config']['name']}（耐压/功率/电流阈值 {critical_pct:g}%）",
        llm_line,
        "",
        "## 结论",
        "",
        f"**{VERDICT_LABEL.get(summary['verdict'], summary['verdict'])}**："
        f"违规 {sev['violation']} 项，临界 {sev['critical']} 项，待确认 {sev['unknown']} 项，通过 {sev['pass']} 项（共 {summary['total']} 项）。",
        "",
    ]
    if report.get("study"):
        study = report["study"]
        notes = ["## 多工况复验", ""]
        for key, label in (("original", "原方案"), ("candidate", "假设调整额定值后")):
            if key in study:
                result = study[key]
                counts = result["by_severity"]
                notes.append(f"- {label}：**{VERDICT_LABEL[result['verdict']]}**，"
                             f"违规 {counts['violation']} 项，临界 {counts['critical']} 项，"
                             f"含待确认 {result['unresolved_checks']} 项。")
        notes.extend(["", "完整工况矩阵见同名 .study.html / .study.json。下文仅为原方案基准工况。", ""])
        start = lines.index("## 结论")
        lines[start:start + 1] = notes + ["## 基准结论"]
    if report.get("redaction"):
        lines += [
            f"> 已脱敏：省略 {report['redaction']['components_omitted']} 个器件明细、"
            f"{report['redaction']['nets_omitted']} 个网络的完整引脚连接和 "
            f"{report['redaction'].get('rails_omitted', 0)} 条 rail 映射，仅保留结论与 findings。",
            "",
        ]
    if project.get("pages"):
        lines.append("已审查页面：" + "、".join(
            f"{p['board']}/{p['page']}" + ("（跳过：" + p["skipped"] + "）" if p.get("skipped") else "")
            for p in project["pages"]
        ))
        lines.append("")

    problems = [f for f in report["findings"] if f["severity"] in ("violation", "critical")]
    unknown = [f for f in report["findings"] if f["severity"] == "unknown"]
    passed = [f for f in report["findings"] if f["severity"] == "pass"]
    diagnostics = report.get("diagnostics") or {}

    lines += [
        "## 判定依据",
        "",
        "| 规则 | 计算式 | 判定阈值 |",
        "| --- | --- | --- |",
        f"| 耐压裕量 | 两个已连接端子的两端负载：\\|最高引脚电压 − 最低引脚电压\\|；连接器/开关等触点类、IC/模块/MOSFET（即使只连两脚）及更多已连接引脚器件：\\|最高引脚对地电压\\|；再除以最大额定电压 | 绝对最大值：临界 {critical_pct:g}%，违规 {violation_pct:g}%；工作上限：>100% 违规；电位差为 0，或多电源域单一限值超限/处于通过边界与 {MULTI_RAIL_GUARD_FLOOR * 100:.0f}% 下界之间时判待确认 |",
        f"| 功率裕量 | U² / R / 额定功率（仅电阻；R 必须大于 0） | 临界 {critical_pct:g}%，违规 {violation_pct:g}% |",
        f"| 电流裕量 | U / R、配置 current_estimates，或唯一 LED-电阻串联 / 两端电压已知的电阻分压拓扑估算；再除以额定电流 | 临界 {critical_pct:g}%，违规 {violation_pct:g}% |",
        "",
    ]
    if summary.get("by_rule", {}).get("pin_voltage"):
        lines.insert(-1, f"| 引脚间电压 | 仅计算指定端子间的双向幅值、正向压差或单向上限 | "
                     f"临界 {critical_pct:g}%，违规 {violation_pct:g}%。正向额定值遇反向电压时待确认 |")
        if any(f["inputs"].get("stress_mode") == "operating" for f in report["findings"]):
            lines.insert(-1, "| 工作范围 | 有符号压差分别与上下限比较，显示距最近边界的电压 | "
                         "低于下限或高于上限为违规，等于边界为临界，区间内为通过 |")
        for ref, target in (report["config"].get("pin_limits") or {}).items():
            lines.append(f"- {_escape(ref)} · {_escape(target['manufacturer'])} · {_escape(target['part'])} · "
                         f"{_escape(target['section'])} · {_escape(target['source'])}")
        lines.append("")
    source_counts = diagnostics.get("limit_source_counts") or {}
    if source_counts:
        lines += ["本次限额来源统计：", "", "| 来源 | 数量 |", "| --- | --- |"]
        for source, count in sorted(source_counts.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"| {_escape(source)} | {count} |")
        lines.append("")
    class_counts = diagnostics.get("limit_class_counts") or {}
    if class_counts:
        labels = {"absolute": "绝对最大值", "operating": "推荐工作上限"}
        lines += ["限值类型统计：", "", "| 类型 | 数量 |", "| --- | --- |"]
        for limit_class, count in sorted(class_counts.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"| {labels.get(limit_class, limit_class)} | {count} |")
        lines.append("")

    details = problems + unknown
    if details:
        lines += [
            "非通过项输入明细：",
            "",
            "| 位号 | 规则 | 输入 | 限额 | 判定 |",
            "| --- | --- | --- | --- | --- |",
        ]
        for item in details:
            verdict = item["severity_label"]
            if item.get("unknown_reason_label"):
                verdict += f"（{item['unknown_reason_label']}）"
            inputs = json.dumps(item.get("inputs") or {}, ensure_ascii=False, sort_keys=True)
            lines.append(
                f"| {_escape(item['designator'])} | {_escape(item['rule_label'])} | {_escape(inputs)} | "
                f"{_escape(item['limit'])} | {_escape(verdict)} |"
            )
        lines.append("")

    if problems:
        lines += ["## 违规 / 临界项", ""] + _table_rows(problems) + [""]
    else:
        lines += ["## 违规 / 临界项", "", "无。", ""]

    unknown_reasons = diagnostics.get("unknown_reasons") or {}
    if unknown_reasons:
        lines += [
            "## 无法判定原因",
            "",
            "| 原因 | 数量 | 涉及位号 | 处理建议 |",
            "| --- | --- | --- | --- |",
        ]
        for reason, bucket in sorted(unknown_reasons.items(), key=lambda kv: (-kv[1]["count"], kv[0])):
            designators = bucket["designators"]
            shown = "、".join(designators[:8]) + ("…" if len(designators) > 8 else "")
            lines.append(
                f"| {_escape(bucket['label'])} | {bucket['count']} | {_escape(shown)} | "
                f"{_escape(UNKNOWN_REMEDIATION.get(reason, '人工复核。'))} |"
            )
        lines.append("")
    else:
        lines += ["## 无法判定原因", "", "无。", ""]

    unmapped = diagnostics.get("unmapped_nets") or {}
    if unmapped:
        lines += [
            "### 未映射网络（含自动网络名）",
            "",
            "| 网络 | 出现次数 | 涉及位号 |",
            "| --- | --- | --- |",
        ]
        for net, bucket in unmapped.items():
            designators = bucket["designators"]
            shown = "、".join(designators[:8]) + ("…" if len(designators) > 8 else "")
            lines.append(f"| `{_escape(net)}` | {bucket['count']} | {_escape(shown)} |")
        lines += [
            "",
            "`$1Nx` 是 EDA 自动生成的网络名，无法从名称推断电压。请按原理图确定该节点的电压上限，"
            "再用 `--rail '$1N17=3.9'` 或配置 `rails` 映射；不要猜测。",
            "",
        ]

    if unknown:
        lines += ["## 待人工确认", "", "以下项目缺少字段或无法确定施加电压，未静默放过：", ""] + _table_rows(unknown) + [""]
    else:
        lines += ["## 待人工确认", "", "无。", ""]

    lines += ["## 通过项", ""] + _table_rows(passed) + [""]

    if report.get("warnings"):
        lines += ["## 导出告警", ""] + [f"- {w}" for w in report["warnings"]] + [""]

    lines += [
        "## 说明与限制",
        "",
        "- 网络电压来自 `rails` 显式映射、`--rail` 或网络名解析（如 `VCC_5V`、`+3.9V`）；这些是声明的电压上限，不是实测值。未映射网络按“无法判定”处理。",
        "- 两个已连接端子的两端负载按引脚间电位差计算；连接器/开关等触点类按触点对地最高电位，IC/模块/MOSFET 即使只连两脚也按最高引脚对地电压，已连接引脚更多的器件同样按对地最高电压。其余按已连接引脚数（封装上空置的焊盘不计），不依赖器件类型识别，避免未识别的两端器件被按对地电压判得更激进；蜂鸣器、保险丝等两端负载仍按压差。不同引脚映射到同一电压、或同一网络的两个引脚，电位差为 0 时判“待确认”，不当作通过。",
        "- 器件限额按器件类型从不同属性名读取（电容 `Voltage Rating`、电阻 `Max Working Voltage`、MOSFET `Vdss`、电感 `Rated Current` 等）。",
        f"- 绝对最大值按 {critical_pct:g}% 降额；`Voltage - Supply` 等工作上限只检查是否超出 100%，避免把 3.3V 供电的 3.6V 上限误报为临界。",
        "- 功率按 `P = U²/R` 估算，仅对可解析且大于 0 的阻值执行；电流按 `I = U/R`、`current_estimates` 或唯一串联拓扑估算。0Ω 电阻判“待确认”。拓扑估算只覆盖“LED + 单只串联电阻”和“两端网络电压均已知的电阻”；多路径、开路、电压缺失或候选器件不唯一时不估算。LED 缺少 Vf 时按 2 V 典型值假设并在结果中标注 `estimated`，配置 `current_estimates` 优先于拓扑结果。",
        f"- 多电源域器件只有一个额定值时，若最高电位超过该值，判“待确认”而不是违规；若最高电位低于通过边界（绝对最大值按降额线，工作上限为 100%）但高于其 {MULTI_RAIL_GUARD_FLOOR * 100:.0f}%，同样判“待确认”，避免较低电位引脚的实际限值更低时被静默放过。更低的比值按正常通过处理，避免把明确低应力的大批 IC 长期留在待确认。需要按引脚提供限值。",
        "- 网表/BOM 由 lceda-pro headless 导出；导出仅对已打开并激活的页面有效。",
        "- 本报告是规则计算结果，不替代器件手册与工程评审；待确认项必须人工复核。",
        "",
    ]
    return "\n".join(lines)


def write_markdown(report: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(report), encoding="utf-8")
