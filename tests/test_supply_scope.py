"""A model cannot promote an output-pin limit or time-limited VIN to a DC supply rating."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from margin_sentinel.config import load_config
from margin_sentinel.llm import OpenAICompatAdapter
from margin_sentinel.normalize import Component
from margin_sentinel.pipeline import _apply_extraction, scan_netlist
from margin_sentinel.recheck import read_review, recheck
from margin_sentinel.rules import evaluate
from margin_sentinel.supply import candidates

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/supply"
FIELD = "voltage_max_v"
HEADING = "Absolute Maximum Ratings"


def extraction(text, *, kind="ic", section=HEADING):
    comp = Component("device", "U1", kind=kind)
    outcome = _apply_extraction(comp, {FIELD: 12}, {FIELD: section}, {FIELD: "absolute_max"}, text)
    return comp, outcome


@pytest.mark.parametrize("line,reason", [
    ("VOUT 12 V", "not_input_supply"), ("EN 12 V", "not_input_supply"),
    ("CE voltage limited to VIN and 12 V", "not_input_supply"),
    ("VIN GPIO3 12 V", "not_input_supply"), ("VIN sense input 12 V", "not_input_supply"),
    ("VIN+ 12 V", "ambiguous_number"), ("模拟输入电压 VIN 12 V", "not_input_supply"),
    ("VIN 12 V for 10 ms", "transient_not_continuous"),
    ("Peak voltage VIN 12 V", "transient_not_continuous"),
    ("VIN 12 V（最长 30 微秒）", "transient_not_continuous"),
    ("VDD 12 V 500 μs", "transient_not_continuous"),
    ("Input supply 12 V at duty cycle = 1%", "transient_not_continuous"),
    ("Working voltage VIN 12 V", "not_absolute_or_rated"),
    ("VIN 工作电压 12 V", "not_absolute_or_rated"),
    ("VIN minimum 12 V", "not_absolute_or_rated"),
    ("VIN 12 V\nVDD 3.3 V", "multiple_supply_limits"),
    ("AVDD 12 V\nDVDD 3.3 V", "multiple_supply_limits"),
    ("VIN 12 V\nVIN 5000 mV", "multiple_supply_limits"),
])
def test_generic_ic_answer_requires_an_unambiguous_input_rating(line, reason):
    comp, result = extraction(HEADING + "\n" + line)
    assert comp.voltage_limit_v is None
    assert result["source_lines"] == {} and result["applied"] == []
    assert result["rejected"] == {FIELD: reason}
    assert result["matches"][FIELD]["match"] == "rejected"
    assert result["matches"][FIELD]["line"] == 2


@pytest.mark.parametrize("text", [
    "极限参数\n输入电压 VIN 12 V", "Absolute maximum ratings\nSupply voltage VCC 12000 mV",
    "Absolute maximum ratings\nVIN -0.3 to 12 V", "Absolute maximum ratings\nPVIN 1 V to 12 V",
    "绝对最大额定值\n电源电压 VDD 12 V\n推荐工作条件\nVDD 9 V",
])
def test_positive_evidence_still_works_for_modules(text):
    comp, result = extraction(text, kind="module")
    assert comp.voltage_limit_v == 12 and result["applied"] == ["voltage"]
    assert result["source_lines"][FIELD] == 2


def test_heading_and_model_section_are_independent():
    assert extraction("VIN 12 V")[1]["rejected"][FIELD] == "no_rating_heading"
    text = HEADING + "\nVIN 12 V"
    assert extraction(text, section="Output absolute maximum")[1]["rejected"][FIELD] == "not_input_supply"
    assert extraction(text, section="VIN peak")[1]["rejected"][FIELD] == "transient_not_continuous"
    assert extraction(text, section="VIN working range")[1]["rejected"][FIELD] == "not_absolute_or_rated"


def test_supply_scope_does_not_change_passive_voltage_evidence():
    comp, result = extraction("Rated voltage 12 V", kind="capacitor")
    assert comp.voltage_limit_v == 12 and result["applied"] == ["voltage"]


def test_large_ambiguous_document_does_not_interrupt_other_parts():
    text = HEADING + "\nVIN 12 V\n" + "VOUT 5 V\n"*64
    comp, result = extraction(text)
    assert comp.voltage_limit_v is None and result["rejected"][FIELD] == "too_many_voltage_candidates"


def voltage(pins, rails, *, source="llm extraction", kind="ic"):
    part = Component("device", "U1", kind=kind, voltage_limit_v=12, voltage_limit_source=source)
    for i, (pin, net) in enumerate(pins, 1):
        part.pins[str(i)] = net
        part.pin_names[str(i)] = pin
    cfg = load_config(None)
    cfg["rails"].update(rails)
    return next(f for f in evaluate({"device": part}, cfg) if f["rule"] == "voltage")


@pytest.mark.parametrize("pairs,rails", [
    ([("VOUT", "A"), ("GND", "GND")], {"A": 5}),
    ([("EN", "A"), ("GND", "GND")], {"A": 5}),
    ([("VIN", "GND"), ("GND", "A")], {"A": 5}),
    ([("VIN", "A"), ("GND", "GND")], {"A": -5}),
    ([("VIN", "A"), ("GND", "B")], {"A": 5, "B": -8}),
    ([("VIN", "A"), ("GND", "GND"), ("VOUT", "B")], {"A": 3, "B": 5}),
    ([("VIN", "A"), ("GND", "GND"), ("VOUT", "B")], {"A": 3, "B": 3}),
    ([("VIN", "A"), ("EN", "A"), ("GND", "GND")], {"A": 5}),
    ([("1", "A"), ("2", "B")], {"A": 5, "B": 0}),
])
def test_named_pin_conflict_or_unconfirmed_return_never_passes(pairs, rails):
    result = voltage(pairs, rails)
    assert result["unknown_reason"] == "unconfirmed_supply"
    assert result["severity"] == "unknown" and result["ratio"] is None


@pytest.mark.parametrize("pairs", [
    [("VIN", "A"), ("GND", "GND")], [("AVDD", "A"), ("VSS", "GND")],
    [("1", "A"), ("2", "GND")], [("VCC", "A"), ("PGND", "GND"), ("OUT", None)],
])
def test_single_grounded_supply_retains_its_full_check(pairs):
    assert voltage(pairs, {"A": 5})["severity"] == "pass"
    assert voltage(pairs, {"A": 13})["severity"] == "violation"


def test_manual_rating_not_subject_to_extracted_supply_scope():
    result = voltage([("VOUT", "A"), ("GND", "GND")], {"A": 5}, source="property VMAX")
    assert result["severity"] == "pass"


def scan_one(tmp_path, text, *, mode="host"):
    manual = tmp_path / "C181692.txt"
    manual.write_text(text, encoding="utf-8")
    kw = {}
    if mode == "host":
        answers = {"datasheet:C181692": {FIELD: 12, "source_section": {FIELD: HEADING},
                   "limit_class": {FIELD: "absolute_max"}, "text_sha256": hashlib.sha256(text.encode()).hexdigest()}}
        path = tmp_path / "answers.json"
        path.write_text(json.dumps(answers), encoding="utf-8")
        kw.update(llm_responses=path)
    return scan_netlist(CASE / "bench.enet", config_path=CASE / "config.json", datasheets=tmp_path,
                        llm_mode=mode, out_dir=tmp_path / "report", review=True, **kw)


def test_external_host_output_only_is_rejected_in_saved_report(tmp_path):
    result = scan_one(tmp_path, HEADING + "\nVOUT 12 V")
    assert result["report"]["summary"]["by_severity"]["unknown"] == 10
    trace, = read_review(Path(result["study"]["html"]))["extractions"]
    assert trace["rejected"][FIELD] == "not_input_supply" and trace["host_hash_matched"]
    assert trace["matches"][FIELD]["line"] == 2


def test_vendor_reply_also_goes_through_the_role_check(tmp_path, monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **kw: pytest.fail("no network"))
    monkeypatch.setattr(OpenAICompatAdapter, "_chat", lambda *a: '{"voltage_max_v":12}')
    result = scan_one(tmp_path, HEADING + "\nEN 12 V", mode="openai")
    trace, = result["report"]["llm"]["extractions"]
    assert trace["rejected"][FIELD] == "not_input_supply"


def test_offline_recheck_revalidates_polarity(tmp_path):
    result = scan_one(tmp_path, HEADING + "\nVIN 12 V")
    assert result["report"]["summary"]["by_severity"]["pass"] == 1
    updated = recheck(Path(result["study"]["html"]), tmp_path / "negative", rails={"SUPPLY": -5})
    run = read_review(Path(updated["study"]["json"]))["original"]["runs"][0]
    row = next(r for r in run["findings"] if r["designator"] == "U1")
    assert row["unknown_reason"] == "unconfirmed_supply" and row["ratio"] is None


@pytest.mark.parametrize("text", [
    "Absolute Maximum Ratings (pulse only)\nVIN 12 V",
    "极限参数（浪涌）\nVIN 12 V",
    "Absolute Maximum Ratings\nVIN 12 V\n(max. 10 ms)",
    "绝对最大额定值\nVIN 12 V\n（最长 30 微秒）",
    "Absolute Maximum Ratings\nVIN (1) 12 V\nVOUT 4 V\n(1) Pulse duration 10 ms max",
    "Absolute Maximum Ratings [3]\nVIN 12 V\nNote 3: 1 ms only",
    "极限参数\nVIN 12 V（注2）\n注2：限时 10 毫秒",
])
def test_time_restriction_outside_the_value_row_rejects_both_paths(text):
    assert candidates(text)[0]["issue"] == "transient_not_continuous"
    comp, outcome = extraction(text)
    assert comp.voltage_limit_v is None
    assert outcome["rejected"] == {FIELD: "transient_not_continuous"}


def test_referenced_pulse_note_does_not_apply_to_adjacent_dc_value():
    text = HEADING + "\nVIN 12 V (1)\nVIN 3.6 V (10)\n(1) 10 ms only\n(10) Continuous"
    first, second = candidates(text)
    assert (first["issue"], second["issue"]) == ("transient_not_continuous", "")
    part = Component("device", "U1", kind="ic", pins={"1": "5V", "2": "GND"},
                     pin_names={"1": "VIN", "2": "GND"})
    result = _apply_extraction(part, {FIELD: 3.6}, datasheet_text=text)
    assert result["source_lines"] == {FIELD: 3}
    finding, = evaluate({"device": part}, load_config(None))
    assert finding["severity"] == "violation"


def test_wrapped_pulse_limit_never_clears_host_check(tmp_path):
    result = scan_one(tmp_path, HEADING + "\nVIN 12 V (1)\n(1) Pulse duration 10 ms max")
    assert result["report"]["summary"]["by_severity"]["unknown"] == 10
    trace, = read_review(Path(result["study"]["html"]))["extractions"]
    assert not trace["applied"] and trace["rejected"] == {FIELD: "transient_not_continuous"}
