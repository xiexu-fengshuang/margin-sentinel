#!/usr/bin/env python3
"""Print the key conclusions of a margin-sentinel report as plain terminal text.

The video uses this instead of scrolling through a long Markdown report: every
number is read from the report JSON, nothing is typed by hand.

Usage:
    python demo/show_report.py reports/violation.json [--unknown 6]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ORDER = {"violation": 0, "critical": 1, "unknown": 2, "pass": 3}
LABEL = {"violation": "违规", "critical": "临界", "unknown": "待确认", "pass": "通过"}


def show(path: Path, unknown_shown: int) -> None:
    report = json.loads(path.read_text(encoding="utf-8"))
    config = report.get("config") or {}
    eda = report.get("eda") or {}
    eda_version = eda.get("version") if isinstance(eda, dict) else eda
    severity = report["summary"]["by_severity"]
    total = report["summary"]["total"]

    print(f"报告：{path.as_posix()}")
    print(f"配置：{config.get('name') or 'default'} · EDA：{eda_version or 'offline'}")
    print(
        f"汇总：{total} 项 · 违规 {severity.get('violation', 0)} · 临界 {severity.get('critical', 0)}"
        f" · 通过 {severity.get('pass', 0)} · 待确认 {severity.get('unknown', 0)}"
    )

    flagged = [f for f in report["findings"] if f["severity"] in ("violation", "critical")]
    print(f"违规/临界（{len(flagged)} 项）：")
    for finding in sorted(flagged, key=lambda f: (ORDER[f["severity"]], f["designator"])):
        print(
            f"  {finding['designator']:<8}{finding['rule_label']:<8}"
            f"{finding['measured']} / {finding['limit']} = {finding['ratio_text']}"
            f"  -> {LABEL[finding['severity']]}  [{finding['limit_source']}]"
        )

    unknown = [f for f in report["findings"] if f["severity"] == "unknown"]
    if not unknown:
        return
    print(f"待确认（{len(unknown)} 项，显示前 {min(unknown_shown, len(unknown))} 项）：")
    for finding in unknown[:unknown_shown]:
        print(f"  {finding['designator']:<8}{finding['rule_label']:<8}{finding['unknown_reason_label'] or '未知原因'}")
    if len(unknown) > unknown_shown:
        print(f"  ... 另有 {len(unknown) - unknown_shown} 项，见报告 JSON")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the key conclusions of a report JSON.")
    parser.add_argument("report", type=Path)
    parser.add_argument("--unknown", type=int, default=6, help="how many unknown findings to list")
    args = parser.parse_args(argv)
    try:
        show(args.report, args.unknown)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        print(f"error: cannot read {args.report}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
