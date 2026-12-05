from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from margin_sentinel.llm import (
    AnthropicAdapter,
    GoogleAdapter,
    OpenAICompatAdapter,
    build_adapter,
)


class _MockHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - stdlib handler name
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        self.server.calls.append(  # type: ignore[attr-defined]
            {"path": self.path, "headers": dict(self.headers), "body": body}
        )
        prompt = ""
        if "messages" in body and body["messages"]:
            prompt = str(body["messages"][0].get("content", ""))
        elif "contents" in body:
            prompt = str(body["contents"][0]["parts"][0].get("text", ""))

        if "hardware review assistant" in prompt:
            text = "更换为额定功率不低于 2.88 W 的电阻。"
        else:
            text = json.dumps(
                {
                    "voltage_max_v": 6.0,
                    "power_w": None,
                    "current_rating_a": None,
                    "evidence": "VIN absolute maximum 6 V",
                    "confidence": 0.95,
                }
            )

        if self.path.endswith("/chat/completions"):
            payload = {"choices": [{"message": {"content": text}}]}
        elif self.path.endswith("/messages"):
            payload = {"content": [{"type": "text", "text": text}]}
        elif ":generateContent" in self.path:
            payload = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        else:
            payload = {"error": "unexpected path"}
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args) -> None:  # silence the test server
        return


@pytest.fixture()
def mock_api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
    server.calls = []  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _base(server) -> str:
    return f"http://127.0.0.1:{server.server_address[1]}/v1"


def _headers(call: dict) -> dict[str, str]:
    return {key.lower(): value for key, value in call["headers"].items()}


def test_openai_adapter_sends_bearer_and_parses(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_OPENAI_KEY", "secret-openai")
    adapter = OpenAICompatAdapter(
        {},
        tmp_path,
        vendor="openai",
        base_url=_base(mock_api),
        model="test-openai-model",
        api_key_env="TEST_OPENAI_KEY",
    )
    result = adapter.extract_ratings("C181692", "VIN max 6 V", "datasheet:C181692")
    assert result is not None
    assert result.values["voltage_max_v"] == 6.0
    assert result.source == "llm-openai"
    assert adapter.endpoint == _base(mock_api) + "/chat/completions"
    call = mock_api.calls[0]  # type: ignore[attr-defined]
    assert call["path"] == "/v1/chat/completions"
    assert _headers(call)["authorization"] == "Bearer secret-openai"
    assert call["body"]["model"] == "test-openai-model"


def test_deepseek_adapter_uses_openai_shape_and_vendor_source(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_DEEPSEEK_KEY", "secret-ds")
    adapter = build_adapter(
        "deepseek",
        {},
        tmp_path,
        base_url=_base(mock_api),
        model="deepseek-chat",
        api_key_env="TEST_DEEPSEEK_KEY",
    )
    assert adapter.vendor == "deepseek"
    assert adapter.mode == "deepseek"
    result = adapter.extract_ratings("C181692", "VIN max 6 V", "datasheet:C181692")
    assert result is not None
    assert result.source == "llm-deepseek"
    assert mock_api.calls[0]["path"] == "/v1/chat/completions"  # type: ignore[attr-defined]


def test_anthropic_adapter_uses_messages_api_headers(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_ANTHROPIC_KEY", "secret-anthropic")
    adapter = build_adapter(
        "anthropic",
        {"max_tokens": 256},
        tmp_path,
        base_url=_base(mock_api),
        model="claude-test",
        api_key_env="TEST_ANTHROPIC_KEY",
    )
    assert isinstance(adapter, AnthropicAdapter)
    result = adapter.extract_ratings("C181692", "VIN max 6 V", "datasheet:C181692")
    assert result is not None
    assert result.source == "llm-anthropic"
    call = mock_api.calls[0]  # type: ignore[attr-defined]
    assert call["path"] == "/v1/messages"
    assert _headers(call)["x-api-key"] == "secret-anthropic"
    assert _headers(call)["anthropic-version"] == "2023-06-01"
    assert call["body"]["max_tokens"] == 256
    assert call["body"]["model"] == "claude-test"


def test_google_adapter_uses_key_query_and_never_reports_it(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_GOOGLE_KEY", "secret-google")
    adapter = build_adapter(
        "google",
        {},
        tmp_path,
        base_url=_base(mock_api),
        model="gemini-test",
        api_key_env="TEST_GOOGLE_KEY",
    )
    assert isinstance(adapter, GoogleAdapter)
    result = adapter.extract_ratings("C181692", "VIN max 6 V", "datasheet:C181692")
    assert result is not None
    assert result.source == "llm-google"
    call = mock_api.calls[0]  # type: ignore[attr-defined]
    assert call["path"] == "/v1/models/gemini-test:generateContent?key=secret-google"
    assert call["body"]["contents"][0]["parts"][0]["text"]
    assert "secret-google" not in adapter.endpoint
    assert adapter.endpoint == _base(mock_api)


def test_rewrite_suggestion_uses_the_same_vendor_source(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_OPENAI_KEY", "secret-openai")
    adapter = build_adapter(
        "openai",
        {},
        tmp_path,
        base_url=_base(mock_api),
        model="test-openai-model",
        api_key_env="TEST_OPENAI_KEY",
    )
    result = adapter.rewrite_suggestion({"id": "power:R1", "designator": "R1", "rule": "power"})
    assert result is not None
    assert result.source == "llm-openai"
    assert "2.88 W" in result.evidence


@pytest.mark.parametrize(
    ("mode", "env_name"),
    [
        ("openai", "TEST_MISSING_OPENAI"),
        ("deepseek", "TEST_MISSING_DEEPSEEK"),
        ("anthropic", "TEST_MISSING_ANTHROPIC"),
        ("google", "TEST_MISSING_GOOGLE"),
    ],
)
def test_each_vendor_requires_an_explicit_key(mode, env_name, tmp_path, monkeypatch):
    monkeypatch.delenv(env_name, raising=False)
    adapter = build_adapter(mode, {}, tmp_path, api_key_env=env_name)
    with pytest.raises(RuntimeError, match=env_name):
        adapter.extract_ratings("C181692", "text", "datasheet:C181692")


def test_vendor_defaults_are_recorded_in_metadata(tmp_path):
    openai = build_adapter("openai", {}, tmp_path)
    deepseek = build_adapter("deepseek", {}, tmp_path)
    anthropic = build_adapter("anthropic", {}, tmp_path)
    google = build_adapter("google", {}, tmp_path)
    assert (openai.vendor, openai.model) == ("openai", "gpt-4o-mini")
    assert (deepseek.vendor, deepseek.model) == ("deepseek", "deepseek-chat")
    assert (anthropic.vendor, anthropic.model) == ("anthropic", "claude-sonnet-4-5")
    assert (google.vendor, google.model) == ("google", "gemini-2.5-flash")
    assert openai.endpoint.endswith("/chat/completions")
    assert anthropic.endpoint.endswith("/messages")
    assert "key=" not in google.endpoint
