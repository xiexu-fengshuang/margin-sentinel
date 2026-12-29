from __future__ import annotations

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from margin_sentinel.cli import main as cli_main
from margin_sentinel.llm import (
    PROTOCOLS,
    VENDOR_REGISTRY,
    CohereAdapter,
    OpenAICompatAdapter,
    build_adapter,
    list_vendors,
    llm_modes,
    vendor_names,
)
from margin_sentinel.pipeline import scan_netlist

ROOT = Path(__file__).resolve().parent.parent


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - stdlib handler name
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        self.server.calls.append({"path": self.path, "headers": dict(self.headers), "body": body})  # type: ignore[attr-defined]
        text = json.dumps(
            {
                "voltage_max_v": 6.0,
                "power_w": None,
                "current_rating_a": None,
                "source_section": {"voltage_max_v": "Section 6 极限参数"},
                "limit_class": {"voltage_max_v": "absolute_max"},
                "evidence": "VIN -0.3 ~ 6 V",
                "confidence": 0.9,
            }
        )
        if self.path.endswith("/chat/completions"):
            payload = {"choices": [{"message": {"content": text}}]}
        elif self.path.endswith("/chat"):
            payload = {"message": {"content": [{"type": "text", "text": text}]}}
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

    def log_message(self, *args) -> None:
        return


@pytest.fixture()
def mock_api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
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


# -- registry ---------------------------------------------------------------


def test_registry_entries_are_complete_and_unique():
    assert len(set(vendor_names())) == len(VENDOR_REGISTRY)
    for name, spec in VENDOR_REGISTRY.items():
        assert spec.name == name
        assert spec.protocol in PROTOCOLS
        assert spec.label.strip()
        assert spec.model.strip()
        assert spec.api_key_env.strip()
        assert spec.kind in {"model_vendor", "provider", "local"}
        assert spec.base_url.startswith("https://") or spec.kind == "local"
        assert spec.requires_key is (spec.kind != "local")


def test_registry_covers_more_than_a_dozen_model_vendors():
    model_vendors = [spec for spec in VENDOR_REGISTRY.values() if spec.kind == "model_vendor"]
    assert len(model_vendors) >= 12
    assert {"openai", "deepseek", "anthropic", "google"} <= {spec.name for spec in model_vendors}


def test_list_vendors_is_json_safe_and_matches_registry():
    payload = json.loads(json.dumps(list_vendors(), ensure_ascii=False))
    assert [item["name"] for item in payload] == vendor_names()
    assert all({"name", "label", "protocol", "base_url", "default_model", "api_key_env"} <= set(item) for item in payload)


def test_llm_modes_lists_local_modes_then_every_vendor():
    modes = llm_modes()
    assert modes[:3] == ["none", "fixture", "host"]
    assert modes[3:5] == ["codex", "openai-responses"]
    assert set(modes[5:]) == set(vendor_names())


@pytest.mark.parametrize("vendor", sorted(VENDOR_REGISTRY))
def test_every_vendor_builds_an_adapter_with_its_protocol(vendor, tmp_path):
    spec = VENDOR_REGISTRY[vendor]
    adapter = build_adapter(vendor, {}, tmp_path)
    assert adapter.vendor == vendor
    assert adapter.mode == vendor
    assert adapter.protocol == spec.protocol
    assert adapter.model == spec.model
    assert adapter.vendor_label == spec.label
    if spec.protocol == "openai_compat":
        assert adapter.endpoint.endswith("/chat/completions")
    elif spec.protocol == "anthropic":
        assert adapter.endpoint.endswith("/messages")
    elif spec.protocol == "cohere":
        assert adapter.endpoint.endswith("/chat")
    else:
        assert adapter.endpoint == spec.base_url


def test_unknown_mode_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown LLM mode"):
        build_adapter("not-a-vendor", {}, tmp_path)


# -- new protocols ----------------------------------------------------------


def test_cohere_adapter_parses_v2_message_blocks(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_COHERE_KEY", "secret-cohere")
    adapter = build_adapter(
        "cohere",
        {},
        tmp_path,
        base_url=_base(mock_api),
        model="command-test",
        api_key_env="TEST_COHERE_KEY",
    )
    assert isinstance(adapter, CohereAdapter)
    result = adapter.extract_ratings("C181692", "VIN max 6 V", "datasheet:C181692")
    assert result is not None
    assert result.values["voltage_max_v"] == 6.0
    assert result.source == "llm-cohere"
    call = mock_api.calls[0]  # type: ignore[attr-defined]
    assert call["path"] == "/v1/chat"
    assert _headers(call)["authorization"] == "Bearer secret-cohere"
    assert call["body"]["model"] == "command-test"
    assert call["body"]["max_tokens"] > 0


def test_cohere_adapter_accepts_legacy_text_reply(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_COHERE_KEY", "secret-cohere")
    adapter = CohereAdapter({}, tmp_path, model="command-test", base_url=_base(mock_api), api_key_env="TEST_COHERE_KEY")

    def fake_post(url, body, headers, timeout_s, user_agent=None):
        return {"text": json.dumps({"voltage_max_v": 6.0})}

    import margin_sentinel.llm as llm_module

    monkeypatch.setattr(llm_module, "_post_json", fake_post)
    result = adapter.extract_ratings("C181692", "text", "datasheet:C181692")
    assert result is not None and result.values["voltage_max_v"] == 6.0


def test_cohere_adapter_rejects_unexpected_envelope(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_COHERE_KEY", "secret-cohere")
    adapter = CohereAdapter({}, tmp_path, model="command-test", base_url=_base(mock_api), api_key_env="TEST_COHERE_KEY")

    import margin_sentinel.llm as llm_module

    monkeypatch.setattr(llm_module, "_post_json", lambda *args, **kwargs: {"unexpected": True})
    with pytest.raises(RuntimeError, match="unexpected Cohere response"):
        adapter.extract_ratings("C181692", "text", "datasheet:C181692")


def test_local_vendor_needs_no_key_and_sends_no_authorization(mock_api, tmp_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    adapter = build_adapter("ollama", {}, tmp_path, base_url=_base(mock_api), model="qwen2.5:7b")
    assert isinstance(adapter, OpenAICompatAdapter)
    result = adapter.extract_ratings("C181692", "VIN max 6 V", "datasheet:C181692")
    assert result is not None
    assert result.source == "llm-ollama"
    assert "authorization" not in _headers(mock_api.calls[0])  # type: ignore[attr-defined]


@pytest.mark.parametrize("vendor", ["qwen", "zhipu", "xai", "cohere"])
def test_new_vendors_still_require_their_key(vendor, tmp_path, monkeypatch):
    spec = VENDOR_REGISTRY[vendor]
    monkeypatch.delenv(spec.api_key_env, raising=False)
    adapter = build_adapter(vendor, {}, tmp_path)
    with pytest.raises(RuntimeError, match=spec.api_key_env):
        adapter.extract_ratings("C181692", "text", "datasheet:C181692")


def test_vendor_prefixed_config_overrides_apply_to_new_vendors(tmp_path):
    adapter = build_adapter("qwen", {"qwen_model": "qwen-max", "qwen_base_url": "https://example.invalid/v1"}, tmp_path)
    assert adapter.model == "qwen-max"
    assert adapter.endpoint == "https://example.invalid/v1/chat/completions"


# -- report provenance ------------------------------------------------------


def test_report_records_protocol_and_vendor_label(mock_api, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_QWEN_KEY", "secret-qwen")
    netlist = {
        "components": {
            "u1": {
                "props": {"Designator": "U1", "Value": "IC", "Manufacturer Part": "TEST-U1", "Supplier Part": "C181692"},
                "pinInfoMap": {"1": {"name": "1", "net": "GND"}, "2": {"name": "2", "net": "VCC_5V"}},
            }
        }
    }
    net_path = tmp_path / "case.enet"
    net_path.write_text(json.dumps(netlist), encoding="utf-8")
    result = scan_netlist(
        net_path,
        out_dir=tmp_path / "reports",
        llm_mode="qwen",
        llm_base_url=_base(mock_api),
        llm_model="qwen-test",
        llm_api_key_env="TEST_QWEN_KEY",
    )
    llm = result["report"]["llm"]
    assert llm["vendor"] == "qwen"
    assert llm["protocol"] == "openai_compat"
    assert llm["vendor_label"] == VENDOR_REGISTRY["qwen"].label
    assert "协议 openai_compat" in result["markdown"]


# -- CLI --------------------------------------------------------------------


def test_cli_vendors_prints_registry(capsys):
    assert cli_main(["vendors"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["count"] == len(VENDOR_REGISTRY)
    assert payload["modes"] == llm_modes()


def test_cli_vendors_filters_by_protocol(capsys):
    assert cli_main(["vendors", "--protocol", "cohere"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 1
    assert payload["vendors"][0]["name"] == "cohere"


def test_cli_scan_accepts_every_registry_mode():
    from margin_sentinel.cli import build_parser

    parser = build_parser()
    for vendor in vendor_names():
        args = parser.parse_args(["scan", "--netlist", "x.enet", "--llm", vendor])
        assert args.llm == vendor


# -- verify_vendor ----------------------------------------------------------


def test_verify_vendor_marks_direct_and_relay_transport(mock_api, tmp_path, monkeypatch):
    module = _load_script("verify_vendor")
    assert module._transport("https://api.deepseek.com/v1", "https://api.deepseek.com/v1", "model_vendor") == "direct"
    assert module._transport("https://api.deepseek.com/v1", "https://relay.example/v1", "model_vendor") == "relay"
    assert module._transport("http://127.0.0.1:11434/v1", "http://127.0.0.1:11434/v1", "local") == "local"

    monkeypatch.setenv("TEST_QWEN_KEY", "secret-qwen")
    code = module.main(
        [
            "--vendor",
            "qwen",
            "--model",
            "qwen-test",
            "--out",
            str(tmp_path / "records"),
            "--llm-base-url",
            _base(mock_api),
            "--api-key-env",
            "TEST_QWEN_KEY",
        ]
    )
    assert code == 0
    record = json.loads(next((tmp_path / "records").glob("qwen-*.json")).read_text(encoding="utf-8"))
    assert record["schema_version"] == "1.2"
    from margin_sentinel import __version__
    assert record["project_version"] == __version__
    assert len(record["prompt_sha256"]) == 64
    assert record["protocol"] == "openai_compat"
    assert record["transport"] == "relay"
    assert record["model_vendor"] is None
    assert record["vendor_label"] == VENDOR_REGISTRY["qwen"].label
    assert record["default_base_url"] == VENDOR_REGISTRY["qwen"].base_url


def test_verify_vendor_records_explicit_model_vendor(mock_api, tmp_path, monkeypatch):
    module = _load_script("verify_vendor")
    monkeypatch.setenv("TEST_OPENAI_KEY", "secret-openai")
    code = module.main(
        [
            "--vendor",
            "openai",
            "--model",
            "grok-test",
            "--model-vendor",
            "xAI Grok",
            "--out",
            str(tmp_path / "records"),
            "--llm-base-url",
            _base(mock_api),
            "--api-key-env",
            "TEST_OPENAI_KEY",
        ]
    )
    assert code == 0
    record = json.loads(next((tmp_path / "records").glob("openai-*.json")).read_text(encoding="utf-8"))
    assert record["model_vendor"] == "xAI Grok"
    assert record["transport"] == "relay"


def test_verify_vendor_local_vendor_runs_without_key(mock_api, tmp_path, monkeypatch):
    module = _load_script("verify_vendor")
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    code = module.main(
        [
            "--vendor",
            "ollama",
            "--model",
            "qwen2.5:7b",
            "--out",
            str(tmp_path / "records"),
            "--llm-base-url",
            _base(mock_api),
        ]
    )
    assert code == 0
    record = json.loads(next((tmp_path / "records").glob("ollama-*.json")).read_text(encoding="utf-8"))
    assert record["transport"] == "local"
    assert record["model_vendor"] == VENDOR_REGISTRY["ollama"].label


# -- verify_matrix ----------------------------------------------------------


def _record(path: Path, **fields) -> None:
    base = {
        "schema_version": "1.2",
        "ok": True,
        "vendor": "deepseek",
        "model": "deepseek-chat",
        "endpoint": "https://api.deepseek.com/v1/chat/completions",
        "latency_ms": 1.0,
        "extraction": {"values": {"voltage_max_v": 6.0}},
    }
    base.update(fields)
    path.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")


def test_matrix_builds_reproducible_argv(tmp_path):
    module = _load_script("verify_matrix")
    argv = module._run_argv(
        {"vendor": "qwen", "model": "qwen-plus", "base_url": "https://relay.example/v1", "api_key_env": "RELAY_KEY"},
        {"datasheet": "fixtures/datasheets/C181692.txt", "part": "C181692", "expected_voltage": 6.0, "timeout": 120},
        "docs/vendor-runs",
    )
    assert argv[:4] == ["--vendor", "qwen", "--out", "docs/vendor-runs"]
    assert "--model" in argv and "qwen-plus" in argv
    assert "--llm-base-url" in argv and "https://relay.example/v1" in argv
    assert "--api-key-env" in argv and "RELAY_KEY" in argv
    assert "--expected-voltage" in argv and "6.0" in argv


def test_matrix_rejects_unknown_vendor():
    module = _load_script("verify_matrix")
    with pytest.raises(ValueError, match="unknown vendor"):
        module._run_argv({"vendor": "nope"}, {}, "docs/vendor-runs")


def test_matrix_summary_separates_direct_relay_and_unlabelled(tmp_path):
    module = _load_script("verify_matrix")
    _record(tmp_path / "direct.json")
    _record(
        tmp_path / "relay.json",
        vendor="openai",
        model="grok-4.7",
        endpoint="https://relay.example/v1/chat/completions",
        transport="relay",
        model_vendor="xAI Grok",
    )
    _record(
        tmp_path / "legacy.json",
        vendor="anthropic",
        model="claude-test",
        endpoint="https://relay.example/v1/messages",
    )
    _record(
        tmp_path / "unknown.json",
        vendor="openai",
        model="mystery-model",
        endpoint="https://relay.example/v1/chat/completions",
        transport="relay",
    )
    records = module.load_records(tmp_path)
    summary = module.render_summary(records, "fixtures/datasheets/C181692.txt", module.load_annotations(tmp_path))
    assert "直连 1 家：DeepSeek 深度求索" in summary
    assert "中转 2 家：Anthropic Claude、xAI Grok" in summary
    assert "openai/mystery-model" in summary
    assert "尚未实测的注册厂商" in summary


def test_matrix_annotations_only_supply_model_vendor(tmp_path):
    module = _load_script("verify_matrix")
    _record(
        tmp_path / "legacy.json",
        vendor="openai",
        model="glm-5",
        endpoint="https://relay.example/v1/chat/completions",
    )
    (tmp_path / "annotations.json").write_text(
        json.dumps({"records": {"legacy.json": {"model_vendor": "智谱 GLM"}}}), encoding="utf-8"
    )
    records = module.load_records(tmp_path)
    assert [record["_file"] for record in records] == ["legacy.json"]
    vendor, source = module._vendor_of(records[0], module.load_annotations(tmp_path))
    assert (vendor, source) == ("智谱 GLM", "人工标注")
    transport, transport_source = module._transport_of(records[0])
    assert (transport, transport_source) == ("relay", "端点推断")


def test_matrix_dry_run_reports_missing_keys_without_calling(tmp_path, capsys, monkeypatch):
    module = _load_script("verify_matrix")
    for spec in VENDOR_REGISTRY.values():
        monkeypatch.delenv(spec.api_key_env, raising=False)
    matrix = tmp_path / "matrix.json"
    matrix.write_text(
        json.dumps({"defaults": {}, "runs": [{"vendor": "qwen"}, {"vendor": "ollama"}, {"vendor": "qwen", "enabled": False}]}),
        encoding="utf-8",
    )
    assert module.main(["--matrix", str(matrix), "--dry-run"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert [item["vendor"] for item in payload["runs"]] == ["qwen", "ollama"]
    assert payload["runs"][0]["key_present"] is False
    assert payload["runs"][1]["key_present"] is True


def test_matrix_summarize_only_writes_summary(tmp_path, capsys):
    module = _load_script("verify_matrix")
    _record(tmp_path / "direct.json")
    summary = tmp_path / "SUMMARY.md"
    assert module.main(["--summarize-only", "--out", str(tmp_path), "--summary", str(summary)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["records"] == 1
    assert "DeepSeek 深度求索" in summary.read_text(encoding="utf-8")


def test_summary_separates_version_sample_prompt_and_deduplicates_transport():
    module = _load_script("verify_matrix")
    record = dict(ok=True, model_vendor="Acme", transport="direct", project_version="1.0",
                  part="A", model="m1", expected={"voltage_max_v": 6, "tolerance_v": 0.01},
                  datasheet_sha256="a" * 64, prompt_sha256="b" * 64)
    records = [record, dict(record, transport="relay"), dict(record, project_version="2.0"),
               dict(record, datasheet_sha256="c" * 64), dict(record, prompt_sha256="d" * 64),
               dict(record, project_version=None), dict(record, transport="local")]
    summary = "\n".join(module._comparison_groups(records, {}))
    assert summary.count("组内去重 1 家") == 4
    assert "历史成功记录共 2 条" in summary
