"""No model, login or network needed to check the recorded investigation."""
import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from scripts import codex_trial as demo


def saved():
    return json.loads(demo.TRACE.read_bytes())


def test_recorded_decisions_match_all_subsets():
    assert demo.verify(saved()) == {"calls": 6, "objectives": 4, "combinations": 16}


def test_study_tool_rejects_non_public_inputs_and_unrelated_tools():
    server = demo.TrialServer()

    def call(name, args):
        return server.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                              "params": {"name": name, "arguments": args}})

    assert "error" in call("margin_sentinel_scan_project", {})
    for args in ({"case": "bus", "refs": [], "out": "other"},
                 {"case": "bus", "refs": ["R1", "R1"]}, {"case": "private", "refs": []}):
        assert call(demo.TOOL, args)["result"]["isError"]


def test_replay_detects_wrong_result_and_nonminimal_solution():
    data = saved()
    data["calls"][0]["result"]["counts"]["pass"] += 1
    with pytest.raises(ValueError, match="replay"):
        demo.verify(data)
    data = saved()
    data["answer"]["bus"]["clear"] = data["answer"]["bus"]["pass"]
    with pytest.raises(ValueError, match="not minimal"):
        demo.verify(data)
    data["answer"]["bus"]["clear"] = ["D1"]
    with pytest.raises(ValueError, match="untested"):
        demo.verify(data)


def test_cli_tool_events_must_be_completed_and_match_recalculated_results(monkeypatch):
    sample = saved()
    events = [{"type": "item.completed", "item": {"type": "tool_call", "tool": "exec", "id": "1"}}]
    for call in sample["calls"]:
        item = {"type": "mcp_tool_call", "server": "margin", "tool": demo.TOOL, "status": "completed",
                "arguments": call["arguments"], "result": {"content": [{"text": json.dumps(call["result"])}]}}
        events.append({"type": "item.completed", "item": item})
    events.append({"type": "turn.completed"})

    def run(cmd, *, cwd, **opts):
        assert opts["input"] == demo.PROMPT.encode()
        assert "mcp_servers.margin.required=true" in cmd
        (Path(cwd)/"reply.json").write_text(json.dumps(sample["answer"]))
        return CompletedProcess(cmd, 0, "\n".join(map(json.dumps, events)).encode())

    monkeypatch.setattr(demo, "exec_args", lambda model: ["fake"])
    monkeypatch.setattr(demo.subprocess, "run", run)
    assert demo.run_live("test")["calls"] == sample["calls"]
    events.pop()
    with pytest.raises(ValueError, match="completion"):
        demo.run_live("test")
    events[1]["item"]["server"] = "other"
    with pytest.raises(ValueError, match="unexpected tool"):
        demo.run_live("test")
