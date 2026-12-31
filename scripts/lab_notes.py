"""Build the standalone, data-bound companion to the contest film."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.ui import page_template
from scripts.closed_loop import TRACE, verify
from scripts.divider_cases import inputs


def check_page(write=False):
    record = json.loads(TRACE.read_bytes())
    result = verify(record)
    banks = json.loads((ROOT/"docs/bank-review.json").read_bytes())
    boards = inputs()
    summary = {k: sum(b[k] for b in banks["cases"].values())
               for k in ("before", "after", "eligible", "changed")}
    for name, board in banks["cases"].items():
        if (board["checks"], board["pages"]) != (boards[name]["checks"], boards[name]["pages"]):
            raise ValueError(f"board export differs: {name}")
        if board["after"] != sum(g["count"] for g in board["active"]):
            raise ValueError("capacitor count differs")
        for group in board["active"]:
            if abs(group["high_v"] - group["v"]*(1+banks["rise_pct"]/100)) > 1e-10:
                raise ValueError("upper supply differs")
    data = {"banks": banks, "record": record, "summary": summary, "boards": boards}
    safe = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    source = page_template(Path(__file__).with_suffix(".html"))
    marker = "/*AUDIT_RECORD*/"
    if source.count(marker) != 1:
        raise ValueError("expected one data slot")
    page = source.replace(marker, safe.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026"))
    target = ROOT/"demo/lab-notes.html"
    if write:
        target.write_text(page, encoding="utf-8", newline="\n")
    elif target.read_text(encoding="utf-8") != page:
        raise ValueError("review companion differs from verified records")
    return {**summary, **result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    print("OK", check_page(parser.parse_args().write))
