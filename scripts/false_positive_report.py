#!/usr/bin/env python3
"""Measure false positives of margin-sentinel reports against engineer labels.

A rule engine can only be trusted if its verdicts are checked by an engineer.
This tool turns that review into numbers:

1. ``init`` writes a labels CSV with one row per finding of one project's
   report(s). The CSV is written as UTF-8 with BOM so Excel opens it directly.
2. An engineer fills the ``verdict`` column for every row and may add rows of
   kind ``missed`` for real problems the tool did not report.
3. ``summarize`` joins the labels with every report of the same project and
   writes a Markdown + JSON summary.

Who reviewed matters as much as what was reviewed. The optional ``reviewer``
column holds the name of the person who judged the row. A sheet without a
reviewer (or signed ``self`` / ``author`` / ``unverified``) is summarised with
``provenance: unverified``: absolute counts only, no rate, so a self-labelled
sheet cannot be quoted as a false-positive figure.

Label vocabulary (``verdict``):

- ``agree``     the tool's conclusion for this finding is correct;
- ``disagree``  the tool's conclusion is wrong;
- ``uncertain``  the reviewer could not decide (counted separately, never as
                 agreement);
- empty         not reviewed yet.

How a label is counted depends on the tool's own severity:

- violation / critical + ``agree``    -> true positive
- violation / critical + ``disagree`` -> false positive
- pass + ``disagree``                 -> missed issue inside a reported finding
- unknown + ``agree``                 -> justified unknown (data really missing)
- unknown + ``disagree``              -> unjustified unknown (tool should have decided)

Usage:
    python scripts/false_positive_report.py init \\
        --report real-cases/eda-pager/reports/eda-pager-mapped.json \\
        --out real-cases/eda-pager/labels.csv

    python scripts/false_positive_report.py summarize \\
        --labels real-cases/eda-pager/labels.csv \\
        --report real-cases/eda-pager/reports/eda-pager-mapped.json \\
        --report real-cases/eda-pager/reports/eda-pager-host.json \\
        --out docs/false-positives/eda-pager.md \\
        --json-out docs/false-positives/eda-pager.json \\
        --require-complete
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

# ``report`` is optional: an empty value applies the row to every report of the
# project, a file name limits it to that one report (useful when the same
# finding is judged differently under two configurations).
# ``reviewer`` is optional: it names who judged the row. A sheet whose labelled
# rows are unsigned, or signed ``self``/``author``/``unverified``, is treated as
# "unverified": counts are still reported, but no rate is produced, because a
# rate is only quotable once an independent reviewer signed the labels.
COLUMNS = ["kind", "id", "designator", "rule", "verdict", "note", "report", "reviewer"]
REQUIRED_COLUMNS = [name for name in COLUMNS if name != "reviewer"]
LABELS = ("agree", "disagree", "uncertain")
KINDS = ("finding", "missed")
FLAGGED = ("violation", "critical")
REVIEWER_UNVERIFIED = {"", "self", "unverified", "author"}  # matched without case
PROVENANCE_UNVERIFIED = "unverified"
PROVENANCE_THIRD_PARTY = "third_party"


class LabelError(ValueError):
    """The labels file cannot be joined with the report."""


def load_findings(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise LabelError(f"report file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise LabelError(f"invalid JSON in report {path}: {exc}") from exc
    findings = data.get("findings")
    if not isinstance(findings, list):
        raise LabelError(f"report {path} has no findings list")
    rows: list[dict[str, Any]] = []
    for item in findings:
        try:
            rows.append(
                {
                    "id": str(item["id"]),
                    "designator": str(item.get("designator") or ""),
                    "rule": str(item.get("rule") or ""),
                    "severity": str(item.get("severity") or ""),
                    "unknown_reason": item.get("unknown_reason"),
                }
            )
        except KeyError as exc:
            raise LabelError(f"finding without {exc} in {path}") from exc
    return rows


def init_labels(report_paths: list[Path], out_path: Path) -> int:
    """Write an empty labels sheet covering every finding id of every report."""
    seen: dict[str, dict[str, str]] = {}
    for report in report_paths:
        for finding in load_findings(report):
            seen.setdefault(
                finding["id"],
                {
                    "kind": "finding",
                    "id": finding["id"],
                    "designator": finding["designator"],
                    "rule": finding["rule"],
                    "verdict": "",
                    "note": "",
                    "report": "",
                    "reviewer": "",
                },
            )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        rows = sorted(seen.values(), key=lambda r: (r["designator"], r["rule"], r["id"]))
        writer.writerows(rows)
    return len(rows)


def _rate(numerator: int, denominator: int) -> float | None:
    if not denominator:
        return None
    return round(numerator / denominator, 4)


def load_labels(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise LabelError(f"labels file not found: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise LabelError(f"labels file {path} is empty")
        # ``reviewer`` is optional so sheets written before it existed still load.
        missing = [name for name in REQUIRED_COLUMNS if name not in reader.fieldnames]
        if missing:
            raise LabelError(f"labels file {path} is missing columns {missing}")
        rows = []
        for line, row in enumerate(reader, start=2):
            if all(not (value or "").strip() for value in row.values()):
                continue
            rows.append({name: (row.get(name) or "").strip() for name in COLUMNS} | {"line": line})
    return rows


def _provenance(labels: list[dict[str, str]]) -> tuple[str, list[str]]:
    """Return (provenance, sorted reviewers) over every labelled row.

    The decision is all-or-nothing: one unsigned or self-signed labelled row
    makes the whole sheet unverified, so a reviewer cannot be attached to just
    the convenient rows.
    """
    reviewers = {
        (row.get("reviewer") or "").strip() for row in labels if row["verdict"]
    }
    # Compared without case, so ``Self`` cannot pass as an independent reviewer.
    if not reviewers or {name.lower() for name in reviewers} & REVIEWER_UNVERIFIED:
        return PROVENANCE_UNVERIFIED, sorted(name for name in reviewers if name)
    return PROVENANCE_THIRD_PARTY, sorted(reviewers)


def _rates(counts: dict[str, int], provenance: str) -> tuple[float | None, float | None]:
    """Rates are only produced for third-party reviewed sheets."""
    if provenance != PROVENANCE_THIRD_PARTY:
        return None, None
    return (
        _rate(counts["false_positive"], counts["true_positive"] + counts["false_positive"]),
        _rate(
            counts["unknown_unjustified"], counts["unknown_justified"] + counts["unknown_unjustified"]
        ),
    )


def summarize(labels_path: Path, report_paths: list[Path]) -> dict[str, Any]:
    labels = load_labels(labels_path)
    # (id, report) -> row; "" means "applies to every report"
    by_id: dict[tuple[str, str], dict[str, str]] = {}
    missed: list[dict[str, str]] = []
    for row in labels:
        kind = row["kind"] or "finding"
        if kind not in KINDS:
            raise LabelError(
                f"labels line {row['line']}: kind must be one of {list(KINDS)}, got {kind!r}"
            )
        verdict = row["verdict"].lower()
        if verdict and verdict not in LABELS:
            raise LabelError(
                f"labels line {row['line']}: verdict must be one of {list(LABELS)} or empty, "
                f"got {row['verdict']!r}"
            )
        if kind == "missed":
            if not row["designator"] or not row["rule"]:
                raise LabelError(
                    f"labels line {row['line']}: a missed row needs designator and rule"
                )
            if not row["note"]:
                raise LabelError(f"labels line {row['line']}: a missed row needs a note")
            missed.append(row)
            continue
        if not row["id"]:
            raise LabelError(f"labels line {row['line']}: a finding row needs an id")
        key = (row["id"], row["report"])
        if key in by_id:
            where = f" for report {row['report']!r}" if row["report"] else ""
            raise LabelError(f"labels line {row['line']}: duplicate id {row['id']!r}{where}")
        by_id[key] = row
    report_names = [report.name for report in report_paths]
    for row in by_id.values():
        if row["report"] and row["report"] not in report_names:
            raise LabelError(
                f"labels line {row['line']}: report {row['report']!r} is not one of {report_names}"
            )
    provenance, reviewers = _provenance(labels)

    known_ids: set[tuple[str, str]] = set()
    reports: list[dict[str, Any]] = []
    disputes: list[dict[str, Any]] = []
    for report_path in report_paths:
        counts = {
            "total": 0,
            "labelled": 0,
            "unlabelled": 0,
            "flagged": 0,
            "true_positive": 0,
            "false_positive": 0,
            "passed": 0,
            "pass_confirmed": 0,
            "pass_disputed": 0,
            "unknown": 0,
            "unknown_justified": 0,
            "unknown_unjustified": 0,
            "uncertain": 0,
        }
        for finding in load_findings(report_path):
            counts["total"] += 1
            known_ids.add((finding["id"], ""))
            known_ids.add((finding["id"], report_path.name))
            label = by_id.get((finding["id"], report_path.name)) or by_id.get((finding["id"], ""))
            verdict = (label["verdict"].lower() if label else "")
            severity = finding["severity"]
            if severity in FLAGGED:
                counts["flagged"] += 1
            elif severity == "pass":
                counts["passed"] += 1
            elif severity == "unknown":
                counts["unknown"] += 1
            if not verdict:
                counts["unlabelled"] += 1
                continue
            counts["labelled"] += 1
            if verdict == "uncertain":
                counts["uncertain"] += 1
            elif severity in FLAGGED:
                counts["true_positive" if verdict == "agree" else "false_positive"] += 1
            elif severity == "pass":
                counts["pass_confirmed" if verdict == "agree" else "pass_disputed"] += 1
            elif severity == "unknown":
                counts["unknown_justified" if verdict == "agree" else "unknown_unjustified"] += 1
            if verdict == "disagree":
                disputes.append(
                    {
                        "report": report_path.name,
                        "id": finding["id"],
                        "designator": finding["designator"],
                        "rule": finding["rule"],
                        "severity": severity,
                        "note": label["note"] if label else "",
                    }
                )
        counts["false_positive_rate"], counts["unjustified_unknown_rate"] = _rates(counts, provenance)
        reports.append({"report": report_path.name, **counts})

    orphans = sorted(set(by_id) - known_ids)
    if orphans:
        shown = ", ".join(f"{fid}" + (f" (report {report})" if report else "") for fid, report in orphans[:5])
        raise LabelError(
            f"labels contain ids that do not appear in the report they are scoped to: {shown}"
            + (" ..." if len(orphans) > 5 else "")
        )

    total = {
        key: sum(item[key] for item in reports)
        for key in (
            "total",
            "labelled",
            "unlabelled",
            "flagged",
            "true_positive",
            "false_positive",
            "passed",
            "pass_confirmed",
            "pass_disputed",
            "unknown",
            "unknown_justified",
            "unknown_unjustified",
            "uncertain",
        )
    }
    total["missed"] = len(missed)
    total["false_positive_rate"], total["unjustified_unknown_rate"] = _rates(total, provenance)
    total["complete"] = total["unlabelled"] == 0
    return {
        "schema_version": "1.1",
        "labels": str(labels_path),
        "reports": reports,
        "total": total,
        "provenance": provenance,
        "reviewers": reviewers,
        "missed": [
            {"designator": row["designator"], "rule": row["rule"], "note": row["note"]} for row in missed
        ],
        "disputes": disputes,
    }


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def render_markdown(summary: dict[str, Any]) -> str:
    total = summary["total"]
    provenance = summary.get("provenance", PROVENANCE_UNVERIFIED)
    lines = ["# 误报率统计", ""]
    if provenance != PROVENANCE_THIRD_PARTY:
        lines += [
            "> **来源：未经独立复核。** 本表的 `verdict` 由填写者自行标注，没有独立复核人签字，",
            "> 因此不输出误报率百分比（显示为 `—`），只给出绝对计数。",
            "> 需要可引用的误报率时，请由独立复核人重填 `verdict` 并填写 `reviewer` 列后重新统计。",
            "",
        ]
    reviewer_line = f"- 标注来源：{'独立复核' if provenance == PROVENANCE_THIRD_PARTY else '未经独立复核'}"
    if summary.get("reviewers"):
        reviewer_line += f"（{', '.join(summary['reviewers'])}）"
    lines += [
        f"- 标注文件：`{Path(summary['labels']).name}`",
        f"- 报告数量：{len(summary['reports'])}",
        reviewer_line,
        f"- 结论总数：{total['total']}（已标注 {total['labelled']}，未标注 {total['unlabelled']}，无法判断 {total['uncertain']}）",
        f"- 标注是否完整：{'是' if total['complete'] else '否'}",
        "",
        "## 汇总",
        "",
        "| 报告 | 结论 | 已标注 | 违规/临界 | 确认 | 误报 | 误报率 | 待确认 | 理由成立 | 应能判定 | 通过 | 通过被推翻 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in summary["reports"]:
        lines.append(
            f"| {item['report']} | {item['total']} | {item['labelled']} | {item['flagged']} | "
            f"{item['true_positive']} | {item['false_positive']} | {_pct(item['false_positive_rate'])} | "
            f"{item['unknown']} | {item['unknown_justified']} | {item['unknown_unjustified']} | "
            f"{item['passed']} | {item['pass_disputed']} |"
        )
    lines.append(
        f"| **合计** | {total['total']} | {total['labelled']} | {total['flagged']} | "
        f"{total['true_positive']} | {total['false_positive']} | {_pct(total['false_positive_rate'])} | "
        f"{total['unknown']} | {total['unknown_justified']} | {total['unknown_unjustified']} | "
        f"{total['passed']} | {total['pass_disputed']} |"
    )
    lines += [
        "",
        "## 指标定义",
        "",
        "- 误报率 = 误报 /（确认 + 误报），只统计工具判为违规或临界的结论。",
        "- 通过被推翻：工具判为通过、工程师认为有问题的结论数。",
        "- 应能判定：工具判为待确认、工程师认为本可判定的结论数。",
        f"- 漏报：工具完全未报告、由工程师补充的问题数，本表为 {total['missed']}。",
        "",
        "## 被推翻的结论",
        "",
    ]
    if not summary["disputes"]:
        lines.append("无。")
    else:
        lines += ["| 报告 | 位号 | 规则 | 工具结论 | 说明 |", "| --- | --- | --- | --- | --- |"]
        for item in summary["disputes"]:
            note = item["note"].replace("|", "\\|").replace("\n", " ")
            lines.append(
                f"| {item['report']} | {item['designator']} | {item['rule']} | {item['severity']} | {note} |"
            )
    lines += ["", "## 漏报", ""]
    if not summary["missed"]:
        lines.append("无。")
    else:
        lines += ["| 位号 | 规则 | 说明 |", "| --- | --- | --- |"]
        for item in summary["missed"]:
            note = item["note"].replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {item['designator']} | {item['rule']} | {note} |")
    lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="false_positive_report",
        description="Join engineer labels with margin-sentinel reports and compute false-positive rates.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="write an empty labels CSV from one or more reports")
    init.add_argument("--report", action="append", required=True, type=Path, help="report JSON (repeatable)")
    init.add_argument("--out", required=True, type=Path, help="labels CSV to create")

    summarize_parser = sub.add_parser("summarize", help="compute the summary from a filled labels CSV")
    summarize_parser.add_argument("--labels", required=True, type=Path)
    summarize_parser.add_argument("--report", action="append", required=True, type=Path, help="report JSON (repeatable)")
    summarize_parser.add_argument("--out", type=Path, help="Markdown output path")
    summarize_parser.add_argument("--json-out", type=Path, help="JSON output path")
    summarize_parser.add_argument(
        "--require-complete",
        action="store_true",
        help="exit with code 1 when any finding is still unlabelled",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init":
            count = init_labels(args.report, args.out)
            print(f"wrote {count} label rows to {args.out}")
            return 0
        summary = summarize(args.labels, args.report)
    except LabelError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    markdown = render_markdown(summary)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(markdown, encoding="utf-8")
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if not args.out:
        print(markdown)
    total = summary["total"]
    if args.require_complete and not total["complete"]:
        print(
            f"error: {total['unlabelled']} of {total['total']} findings are still unlabelled",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
