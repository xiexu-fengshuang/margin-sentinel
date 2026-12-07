from __future__ import annotations

import json
from typing import Any

import pytest

from margin_sentinel.normalize import normalize_components
from margin_sentinel.report import _redact_finding
from margin_sentinel.rules import evaluate
from margin_sentinel.topology import apply_current_estimates

CFG = {
    "severity": {"violation_at": 1.0, "critical_at": 0.8},
    "checks": {"voltage": True, "power": True, "current": True},
    "rails": {"VCC_5V": 5.0, "GND": 0.0},
}


def _component(
    designator: str,
    pins: dict[str, str | None],
    *,
    pin_names: dict[str, str] | None = None,
    **props: Any,
) -> dict[str, Any]:
    pin_names = pin_names or {}
    pin_info = {}
    for number, net in pins.items():
        pin_info[str(number)] = {
            "name": pin_names.get(str(number), str(number)),
            "number": str(number),
            "net": net,
        }
    return {
        "props": {"Designator": designator, **props},
        "pinInfoMap": pin_info,
    }


def _led_branch(**led_props: Any) -> dict[str, Any]:
    props = {
        "Value": "LED",
        "LCSC Part Name": "翠绿 LED",
        "Forward Voltage": "2.0V",
        "Forward Current": "20mA",
        **led_props,
    }
    return {
        "r1": _component(
            "R1",
            {"1": "VCC_5V", "2": "LED_A"},
            Value="1kΩ",
            **{"Current Rating": "10mA"},
        ),
        "led1": _component(
            "LED1",
            {"1": "LED_A", "2": "GND"},
            pin_names={"1": "A", "2": "K"},
            **props,
        ),
    }


def _normalize(raw: dict[str, Any], cfg: dict[str, Any] | None = None, estimates=None):
    cfg = cfg or CFG
    comps = normalize_components(raw, [], {}, estimates or {})
    apply_current_estimates(comps, cfg)
    return comps


def _current(comps, designator: str) -> dict[str, Any]:
    return [
        finding
        for finding in evaluate(comps, CFG)
        if finding["rule"] == "current" and finding["designator"] == designator
    ][0]


def test_led_series_resistor_estimates_current_with_property_vf():
    comps = _normalize(_led_branch())

    led = comps["led1"]
    resistor = comps["r1"]
    assert led.current_estimate_a == pytest.approx(0.003)
    assert resistor.current_estimate_a == pytest.approx(0.003)
    assert led.current_estimate_source == "topology:led_series"
    assert resistor.current_estimate_source == "topology:led_series"
    assert led.current_estimate_estimated is True
    assert led.current_estimate_evidence["vf_source"] == "property"
    assert led.current_estimate_evidence["supply_net"] == "VCC_5V"
    assert led.current_estimate_evidence["return_net"] == "GND"

    finding = _current(comps, "LED1")
    assert finding["severity"] == "pass"
    assert finding["measured"] == "3 mA（估算）"
    assert finding["estimated"] is True
    assert finding["assumptions"] == led.current_estimate_assumptions
    assert "topology:led_series" in finding["measured_source"]
    assert "来源 topology:led_series" in finding["basis"]
    assert finding["inputs"]["estimated"] is True
    assert finding["inputs"]["current_estimate_source"] == "topology:led_series"

    resistor_finding = _current(comps, "R1")
    assert resistor_finding["measured"] == "3 mA（估算）"
    assert resistor_finding["estimated"] is True


def test_missing_vf_uses_documented_default_assumption():
    comps = _normalize(_led_branch(**{"Forward Voltage": None}))
    led = comps["led1"]

    assert led.current_estimate_a == pytest.approx(0.003)
    assert led.current_estimate_evidence["vf_v"] == 2.0
    assert led.current_estimate_evidence["vf_source"] == "assumed_default"
    assumption = led.current_estimate_assumptions[0]
    assert "2 V" in assumption
    assert "假设" in assumption
    assert "手册" in assumption

    finding = _current(comps, "LED1")
    assert finding["measured"] == "3 mA（估算）"
    assert finding["estimated"] is True


def test_vf_property_units_are_parsed():
    comps = _normalize(_led_branch(**{"Forward Voltage": "2000 mV"}))
    assert comps["led1"].current_estimate_a == pytest.approx(0.003)
    assert "2000 mV" in comps["led1"].current_estimate_assumptions[0]


def test_vf_range_uses_lower_bound_for_worst_case_current():
    comps = _normalize(_led_branch(**{"Forward Voltage": "1.8~2.2V"}))
    led = comps["led1"]

    assert led.current_estimate_a == pytest.approx((5.0 - 1.8) / 1000.0)
    assert led.current_estimate_evidence["vf_v"] == 1.8
    assert "取较低值" in led.current_estimate_assumptions[0]


def test_multiple_series_resistors_are_not_guessed():
    raw = _led_branch()
    raw["r2"] = _component(
        "R2",
        {"1": "LED_A", "2": "GND"},
        Value="1kΩ",
        **{"Current Rating": "10mA"},
    )

    comps = _normalize(raw)

    assert comps["led1"].current_estimate_a is None
    assert comps["r1"].current_estimate_a is None
    finding = _current(comps, "LED1")
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "current_stress_unavailable"


def test_parallel_bypass_across_led_is_not_guessed():
    raw = _led_branch()
    raw["r2"] = _component(
        "R2",
        {"1": "LED_A", "2": "GND"},
        Value="10kΩ",
        **{"Current Rating": "10mA"},
    )

    comps = _normalize(raw)

    assert comps["led1"].current_estimate_a is None
    assert comps["r1"].current_estimate_a is None
    assert _current(comps, "LED1")["unknown_reason"] == "current_stress_unavailable"


def test_extra_pin_on_middle_net_is_not_guessed():
    raw = _led_branch()
    raw["u1"] = _component(
        "U1",
        {"1": "LED_A", "2": "GND"},
        pin_names={"1": "IN", "2": "GND"},
        Value="IC",
        **{"Current Rating": "1mA", "Supply Voltage (Max)": "5V"},
    )

    comps = _normalize(raw)

    assert comps["led1"].current_estimate_a is None
    assert comps["r1"].current_estimate_a is None
    finding = _current(comps, "LED1")
    assert finding["unknown_reason"] == "current_stress_unavailable"


def test_open_or_reverse_biased_led_branch_is_not_guessed():
    open_raw = _led_branch()
    open_raw["led1"]["pinInfoMap"]["2"]["net"] = None
    open_comps = _normalize(open_raw)
    assert open_comps["led1"].current_estimate_a is None
    assert _current(open_comps, "LED1")["unknown_reason"] == "current_stress_unavailable"

    reverse_raw = _led_branch()
    reverse_raw["led1"]["pinInfoMap"]["1"]["name"] = "K"
    reverse_raw["led1"]["pinInfoMap"]["2"]["name"] = "A"
    reverse_comps = _normalize(reverse_raw)
    assert reverse_comps["led1"].current_estimate_a is None


def test_led_without_anode_cathode_pin_names_is_not_guessed():
    raw = _led_branch()
    raw["led1"]["pinInfoMap"]["1"]["name"] = "1"
    raw["led1"]["pinInfoMap"]["2"]["name"] = "2"

    comps = _normalize(raw)

    assert comps["led1"].current_estimate_a is None
    assert _current(comps, "LED1")["unknown_reason"] == "current_stress_unavailable"


def test_divider_resistors_with_known_midpoint_estimate_their_own_current():
    cfg = {
        **CFG,
        "rails": {"VCC_5V": 5.0, "MID": 2.5, "GND": 0.0},
    }
    raw = {
        "r1": _component(
            "R1",
            {"1": "VCC_5V", "2": "MID"},
            Value="1kΩ",
            **{"Current Rating": "10mA"},
        ),
        "r2": _component(
            "R2",
            {"1": "MID", "2": "GND"},
            Value="1kΩ",
            **{"Current Rating": "10mA"},
        ),
    }

    comps = _normalize(raw, cfg)

    for designator in ("R1", "R2"):
        comp = comps[designator.lower()]
        assert comp.current_estimate_a == pytest.approx(0.0025)
        assert comp.current_estimate_source == "topology:divider"
        assert comp.current_estimate_estimated is True
        assert comp.current_estimate_evidence["topology"] == "divider"
        assert any(
            "不推断分压中点负载电流" in assumption
            for assumption in comp.current_estimate_assumptions
        )
        finding = [
            item
            for item in evaluate(comps, cfg)
            if item["rule"] == "current" and item["designator"] == designator
        ][0]
        assert finding["measured"] == "2.5 mA（估算）"
        assert finding["estimated"] is True
        assert "topology:divider" in finding["measured_source"]


def test_divider_with_unknown_midpoint_is_not_guessed():
    raw = {
        "r1": _component(
            "R1",
            {"1": "VCC_5V", "2": "MID"},
            Value="1kΩ",
            **{"Current Rating": "10mA"},
        ),
        "r2": _component(
            "R2",
            {"1": "MID", "2": "GND"},
            Value="1kΩ",
            **{"Current Rating": "10mA"},
        ),
    }

    comps = _normalize(raw)

    assert comps["r1"].current_estimate_a is None
    assert comps["r2"].current_estimate_a is None
    for designator in ("R1", "R2"):
        finding = _current(comps, designator)
        assert finding["severity"] == "unknown"
        assert finding["unknown_reason"] == "current_stress_unavailable"
        assert "MID" in finding["measured_source"]


def test_config_current_estimate_takes_precedence_over_topology():
    comps = _normalize(_led_branch(), estimates={"LED1": 0.01})
    led = comps["led1"]

    assert led.current_estimate_a == pytest.approx(0.01)
    assert led.current_estimate_source == "config current_estimates"
    assert led.current_estimate_estimated is False
    assert led.current_estimate_assumptions == []

    finding = _current(comps, "LED1")
    assert finding["measured"] == "10 mA"
    assert finding["measured_source"] == "配置电流估算 config current_estimates = 10 mA"
    assert finding["estimated"] is False
    assert finding["assumptions"] == []


def test_redacted_finding_does_not_leak_topology_net_names():
    comps = _normalize(_led_branch())
    clean = _redact_finding(_current(comps, "LED1"))

    text = json.dumps(clean, ensure_ascii=False)
    assert "VCC_5V" not in text
    assert "LED_A" not in text
    assert "GND" not in text
    assert clean["estimated"] is True
    assert clean["assumptions"] == ["（估算假设中的网络明细已脱敏）"]
    assert clean["inputs"]["assumptions"] == ["（估算假设中的网络明细已脱敏）"]
    assert "topology" not in clean["inputs"]


# ---- what the assumptions tell the reader -----------------------------------------

def test_missing_vf_note_explains_direction_of_error_without_a_fixed_percentage():
    comps = _normalize(_led_branch(**{"Forward Voltage": None}))
    assumption = comps["led1"].current_estimate_assumptions[0]

    assert "Vf 越低电流越大" in assumption
    assert "电源余量" in assumption
    # the error depends on the headroom, so no single percentage is promised
    assert "%" not in assumption


def test_divider_assumptions_warn_about_active_drivers():
    cfg = {**CFG, "rails": {"VCC_5V": 5.0, "MID": 2.5, "GND": 0.0}}
    raw = {
        "r1": _component(
            "R1", {"1": "VCC_5V", "2": "MID"}, Value="1kΩ", **{"Current Rating": "10mA"}
        ),
        "r2": _component(
            "R2", {"1": "MID", "2": "GND"}, Value="1kΩ", **{"Current Rating": "10mA"}
        ),
    }
    comps = _normalize(raw, cfg)

    for designator in ("r1", "r2"):
        text = " ".join(comps[designator].current_estimate_assumptions)
        assert "有源器件" in text
        assert "可能明显高于" in text
        assert "上拉" in text
    # the estimate itself is unchanged: only the wording grew
    assert comps["r1"].current_estimate_a == pytest.approx(0.0025)


# ---- switching estimation off ----------------------------------------------------

def _divider_branch() -> tuple[dict[str, Any], dict[str, Any]]:
    cfg = {**CFG, "rails": {"VCC_5V": 5.0, "MID": 2.5, "GND": 0.0}}
    raw = {
        "r1": _component(
            "R1", {"1": "VCC_5V", "2": "MID"}, Value="1kΩ", **{"Current Rating": "10mA"}
        ),
        "r2": _component(
            "R2", {"1": "MID", "2": "GND"}, Value="1kΩ", **{"Current Rating": "10mA"}
        ),
    }
    return raw, cfg


def test_topology_disabled_yields_no_estimates():
    raw, cfg = _divider_branch()
    comps = _normalize(raw, {**cfg, "topology": {"enabled": False}})

    assert comps["r1"].current_estimate_a is None
    assert comps["r2"].current_estimate_a is None
    assert not comps["r1"].current_estimate_source
    assert [f for f in evaluate(comps, cfg) if f.get("estimated")] == []


def test_each_topology_kind_can_be_switched_off_separately():
    raw, cfg = _divider_branch()
    # divider off: neither resistor is estimated (the LED pass finds no LED here)
    comps = _normalize(raw, {**cfg, "topology": {"divider": False}})
    assert comps["r1"].current_estimate_a is None
    assert comps["r2"].current_estimate_a is None

    # LED off only: divider estimates still appear
    comps = _normalize(raw, {**cfg, "topology": {"led_series": False}})
    assert comps["r1"].current_estimate_source == "topology:divider"

    # LED branch on and off
    assert _normalize(_led_branch())["led1"].current_estimate_source == "topology:led_series"
    comps = _normalize(_led_branch(), {**CFG, "topology": {"led_series": False}})
    assert comps["led1"].current_estimate_a is None
    assert comps["r1"].current_estimate_a is None


def test_switching_topology_off_keeps_explicit_config_estimates():
    comps = _normalize(
        _led_branch(), {**CFG, "topology": {"enabled": False}}, estimates={"LED1": 0.01}
    )

    assert comps["led1"].current_estimate_a == pytest.approx(0.01)
    assert comps["led1"].current_estimate_source == "config current_estimates"


def test_topology_switch_result_is_returned_for_the_report():
    from margin_sentinel.topology import apply_current_estimates as apply

    raw, cfg = _divider_branch()
    comps = normalize_components(raw, [], {}, {})
    assert apply(comps, cfg)["divider"] == 2
    assert apply(comps, {**cfg, "topology": {"enabled": False}}) == {"led_series": 0, "divider": 0}
