"""Regression cases from board-scale imports and signed supplies."""
import json
from pathlib import Path

import pytest

from margin_sentinel.config import load_config
from margin_sentinel.normalize import Component, detect_kind, normalize_components
from margin_sentinel.part_cache import load_part_cache
from margin_sentinel.pipeline import _apply_extraction
from margin_sentinel.rules import evaluate, rail_voltage
from margin_sentinel.rail_drafts import _name_candidate


@pytest.mark.parametrize("label,expected", [
    ("-12V", -12), ("−3V3", -3.3), ("-1.2V", -1.2),
    ("+12V", 12), ("VCC-3V3", 3.3), ("-0V9", -0.9),
])
def test_draft_agrees_with_scan_on_signed_rails(label, expected):
    cfg = load_config(None)
    assert rail_voltage(label, cfg) == (expected, "rail name")
    assert _name_candidate(label, cfg["rail_name_patterns"])[0] == expected


def test_signed_rails_do_not_cancel():
    cap = Component("c", "C1", kind="capacitor", pins={"1": "+12V", "2": "-12V"}, voltage_limit_v=16)
    item, = evaluate({"c": cap}, load_config(None))
    assert item["severity"] == "violation"
    assert item["ratio"] == 1.5
    assert item["inputs"]["pins"] == {"+12V": 12, "-12V": -12}


def test_explicit_negative_supply_has_priority():
    assert rail_voltage("-12V", {"rails": {"-12V": -13}}) == (-13, "config rails")


@pytest.mark.parametrize("pattern", [r"^VCC$", r"(a)(b)(c)", "text"])
def test_bad_custom_pattern_rejected_at_load(pattern, tmp_path):
    cfg = tmp_path / "inputs.json"
    cfg.write_text(json.dumps({"rail_name_patterns": [pattern]}))
    with pytest.raises(ValueError, match="capture groups"):
        load_config(cfg)


@pytest.mark.parametrize("name,kind", [
    ("CPU1", "ic"), ("PCH2", "ic"), ("DIMMA1", "connector"),
    ("LAN1", "connector"), ("ATXPWR1", "connector"), ("R12", "resistor"),
])
def test_multiletter_designators(name, kind):
    assert detect_kind({}, "", designator=name) == kind


def resistor(**fields):
    p = {"Designator": "R9", "Value": "100kΩ", "Supplier Part": "C123", "Power(Watts)": "1W", **fields}
    return {"r": {"props": p, "pinInfoMap": {"1": {"net": "60V"}, "2": {"net": "GND"}}}}


@pytest.mark.parametrize("alias", ["Overload Voltage (Max)", "Max Overload Voltage"])
def test_overload_only_is_not_accepted_as_a_continuous_limit(alias):
    raw = resistor(**{alias: "100V"})
    parts = normalize_components(raw, [], {})
    outcomes = {f["rule"]: f for f in evaluate(parts, load_config(None))}
    assert outcomes["voltage"]["unknown_reason"] == "overload_only"
    assert outcomes["voltage"]["ratio"] is None
    assert outcomes["power"]["severity"] == "pass"
    # A supported steady-state limit can still be supplied by part number.
    parts = normalize_components(raw, [], {"C123": {"voltage_max_v": 50}})
    v = next(f for f in evaluate(parts, load_config(None)) if f["rule"] == "voltage")
    assert v["severity"] == "violation" and v["ratio"] == 1.2


@pytest.mark.parametrize("text", ["Overload 100 V", "最大过负荷 100V", "Pulse test 100 V"])
def test_host_cannot_reintroduce_pulse_limit(text):
    part = Component("a", "R2", kind="resistor")
    result = _apply_extraction(part, {"voltage_max_v": 100}, datasheet_text=text)
    assert result["rejected"] == {"voltage_max_v": "transient_not_continuous"}
    assert part.voltage_limit_v is None


@pytest.mark.parametrize("value,part,power,expected", [
    ("10kΩ", "0805W8F1002T5E", "125mW", (10000 * 0.125)**0.5),
    ("10kΩ", "0805W8F1002T5E", "50mW", (10000 * 0.05)**0.5),
    ("10kΩ", "0805W8F1002T5E", "250mW", None),
    ("10kΩ", "0805W8F1002T5E", "", None),
    ("10kΩ", "unknown", "125mW", None),
    ("8kΩ", "0805W8F1002T5E", "125mW", None),
])
def test_rcwv_requires_exact_part_and_applicable_power(value, part, power, expected):
    cache, _ = load_part_cache(Path(__file__).resolve().parents[1]/"data/part_ratings", max_age_days=None)
    raw = resistor(**{"Supplier Part": "C17414", "Manufacturer Part": part, "Value": value,
                      "Power(Watts)": power, "Overload Voltage (Max)": "150V"})
    comp = normalize_components(raw, [], {}, cache_ratings=cache)["r"]
    assert comp.voltage_limit_v == expected
    if expected:
        assert "√" in comp.voltage_limit_source


def test_verified_chip_resistors_check_code_value_and_power():
    folder = Path(__file__).resolve().parents[1] / "data/part_ratings"
    entries, errors = load_part_cache(folder, max_age_days=None)
    assert not errors
    selected = {k:v for k,v in entries.items() if v.get("manufacturer_part", "").startswith(("0402WGF","0603WAF"))}
    assert len(selected) == 27
    for sku, row in selected.items():
        mpn = row["manufacturer_part"]
        watts, vmax = (0.0625, 50) if mpn.startswith("0402") else (0.1,75)
        code = mpn[7:11]
        multiplier = {"K":.01,"J":.1, "0":1, "1":10, "2":100, "3":1000, "4":10000}
        ohms = int(code[:3]) * multiplier[code[-1]]
        assert row["resistance_ohm"] == pytest.approx(ohms)
        assert row["max_applicable_power_w"] == watts and row["voltage_max_v"] == vmax
        assert row["power_w"] is None and row["current_rating_a"] is None
        meta = json.loads((folder / f"{sku}.json").read_text(encoding="utf-8"))
        assert meta["part_url"].endswith(f"/{sku}.html") and "#page=5" in row["source_url"]
        attrs = {"Supplier Part": sku, "Manufacturer Part": mpn, "Power(Watts)": f"{watts}W",
                 "Value": f"{ohms:.4f}Ω", "Overload Voltage (Max)": f"{vmax*2}V"}
        comp = normalize_components(resistor(**attrs), [], {}, cache_ratings=entries)["r"]
        assert comp.voltage_limit_v == pytest.approx(min(vmax,(watts*ohms)**0.5))
        assert comp.voltage_limit_source.startswith(f"cache:{sku}")
        attrs["Manufacturer Part"] += "-unverified"
        conflict = normalize_components(resistor(**attrs), [], {}, cache_ratings=entries)["r"]
        assert conflict.voltage_limit_v is None
