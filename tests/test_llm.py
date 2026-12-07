from __future__ import annotations

import json

import pytest

from margin_sentinel.llm import (
    EXTRACTION_PROMPT,
    FixtureAdapter,
    HostAdapter,
    NoneAdapter,
    OpenAICompatAdapter,
    build_adapter,
    read_datasheet_text,
)
from margin_sentinel.normalize import Component
from margin_sentinel.pipeline import _apply_extraction
from margin_sentinel.rules import evaluate


def _fixture_root(tmp_path):
    root = tmp_path
    (root / "fixtures" / "extractions").mkdir(parents=True)
    (root / "fixtures" / "suggestions").mkdir(parents=True)
    (root / "fixtures" / "datasheets").mkdir(parents=True)
    return root


def test_fixture_adapter_is_labelled_and_needs_no_api_key(tmp_path, monkeypatch):
    monkeypatch.delenv("MARGIN_LLM_API_KEY", raising=False)
    root = _fixture_root(tmp_path)
    (root / "fixtures" / "extractions" / "C14663.json").write_text(
        json.dumps(
            {
                "fixture": True,
                "voltage_max_v": 50,
                "power_w": None,
                "current_rating_a": None,
                "evidence": "DC voltage 50 V",
                "confidence": 0.99,
            }
        ),
        encoding="utf-8",
    )
    adapter = build_adapter("fixture", {}, root)
    assert isinstance(adapter, FixtureAdapter)
    result = adapter.extract_ratings("C14663", "irrelevant fixture text", "datasheet:C14663")
    assert result is not None
    assert result.source == "llm-fixture"
    assert result.values["voltage_max_v"] == 50
    assert result.evidence == "DC voltage 50 V"

    assert adapter.extract_ratings("UNKNOWN", "x", "datasheet:UNKNOWN") is None


def test_fixture_adapter_reads_suggestion_fixture(tmp_path):
    root = _fixture_root(tmp_path)
    (root / "fixtures" / "suggestions" / "power__R1.md").write_text("换用 2.88 W 电阻。\n", encoding="utf-8")
    adapter = FixtureAdapter({}, root)
    result = adapter.rewrite_suggestion({"id": "power:R1"})
    assert result is not None
    assert result.source == "llm-fixture"
    assert "2.88 W" in result.evidence


def test_host_adapter_writes_requests_and_applies_host_responses(tmp_path):
    root = _fixture_root(tmp_path)
    responses = tmp_path / "responses.json"
    responses.write_text(
        json.dumps(
            {
                "datasheet:PARTX": {
                    "voltage_max_v": 40,
                    "power_w": 0.25,
                    "current_rating_a": 1.0,
                    "evidence": "Absolute maximum 40 V",
                    "confidence": 0.8,
                }
            }
        ),
        encoding="utf-8",
    )
    requests_out = tmp_path / "requests.json"
    adapter = build_adapter("host", {}, root, responses_path=responses, requests_out=requests_out)
    assert isinstance(adapter, HostAdapter)

    result = adapter.extract_ratings("PARTX", "Absolute maximum 40 V", "datasheet:PARTX")
    assert result is not None
    assert result.source == "llm-host"
    assert result.values["voltage_max_v"] == 40

    adapter.flush_requests()
    payload = json.loads(requests_out.read_text(encoding="utf-8"))
    assert len(payload["requests"]) == 1
    request = payload["requests"][0]
    assert request["id"] == "datasheet:PARTX"
    assert request["part"] == "PARTX"
    assert "PARTX" in request["prompt"]
    assert "voltage_max_v" in request["response_schema"]
    assert "source_section" in request["response_schema"]
    assert "limit_class" in request["response_schema"]


def test_host_adapter_without_response_returns_none_but_still_records_request(tmp_path):
    root = _fixture_root(tmp_path)
    adapter = HostAdapter({}, root, None, None)
    assert adapter.extract_ratings("PARTY", "text", "datasheet:PARTY") is None
    assert len(adapter.requests) == 1


def test_none_adapter_never_returns_model_like_data(tmp_path):
    adapter = build_adapter("none", {}, _fixture_root(tmp_path))
    assert isinstance(adapter, NoneAdapter)
    assert adapter.extract_ratings("C14663", "text", "id") is None
    assert adapter.rewrite_suggestion({"id": "voltage:C1"}) is None


def test_openai_adapter_requires_configured_api_key(tmp_path, monkeypatch):
    monkeypatch.delenv("MARGIN_LLM_API_KEY", raising=False)
    adapter = OpenAICompatAdapter({}, _fixture_root(tmp_path))
    with pytest.raises(RuntimeError, match="MARGIN_LLM_API_KEY"):
        adapter.extract_ratings("C14663", "text", "id")


def test_apply_extraction_fills_voltage_power_but_never_current():
    comp = Component(component_id="c1", designator="C1", power_limit_w=0.1)
    outcome = _apply_extraction(
        comp,
        {"voltage_max_v": 50, "power_w": 0.25, "current_rating_a": 0.5},
        source_section={"current_rating_a": "Absolute Maximum Ratings"},
        limit_class={"current_rating_a": "absolute_max"},
    )
    assert outcome["applied"] == ["voltage"]
    assert comp.voltage_limit_v == 50
    assert comp.voltage_limit_source == "llm extraction"
    assert comp.power_limit_w == 0.1
    assert "property" not in comp.power_limit_source
    assert comp.current_limit_a is None
    assert comp.current_limit_source == ""
    assert outcome["rejected"]["current_rating_a"] == "extraction_current_not_used"


def test_extraction_current_requires_absolute_maximum_section():
    comp = Component(component_id="c1", designator="C1")

    outcome = _apply_extraction(comp, {"current_rating_a": 2.4})
    assert comp.current_limit_a is None
    assert outcome["values"]["current_rating_a"] is None
    assert outcome["rejected"]["current_rating_a"] == "missing_source_section"

    outcome = _apply_extraction(
        comp,
        {"current_rating_a": 2.4},
        source_section={"current_rating_a": "7 推荐工作条件"},
    )
    assert outcome["values"]["current_rating_a"] is None
    assert outcome["rejected"]["current_rating_a"] == "section_not_absolute_maximum"

    outcome = _apply_extraction(
        comp,
        {"current_rating_a": 2.4},
        source_section={"current_rating_a": "Absolute Maximum Ratings"},
        limit_class={"current_rating_a": "operating"},
    )
    assert outcome["values"]["current_rating_a"] is None
    assert outcome["rejected"]["current_rating_a"] == "limit_class_not_absolute_maximum"


def test_legacy_extraction_without_provenance_still_parses(tmp_path):
    root = _fixture_root(tmp_path)
    responses = tmp_path / "responses.json"
    responses.write_text(
        json.dumps(
            {
                "datasheet:P1": {
                    "voltage_max_v": 40,
                    "power_w": 0.25,
                    "current_rating_a": 2.4,
                    "evidence": "Absolute maximum 40 V",
                    "confidence": 0.8,
                }
            }
        ),
        encoding="utf-8",
    )
    adapter = HostAdapter({}, root, responses, None)
    result = adapter.extract_ratings("P1", "Absolute maximum 40 V", "datasheet:P1")
    assert result is not None
    assert result.values["voltage_max_v"] == 40
    assert result.source_section == {}
    assert result.limit_class == {}

    comp = Component(component_id="p1", designator="P1")
    outcome = _apply_extraction(
        comp,
        result.values,
        source_section=result.source_section,
        limit_class=result.limit_class,
    )
    assert outcome["applied"] == ["voltage", "power"]
    assert comp.current_limit_a is None
    assert outcome["values"]["current_rating_a"] is None
    assert outcome["rejected"]["current_rating_a"] == "missing_source_section"


def test_manual_current_rating_is_not_overridden():
    comp = Component(
        component_id="c1",
        designator="C1",
        current_limit_a=2.0,
        current_limit_source="config:part_ratings[C1]",
    )
    outcome = _apply_extraction(
        comp,
        {"current_rating_a": 0.5},
        source_section={"current_rating_a": "Absolute Maximum Ratings"},
        limit_class={"current_rating_a": "absolute_max"},
    )
    assert comp.current_limit_a == 2.0
    assert comp.current_limit_source == "config:part_ratings[C1]"
    assert "current" not in outcome["applied"]
    assert outcome["rejected"]["current_rating_a"] == "extraction_current_not_used"


def test_extraction_only_fills_fields_missing_after_cache():
    comp = Component(
        component_id="u6",
        designator="U6",
        supplier_part="C181692",
        voltage_limit_v=6.0,
        voltage_limit_source="cache:C181692",
        voltage_limit_class="absolute",
    )
    outcome = _apply_extraction(
        comp,
        {"voltage_max_v": 5.0, "power_w": 0.5},
        source_section={
            "voltage_max_v": "Absolute Maximum Ratings",
            "power_w": "Absolute Maximum Ratings",
        },
        limit_class={"voltage_max_v": "absolute_max", "power_w": "absolute_max"},
    )
    assert comp.voltage_limit_v == 6.0
    assert comp.voltage_limit_source == "cache:C181692"
    assert comp.power_limit_w == 0.5
    assert comp.power_limit_source == "llm extraction"
    assert outcome["applied"] == ["power"]


def test_current_rating_from_host_response_is_not_used_in_evaluation(tmp_path):
    root = _fixture_root(tmp_path)
    responses = tmp_path / "responses.json"
    responses.write_text(
        json.dumps(
            {
                "datasheet:R1": {
                    "voltage_max_v": 6.0,
                    "current_rating_a": 2.4,
                    "source_section": {"current_rating_a": "Absolute Maximum Ratings"},
                    "limit_class": {"current_rating_a": "absolute_max"},
                    "evidence": "Absolute maximum 6 V",
                    "confidence": 0.9,
                }
            }
        ),
        encoding="utf-8",
    )
    adapter = HostAdapter({}, root, responses, None)
    result = adapter.extract_ratings("R1", "Absolute maximum 6 V", "datasheet:R1")
    assert result is not None
    assert result.source_section["current_rating_a"] == "Absolute Maximum Ratings"

    comp = Component(
        component_id="r1",
        designator="R1",
        resistance_ohm=10.0,
        voltage_limit_v=50.0,
        voltage_limit_source="property",
    )
    outcome = _apply_extraction(
        comp,
        result.values,
        source_section=result.source_section,
        limit_class=result.limit_class,
    )
    assert comp.current_limit_a is None
    assert outcome["rejected"]["current_rating_a"] == "extraction_current_not_used"

    findings = evaluate(
        {"r1": comp},
        {
            "checks": {"voltage": True, "power": True, "current": True},
            "severity": {"critical_at": 0.8, "violation_at": 1.0},
        },
    )
    assert not [finding for finding in findings if finding["rule"] == "current"]


def test_read_datasheet_text_supports_plain_text(tmp_path):
    path = tmp_path / "PART.txt"
    path.write_text("Absolute Maximum Voltage 40 V", encoding="utf-8")
    assert "40 V" in read_datasheet_text(path)


def test_extraction_prompt_declares_provenance_and_no_guessing():
    prompt = EXTRACTION_PROMPT.format(part="X", text="Y")
    assert "voltage_max_v" in prompt
    assert "source_section" in prompt
    assert "limit_class" in prompt
    assert "Absolute Maximum Ratings" in prompt
    assert "Do not guess" in prompt
