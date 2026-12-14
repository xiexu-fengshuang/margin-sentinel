"""The model cannot promote an embedded number in another physical quantity."""
from __future__ import annotations

import pytest

from margin_sentinel.evidence import match_rating
from margin_sentinel.normalize import Component
from margin_sentinel.pipeline import _apply_extraction


@pytest.mark.parametrize("row,field,value,reason", [
    ("Slew rate 20 V/µs", "voltage_max_v", 20, "derived_unit"),
    ("增益 20 V ／ V", "voltage_max_v", 20, "derived_unit"),
    ("noise 6 mV / √Hz", "voltage_max_v", 0.006, "derived_unit"),
    ("6 V²", "voltage_max_v", 6, "derived_unit"),
    ("Area 6 V·µs", "voltage_max_v", 6, "derived_unit"),
    ("6 V per second", "voltage_max_v", 6, "derived_unit"),
    ("6 V s⁻¹", "voltage_max_v", 6, "derived_unit"),
    ("Slope 2 W ∕ °C", "power_w", 2, "derived_unit"),
    ("Thermal 250 mW/K", "power_w", .25, "derived_unit"),
    ("Density 4 W m^-2", "power_w", 4, "derived_unit"),
    ("VOUT ≤ VIN + 0.3 V", "voltage_max_v", 0.3, "ambiguous_number"),
    ("VOUT ≤ VIN ＋ 0.3 V", "voltage_max_v", 0.3, "ambiguous_number"),
    ("VGS(th) 1.4 V", "voltage_max_v", 1.4, "not_absolute_or_rated"),
    ("Gate Threshold Voltage 1.4 V", "voltage_max_v", 1.4, "not_absolute_or_rated"),
    ("Voltage 0,6 V", "voltage_max_v", 6, "ambiguous_number"),
    ("Voltage − 6 V", "voltage_max_v", 6, "ambiguous_number"),
    ("Voltage ±6 V", "voltage_max_v", 6, "ambiguous_number"),
    ("Voltage 2 500 mV", "voltage_max_v", .5, "ambiguous_number"),
    ("Power 1/4 W", "power_w", 4, "ambiguous_number"),
    ("Power 1 ⁄ 8 W", "power_w", 8, "ambiguous_number"),
    ("VIN 6 V to 12 V", "voltage_max_v", 6, "range_lower_bound"),
    ("VIN 6V～12V", "voltage_max_v", 6, "range_lower_bound"),
    ("VIN 6V – 12V", "voltage_max_v", 6, "range_lower_bound"),
    ("Recommended supply 6 V", "voltage_max_v", 6, "not_absolute_or_rated"),
    ("Test conditions\nVIN 6 V", "voltage_max_v", 6, "not_absolute_or_rated"),
    ("出厂测试电压 6 V", "voltage_max_v", 6, "not_absolute_or_rated"),
    ("Nominal power 6 W", "power_w", 6, "not_absolute_or_rated"),
])
def test_lookalikes_cannot_be_used_as_ratings(row, field, value, reason):
    component = Component("one", "X1")
    result = _apply_extraction(component, {field: value}, source_section={field: "Absolute Maximum Ratings"},
                               limit_class={field: "absolute_max"}, datasheet_text="Absolute Maximum Ratings\n" + row)
    assert result["rejected"] == {field: reason}
    assert result["applied"] == []
    assert component.voltage_limit_v is component.power_limit_w is None


@pytest.mark.parametrize("row", [
    "输入电压 0 V 至 6 V", "VIN -0.3 ~ 6 V", "VIN 1.8 V - 6 V", "VIN 1.8 V to 6 V",
    "DC rated voltage 6000mV", "额定电压 6 V（直流）", "VIN 6 V, Tj = 25 °C",
])
def test_explicit_valid_upper_endpoint_still_matches(row):
    result = match_rating("Absolute maximum ratings\n"+row, 6.0, "voltage_max_v", "")
    assert result["match"] == "rating_context" and result["line"] == 2


def test_prefers_a_real_rating_over_a_different_dimension():
    text = "Absolute maximum ratings\nSlope 7 V/µs\nVIN maximum 7 V"
    assert match_rating(text, 7, "voltage_max_v", "")["line"] == 3
