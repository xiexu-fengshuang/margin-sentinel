#!/usr/bin/env python3
"""Compare two margin-sentinel JSON reports.

A finding is matched by its stable ``id`` first; findings without an id are
matched by ``(rule, designator, parameter)``. Only finding severity is used
for the change category; report timestamps, generated paths and other run
metadata are ignored. A different project or config is reported as a warning
because the two runs may not be comparable.

Exit codes: 0 = no new/worsened findings (or --fail-on-new not requested),
1 = --fail-on-new and at least one new/worsened finding, 2 = input/usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from margin_sentinel.rules import SEVERITY_ORDER  # noqa: E402

SEVERITY_RANK = dict(SEVERITY_ORDER)
CATEGORIES = (
    "new",
    "worsened",
    "unknown_added",
    "improved",
    "unknown_resolved",
    "resolved",
    "unchanged",
)


class DiffError(RuntimeError):
    """A report cannot be compared unambiguously."""


def load_report(path: str | Path) -> dict[str, Any]:
    report_path = Path(path)
    try:
        raw = report_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DiffError(f"cannot read {report_path}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DiffError(f"invalid JSON in {report_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise DiffError(f"{report_path} is not a JSON object")
    findings = data.get("findings")
    if not isinstance(findings, list):
        raise DiffError(f"{report_path} has no findings array")
    for field in ("project", "config"):
        value = data.get(field)
        if value is not None and not isinstance(value, dict):
            raise DiffError(f"{report_path} {field} is not an object")
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            raise DiffError(f"{report_path} findings[{index}] is not an object")
        severity = finding.get("severity")
        if not isinstance(severity, str) or severity not in SEVERITY_RANK:
            raise DiffError(
                f"{report_path} findings[{index}] has unsupported severity {severity!r}; "
                f"expected one of {', '.join(SEVERITY_RANK)}"
            )
        if not _finding_id(finding) and not _fallback_key(finding):
            raise DiffError(
                f"{report_path} findings[{index}] needs an id or "
                "(rule, designator, parameter) for matching"
            )
    return data


def _finding_id(finding: dict[str, Any]) -> str | None:
    value = finding.get("id")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _fallback_key(finding: dict[str, Any]) -> tuple[str, str, str] | None:
    values = (finding.get("rule"), finding.get("designator"), finding.get("parameter"))
    if all(isinstance(value, str) and value.strip() for value in values):
        return (values[0].strip(), values[1].strip(), values[2].strip())
    return None


def _key_label(finding: dict[str, Any]) -> str:
    finding_id = _finding_id(finding)
    if finding_id:
        return f"id={finding_id}"
    key = _fallback_key(finding)
    if key:
        return "fallback=" + "|".join(key)
    return "<unkeyed>"


def _metadata_warnings(baseline: dict[str, Any], current: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    base_schema = baseline.get("schema_version")
    cur_schema = current.get("schema_version")
    if base_schema != cur_schema:
        warnings.append(f"schema_version differs: {base_schema!r} -> {cur_schema!r}")

    base_project = baseline.get("project") or {}
    cur_project = current.get("project") or {}
    if base_project.get("name") != cur_project.get("name"):
        warnings.append(
            f"project.name differs: {base_project.get('name')!r} -> {cur_project.get('name')!r}"
        )
    if base_project.get("boards") != cur_project.get("boards"):
        warnings.append("project.boards differs; page/board coverage may not be comparable")
    if base_project.get("pages") != cur_project.get("pages"):
        warnings.append("project.pages differs; exported page coverage may not be comparable")

    base_config = baseline.get("config")
    cur_config = current.get("config")
    if base_config != cur_config:
        warnings.append(
            "config differs (thresholds/rails/part_ratings/checks); "
            "finding changes may come from configuration rather than the design"
        )
    return warnings


def _classify(baseline: dict[str, Any], current: dict[str, Any]) -> str:
    old = baseline["severity"]
    new = current["severity"]
    if old == new:
        return "unchanged"
    if new == "unknown" and old != "unknown":
        return "unknown_added"
    if old == "unknown" and new == "pass":
        return "unknown_resolved"
    if SEVERITY_RANK[old] < SEVERITY_RANK[new]:
        return "worsened"
    return "improved"


def _change(
    category: str,
    key: str,
    baseline: dict[str, Any] | None,
    current: dict[str, Any] | None,
) -> dict[str, Any]:
    source = current if current is not None else baseline or {}
    base = baseline or {}
    cur = current or {}
    return {
        "category": category,
        "key": key,
        "designator": source.get("designator"),
        "rule": source.get("rule"),
        "parameter": source.get("parameter"),
        "baseline_severity": base.get("severity"),
        "current_severity": cur.get("severity"),
        "baseline_ratio": base.get("ratio"),
        "current_ratio": cur.get("ratio"),
        "baseline_basis": base.get("basis"),
        "current_basis": cur.get("basis"),
    }


def _index_by_id(findings: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for finding in findings:
        finding_id = _finding_id(finding)
        if not finding_id:
            continue
        if finding_id in indexed:
            raise DiffError(f"{label} has duplicate finding id {finding_id!r}")
        indexed[finding_id] = finding
    return indexed


def compare_reports(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    warnings = _metadata_warnings(baseline, current)
    base_findings = list(baseline["findings"])
    cur_findings = list(current["findings"])
    base_by_id = _index_by_id(base_findings, "baseline")
    cur_by_id = _index_by_id(cur_findings, "current")

    matched: list[tuple[dict[str, Any], dict[str, Any]]] = []
    base_rest: list[dict[str, Any]] = []
    cur_rest: list[dict[str, Any]] = []
    for finding in base_findings:
        finding_id = _finding_id(finding)
        if finding_id and finding_id in cur_by_id:
            matched.append((finding, cur_by_id[finding_id]))
        else:
            base_rest.append(finding)
    for finding in cur_findings:
        finding_id = _finding_id(finding)
        if not finding_id or finding_id not in base_by_id:
            cur_rest.append(finding)

    base_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    cur_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for finding in base_rest:
        key = _fallback_key(finding)
        if key:
            base_groups[key].append(finding)
    for finding in cur_rest:
        key = _fallback_key(finding)
        if key:
            cur_groups[key].append(finding)

    for key in sorted(set(base_groups) | set(cur_groups)):
        base_group = base_groups.get(key, [])
        cur_group = cur_groups.get(key, [])
        if len(base_group) > 1 or len(cur_group) > 1:
            raise DiffError(
                "cannot match findings without ids unambiguously for "
                f"{key[0]}/{key[1]}/{key[2]} (baseline={len(base_group)}, current={len(cur_group)})"
            )
        if base_group and cur_group:
            baseline_finding = base_group[0]
            current_finding = cur_group[0]
            matched.append((baseline_finding, current_finding))
        elif base_group:
            baseline_finding = base_group[0]
            matched.append((baseline_finding, {}))
        else:
            current_finding = cur_group[0]
            matched.append(({}, current_finding))

    changes: list[dict[str, Any]] = []
    for baseline_finding, current_finding in matched:
        if not baseline_finding:
            changes.append(_change("new", _key_label(current_finding), None, current_finding))
        elif not current_finding:
            changes.append(_change("resolved", _key_label(baseline_finding), baseline_finding, None))
        else:
            changes.append(
                _change(
                    _classify(baseline_finding, current_finding),
                    _key_label(current_finding),
                    baseline_finding,
                    current_finding,
                )
            )

    summary = {category: 0 for category in CATEGORIES}
    for change in changes:
        summary[change["category"]] += 1
    changes.sort(
        key=lambda item: (
            CATEGORIES.index(item["category"]),
            str(item["designator"] or ""),
            str(item["rule"] or ""),
            str(item["parameter"] or ""),
            item["key"],
        )
    )
    return {
        "baseline": _report_meta(baseline),
        "current": _report_meta(current),
        "warnings": warnings,
        "summary": summary,
        "changes": changes,
    }


def _report_meta(report: dict[str, Any]) -> dict[str, Any]:
    project = report.get("project") or {}
    config = report.get("config") or {}
    return {
        "schema_version": report.get("schema_version"),
        "generated_at": report.get("generated_at"),
        "project": project.get("name"),
        "boards": project.get("boards"),
        "config": config.get("name"),
    }


def _render_change(change: dict[str, Any]) -> str:
    old = change["baseline_severity"] or "—"
    new = change["current_severity"] or "—"
    return (
        f"  - {change['key']} | {change['designator'] or '?'} "
        f"{change['rule'] or '?'} | {old} -> {new}"
    )


def render_text(result: dict[str, Any]) -> str:
    summary = result["summary"]
    lines = [
        "报告对比",
        f"基线：{result['baseline'].get('project') or '?'} "
        f"(config={result['baseline'].get('config') or '?'})",
        f"当前：{result['current'].get('project') or '?'} "
        f"(config={result['current'].get('config') or '?'})",
        "严重度顺序："
        + ", ".join(
            f"{name}={rank}"
            for name, rank in sorted(SEVERITY_RANK.items(), key=lambda item: item[1])
        )
        + "（数值越大越严重）",
    ]
    if result["warnings"]:
        lines.extend(["", "警告（不阻断）："])
        lines.extend(f"  - {warning}" for warning in result["warnings"])
    lines.extend(
        [
            "",
            "摘要："
            + " ".join(f"{name}={summary[name]}" for name in CATEGORIES),
        ]
    )
    if summary["unknown_added"]:
        lines.append(
            f"  [!] unknown_added={summary['unknown_added']}："
            "不确定性增加，不计入 improved，--fail-on-new 不触发"
        )

    sections = (
        ("unknown_added", "  [!] 新增不确定性：不计入 improved；--fail-on-new 不触发"),
        ("new", "  新增 finding"),
        ("worsened", "  恶化 finding"),
        ("improved", "  改善 finding"),
        ("unknown_resolved", "  由待确认转为通过"),
        ("resolved", "  已消失 finding"),
    )
    for category, title in sections:
        items = [change for change in result["changes"] if change["category"] == category]
        if not items:
            continue
        lines.extend(["", f"{title}（{len(items)}）："])
        lines.extend(_render_change(change) for change in items)
    if summary["unchanged"]:
        lines.extend(["", f"未变 finding：{summary['unchanged']} 项（未逐条列出）"])
    return "\n".join(lines)


def _write_json(result: dict[str, Any], path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Compare two margin-sentinel JSON reports by finding id (fallback: "
            "rule/designator/parameter) and classify severity changes."
        )
    )
    parser.add_argument("baseline", help="baseline report JSON")
    parser.add_argument("current", help="current report JSON")
    parser.add_argument("--json-out", help="write the full comparison as JSON")
    parser.add_argument(
        "--fail-on-new",
        action="store_true",
        help="exit 1 when there is at least one new or worsened finding; unknown_added does not trigger",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        baseline = load_report(args.baseline)
        current = load_report(args.current)
        result = compare_reports(baseline, current)
        print(render_text(result))
        if args.json_out:
            _write_json(result, args.json_out)
    except (DiffError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.fail_on_new:
        count = result["summary"]["new"] + result["summary"]["worsened"]
        if count:
            print(
                f"\n[FAIL] new={result['summary']['new']} worsened={result['summary']['worsened']}; "
                f"unknown_added={result['summary']['unknown_added']} does not trigger this gate"
            )
            return 1
        message = "\n[OK] no new or worsened findings"
        if result["summary"]["unknown_added"]:
            message += f" (unknown_added={result['summary']['unknown_added']} 不计入)"
        print(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
