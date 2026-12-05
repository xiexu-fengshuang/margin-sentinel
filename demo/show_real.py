#!/usr/bin/env python3
"""Summarize the real EDA-Pager report without showing upstream source files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "real-cases" / "eda-pager" / "reports" / "eda-pager-host.json"


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    report = json.loads(path.read_text(encoding="utf-8"))
    summary = report["summary"]
    sev = summary["by_severity"]

    print("工程：EDA-Pager（真实公开工程；上游源文件不展示、不分发）")
    print(
        f"总项 {summary['total']} | 违规 {sev['violation']} | 临界 {sev['critical']} | "
        f"通过 {sev['pass']} | 待确认 {sev['unknown']}"
    )

    u6 = next(
        (
            f
            for f in report["findings"]
            if f["designator"] == "U6" and f["rule"] == "voltage"
        ),
        None,
    )
    if u6:
        print("\n关键结论：")
        print(
            f"  {u6['designator']} {u6['part']}: {u6['measured']} / {u6['limit']} = "
            f"{u6['ratio_text']} → {u6['severity_label']}"
        )
        print(f"  限额来源：{u6['limit_source']}（supplier_part={u6['supplier_part']}）")
        print(f"  依据：{u6['basis']}")

    reasons = report.get("diagnostics", {}).get("unknown_reasons", {})
    if reasons:
        parts = [f"{bucket['label']} {bucket['count']}" for bucket in reasons.values()]
        print("\n待确认原因：" + "；".join(parts))

    print(f"\n报告：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
