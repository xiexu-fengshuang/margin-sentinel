#!/usr/bin/env python3
"""Run the offline example and check it against its expected result.

This is the cross-platform replacement for the inline Python block in CI: it
reviews ``examples/offline/demo.enet`` through the same ``scan_netlist`` path as
``margin-sentinel scan --netlist`` (no ``lceda-pro``, no Xvfb, no network) and
compares the summary with ``examples/offline/case.json``.

Usage:
    python scripts/run_offline.py                    # reports written to a temp dir
    python scripts/run_offline.py --out reports-offline
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from margin_sentinel.pipeline import scan_netlist  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", help="output directory (default: a temporary directory)")
    args = parser.parse_args(argv)

    case_dir = ROOT / "examples" / "offline"
    expected = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))["expected"]
    out_dir = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="margin-offline-"))

    result = scan_netlist(
        netlist=case_dir / "demo.enet",
        bom=case_dir / "demo_bom.csv",
        out_dir=out_dir,
        report_name="offline-demo",
    )
    report = result["report"]
    severity = report["summary"]["by_severity"]
    actual = {
        "verdict": report["summary"]["verdict"],
        "total": report["summary"]["total"],
        "violation": severity["violation"],
        "critical": severity["critical"],
        "unknown": severity["unknown"],
        "pass": severity["pass"],
    }
    print("offline example:", json.dumps(actual, ensure_ascii=False))
    print("json:    ", result["json_path"])
    print("markdown:", result["markdown_path"])
    if actual != expected:
        print(f"FAIL: expected {json.dumps(expected, ensure_ascii=False)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
