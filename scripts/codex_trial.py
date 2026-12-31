"""Run an opt-in Codex MCP investigation or replay its exact calls without a model."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.codex_cli import exec_args
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.options import Experiment
from margin_sentinel.review import digest
from scripts.mcp_client import session

TRACE = ROOT / "docs/codex-trial.json"
# Only these two public synthetic reports are allowed, even when launched elsewhere.
CASES = {"bus": "1d2fb7ddc7c0d9463c1058f16387f9ce6583b4a9fca4ca9826a01d6c552e496a",
         "corners": "b7abeec98552e59b51a98eab355e50b16ab650c9d8d846a164a10a6fa1e34074"}
PARTS = ["C1", "D1", "R1"]
TOOL = "try_ratings"
REFS = {"type": "array", "items": {"type": "string", "enum": PARTS}}
GOALS = ["clear", "pass"]
DECISION = {"type": "object", "required": GOALS, "additionalProperties": False,
            "properties": dict.fromkeys(GOALS, REFS)}
SCHEMA = {"type": "object", "required": list(CASES), "additionalProperties": False,
          "properties": dict.fromkeys(CASES, DECISION)}
SPEC = {"name": TOOL, "description": (
    "Independently re-evaluate one subset of rating changes on one public DC study. "
    "Use refs=[] for the unchanged design. All conditions are evaluated together. "
    "Only the named components change. Results show every non-passing check."),
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["case", "refs"],
                    "properties": {"case": {"type": "string", "enum": list(CASES)}, "refs": REFS}}}
PROMPT = (
    "You are reviewing two independent public synthetic EDA studies, bus and corners. "
    "The only available rating changes are C1 to 80 V, R1 to 500 mW, and D1 to 80 V. "
    "Use only the try_ratings MCP tool. Decide which tests to run, in at most 8 calls total. "
    "Find the fewest changed components for each goal separately in each study: "
    "clear = no violations, critical allowed; pass = all checks pass. "
    "Both goals require zero unresolved checks in all conditions. "
    "Test each baseline and each reported solution on its own study. "
    "Return just the designators for each goal, without narrative."
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


@lru_cache(maxsize=2)
def experiment(case):
    exp = Experiment(ROOT / f"demo/{case}.study.html")
    require(exp.sha == CASES[case] and exp.refs == PARTS, "public study differs from the approved snapshot")
    return exp


def trial(args):
    case = args.get("case")
    require(set(args) == {"case", "refs"} and isinstance(case, str) and case in CASES, "invalid study")
    exp = experiment(case)
    value = exp.trial(args["refs"])
    return {"case": case, "conditions": len(exp.conditions), "refs": value["refs"], "counts": value["counts"],
            "unresolved": value["unresolved"],
            "remaining": [r for r in value["rows"] if r["severity"] != "pass" or r["unknown_in"]]}


class TrialServer(MCPServer):
    """An isolated, read-only surface. No path, endpoint, configuration or file parameters."""
    tools = [SPEC]
    handlers = {TOOL: trial}

    def _initialize(self, params):
        response = super()._initialize(params)
        response["instructions"] = "Use try_ratings on the two fixed studies. No file paths or network calls."
        return response


def call_record(args, result):
    expected = trial(args)
    require(digest(expected) == digest(result), "unexpected tool result")
    return {"arguments": args, "result": expected}


def valid_answer(answer):
    require(isinstance(answer, dict) and answer.keys() == CASES.keys(), "incomplete answer")
    for case, goals in answer.items():
        require(isinstance(goals, dict) and set(goals) == set(GOALS), "missing goal")
        for selected in goals.values():
            require(isinstance(selected, list) and all(ref in PARTS for ref in selected)
                    and len(set(selected)) == len(selected), "invalid component selection")


def run_live(model):
    for case in CASES:
        experiment(case)
    return run_investigation(model, __file__, PROMPT, SCHEMA, SPEC, call_record, valid_answer, CASES)


def run_investigation(model, script, prompt, schema, spec, record_call, validate_answer, reports, *, server_args=()):
    """Run one dedicated MCP server. Verify every completed event against local calculations."""
    tool = spec["name"]
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", model), "invalid model identifier")
    with TemporaryDirectory(prefix="margin-trial-") as temp:
        folder = Path(temp)
        (folder/"schema.json").write_text(json.dumps(schema), encoding="utf-8")
        cmd = exec_args(model)
        config = {"command": sys.executable, "args": ["-u", "-S", str(Path(script).resolve()), "--serve", *server_args],
                  "required": True, "enabled_tools": [tool]}
        for name, value in config.items():
            cmd.extend(["-c", f"mcp_servers.margin.{name}=" + json.dumps(value, ensure_ascii=False)])
        proc = subprocess.run([*cmd, "-"], input=prompt.encode(), cwd=temp, capture_output=True, timeout=180)
        require(not proc.returncode, "Codex exec failed. Check model access, MCP settings and CLI version")
        calls, completed = [], False
        for line in proc.stdout.splitlines():
            event = json.loads(line)
            kind = event["type"]
            require(kind != "turn.failed", "Codex did not finish")
            if kind == "turn.completed":
                completed = True
            if not kind.startswith("item."):
                continue
            item = event["item"]
            if item["type"] in ("agent_message", "reasoning"):
                continue
            # This CLI also emits generic exec wrapper events for tool discovery and
            # dispatch. They carry no result or arguments and never count as trials.
            if (item["type"] == "tool_call" and item.get("tool") == "exec"
                    and set(item) <= {"id", "type", "tool"}):
                continue
            require(item["type"] == "mcp_tool_call" and item["server"] == "margin" and item["tool"] == tool,
                    "unexpected tool call")
            if kind == "item.completed":
                require(item["status"] == "completed" and not item.get("error"), "MCP call failed")
                content, = item["result"]["content"]
                calls.append(record_call(item["arguments"], json.loads(content["text"])))
        require(completed and calls, "missing completion or tool results")
        answer = json.loads((folder/"reply.json").read_bytes())
        validate_answer(answer)
        return {"requested_model": model, "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "reports": reports, "task_sha256": digest([prompt, schema, spec]),
                "tool": tool, "calls": calls, "answer": answer}


def verify(record):
    require(record["reports"] == CASES and record["task_sha256"] == digest([PROMPT, SCHEMA, SPEC])
            and record["tool"] == TOOL, "trial inputs changed")
    require(1 <= len(record["calls"]) <= 8, "expected 1–8 tool calls")
    valid_answer(record["answer"])
    tested = set()
    with session(options_demo=True) as client:
        require(client.initialize()["tools"] == [TOOL], "unexpected MCP tools")
        for saved in record["calls"]:
            args = saved["arguments"]
            reply, error = client.call(TOOL, args)
            require(not error and digest(reply) == digest(saved["result"]), "MCP replay differs")
            tested.add((args["case"], tuple(sorted(args["refs"]))))
    for case in CASES:
        require((case, ()) in tested, "baseline was not checked")
        data = experiment(case).compare()
        for goal in GOALS:
            selected = sorted(record["answer"][case][goal])
            require((case, tuple(selected)) in tested, f"untested selection: {case}/{goal}")
            winners = [data["choices"][i]["refs"] for i in data["winners"][goal]]
            require(selected in winners, f"selection is not minimal or infeasible: {case}/{goal}")
    return {"calls": len(record["calls"]), "objectives": 4, "combinations": 16}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--serve", action="store_true", help="serve the single read-only MCP trial tool on stdio")
    modes.add_argument("--live", action="store_true", help="call Codex CLI with public study data, consumes quota")
    parser.add_argument("--model", help="model requested for --live")
    args = parser.parse_args()
    if args.model and not args.live:
        parser.error("--model requires --live")
    if args.serve:
        for stream in (sys.stdin, sys.stdout):
            stream.reconfigure(encoding="utf-8")
        return TrialServer().serve()
    if args.live:
        record = run_live(args.model or "gpt-6.2-sol")
        path = ROOT / "demo/out/codex-trial.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")
    else:
        record = json.loads(TRACE.read_bytes())
    result = verify(record)
    print("OK", "live" if args.live else "offline replay", result, record["answer"])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.TimeoutExpired:
        sys.exit("Trial timed out after 180 seconds")
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        sys.exit(f"Trial failed: {exc}")
