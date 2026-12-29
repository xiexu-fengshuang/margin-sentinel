"""Exercise the Responses wire format with a local substitute for urlopen."""
import io
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from margin_sentinel.openai_responses import OpenAIResponsesAdapter
from margin_sentinel.pipeline import scan_netlist


def message(*parts, **extra):
    return {"type": "message", "role": "assistant", "status": "completed",
            "content": list(parts), **extra}


def text(value):
    return {"type": "output_text", "text": value}


@pytest.fixture
def wire(monkeypatch):
    calls = []
    replies = []

    def receive(request, timeout):
        calls.append((request, timeout))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(urllib.request, "urlopen", receive)
    monkeypatch.setenv("TEST_RESPONSES_KEY", "test-responses-only")
    return calls, replies


def test_extract_and_rewrite_via_responses(wire, tmp_path):
    calls, replies = wire
    payload = {"voltage_max_v": 6, "current_rating_a": None, "power_w": None,
               "source_section": {"voltage_max_v": "6 极限参数"},
               "limit_class": {"voltage_max_v": "absolute_max"}, "evidence": "VIN 6 V"}
    raw = json.dumps(payload)
    reply = {"status": "completed", "output": [
        {"type": "reasoning", "summary": [text("ignore this")]},
        message(text("Checking..."), phase="commentary"),
        message(text(raw[:24]), text(raw[24:]), phase="final_answer"),
    ]}
    replies.extend([
        reply,
        {"status": "completed", "output": [message(text("  核对输入电压。  "))]},
    ])
    adapter = OpenAIResponsesAdapter(
        {"openai_model": "old", "user_agent": "local-test"},
        tmp_path, model="example-model", base_url="https://mock.invalid/v1/",
        api_key_env="TEST_RESPONSES_KEY", timeout_s=12, max_tokens=2048,
    )
    assert (adapter.mode, adapter.vendor, adapter.protocol) == ("openai-responses", "openai", "openai_responses")
    result = adapter.extract_ratings("C181692", "极限参数 VIN 6 V", "datasheet:C181692")
    assert result.values["voltage_max_v"] == 6
    assert result.source_section == payload["source_section"]
    assert result.limit_class == payload["limit_class"]
    assert result.source == "llm-openai"
    rewrite = adapter.rewrite_suggestion({"designator": "U1"})
    assert rewrite.evidence == "核对输入电压。"
    assert len(calls) == 2
    for (request, timeout), marker in zip(calls, ("极限参数 VIN 6 V", "U1")):
        assert timeout == 12
        assert request.get_method() == "POST"
        assert request.full_url == "https://mock.invalid/v1/responses"
        assert request.get_header("Authorization") == "Bearer test-responses-only"
        assert request.get_header("User-agent") == "local-test"
        body = json.loads(request.data)
        assert marker in body.pop("input")
        assert body == {"model": "example-model", "max_output_tokens": 2048, "store": False}
    # Run the same fake reply through the real rule engine without editing its evidence gate.
    replies.append(reply)
    study = Path(__file__).resolve().parents[1] / "examples" / "study"
    report = scan_netlist(
        study / "bus.enet", config_path=study / "config.json", out_dir=tmp_path / "reports",
        llm_mode="openai-responses", llm_model="example-model",
        llm_api_key_env="TEST_RESPONSES_KEY", llm_base_url="https://mock.invalid/v1",
    )["report"]
    assert report["llm"]["protocol"] == "openai_responses"
    extraction, = report["llm"]["extractions"]
    assert extraction["source_lines"] == {"voltage_max_v": 10}
    assert extraction["applied"] == ["voltage"]
    assert "test-responses-only" not in json.dumps(report)


def test_requires_explicit_responses_model_and_key(wire, tmp_path, monkeypatch):
    calls, _ = wire
    for cfg in ({}, {"model": "legacy"}, {"openai_model": " "}):
        with pytest.raises(ValueError, match="llm.openai_model"):
            OpenAIResponsesAdapter(cfg, tmp_path)
    monkeypatch.delenv("MARGIN_LLM_API_KEY", raising=False)
    adapter = OpenAIResponsesAdapter({"openai_model": "example-model"}, tmp_path)
    assert adapter.endpoint == "https://api.openai.com/v1/responses"
    with pytest.raises(RuntimeError, match="MARGIN_LLM_API_KEY"):
        adapter.rewrite_suggestion({})
    assert not calls


def test_refusal_or_partial_text_cannot_become_a_rating(wire, tmp_path):
    calls, replies = wire
    adapter = OpenAIResponsesAdapter({"openai_model": "example-model", "openai_api_key_env": "TEST_RESPONSES_KEY"},
                                     tmp_path)
    valid = text('{"voltage_max_v": 6}')
    for response in (
        {"status": "failed", "output": [message(valid)]},
        {"status": "incomplete", "output": [message(valid)],
         "incomplete_details": {"reason": "max_output_tokens"}},
        {"status": "completed", "error": {"message": "private"}, "output": [message(valid)]},
        {"status": "completed", "output": [message(valid, status="incomplete")]},
        {"status": "completed", "output": [{"type": "reasoning", "status": "incomplete"}, message(valid)]},
        {"status": "completed", "output": [message(valid, {"type": "refusal", "refusal": "private"})]},
        {"status": "completed", "output": [message(valid), message(valid)]},
        {"status": "completed", "output": [message(valid, role="user")]},
        {"status": "completed", "output": [message(valid, phase="commentary")]},
        {"status": "completed", "output": [message(text(42))]},
        {"status": "completed", "output": [{"type": "function_call"}, message(valid)]},
        {"status": "completed", "output": [message(text("   "))]},
        {"status": "completed", "output_text": "private"},
        [],
    ):
        replies.append(response)
        with pytest.raises(RuntimeError, match="OpenAI Responses") as exc:
            adapter.extract_ratings("C181692", "example", "datasheet:C181692")
        assert "private" not in str(exc.value)
    assert calls and not replies


def test_responses_http_errors_redact_api_tokens(wire, tmp_path):
    _, replies = wire
    adapter = OpenAIResponsesAdapter({}, tmp_path, model="example-model", api_key_env="TEST_RESPONSES_KEY")
    replies.append(urllib.error.HTTPError(adapter.endpoint, 401, "unauthorized", {},
                                         io.BytesIO(b'{"token":"secret-token-123"}')))
    with pytest.raises(RuntimeError, match="HTTP 401") as exc:
        adapter.rewrite_suggestion({})
    assert "secret-token-123" not in str(exc.value)
