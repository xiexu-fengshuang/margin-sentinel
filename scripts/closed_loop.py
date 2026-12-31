"""Replay a public Codex / MCP divider experiment, optionally using local ngspice."""
from __future__ import annotations

import argparse
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import spice
from margin_sentinel.dividers import spice_cases
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.review import digest
from scripts.codex_trial import require, run_investigation
from scripts.divider_cases import FRACTION, INPUT_SHA, inputs, sweep
from scripts.mcp_client import session

TRACE = ROOT / "docs/closed-loop.json"
BOARDS = inputs()
SCALES = [100, 82, 68, 56, 47, 39, 33, 27, 22, 18, 15, 10]
LOAD = 100000
BUDGET = 20
MODEL = "gpt-6.2-sol"
TOOL = "simulate_scale"
PERCENT = {"type": "integer", "enum": SCALES}
SCHEMA = {"type": "object", "additionalProperties": False, "required": list(BOARDS),
          "properties": dict.fromkeys(BOARDS, PERCENT)}
SPEC = {"name": TOOL, "description": (
    "Test one common resistance scale percentage on one fixed public divider under a 100 kOhm shunt. "
    "Returns the worst voltage, power costs and ok across nominal and four tolerance corners."),
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["name", "scale_pct"],
                    "properties": {"name": {"type": "string", "enum": list(BOARDS)}, "scale_pct": PERCENT}}}
PROMPT = (
    "Investigate these independent public ideal DC divider examples: " + json.dumps(list(BOARDS)) +
    ". Only use the simulate_scale MCP tool. First call it at 100 percent once per example. "
    "All four baselines must finish before trying any changes. Then decide your own probes based on results. "
    "Both resistors scale together. Keep a fixed hypothetical 100 kOhm shunt to ground. "
    "Each example must retain at least 95 percent of the original unloaded nominal voltage at all "
    "corners without exceeding resistor power ratings. Find the largest passing percentage per example "
    "to minimize added supply current. Allowed percentages, descending: " + json.dumps(SCALES) +
    ". Trust the unrounded ok flag. For each unchanged passing example, report 100. Otherwise "
    "actually test the winning percentage AND its immediately larger failing neighbor on that example. "
    f"Use at most {BUDGET} calls total, including baselines. Return just the four winning integer percentages."
)


def validate(answer):
    require(type(answer) is dict and answer.keys() == BOARDS.keys() and
            all(type(v) is int and v in SCALES for v in answer.values()), "invalid scale selection")


def arguments(args):
    require(type(args) is dict and set(args) == {"name", "scale_pct"}, "expected only name and scale_pct")
    name, pct = args["name"], args["scale_pct"]
    require(type(name) is str and name in BOARDS and type(pct) is int and pct in SCALES, "invalid board or scale")
    return name, pct


def setup(name, pct):
    board = BOARDS[name]
    target = FRACTION * sweep(board, [])["trials"][0]["mid_v"]
    row = board["divider"]
    arms = [{**a, "ohm": a["ohm"] * pct / 100} for a in row["arms"]]
    exp = sweep({**board, "divider": {**row, "arms": arms}}, [LOAD])
    exp["trials"] = exp["trials"][5:]  # The five loaded states only.
    return exp, target


def summary(name, pct, exp, target, results):
    upper, lower = exp["upper"], exp["lower"]
    powers = [upper["volts"] * r["upper_a"] for r in results]
    for p, r in zip(powers, results):
        require(math.isclose(p, r["upper_w"] + r["lower_w"] + r["mid_v"]**2 / LOAD,
                             rel_tol=spice.REL_TOL, abs_tol=spice.ABS_TOL["upper_w"]), "power balance failed")
    min_v = min(r["mid_v"] for r in results)
    top = max(r["upper_w"] for r in results)
    bottom = max(r["lower_w"] for r in results)
    return {"name": name, "scale_pct": pct, "load_ohm": LOAD, "upper_ohm": upper["ohm"],
            "lower_ohm": lower["ohm"], "nominal_v": results[0]["mid_v"], "min_v": min_v,
            "target_v": target, "nominal_a": results[0]["upper_a"], "nominal_w": powers[0],
            "max_total_w": max(powers), "max_upper_w": top, "max_lower_w": bottom,
            "ok": min_v >= target and top <= upper["power_limit_w"] and bottom <= lower["power_limit_w"]}


def evaluate(args, *, binary=None, saved=None):
    name, pct = arguments(args)
    exp, target = setup(name, pct)
    ref = summary(name, pct, exp, target, exp["trials"])
    if binary is None and saved is None:
        return ref
    cases = spice_cases(exp)
    run = spice.simulate(cases, binary) if binary is not None else saved
    require(re.fullmatch(r"ngspice-\d+(?:\.\d+)*\+?", run["version"]) and
            run["deck_sha256"] == hashlib.sha256(spice.deck(cases).encode("ascii")).hexdigest(),
            "unexpected simulator or deck")
    errors = spice.compare(cases, exp["trials"], run["results"])
    value = summary(name, pct, exp, target, run["results"])
    require(value["ok"] == ref["ok"], "ngspice decision differs")
    value["spice"] = {"version": run["version"], "deck_sha256": run["deck_sha256"],
                      "max_abs_error": errors, "results": run["results"]}
    return value


class Server(MCPServer):
    tools = [SPEC]

    def __init__(self, binary=None):
        super().__init__()
        self.handlers = {TOOL: self.probe}
        self.binary, self.pending, self.count = binary, set(BOARDS), 0

    def _initialize(self, params):
        result = super()._initialize(params)
        result["instructions"] = "Use simulate_scale only. Begin with all four 100% trials. No paths or network."
        return result

    def probe(self, args):
        name, pct = arguments(args)
        require(not self.pending or (name in self.pending and pct == 100), "finish all four baselines first")
        require(self.count < BUDGET, "probe budget exhausted")
        self.count += 1
        result = evaluate(args, binary=self.binary)
        self.pending.discard(name)
        return result


def checked_call(args, result):
    expected = evaluate(args, saved=result["spice"])
    require(digest(expected) == digest(result), "unexpected simulation result")
    return expected


def live(binary):
    require(binary.is_file(), "need a trusted ngspice console executable")
    return run_investigation(MODEL, __file__, PROMPT, SCHEMA, SPEC, checked_call, validate, INPUT_SHA,
                             server_args=("--ngspice", str(binary.resolve())))


def exhaustive(board):
    """Independent nodal analysis of every scale, without experiment(), MCP, or the transcript."""
    high, low = sorted(board["divider"]["arms"], key=lambda a: a["net"] == "GND")
    vin = board["input_v"]
    target = FRACTION * vin * low["ohm"] / (high["ohm"] + low["ohm"])
    scores = {}
    for pct in SCALES:
        passed = True
        for a, b in [(0, 0), *product((-1, 1), repeat=2)]:
            u = high["ohm"] * pct/100 * (1 + a * high["tolerance_pct"]/100)
            d = low["ohm"] * pct/100 * (1 + b * low["tolerance_pct"]/100)
            mid = (vin/u) / (1/u + 1/d + 1/LOAD)
            passed &= (mid >= target and (vin-mid)**2/u <= high["power_limit_w"]
                       and mid**2/d <= low["power_limit_w"])
            if a == b == 0:
                current = (vin-mid)/u
        if passed:
            scores[pct] = current
    require(scores and max(scores) == min(scores, key=scores.get), "unexpected scale/current tradeoff")
    return max(scores)


def verify(record, binary=None):
    require(record["reports"] == INPUT_SHA and record["tool"] == TOOL and record["requested_model"] == MODEL
            and record["task_sha256"] == digest([PROMPT, SCHEMA, SPEC]), "public experiment changed")
    validate(record["answer"])
    require(4 <= len(record["calls"]) <= BUDGET, "invalid number of probes")
    tried = set()
    with session(closed_loop=True, ngspice=binary) as client:
        require(client.initialize()["tools"] == [TOOL], "unexpected MCP tools")
        for saved in record["calls"]:
            args = {k: saved[k] for k in ("name", "scale_pct")}
            checked_call(args, saved)
            reply, error = client.call(TOOL, args)
            require(not error, "MCP replay rejected the probe or its ordering")
            if binary is not None:
                checked_call(args, reply)
                exp, _ = setup(*arguments(args))
                spice.compare(spice_cases(exp), saved["spice"]["results"], reply["spice"]["results"])
            else:
                require(digest(reply) == digest(evaluate(args)), "MCP calculation changed")
            require(reply["ok"] == saved["ok"], "decision changed")
            tried.add((args["name"], args["scale_pct"], saved["ok"]))
    for name, board in BOARDS.items():
        chosen = record["answer"][name]
        require(chosen == exhaustive(board), f"wrong scale for {name}")
        require((name, chosen, True) in tried, f"no successful confirmation for {name}")
        if chosen != 100:
            neighbor = SCALES[SCALES.index(chosen)-1]
            require((name, neighbor, False) in tried, f"no adjacent rejection for {name}")
    grid = len(SCALES)*len(BOARDS)
    return {"calls": len(record["calls"]), "unique": len(tried), "grid": grid, "corners": 5*grid}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--serve", action="store_true")
    modes.add_argument("--live", action="store_true", help="use Codex CLI on four fixed public cases, consumes quota")
    parser.add_argument("--ngspice", type=Path, help="trusted console executable for live calls or replay")
    args = parser.parse_args()
    if args.serve:
        for stream in (sys.stdin, sys.stdout):
            stream.reconfigure(encoding="utf-8")
        return Server(args.ngspice).serve()
    if args.live and not args.ngspice:
        parser.error("--live requires --ngspice")
    record = live(args.ngspice) if args.live else json.loads(TRACE.read_bytes())
    result = verify(record, args.ngspice)
    if args.live:
        path = ROOT / "demo/out/closed-loop.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2)+"\n", encoding="utf-8", newline="\n")
    print("OK", "live" if args.live else "replay", result, record["answer"])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Closed-loop investigation failed: {exc}")
