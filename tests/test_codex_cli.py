"""No account, network, model or local CLI is required in CI."""
import json
import os
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired

import pytest

from margin_sentinel import codex_cli as codex
from margin_sentinel.llm import build_adapter
from margin_sentinel.mcp_server import _LLM_ENUM, _scan_common
from scripts.verify_codex import SAVED, TEXT, verify


@pytest.fixture
def fake_cli(monkeypatch, tmp_path):
    exe = tmp_path / ("codex.exe" if os.name == "nt" else "codex")
    exe.touch()
    exe.chmod(0o755)
    monkeypatch.setattr(os, "get_exec_path", lambda: [str(tmp_path)])
    return exe


def test_exec_uses_schema_readonly_and_stdin(fake_cli, monkeypatch, tmp_path):
    text = TEXT.read_text(encoding="utf8")

    def execute(args, *, cwd, input, stderr, stdout, timeout):
        assert args[0] == str(fake_cli) and args[-1] == "-"
        assert args[args.index("--sandbox")+1] == "read-only"
        assert "--ephemeral" in args and "--ignore-user-config" in args
        assert args[args.index("--model")+1] == "sample-model"
        assert timeout == 33 and not (Path(cwd) / ".git").exists()
        assert json.loads((Path(cwd) / "schema.json").read_text()) == codex.SCHEMA
        assert input == codex.prompt_for("C181692", text).encode()
        (Path(cwd) / "reply.json").write_bytes(b'{"voltage_max_v":{"line":10,"value":6},"power_w":null}')
        return CompletedProcess(args, 0, b'{"type":"turn.completed"}\n')

    monkeypatch.setattr(codex.subprocess, "run", execute)
    agent = build_adapter("codex", {}, tmp_path, model="sample-model", timeout_s=33)
    row = agent.extract_ratings("C181692", text, "test")
    assert row.source == "llm-codex" and row.values["voltage_max_v"] == 6
    assert row.source_section["voltage_max_v"] == "6 极限参数"


def test_wrong_voltage_wrong_line_and_abstention(monkeypatch, tmp_path):
    agent = build_adapter("codex", {}, tmp_path)
    text = TEXT.read_text(encoding="utf8")
    for line, value in [(23, 5.5), (23, 6), (10, 5.5), (999, 55)]:
        response = {"voltage_max_v": {"line": line, "value": value}, "power_w": None}
        monkeypatch.setattr(codex, "_run", lambda *_: response)
        with pytest.raises(ValueError, match="source verification"):
            agent.extract_ratings("C181692", text, "test")
    monkeypatch.setattr(codex, "_run", lambda *_: dict.fromkeys(codex.FIELDS))
    assert agent.extract_ratings("C181692", text, "test").values["voltage_max_v"] is None


def test_invalid_reply_cannot_supply_a_limit():
    for bad in (b"{}", b"{", b"x"*4097, b'{"power_w":null,"voltage_max_v":null,"power_w":null}',
                b'{"voltage_max_v":{"line":true,"value":6},"power_w":null}',
                b'{"voltage_max_v":{"line":10,"value":NaN},"power_w":null}'):
        with pytest.raises(RuntimeError):
            codex._parse(bad)


def test_no_implicit_exec_via_mcp_or_http_options(tmp_path):
    assert "codex" not in _LLM_ENUM
    with pytest.raises(ValueError):
        _scan_common({"llm": "CoDeX"})
    for incompatible in ({"api_key_env": "ALT"}, {"base_url": "http://example.invalid"},
                         {"model": "--bad"}, {"responses_path": tmp_path}):
        with pytest.raises(ValueError):
            build_adapter("codex", {}, tmp_path, **incompatible)


def test_cli_errors_are_sanitized(fake_cli, monkeypatch):
    for event in (b'{"type":"turn.failed"}', b'{"type":"item.completed","item":{"type":"command_execution"}}',
                  b"not JSON", b"", None):
        def execute(args, **kwargs):
            if event is None:
                raise TimeoutExpired(args, 1, stderr=b"private")
            (Path(kwargs["cwd"]) / "reply.json").write_text('{"voltage_max_v":null,"power_w":null}')
            return CompletedProcess(args, 0, event, b"private")

        monkeypatch.setattr(codex.subprocess, "run", execute)
        with pytest.raises(RuntimeError) as error:
            codex._run("private", None, 1)
        assert "private" not in str(error.value)


def test_saved_response_replays_without_codex(tmp_path, monkeypatch):
    monkeypatch.setattr(codex, "_run", lambda *_: pytest.fail("unexpected Codex call"))
    saved = json.loads(SAVED.read_text(encoding="utf8"))
    verify(saved, tmp_path)
    with pytest.raises(ValueError, match="mismatch"):
        verify({**saved, "prompt_sha256": "0"*64}, tmp_path)
