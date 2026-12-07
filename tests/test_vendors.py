from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from margin_sentinel.llm import (
    AnthropicAdapter,
    DEFAULT_USER_AGENT,
    GoogleAdapter,
    OpenAICompatAdapter,
    build_adapter,
    scrub_secrets,
)
from margin_sentinel.pipeline import scan_netlist


class _MockHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - stdlib handler name
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        self.server.calls.append(  # type: ignore[attr-defined]
            {"path": self.path, "headers": dict(self.headers), "body": body}
        )
        fail = getattr(self.server, "fail", None)
        if fail is not None:
            status, text = fail
            raw = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        prompt = ""
        if "messages" in body and body["messages"]:
            prompt = str(body["messages"][0].get("content", ""))
        elif "contents" in body:
            prompt = str(body["contents"][0]["parts"][0].get("text", ""))

        text = getattr(self.server, "reply_text", None)
        if text is None:
            if "hardware review assistant" in prompt:
                text = "更换为额定功率不低于 2.88 W 的电阻。"
            else:
                text = json.dumps(
                    {
                        "voltage_max_v": 6.0,
                        "power_w": None,
                        "current_rating_a": None,
                        "source_section": {
                            "voltage_max_v": "Section 6 Absolute Maximum Ratings"
                        },
                        "limit_class": {"voltage_max_v": "absolute_max"},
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
    assert result.source_section["voltage_max_v"] == "Section 6 Absolute Maximum Ratings"
    assert result.limit_class["voltage_max_v"] == "absolute_max"
    assert adapter.endpoint == _base(mock_api) + "/chat/completions"
    call = mock_api.calls[0]  # type: ignore[attr-defined]
    assert call["path"] == "/v1/chat/completions"
    assert _headers(call)["authorization"] == "Bearer secret-openai"
    assert _headers(call)["user-agent"] == DEFAULT_USER_AGENT
    assert call["body"]["model"] == "test-openai-model"


def test_user_agent_can_be_overridden_by_config(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_OPENAI_KEY", "secret-openai")
    adapter = OpenAICompatAdapter(
        {"user_agent": "relay-client/9.9"},
        tmp_path,
        vendor="openai",
        base_url=_base(mock_api),
        model="test-openai-model",
        api_key_env="TEST_OPENAI_KEY",
    )
    adapter.extract_ratings("C181692", "VIN max 6 V", "datasheet:C181692")
    assert _headers(mock_api.calls[0])["user-agent"] == "relay-client/9.9"  # type: ignore[attr-defined]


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
    assert _headers(call)["user-agent"] == DEFAULT_USER_AGENT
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
    assert _headers(call)["user-agent"] == DEFAULT_USER_AGENT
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


def test_scrub_secrets_removes_common_key_echoes():
    text = (
        "GET /v1/models/x:generateContent?key=fake-key-123&alt=sse "
        "Authorization: Bearer fake-bearer-token "
        "x-api-key: fake-header-key "
        "sk-fake-secret-123456 AIzaFAKE0123456789abcdefghij "
        "invalid key: SECRET-PLAINCOLON-999 "
        '{"error":"unauthorized","key":"SECRET-1"} '
        "Received API Key = SECRET-PROXY-2"
    )
    cleaned = scrub_secrets(text)
    for secret in (
        "fake-key-123",
        "fake-bearer-token",
        "fake-header-key",
        "sk-fake-secret-123456",
        "AIzaFAKE0123456789abcdefghij",
        "SECRET-PLAINCOLON-999",
        "SECRET-1",
        "SECRET-PROXY-2",
    ):
        assert secret not in cleaned
    assert "[REDACTED]" in cleaned


def test_scrub_secrets_leaves_benign_identifiers_alone():
    benign = (
        "PublicKey=x509",
        "keyboard=us",
        "sk-learn",
        "monkey=banana",
        "hockey=stick",
        "max_key_length=32",
        "tokenizer=bert",
        "the key: value",
        "api_key_name=foo",
    )
    for text in benign:
        assert scrub_secrets(text) == text


def test_provider_error_echo_is_scrubbed_before_surfacing(mock_api, tmp_path, monkeypatch):
    key = "fake-google-key-abc123"
    monkeypatch.setenv("TEST_GOOGLE_KEY", key)
    mock_api.fail = (  # type: ignore[attr-defined]
        401,
        json.dumps(
            {
                "error": "unauthorized",
                "key": "SECRET-JSON-1",
                "message": (
                    f"invalid key: SECRET-PLAINCOLON-999; Received API Key = SECRET-PROXY-2; "
                    f"request=/v1/models/gemini-test:generateContent?key={key}"
                ),
            }
        ),
    )
    adapter = build_adapter(
        "google",
        {},
        tmp_path,
        base_url=_base(mock_api),
        model="gemini-test",
        api_key_env="TEST_GOOGLE_KEY",
    )
    with pytest.raises(RuntimeError) as excinfo:
        adapter.extract_ratings("C181692", "VIN max 6 V", "datasheet:C181692")
    message = str(excinfo.value)
    for secret in (key, "SECRET-JSON-1", "SECRET-PLAINCOLON-999", "SECRET-PROXY-2"):
        assert secret not in message
    assert "[REDACTED]" in message


def _write_offline_case(tmp_path: Path) -> tuple[Path, Path]:
    netlist = {
        "version": "2.0.0",
        "components": {
            "offline-d9": {
                "props": {
                    "Designator": "D9",
                    "Value": "LED",
                    "Type": "LED",
                    "Manufacturer Part": "TEST-D9",
                },
                "pinInfoMap": {
                    "1": {"name": "1", "number": "1", "net": "GND"},
                    "2": {"name": "2", "number": "2", "net": "VCC_5V"},
                },
            }
        },
    }
    net_path = tmp_path / "case.enet"
    net_path.write_text(json.dumps(netlist), encoding="utf-8")
    bom_path = tmp_path / "case_bom.csv"
    bom_path.write_text(
        "No.\tQuantity\tComment\tDesignator\tFootprint\tValue\tManufacturer Part\t"
        "Manufacturer\tSupplier Part\tSupplier\n"
        "1\t1\tLED\tD9\tLED0603\tLED\tTEST-D9\tSynthetic\tC181692\tLCSC\n",
        encoding="utf-8",
    )
    return net_path, bom_path


def test_scan_error_report_and_markdown_do_not_contain_the_key(mock_api, tmp_path, monkeypatch):
    key = "fake-google-key-abc123"
    monkeypatch.setenv("TEST_GOOGLE_KEY", key)
    mock_api.fail = (  # type: ignore[attr-defined]
        401,
        json.dumps(
            {
                "error": "unauthorized",
                "key": "SECRET-JSON-1",
                "message": (
                    f"invalid key: SECRET-PLAINCOLON-999; Received API Key = SECRET-PROXY-2; "
                    f"request=/v1/models/gemini-test:generateContent?key={key}"
                ),
            }
        ),
    )
    netlist, bom = _write_offline_case(tmp_path)
    result = scan_netlist(
        netlist,
        bom,
        out_dir=tmp_path / "reports",
        llm_mode="google",
        llm_base_url=_base(mock_api),
        llm_model="gemini-test",
        llm_api_key_env="TEST_GOOGLE_KEY",
    )
    report = result["report"]
    assert report["llm"]["errors"]
    secrets = (key, "SECRET-JSON-1", "SECRET-PLAINCOLON-999", "SECRET-PROXY-2")
    for secret in secrets:
        assert secret not in json.dumps(report, ensure_ascii=False)
        assert secret not in result["json_path"].read_text(encoding="utf-8")
        assert secret not in result["markdown_path"].read_text(encoding="utf-8")


def test_non_json_model_reply_degrades_to_unknown_instead_of_crashing(
    mock_api, tmp_path, monkeypatch
):
    monkeypatch.setenv("TEST_OPENAI_KEY", "secret-openai")
    mock_api.reply_text = "抱歉，我无法返回 JSON。"  # type: ignore[attr-defined]
    netlist, bom = _write_offline_case(tmp_path)
    result = scan_netlist(
        netlist,
        bom,
        out_dir=tmp_path / "reports",
        llm_mode="openai",
        llm_base_url=_base(mock_api),
        llm_model="test-openai-model",
        llm_api_key_env="TEST_OPENAI_KEY",
    )
    report = result["report"]
    assert report["llm"]["errors"]
    assert "did not contain a JSON object" in report["llm"]["errors"][0]["error"]
    assert result["json_path"].exists()
    assert result["markdown_path"].exists()
    assert "datasheet C181692.txt" in result["markdown"]


def test_verify_vendor_record_scrubs_error_details(mock_api, tmp_path, monkeypatch):
    import importlib.util

    key = "fake-google-key-abc123"
    monkeypatch.setenv("TEST_GOOGLE_KEY", key)
    mock_api.fail = (  # type: ignore[attr-defined]
        401,
        json.dumps(
            {
                "error": "unauthorized",
                "key": "SECRET-JSON-1",
                "message": (
                    f"invalid key: SECRET-PLAINCOLON-999; Received API Key = SECRET-PROXY-2; "
                    f"request=/v1/models/gemini-test:generateContent?key={key}"
                ),
            }
        ),
    )
    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "verify_vendor_under_test", root / "scripts" / "verify_vendor.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    code = module.main(
        [
            "--vendor",
            "google",
            "--model",
            "gemini-test",
            "--out",
            str(tmp_path / "records"),
            "--llm-base-url",
            _base(mock_api),
            "--api-key-env",
            "TEST_GOOGLE_KEY",
        ]
    )
    assert code == 1
    records = list((tmp_path / "records").glob("google-*.json"))
    assert len(records) == 1
    text = records[0].read_text(encoding="utf-8")
    for secret in (key, "SECRET-JSON-1", "SECRET-PLAINCOLON-999", "SECRET-PROXY-2"):
        assert secret not in text
    assert "[REDACTED]" in text
    record = json.loads(text)
    assert record["ok"] is False
    assert record["error"].startswith("RuntimeError:")
