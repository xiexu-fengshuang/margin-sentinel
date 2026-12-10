#!/usr/bin/env python3
"""Drive the MCP stdio server once and print what it answered.

The video uses this to show the MCP path end to end: the handshake, the tool
list and one real offline review. Every line is read from the server's JSON-RPC
responses; nothing is typed by hand.

Usage:
    python demo/show_mcp.py [--out demo/out/mcp]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _send(proc: subprocess.Popen, message: dict) -> None:
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
    proc.stdin.flush()


def _recv(proc: subprocess.Popen, message_id: int) -> dict:
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        response = json.loads(line)
        if response.get("id") == message_id:
            if "error" in response:
                raise RuntimeError(f"JSON-RPC error {response['error']['code']}: {response['error']['message']}")
            return response["result"]
    raise RuntimeError(f"no response for request {message_id}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one MCP session and print the answers.")
    parser.add_argument("--netlist", default="examples/offline/demo.enet")
    parser.add_argument("--bom", default="examples/offline/demo_bom.csv")
    parser.add_argument("--out", default="demo/out/mcp")
    args = parser.parse_args(argv)

    # The answers contain Chinese; a Windows console code page would mangle or
    # reject them when stdout is redirected (CI, pipes).
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "margin_sentinel.mcp_server"],
        cwd=ROOT,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        _send(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                     "params": {"protocolVersion": "2025-06-18", "capabilities": {}}})
        init = _recv(proc, 1)
        _send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})

        _send(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = _recv(proc, 2)["tools"]

        _send(proc, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "margin_sentinel_scan_netlist",
            "arguments": {
                "netlist": args.netlist,
                "bom": args.bom,
                "out_dir": args.out,
                "report_name": "mcp-offline",
                "include_findings": False,
            },
        }})
        call = _recv(proc, 3)
    finally:
        if proc.stdin is not None:
            proc.stdin.close()
        stderr = proc.stderr.read() if proc.stderr is not None else ""
        code = proc.wait(timeout=60)

    if code != 0:
        print(f"error: server exited with {code}: {stderr.strip()[-300:]}", file=sys.stderr)
        return 2
    if call.get("isError"):
        print(f"error: tool reported {call['content'][0]['text']}", file=sys.stderr)
        return 2

    payload = json.loads(call["content"][0]["text"])
    severity = payload["summary"]["by_severity"]
    server = init["serverInfo"]
    report_path = Path(payload["json"])
    try:
        shown_path = report_path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        shown_path = report_path.as_posix()
    print(f"initialize    -> 协议 {init['protocolVersion']} · {server['name']} {server['version']}")
    print(f"tools/list    -> {len(tools)} 个工具：{'、'.join(tool['name'] for tool in tools)}")
    print(
        f"tools/call    -> verdict={payload['verdict']} · 共 {payload['summary']['total']} 项"
        f" · 违规 {severity['violation']} · 临界 {severity['critical']}"
        f" · 通过 {severity['pass']} · 待确认 {severity['unknown']}"
    )
    print(f"报告          -> {shown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
