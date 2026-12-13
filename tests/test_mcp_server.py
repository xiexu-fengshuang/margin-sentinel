from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from margin_sentinel import __version__
from margin_sentinel.llm import VENDOR_REGISTRY
from margin_sentinel.mcp_server import (
    SUPPORTED_PROTOCOL_VERSIONS,
    TOOLS,
    MCPServer,
    main as mcp_main,
)

ROOT = Path(__file__).resolve().parent.parent
OFFLINE = ROOT / "examples" / "offline"


def _run(messages: list[dict | str]) -> list[dict]:
    lines = [message if isinstance(message, str) else json.dumps(message) for message in messages]
    stdout = io.StringIO()
    MCPServer(stdin=io.StringIO("\n".join(lines) + "\n"), stdout=stdout).serve()
    return [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]


def _request(method: str, message_id: int, params: dict | None = None) -> dict:
    payload: dict = {"jsonrpc": "2.0", "id": message_id, "method": method}
    if params is not None:
        payload["params"] = params
    return payload


def _call(name: str, arguments: dict) -> dict:
    return _request("tools/call", 1, {"name": name, "arguments": arguments})


def _tool_payload(response: dict) -> dict:
    assert response["result"]["isError"] is False
    return json.loads(response["result"]["content"][0]["text"])


# -- handshake --------------------------------------------------------------


def test_initialize_reports_protocol_and_server_info():
    (response,) = _run([_request("initialize", 1, {"protocolVersion": "2025-06-18", "capabilities": {}})])
    result = response["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["capabilities"]["tools"] == {"listChanged": False}
    assert result["serverInfo"] == {"name": "margin-sentinel", "version": __version__}
    assert "unknown" in result["instructions"]


def test_initialize_falls_back_to_a_supported_protocol_version():
    (response,) = _run([_request("initialize", 1, {"protocolVersion": "1999-01-01"})])
    assert response["result"]["protocolVersion"] == SUPPORTED_PROTOCOL_VERSIONS[0]


def test_notifications_get_no_response():
    responses = _run(
        [
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            _request("ping", 2),
        ]
    )
    assert [response["id"] for response in responses] == [2]


def test_unknown_method_is_a_protocol_error():
    (response,) = _run([_request("resources/list", 7)])
    assert response["error"]["code"] == -32601
    assert response["id"] == 7


def test_invalid_json_does_not_stop_the_server():
    responses = _run(["{not json", _request("ping", 3)])
    assert responses[0]["error"]["code"] == -32700
    assert responses[1]["result"] == {}


def test_batch_requests_return_a_batch():
    (response,) = _run([[_request("ping", 1), _request("ping", 2)]])
    assert [item["id"] for item in response] == [1, 2]


# -- tools/list -------------------------------------------------------------


def test_tools_list_exposes_five_tools_with_schemas():
    (response,) = _run([_request("tools/list", 1)])
    tools = response["result"]["tools"]
    assert [tool["name"] for tool in tools] == [tool["name"] for tool in TOOLS]
    assert {tool["name"] for tool in tools} == {
        "margin_sentinel_scan_netlist",
        "margin_sentinel_scan_project",
        "margin_sentinel_doctor",
        "margin_sentinel_locate",
        "margin_sentinel_list_vendors",
    }
    for tool in tools:
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"
        assert tool["inputSchema"]["additionalProperties"] is False


def test_list_tools_cli_prints_the_same_definitions(capsys):
    assert mcp_main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert [tool["name"] for tool in payload["tools"]] == [tool["name"] for tool in TOOLS]


# -- tools/call -------------------------------------------------------------


def test_scan_netlist_tool_reviews_the_offline_example(tmp_path):
    (response,) = _run(
        [
            _call(
                "margin_sentinel_scan_netlist",
                {
                    "netlist": str(OFFLINE / "demo.enet"),
                    "bom": str(OFFLINE / "demo_bom.csv"),
                    "out_dir": str(tmp_path),
                    "report_name": "mcp-offline",
                },
            )
        ]
    )
    payload = _tool_payload(response)
    assert payload["ok"] is True
    assert payload["verdict"] == "fail"
    assert payload["summary"]["total"] == 8
    assert payload["summary"]["by_severity"]["violation"] == 2
    assert payload["findings"]
    assert "markdown" not in payload
    assert Path(payload["json"]).exists()
    assert Path(payload["markdown_path"]).exists()


def test_scan_netlist_tool_can_omit_findings_and_include_markdown(tmp_path):
    (response,) = _run(
        [
            _call(
                "margin_sentinel_scan_netlist",
                {
                    "netlist": str(OFFLINE / "demo.enet"),
                    "out_dir": str(tmp_path),
                    "include_findings": False,
                    "include_markdown": True,
                },
            )
        ]
    )
    payload = _tool_payload(response)
    assert "findings" not in payload
    assert payload["markdown"].startswith("# 裕量哨兵审查报告")


def test_scan_netlist_tool_accepts_rail_overrides(tmp_path):
    (response,) = _run(
        [
            _call(
                "margin_sentinel_scan_netlist",
                {
                    "netlist": str(OFFLINE / "demo.enet"),
                    "bom": str(OFFLINE / "demo_bom.csv"),
                    "out_dir": str(tmp_path),
                    "rails": {"VIN_40V": 52},
                    "include_findings": False,
                },
            )
        ]
    )
    payload = _tool_payload(response)
    assert payload["summary"]["by_severity"]["violation"] >= 3


def test_scan_netlist_tool_reports_a_missing_file_as_tool_error(tmp_path):
    (response,) = _run(
        [_call("margin_sentinel_scan_netlist", {"netlist": str(tmp_path / "nope.enet")})]
    )
    assert response["result"]["isError"] is True
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload["ok"] is False
    assert "netlist file not found" in payload["error"]


def test_missing_required_argument_is_a_tool_error_the_model_can_fix():
    (response,) = _run([_call("margin_sentinel_scan_netlist", {})])
    assert response["result"]["isError"] is True
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload["ok"] is False
    assert "netlist" in payload["error"]


def test_unknown_tool_is_invalid_params_and_unknown_argument_is_a_tool_error():
    (unknown_tool,) = _run([_call("margin_sentinel_nope", {})])
    assert unknown_tool["error"]["code"] == -32602
    (unknown_arg,) = _run([_call("margin_sentinel_list_vendors", {"nope": 1})])
    assert unknown_arg["result"]["isError"] is True
    assert "nope" in json.loads(unknown_arg["result"]["content"][0]["text"])["error"]


def test_rails_must_be_finite_numbers(tmp_path):
    (response,) = _run(
        [
            _call(
                "margin_sentinel_scan_netlist",
                {"netlist": str(OFFLINE / "demo.enet"), "out_dir": str(tmp_path), "rails": {"VCC": "5"}},
            )
        ]
    )
    assert response["result"]["isError"] is True
    assert "必须是数字" in json.loads(response["result"]["content"][0]["text"])["error"]


def test_doctor_tool_returns_a_structured_failure_without_the_editor(monkeypatch):
    import shutil

    monkeypatch.delenv("MARGIN_EDA_BINARY", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    (response,) = _run([_call("margin_sentinel_doctor", {})])
    payload = _tool_payload(response)
    assert payload["ok"] is False
    assert payload["binary"] == "lceda-pro"
    assert "not found" in payload["error"]


def test_list_vendors_tool_matches_the_registry():
    (response,) = _run([_call("margin_sentinel_list_vendors", {})])
    payload = _tool_payload(response)
    assert payload["count"] == len(VENDOR_REGISTRY)
    (filtered,) = _run([_call("margin_sentinel_list_vendors", {"protocol": "cohere"})])
    assert _tool_payload(filtered)["vendors"][0]["name"] == "cohere"


# -- stdio transport --------------------------------------------------------


def test_stdio_transport_serves_a_full_session(tmp_path):
    messages = [
        _request("initialize", 1, {"protocolVersion": "2024-11-05", "capabilities": {}}),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        _request("tools/list", 2),
        _request(
            "tools/call",
            3,
            {
                "name": "margin_sentinel_scan_netlist",
                "arguments": {
                    "netlist": str(OFFLINE / "demo.enet"),
                    "bom": str(OFFLINE / "demo_bom.csv"),
                    "out_dir": str(tmp_path),
                    "include_findings": False,
                },
            },
        ),
    ]
    stdin = "\n".join(json.dumps(message, ensure_ascii=False) for message in messages) + "\n"
    proc = subprocess.run(
        [sys.executable, "-m", "margin_sentinel.mcp_server"],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    responses = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    assert [response["id"] for response in responses] == [1, 2, 3]
    assert responses[0]["result"]["protocolVersion"] == "2024-11-05"
    assert len(responses[1]["result"]["tools"]) == len(TOOLS)
    payload = json.loads(responses[2]["result"]["content"][0]["text"])
    assert payload["summary"]["total"] == 8
