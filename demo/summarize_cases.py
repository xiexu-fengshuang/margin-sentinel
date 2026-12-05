#!/usr/bin/env python3
"""Print the real values from the three generated case reports."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name: str) -> dict:
    return json.loads((ROOT / "reports" / f"{name}.json").read_text(encoding="utf-8"))


def main() -> int:
    rows = []
    for name in ("normal", "marginal", "violation"):
        report = load(name)
        summary = report["summary"]
        sev = summary["by_severity"]
        rows.append(
            (
                name,
                summary["verdict"],
                summary["total"],
                sev["violation"],
                sev["critical"],
                sev["unknown"],
                sev["pass"],
            )
        )

    violation = load("violation")
    wanted = {("power", "R1"), ("voltage", "C1")}
    print("violation 报告关键项（直接取自 JSON）：")
    for finding in violation["findings"]:
        if (finding["rule"], finding["designator"]) not in wanted:
            continue
        print(
            f"  {finding['designator']:<3} {finding['rule_label']:<6} "
            f"{finding['ratio'] * 100:>7.1f}%  {finding['severity_label']:<4} "
            f"{finding['measured']} / {finding['limit']}"
        )

    print("\nmarginal 报告关键项：")
    for finding in load("marginal")["findings"]:
        if finding["severity"] == "critical":
            print(
                f"  {finding['designator']:<3} {finding['rule_label']:<6} "
                f"{finding['ratio'] * 100:>7.1f}%  {finding['severity_label']:<4} "
                f"{finding['measured']} / {finding['limit']}"
            )

    if "--table" in sys.argv[1:]:
        print(f"\n{'案例':<10}{'verdict':<9}{'total':>6}{'违规':>6}{'临界':>6}{'待确认':>7}{'通过':>6}")
        print("-" * 56)
        for row in rows:
            print(f"{row[0]:<10}{row[1]:<9}{row[2]:>6}{row[3]:>6}{row[4]:>6}{row[5]:>7}{row[6]:>6}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
