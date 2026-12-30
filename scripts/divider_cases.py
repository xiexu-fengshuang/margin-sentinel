"""Shared definitions of the public divider challenge. No file or rail input from the model."""
from __future__ import annotations

import json
from pathlib import Path

from margin_sentinel.dividers import experiment
from margin_sentinel.review import digest

ROOT = Path(__file__).resolve().parents[1]
INPUT_SHA = "586200f4562325b262a8772d4b636621c8762c7c584ab22710b05bb2822ee3d5"
LOADS = [10000, 18000, 22000, 27000, 47000, 100000, 220000, 270000,
         330000, 390000, 470000, 1000000]
FRACTION = 0.95  # For the benchmark only. Not an IC input threshold.


def inputs():
    data = json.loads((ROOT/"docs/divider-boards.json").read_bytes())
    if digest(data) != INPUT_SHA:
        raise ValueError("public design projections changed")
    return {b["name"]: b for b in data["boards"]}


def sweep(board, loads):
    row = board["divider"]
    rails = {a["net"]: (0.0 if a["net"] == "GND" else board["input_v"]) for a in row["arms"]}
    result = experiment(row, rails, (None, *loads))
    if len(result["trials"]) != 5*(1+len(loads)):
        raise ValueError("need nominal and four tolerance corners for every load")
    return result


def verdict(name, trials, load):
    target = FRACTION * trials[0]["mid_v"]
    minimum = min(t["mid_v"] for t in trials if t["load_ohm"] == load)
    return {"name": name, "load_ohm": load, "min_v": minimum, "target_v": target, "ok": minimum >= target}


def bracket(name, trials):
    passed = [verdict(name, trials, r)["ok"] for r in LOADS]
    if not any(passed) or all(passed) or passed != sorted(passed):
        raise ValueError("expected an interior transition in the public test grid")
    i = passed.index(True)
    return {"minimum_ohm": LOADS[i], "rejected_ohm": LOADS[i-1]}
