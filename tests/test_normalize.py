from __future__ import annotations

import pytest

from margin_sentinel.normalize import (
    Component,
    lookup_prop,
    normalize_components,
    parse_capacitance,
    parse_current,
    parse_power,
    parse_resistance,
    parse_voltage,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1kΩ", 1000.0),
        ("4k7", 4700.0),
        ("10kΩ", 10000.0),
        ("100mΩ", 0.1),
        ("1MΩ", 1e6),
        ("0R0", 0.0),
        ("abc", None),
        (None, None),
    ],
)
def test_parse_resistance(text, expected):
    assert parse_resistance(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("100nF", 100e-9), ("4u7F", 4.7e-6), ("10pF", 10e-12), ("10n", None)],
)
def test_parse_capacitance(text, expected):
    assert parse_capacitance(text) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("50V", 50.0), ("5.5V", 5.5), ("100mV", 0.1), ("1kV", 1000.0), ("50 V", 50.0), (75, 75.0)],
)
def test_parse_voltage(text, expected):
    assert parse_voltage(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("100mW", 0.1), ("0.125W", 0.125), ("1W", 1.0), ("250uW", 250e-6), (0.25, 0.25)],
)
def test_parse_power(text, expected):
    assert parse_power(text) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("500mA", 0.5), ("1A", 1.0), ("500uA", 500e-6), ("0.5 A", 0.5), (2, 2.0)],
)
def test_parse_current(text, expected):
    assert parse_current(text) == expected


def test_lookup_prop_is_alias_and_punctuation_insensitive():
    props = {"voltage supply max": "75V", "Power(Watts)": "100mW"}
    assert lookup_prop(props, ["Voltage-Supply(Max)"]) == ("voltage supply max", "75V")
    assert lookup_prop(props, ["Power Rating", "Power(Watts)"]) == ("Power(Watts)", "100mW")
    assert lookup_prop(props, ["Voltage Rating"]) == (None, None)


def test_normalize_components_uses_bom_and_aliases():
    raw = {
        "cid-r1": {
            "props": {
                "Designator": "R1",
                "Device": "RES-0603",
                "Value": "10kΩ",
                "Voltage-Supply(Max)": "75V",
                "Power(Watts)": "100mW",
            },
            "pinInfoMap": {"1": {"net": "GND"}, "2": {"net": "VCC_5V"}},
        },
        "cid-c1": {
            "props": {"Designator": "C1", "Value": "100nF", "Voltage Rating": "50V"},
            "pinInfoMap": {"1": {"net": "GND"}, "2": {"net": "VCC_5V"}},
        },
    }
    bom = [
        {
            "Designator": "R1",
            "Manufacturer Part": "0603WAF1002T5E",
            "Supplier Part": "C25804",
            "Footprint": "R0603",
            "Manufacturer": "UNI-ROYAL",
            "Value": "10kΩ",
        }
    ]

    comps = normalize_components(raw, bom, {})

    r1 = comps["cid-r1"]
    assert r1.part == "0603WAF1002T5E"
    assert r1.supplier_part == "C25804"
    assert r1.kind == "resistor"
    assert r1.resistance_ohm == 10000.0
    assert r1.voltage_limit_v == 75.0
    assert r1.power_limit_w == 0.1
    assert r1.pins == {"1": "GND", "2": "VCC_5V"}
    assert "Voltage-Supply(Max)" in r1.voltage_limit_source

    c1 = comps["cid-c1"]
    assert c1.kind == "capacitor"
    assert c1.capacitance_f == pytest.approx(100e-9)
    assert c1.voltage_limit_v == 50.0


def test_normalize_components_part_ratings_override_only_fills_missing():
    raw = {
        "cid1": {
            "props": {"Designator": "R1", "Value": "1kΩ", "Power(Watts)": "0.1W"},
            "pinInfoMap": {},
        }
    }
    bom = [{"Designator": "R1", "Supplier Part": "C21190"}]
    comps = normalize_components(
        raw,
        bom,
        {"C21190": {"power_w": 0.25, "voltage_max_v": 75, "current_rating_a": 1.0}},
    )
    comp = comps["cid1"]
    assert comp.power_limit_w == 0.1
    assert "property" in comp.power_limit_source
    assert comp.voltage_limit_v == 75.0
    assert comp.current_limit_a == 1.0
    assert "part_ratings[C21190]" in comp.voltage_limit_source


def test_component_to_dict_is_json_safe():
    comp = Component(component_id="x", designator="R1", pins={"1": None})
    data = comp.to_dict()
    assert data["pins"] == {"1": None}
    assert data["voltage_limit_v"] is None
