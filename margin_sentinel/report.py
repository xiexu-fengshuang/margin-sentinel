"""JSON and Markdown report generation."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .rules import summarize


def _escape(text: Any) -> str:
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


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
) -> dict[str, Any]:
    summary = summarize(findings)
    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": {
            "path": str(project_path),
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
        "config": cfg,
        "llm": llm_meta,
        "summary": summary,
        "components": [comp.to_dict() for comp in components.values()],
        "nets": {name: pins for name, pins in sorted(net_index.items())},
        "findings": findings,
        "warnings": warnings,
    }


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
    lines = [
        f"# 裕量哨兵审查报告：{project['name']}",
        "",
        f"- 工程：`{project['path']}`",
        f"- 生成时间：{report['generated_at']}",
        f"- EDA 版本：{report['eda']['version']}",
        f"- 规则配置：{report['config']['name']}（耐压/功率/电流阈值 {report['config']['severity']['critical_at'] * 100:.0f}%）",
        f"- LLM 模式：{report['llm'].get('mode')}",
        "",
        "## 结论",
        "",
        f"**{'不通过' if summary['verdict'] == 'fail' else ('需复核' if summary['verdict'] == 'warn' else '通过')}**："
        f"违规 {sev['violation']} 项，临界 {sev['critical']} 项，待确认 {sev['unknown']} 项，通过 {sev['pass']} 项（共 {summary['total']} 项）。",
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

    if problems:
        lines += ["## 违规 / 临界项", ""] + _table_rows(problems) + [""]
    else:
        lines += ["## 违规 / 临界项", "", "无。", ""]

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
        "- 网络电压来自 `rails` 显式映射或网络名解析（如 `VCC_5V`）；未映射网络按“无法判定”处理。",
        "- 功率/电流按 `P = U²/R`、`I = U/R` 估算，仅对可解析阻值的电阻执行。",
        "- 网表/BOM 由 lceda-pro headless 导出；导出仅对已打开并激活的页面有效。",
        "- 本报告是规则计算结果，不替代器件手册与工程评审；待确认项必须人工复核。",
        "",
    ]
    return "\n".join(lines)


def write_markdown(report: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(report), encoding="utf-8")


def report_paths(out_dir: Path, project_name: str) -> tuple[Path, Path]:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = f"{project_name}-{stamp}"
    return out_dir / f"{base}.json", out_dir / f"{base}.md"
