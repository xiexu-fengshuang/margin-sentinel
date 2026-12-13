import json
from pathlib import Path

import pytest

from margin_sentinel.normalize import Component
from margin_sentinel.pipeline import _apply_extraction, scan_netlist

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("text", ["60 V", "16 V", "1.6 V", "6 mV", "-6 V", "6 W", "6 VA", "6 Vpp"])
def test_matching_unit_and_quantity_required(text):
    comp = Component("u", "U1")
    outcome = _apply_extraction(comp, {"voltage_max_v": 6}, datasheet_text=text)
    assert outcome["rejected"]["voltage_max_v"] == "quantity_not_in_datasheet"
    assert comp.voltage_limit_v is None


def test_trace_converts_units_and_keeps_explicit_operating_out():
    comp = Component("u", "U1")
    outcome = _apply_extraction(comp, {"voltage_max_v": 5.5, "power_w": 0.25},
                                limit_class={"voltage_max_v": "operating"},
                                datasheet_text="Operating 5.5 V\nPower 250 mW")
    assert outcome["source_lines"] == {"power_w": 2}
    assert outcome["rejected"]["voltage_max_v"] == "not_absolute_or_rated"
    assert comp.voltage_limit_v is None and comp.power_limit_w == 0.25


def test_host_hallucination_fails_closed(tmp_path):
    example = ROOT / "examples/study"
    response = tmp_path / "host.json"
    response.write_text(json.dumps({"datasheet:C181692": {"voltage_max_v": 999, "confidence": 1}}))
    result = scan_netlist(example / "bus.enet", config_path=example / "config.json",
                          out_dir=tmp_path, llm_mode="host", llm_responses=response)
    report = result["report"]
    trace, = report["llm"]["extractions"]
    assert trace["applied"] == [] and len(trace["text_sha256"]) == 64
    assert report["summary"]["verdict"] == "incomplete"
    assert any("quantity_not_in_datasheet" in w for w in report["warnings"])
