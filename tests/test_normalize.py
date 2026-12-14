from __future__ import annotations

import pytest

from margin_sentinel.normalize import (
    Component,
    RatingInputError,
    detect_capacitor_profile,
    lookup_prop,
    normalize_components,
    parse_capacitance,
    parse_current,
    parse_inductance,
    parse_positive_rating,
    parse_power,
    parse_resistance,
    parse_tolerance,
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
    [
        ("50V", 50.0),
        ("5.5V", 5.5),
        ("100mV", 0.1),
        ("1kV", 1000.0),
        ("50 V", 50.0),
        ("3V~3.6V", 3.6),
        ("-0.3 ~ 6V", 6.0),
        ("4.65～5.5V", 5.5),
        (75, 75.0),
    ],
)
def test_parse_voltage(text, expected):
    assert parse_voltage(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("4.7uH", 4.7e-6), ("1uH", 1e-6), ("10nH", 10e-9), ("4u7H", 4.7e-6), ("10u", None)],
)
def test_parse_inductance(text, expected):
    assert parse_inductance(text) == pytest.approx(expected)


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


@pytest.mark.parametrize(
    ("text", "expected"),
    [("±10%", 10.0), ("1%", 1.0), ("5", 5.0), ("0.1%", 0.1), (None, None), ("abc", None)],
)
def test_parse_tolerance(text, expected):
    assert parse_tolerance(text) == expected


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
                "Tolerance": "±1%",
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
    assert r1.tolerance_pct == 1.0
    assert "Tolerance" in r1.tolerance_source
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
    assert comp.voltage_limit_source == "config:part_ratings[C21190]"
    assert comp.current_limit_source == "config:part_ratings[C21190]"


def test_supplier_and_manufacturer_aliases_apply_to_bom_then_props():
    raw = {
        "bom-wins": {
            "props": {
                "Designator": "R1",
                "Value": "1kΩ",
                "LCSC Part": "C-FROM-PROPS",
                "Mfr": "Props Manufacturer",
            },
            "pinInfoMap": {},
        },
        "props-fallback": {
            "props": {
                "Designator": "R2",
                "Value": "10kΩ",
                "Supplier Part": "C-PROP",
                "Brand": "Prop Brand",
            },
            "pinInfoMap": {},
        },
    }
    bom = [{"Designator": "R1", "LCSC Part #": "C-BOM", "Brand": "BOM Brand"}]

    comps = normalize_components(raw, bom, {})

    assert comps["bom-wins"].supplier_part == "C-BOM"
    assert comps["bom-wins"].manufacturer == "BOM Brand"
    assert comps["props-fallback"].supplier_part == "C-PROP"
    assert comps["props-fallback"].manufacturer == "Prop Brand"


def test_cache_fills_missing_ratings_with_cache_source():
    raw = {
        "cid1": {
            "props": {"Designator": "C1", "Value": "100nF"},
            "pinInfoMap": {},
        }
    }
    bom = [{"Designator": "C1", "Supplier Part": "C14663"}]
    comps = normalize_components(
        raw,
        bom,
        {},
        None,
        {"C14663": {"voltage_max_v": 50, "power_w": 0.5, "current_rating_a": 1.0}},
    )
    comp = comps["cid1"]
    assert comp.voltage_limit_v == 50.0
    assert comp.voltage_limit_source == "cache:C14663"
    assert comp.voltage_limit_class == "absolute"
    assert comp.power_limit_w == 0.5
    assert comp.power_limit_source == "cache:C14663"
    assert comp.current_limit_a == 1.0
    assert comp.current_limit_source == "cache:C14663"


def test_config_part_ratings_override_cache():
    raw = {"cid1": {"props": {"Designator": "C1", "Value": "100nF"}, "pinInfoMap": {}}}
    bom = [{"Designator": "C1", "Supplier Part": "C14663"}]
    comps = normalize_components(
        raw,
        bom,
        {"C14663": {"voltage_max_v": 25}},
        None,
        {"C14663": {"voltage_max_v": 50, "power_w": 0.5}},
    )
    comp = comps["cid1"]
    assert comp.voltage_limit_v == 25.0
    assert comp.voltage_limit_source == "config:part_ratings[C14663]"
    assert comp.power_limit_w == 0.5
    assert comp.power_limit_source == "cache:C14663"


def test_property_rating_overrides_config_and_cache():
    raw = {
        "cid1": {
            "props": {"Designator": "C1", "Value": "100nF", "Voltage Rating": "35V"},
            "pinInfoMap": {},
        }
    }
    bom = [{"Designator": "C1", "Supplier Part": "C14663"}]
    comps = normalize_components(
        raw,
        bom,
        {"C14663": {"voltage_max_v": 25}},
        None,
        {"C14663": {"voltage_max_v": 50, "current_rating_a": 1.0}},
    )
    comp = comps["cid1"]
    assert comp.voltage_limit_v == 35.0
    assert "property" in comp.voltage_limit_source
    assert comp.current_limit_a == 1.0
    assert comp.current_limit_source == "cache:C14663"


def test_cache_miss_leaves_ratings_unknown():
    raw = {"cid1": {"props": {"Designator": "C1", "Value": "100nF"}, "pinInfoMap": {}}}
    bom = [{"Designator": "C1", "Supplier Part": "C-UNKNOWN"}]
    comps = normalize_components(raw, bom, {}, None, {"C14663": {"voltage_max_v": 50}})
    comp = comps["cid1"]
    assert comp.voltage_limit_v is None
    assert comp.power_limit_w is None
    assert comp.current_limit_a is None
    assert comp.voltage_limit_source == ""


def test_component_to_dict_is_json_safe():
    comp = Component(component_id="x", designator="R1", pins={"1": None})
    data = comp.to_dict()
    assert data["pins"] == {"1": None}
    assert data["voltage_limit_v"] is None


def test_per_kind_rating_aliases():
    raw = {
        "cap": {"props": {"Designator": "C1", "Value": "10uF", "Voltage Rated": "25V"}, "pinInfoMap": {}},
        "res": {"props": {"Designator": "R1", "Value": "10kΩ", "Overload Voltage (Max)": "150V"}, "pinInfoMap": {}},
        "fet": {
            "props": {
                "Designator": "Q1",
                "Value": "",
                "Drain Source Voltage (Vdss)": "30V",
                "Continuous Drain Current (Id)": "5.8A",
                "Power Dissipation (Pd)": "1.4W",
            },
            "pinInfoMap": {},
        },
        "ind": {"props": {"Designator": "L1", "Value": "4.7uH", "Rated Current": "2.8A"}, "pinInfoMap": {}},
        "ic": {"props": {"Designator": "U5", "Value": "", "Voltage - Supply": "3V~3.6V"}, "pinInfoMap": {}},
        "usb": {"props": {"Designator": "USB1", "Value": "", "Voltage Rating": "5V"}, "pinInfoMap": {}},
    }
    comps = normalize_components(raw, [], {})
    assert comps["cap"].kind == "capacitor"
    assert comps["cap"].voltage_limit_v == 25.0
    assert comps["cap"].voltage_limit_class == "absolute"
    assert comps["res"].kind == "resistor"
    assert comps["res"].voltage_limit_v is None
    assert comps["res"].overload_voltage_v == 150.0
    assert comps["fet"].kind == "mosfet"
    assert comps["fet"].voltage_limit_v == 30.0
    assert comps["fet"].current_limit_a == 5.8
    assert comps["fet"].power_limit_w == 1.4
    assert comps["ind"].kind == "inductor"
    assert comps["ind"].current_limit_a == 2.8
    assert comps["ic"].kind == "module"
    assert comps["ic"].voltage_limit_v == 3.6
    assert comps["ic"].voltage_limit_class == "operating"
    assert comps["usb"].kind == "connector"
    assert comps["usb"].voltage_limit_v == 5.0
    assert comps["usb"].voltage_limit_class == "operating"


def test_current_estimates_fill_missing_stress_input():
    raw = {
        "ind": {"props": {"Designator": "L1", "Value": "4.7uH", "Rated Current": "2.8A"}, "pinInfoMap": {}},
    }
    comps = normalize_components(raw, [], {}, {"L1": 1.5})
    comp = comps["ind"]
    assert comp.current_limit_a == 2.8
    assert comp.current_estimate_a == 1.5
    assert comp.current_estimate_source == "config current_estimates"


@pytest.mark.parametrize(
    ("value", "field", "expected"),
    [
        (None, "voltage_max_v", None),
        (6, "voltage_max_v", 6.0),
        ("6", "voltage_max_v", 6.0),
        ("6 V", "voltage_max_v", 6.0),
        ("100mW", "power_w", 0.1),
        ("2A", "current_rating_a", 2.0),
    ],
)
def test_parse_positive_rating_accepts_numbers_and_units(value, field, expected):
    assert parse_positive_rating(value, field, "U1") == expected


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (-5.0, "voltage_max_v"),
        (0, "voltage_max_v"),
        ("abc", "voltage_max_v"),
        (float("nan"), "power_w"),
        (True, "current_rating_a"),
    ],
)
def test_parse_positive_rating_rejects_invalid_input_with_structured_error(value, field):
    with pytest.raises(RatingInputError) as excinfo:
        parse_positive_rating(value, field, "U1")
    assert field in str(excinfo.value)
    assert "大于 0" in str(excinfo.value)


def test_invalid_part_rating_in_config_is_rejected(tmp_path):
    from margin_sentinel.config import load_config

    path = tmp_path / "bad.json"
    path.write_text('{"part_ratings": {"C1": {"voltage_max_v": -5}}}', encoding="utf-8")
    with pytest.raises(ValueError, match="greater than 0"):
        load_config(path)


def test_led_forward_voltage_is_not_used_as_a_reverse_voltage_rating():
    from margin_sentinel.rules import evaluate

    raw = {
        "vf-only": {
            "props": {
                "Designator": "D1",
                "Value": "红色LED",
                "Description": "LED 0603",
                "Voltage - Forward (Vf) (Max)": "2.1V",
            },
            "pinInfoMap": {
                "1": {"net": "GND"},
                "2": {"net": "VCC_5V"},
            },
        },
        "vr": {
            "props": {
                "Designator": "D2",
                "Value": "红色LED",
                "Description": "LED 0603",
                "Reverse Voltage": "5V",
            },
            "pinInfoMap": {},
        },
    }
    comps = normalize_components(raw, [], {})
    led = comps["vf-only"]
    assert led.kind == "led"
    assert led.voltage_limit_v is None
    assert comps["vr"].voltage_limit_v == 5.0

    cfg = {
        "severity": {"violation_at": 1.0, "critical_at": 0.8},
        "checks": {"voltage": True, "power": True, "current": True},
        "rails": {"GND": 0.0, "VCC_5V": 5.0},
    }
    finding = [f for f in evaluate({"vf-only": led}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "missing_voltage_rating"
    assert finding["ratio"] is None


def test_invalid_model_rating_is_not_applied():
    from margin_sentinel.pipeline import _apply_extraction

    comp = Component(component_id="u1", designator="U1", supplier_part="C1")
    with pytest.raises(RatingInputError):
        _apply_extraction(comp, {"voltage_max_v": "6 V", "power_w": "oops"})
    assert comp.voltage_limit_v is None
    assert comp.power_limit_w is None


# ---- resistor working voltage beats overload voltage ---------------------------

def test_resistor_prefers_working_voltage_over_overload_voltage():
    # 0603 thick-film parts commonly list a 150 V short-pulse overload rating
    # and a 75 V continuous working voltage; the continuous limit is the one
    # the voltage rule must compare against.
    props = {
        "Designator": "R1",
        "Value": "1kΩ",
        "Overload Voltage (Max)": "150V",
        "Operating Voltage (Max)": "75V",
    }
    comp = normalize_components({"r1": {"props": props, "pinInfoMap": {}}}, [], {})["r1"]
    assert comp.kind == "resistor"
    assert comp.voltage_limit_v == 75.0
    assert "Operating Voltage (Max)" in comp.voltage_limit_source


@pytest.mark.parametrize(
    ("alias", "expected"),
    [
        ("Max. Working Voltage", 75.0),
        ("Max Working Voltage", 75.0),
        ("Working Voltage", 75.0),
        ("Rated Voltage", 75.0),
        ("Voltage Rating", 75.0),
        ("Voltage-Supply(Max)", 75.0),
    ],
)
def test_resistor_voltage_alias_fallbacks(alias, expected):
    props = {"Designator": "R2", "Value": "10kΩ", alias: f"{expected:g}V"}
    comp = normalize_components({"r2": {"props": props, "pinInfoMap": {}}}, [], {})["r2"]
    assert comp.voltage_limit_v == expected


# ---- capacitor profile detection -----------------------------------------------

@pytest.mark.parametrize(
    ("props", "expected"),
    [
        ({"Value": "100nF", "Type": "多层陶瓷电容"}, ""),
        ({"Value": "100nF", "Type": "贴片铝电解电容"}, "aluminum_electrolytic"),
        ({"Value": "10uF", "Description": "CAP Aluminum Electrolytic 25V"}, "aluminum_electrolytic"),
        ({"Value": "10uF", "Description": "CAP Tantalum 10uF 25V"}, "tantalum"),
        ({"Value": "100nF", "Type": "多层陶瓷电容", "Temperature Coefficient": "X7R"}, "ceramic_class2"),
        ({"Value": "100nF", "LCSC Part Name": "CL10A105KB8NNNC X5R 50V"}, "ceramic_class2"),
        ({"Value": "100nF", "Dielectric": "C0G (NP0)"}, ""),
        ({"Value": "100nF", "Description": "MLCC 16V0 X7R 105K"}, "ceramic_class2"),
    ],
)
def test_detect_capacitor_profile(props, expected):
    assert detect_capacitor_profile(props) == expected


def test_dielectric_code_must_be_a_whole_token():
    # "X5R" inside another word or a longer code is not a dielectric.
    assert detect_capacitor_profile({"Description": "RES 5X5RP 1K"}) == ""


def test_normalize_sets_profile_only_for_capacitors():
    raw = {
        "c1": {
            "props": {"Designator": "C1", "Value": "10uF", "Type": "铝电解电容"},
            "pinInfoMap": {},
        },
        "r1": {
            "props": {"Designator": "R1", "Value": "10kΩ", "Description": "铝电解 is not a resistor"},
            "pinInfoMap": {},
        },
    }
    comps = normalize_components(raw, [], {})
    assert comps["c1"].kind == "capacitor"
    assert comps["c1"].capacitor_profile == "aluminum_electrolytic"
    assert comps["r1"].kind == "resistor"
    assert comps["r1"].capacitor_profile == ""
    assert comps["c1"].to_dict()["capacitor_profile"] == "aluminum_electrolytic"
