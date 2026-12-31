"""Minimal synchronous client for the local MarginSentinel stdio demo."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from tempfile import TemporaryFile
from threading import Thread


ROOT = Path(__file__).resolve().parents[1]
VERSION = "2025-06-18"


class Client:
    """Allow one call in flight. Keep stderr and protocol frames separate."""

    def __init__(self, proc):
        self.proc = proc
        self.seq = 0
        self.lines = Queue()
        self.reader = Thread(target=self._read, name="review-stdio", daemon=True)
        self.reader.start()

    def _read(self):
        try:
            for line in self.proc.stdout:
                if line.strip():
                    self.lines.put(line)
        finally:
            self.lines.put(None)

    def request(self, method, params, *, notify=False):
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            self.seq += 1
            body["id"] = self.seq
        self.proc.stdin.write(json.dumps(body, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        if notify:
            return None
        try:
            line = self.lines.get(timeout=45)
        except Empty as exc:
            raise RuntimeError(f"no stdio response for {method}") from exc
        if not line:
            raise RuntimeError(f"server closed before replying to {method}")
        frame = json.loads(line)
        if frame.get("jsonrpc") != "2.0" or frame.get("id") != self.seq or "result" not in frame:
            raise RuntimeError(f"invalid JSON-RPC reply for {method}: {frame.get('error')}")
        return frame["result"]

    def initialize(self):
        init = self.request("initialize", {"protocolVersion": VERSION,
                                            "clientInfo": {"name": "margin-review-demo", "version": "1"},
                                            "capabilities": {}})
        self.request("notifications/initialized", {}, notify=True)
        names = [t["name"] for t in self.request("tools/list", {})["tools"]]
        return {"protocol": init["protocolVersion"], "server": init["serverInfo"], "tools": names}

    def call(self, tool, arguments):
        frame = self.request("tools/call", {"name": tool, "arguments": arguments})
        item, = frame["content"]
        if item["type"] != "text":
            raise ValueError("expected a JSON text result")
        return json.loads(item["text"]), frame.get("isError", False)


@contextmanager
def session(*, options_demo=False, divider_demo=False, closed_loop=False, ngspice=None):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("MARGIN_", "PYTHON"))
           and not k.upper().endswith(("_API_KEY", "_TOKEN", "_PROXY"))}
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONNOUSERSITE="1")
    server = ["scripts/codex_trial.py", "--serve"] if options_demo else ["-m", "margin_sentinel.mcp_server"]
    if divider_demo:
        server = ["scripts/divider_agent.py", "--serve"]
    if closed_loop:
        server = ["scripts/closed_loop.py", "--serve"]
        if ngspice is not None:
            server.extend(["--ngspice", str(Path(ngspice).resolve())])
    with TemporaryFile() as err, subprocess.Popen(
        [sys.executable, "-u", "-S", *server], cwd=ROOT,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, env=env,
        text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as proc:
        client = Client(proc)
        try:
            yield client
        finally:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
            try:
                code = proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=8)
                raise RuntimeError("local MCP server did not stop after EOF")
            finally:
                client.reader.join(timeout=2)
        if code:
            err.seek(0)
            raise RuntimeError(f"MCP exited {code}: {err.read(600).decode('utf-8', errors='replace')}")
