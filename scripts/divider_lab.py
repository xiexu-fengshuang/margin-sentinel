"""Verify the public ngspice sweep, MCP transcript and self-contained interactive report."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.dividers import load_limit, spice_cases
from margin_sentinel.spice import compare, deck, simulate
from margin_sentinel.ui import page_template
from scripts.divider_agent import TRACE, verify
from scripts.divider_cases import inputs, bracket, sweep, FRACTION, LOADS

SPICE = ROOT / "docs/divider-spice.json"
DECK = ROOT / "demo/dividers.cir"
PAGE = ROOT / "demo/divider-lab.html"


def prepare():
    boards, cases, trials = [], [], []
    for name, data in inputs().items():
        result = sweep(data, LOADS)
        cases.extend(spice_cases(result))
        trials.extend(result["trials"])
        row = data["divider"]
        bounds = bracket(name, result["trials"])
        limit = load_limit(result, FRACTION * result["trials"][0]["mid_v"])
        if not bounds["rejected_ohm"] < limit["minimum_ohm"] <= bounds["minimum_ohm"]:
            raise ValueError("analytical limit lies outside the discrete bracket")
        boards.append({**{k: v for k, v in data.items() if k != "divider"},
                       **{k: row[k] for k in ("net", "capacitors", "other_pins", "mapped_v", "source")},
                       **result, **bounds, "limit": limit})
    return boards, cases, trials


def evaluate(record=None, binary=None):
    boards, cases, trials = prepare()
    source = deck(cases)
    if binary:
        record = simulate(cases, binary)
    elif record is None:
        record = json.loads(SPICE.read_bytes())
    if hashlib.sha256(source.encode("ascii")).hexdigest() != record["deck_sha256"]:
        raise ValueError("ngspice deck digest differs")
    errors = compare(cases, trials, record["results"])
    for trial, result in zip(trials, record["results"]):
        trial["spice"] = result
    for board in boards:
        independent = [{**t, **t["spice"]} for t in board["trials"]]
        if bracket(board["name"], independent)["minimum_ohm"] != board["minimum_ohm"]:
            raise ValueError("SPICE load boundary differs")
    return {"spice": {k: record[k] for k in ("version", "deck_sha256")},
            "errors": errors, "boards": boards}, source, record


def render(data):
    template = page_template(Path(__file__).with_suffix(".html"))
    marker = "/*DIVIDER_DATA*/"
    if template.count(marker) != 1:
        raise ValueError("expected one divider data slot")
    safe = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return template.replace(marker, safe.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026"))


def check_page(*, write=False):
    data, source, record = evaluate()
    data["agent"] = json.loads(TRACE.read_bytes())
    result = verify(data["agent"])
    for target, content in ((DECK, source), (PAGE, render(data))):
        if write:
            target.write_text(content, encoding="utf-8", newline="\n")
        elif target.read_text(encoding="utf-8") != content:
            raise ValueError(f"published file differs from replay: {target.name}")
    return {**result, "points": len(record["results"]), "max_abs_v": data["errors"]["mid_v"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="rebuild the page and deck from saved records")
    mode.add_argument("--ngspice", type=Path, help="rerun a local console executable, write only to demo/out")
    args = parser.parse_args()
    if args.ngspice:
        data, _, record = evaluate(binary=args.ngspice)
        path = ROOT / "demo/out/divider-spice.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2)+"\n", encoding="utf-8", newline="\n")
        print("OK", record["version"], len(record["results"]), "points", data["errors"], path)
    else:
        print("OK divider replay", check_page(write=args.write))


if __name__ == "__main__":
    main()
