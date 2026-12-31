"""Independent terminal labels may support a draft. They never authorize a rail."""
from copy import deepcopy

import pytest

from margin_sentinel.normalize import Component
from margin_sentinel.rail_pins import corroborate


def part(net, *labels, ref="J1", kind="connector", start=1):
    names = {str(i): label for i, label in enumerate(labels, start)}
    return Component("id-" + ref, ref, kind=kind, pins=dict.fromkeys(names, net), pin_names=names)


@pytest.mark.parametrize("net, labels, expected", [
    ("VCC3_3", ("3.3V_1", "3.3V_2"), 3.3),
    ("VCC5", ("+5V_1", "5V_2"), 5.0),
    ("VCC12", ("12V_1", "12V_2"), 12.0),
    ("+VCCPRIM_P82V", ("VCCHSIO_0P82_1", "VCCPRIM_CORE_0P82_4"), 0.82),
])
def test_whole_names_require_two_labeled_terminals(net, labels, expected):
    c = part(net, *labels)
    parts = {"id": c}
    original = deepcopy(parts)
    assert corroborate(parts) == {net: {"voltage_v": expected, "pins": [
        {"ref": "J1", "number": str(i), "pin": label} for i, label in enumerate(labels, 1)
    ]}}
    assert parts == original


def test_signal_names_and_numbered_domains_are_not_assumptions():
    for net in ("VDD10_1", "VDD33_1", "V_SM", "+VCCCORE", "V12MOS", "+VDD2_EDGECAP",
                "VCC5_EN", "EN_VCC5", "VCC5V", "VCC5_1", "-VCC5", "+-VCC5", "VCC5#"):
        assert not corroborate({"j": part(net, "5V_1", "5V_2")})


def test_ratings_non_terminal_text_and_indices_do_not_vote():
    c = part("VCC12", "12V_1", "+12V1", "+12V2", "12V_MAX", "VIN", "12", "rated 12V")
    c.voltage_limit_v = 12
    c.props = {"Rated Voltage": "12V"}
    assert not corroborate({"j": c, "passive": part("VCC12", "12V", "12V", kind="capacitor")})
    assert not corroborate({"j": part("VCC12", "12V_MAX", "12V_EN", "SENSE_12V", "12V±5%")})


def test_duplicate_symbols_and_blank_identifiers_do_not_supply_a_second_terminal():
    c = part("VCC5", "5V_1")
    assert not corroborate({"a": c, "b": deepcopy(c), "c": part("VCC5", "5V_2", ref="J2")})
    assert not corroborate({"a": c, "b": part("VCC5", "5V_2", ref="", start=2)})
    b = part("VCC5", "5V_2", ref="J2", kind="ic", start=2)
    assert len(corroborate({"a": c, "b": b, "c": deepcopy(c)})["VCC5"]["pins"]) == 2


def test_counterevidence_blocks_only_its_own_net():
    good = part("VCC5", "5V_1", "5V_2")
    other = part("VCC12", "12V_1", "12V_2", ref="J3")
    for label in ("-5V", "−5V_2", "3.3V_3", "+12V", "+12V2", "0V", "GND", "VSS_2",
                  "VCC_3P3", "VCCDUSB_0P82", "VDD_1.8V", "VDDIO1P8", "- 5 V", "3V3"):
        bad = part("VCC5", label, ref="U1", kind="ic")
        assert set(corroborate({"j": good, "k": other, "u": bad})) == {"VCC12"}, label
        assert set(corroborate({"u": bad, "k": other, "j": good})) == {"VCC12"}, label
