"""A bounded MCP load-selection task. Default mode verifies a saved trace offline."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.review import digest
from scripts.codex_trial import require, run_investigation
from scripts.divider_cases import bracket, inputs, INPUT_SHA, LOADS, FRACTION, sweep, verdict
from scripts.mcp_client import session

TRACE = ROOT / "docs/divider-agent.json"
BOARDS = inputs()
TOOL = "probe_load"
BUDGET = 18
RESISTANCE = {"type": "integer", "enum": LOADS}
SCHEMA = {"type": "object", "required": list(BOARDS), "additionalProperties": False,
          "properties": dict.fromkeys(BOARDS, RESISTANCE)}
SPEC = {"name": TOOL, "description": (
    "Evaluate a shunt from the divider midpoint to ground on one public board example. "
    "Returns minimum voltage over nominal and four resistor corners, target voltage, and ok."),
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["name", "load_ohm"],
                    "properties": {"name": {"type": "string", "enum": list(BOARDS)},
                                   "load_ohm": RESISTANCE}}}
PROMPT = (
    "For each of these independent public design examples " + json.dumps(list(BOARDS)) +
    " find the smallest shunt resistance that passes. Allowed ohms in increasing order: " +
    json.dumps(LOADS) + ". A larger resistance can only improve the result. The demonstration "
    f"requires at least {FRACTION:.0%} of unloaded nominal voltage at every resistor corner. "
    f"Choose your own probes. Use only probe_load, at most {BUDGET} calls total for all four examples. "
    "For each example, you must actually probe the winning resistance and the immediately smaller "
    "failing entry, if any. Trust the unrounded ok flag. Return the four winning resistances in ohms."
)


def probe(args):
    require(isinstance(args, dict) and set(args) == {"name", "load_ohm"}, "unexpected parameters")
    name, load = args["name"], args["load_ohm"]
    require(type(name) is str and name in BOARDS and type(load) is int and load in LOADS,
            "expected a published example and one allowed integer resistance")
    trials = sweep(BOARDS[name], [load])["trials"]
    return verdict(name, trials, load)


class Server(MCPServer):
    tools = [SPEC]
    handlers = {TOOL: probe}

    def _initialize(self, params):
        result = super()._initialize(params)
        result["instructions"] = "Only probe_load on four fixed examples. No file or network parameters."
        return result


def checked_call(args, result):
    expected = probe(args)
    require(digest(expected) == digest(result), "MCP result differs from local calculation")
    return expected


def validate(answer):
    require(type(answer) is dict and answer.keys() == BOARDS.keys() and
            all(type(v) is int and v in LOADS for v in answer.values()), "invalid load selection")


def verify(record):
    require(record["reports"] == INPUT_SHA and record["tool"] == TOOL and
            record["task_sha256"] == digest([PROMPT, SCHEMA, SPEC]), "public task changed")
    validate(record["answer"])
    require(1 <= len(record["calls"]) <= BUDGET, "invalid number of probes")
    tried = set()
    with session(divider_demo=True) as client:
        require(client.initialize()["tools"] == [TOOL], "unexpected MCP tools")
        for saved in record["calls"]:
            args = {k: saved[k] for k in ("name", "load_ohm")}
            result, error = client.call(TOOL, args)
            require(not error and digest(result) == digest(saved), "MCP replay differs")
            tried.add((saved["name"], saved["load_ohm"], saved["ok"]))
    for name, board in BOARDS.items():
        limits = bracket(name, sweep(board, LOADS)["trials"])
        chosen = record["answer"][name]
        require(chosen == limits["minimum_ohm"], f"nonminimal or failing selection for {name}")
        require((name, chosen, True) in tried and (name, limits["rejected_ohm"], False) in tried,
                f"missing boundary probes for {name}")
    return {"calls": len(record["calls"]), "unique": len(tried), "grid": len(BOARDS)*len(LOADS)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--serve", action="store_true")
    modes.add_argument("--live", action="store_true", help="run Codex CLI on fixed public data, consumes quota")
    parser.add_argument("--model")
    args = parser.parse_args()
    if args.model and not args.live:
        parser.error("--model requires --live")
    if args.serve:
        for stream in (sys.stdin, sys.stdout):
            stream.reconfigure(encoding="utf-8")
        return Server().serve()
    if args.live:
        record = run_investigation(args.model or "gpt-6.2-sol", __file__, PROMPT, SCHEMA, SPEC,
                                   checked_call, validate, INPUT_SHA)
        path = ROOT / "demo/out/divider-agent.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2)+"\n", encoding="utf-8", newline="\n")
    else:
        record = json.loads(TRACE.read_bytes())
    print("OK", "live" if args.live else "offline replay", verify(record), record["answer"])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Load investigation failed: {exc}")
