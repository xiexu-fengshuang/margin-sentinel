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


def bank_summary(banks, boards):
    """Verify the facts used by the film before rendering or overwriting the page."""
    cases = banks["cases"]
    if cases.keys() != boards.keys() or banks["rise_pct"] != 5:
        raise ValueError("unexpected board set or supply scenario")
    for name, board in cases.items():
        if (board["checks"], board["pages"]) != (boards[name]["checks"], boards[name]["pages"]):
            raise ValueError(f"board export differs: {name}")
        active = board["active"]
        if (not 0 <= board["before"] <= board["after"] <= board["eligible"]
                or board["after"] != sum(g["count"] for g in active)
                or board["changed"] != sum(len(g["changed"]) for g in active)
                or len({g["net"] for g in active}) != len(active)):
            raise ValueError(f"capacitor count differs: {name}")
        refs = set()
        for group in active:
            if abs(group["high_v"] - group["v"]*1.05) > 1e-10:
                raise ValueError(f"upper supply differs: {name}")
            changes = group["changed"]
            if not 0 <= len(changes) <= group["count"] or group["count"] <= 0:
                raise ValueError(f"group count differs: {name}")
            for item in changes:
                rating = item["rating_v"]
                if (not item["ref"] or item["ref"] in refs
                        or (item["nominal"], item["high"]) != ("pass", "critical")
                        or not abs(group["v"]) < .8*rating <= abs(group["high_v"]) < rating):
                    raise ValueError(f"invalid critical transition: {name} {item['ref']}")
                refs.add(item["ref"])
    return {k: sum(b[k] for b in cases.values()) for k in ("before", "after", "eligible", "changed")}


def check_page(write=False):
    record = json.loads(TRACE.read_bytes())
    result = verify(record)
    banks = json.loads((ROOT/"docs/bank-review.json").read_bytes())
    boards = inputs()
    summary = bank_summary(banks, boards)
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
