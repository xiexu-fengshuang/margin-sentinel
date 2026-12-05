#!/usr/bin/env python3
"""Show how a host-mode extraction was applied to the report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "real-cases" / "eda-pager" / "reports" / "eda-pager-host.json"


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    report = json.loads(path.read_text(encoding="utf-8"))
    llm = report.get("llm") or {}
    extraction = (llm.get("extractions") or [{}])[0]
    values = extraction.get("values") or {}

    print(f"报告：{path}")
    print(f"LLM 模式：{llm.get('mode')}")
    print(
        f"抽取：part={extraction.get('part')} datasheet={extraction.get('datasheet')} "
        f"source={extraction.get('source')} applied={extraction.get('applied')}"
    )
    print(
        "值：voltage_max_v={} power_w={} current_rating_a={}".format(
            values.get("voltage_max_v"), values.get("power_w"), values.get("current_rating_a")
        )
    )
    print(f"证据：{extraction.get('evidence')}")

    u6 = next(
        (
            f
            for f in report["findings"]
            if f["designator"] == "U6" and f["rule"] == "voltage"
        ),
        None,
    )
    if u6:
        print(
            f"\nCLI 应用：{u6['designator']} {u6['measured']} / {u6['limit']} = "
            f"{u6['ratio_text']} → {u6['severity_label']}，limit_source={u6['limit_source']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
