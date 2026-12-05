from __future__ import annotations

import pytest

from margin_sentinel.normalize import Component
from margin_sentinel.rules import classify, evaluate, parse_rail_voltage, summarize

CFG = {
    "severity": {"violation_at": 1.0, "critical_at": 0.8},
    "checks": {"voltage": True, "power": True, "current": True},
    "rails": {"VBAT": 3.7},
    "rail_name_patterns": [
        r"^(?:VCC|VDD|VIN|VBUS|VSYS|VOUT|VREF|\+)?[_-]?(\d+)V(\d+)$",
        r"^(?:VCC|VDD|VIN|VBUS|VSYS|VOUT|VREF|\+)?[_-]?(\d+(?:\.\d+)?)V$",
    ],
}


def make_comp(**kwargs) -> Component:
    base = dict(
        component_id=kwargs.get("designator", "cid"),
        designator=kwargs.get("designator", "X1"),
        part="TEST",
        value="",
        pins={},
    )
    base.update(kwargs)
    return Component(**base)


@pytest.mark.parametrize(
    ("net", "expected"),
    [
        ("GND", 0.0),
        ("AGND", 0.0),
        ("VCC_5V", 5.0),
        ("3V3", 3.3),
        ("VIN_40V", 40.0),
        ("+12V", 12.0),
        ("VBAT", 3.7),
        ("SENSE", None),
        (None, None),
    ],
)
def test_parse_rail_voltage(net, expected):
    assert parse_rail_voltage(net, CFG) == expected


@pytest.mark.parametrize(
    ("ratio", "expected"),
    [(0.0, "pass"), (0.799, "pass"), (0.8, "critical"), (0.999, "critical"), (1.0, "violation")],
)
def test_classify_thresholds(ratio, expected):
    assert classify(ratio, CFG) == expected


def test_voltage_margin_pass_critical_and_violation():
    def finding(limit, rail):
        comp = make_comp(designator="C1", pins={"1": "GND", "2": rail}, voltage_limit_v=limit)
        return evaluate({"cid": comp}, CFG)[0]

    assert finding(50.0, "VCC_5V")["severity"] == "pass"
    assert finding(50.0, "VIN_40V")["severity"] == "critical"
    assert finding(50.0, "VIN_48V")["severity"] == "critical"
    violation = finding(40.0, "VIN_48V")
    assert violation["severity"] == "violation"
    assert violation["ratio"] == 1.2
    assert "必须更换耐压不低于 60 V" in violation["suggestion"]


def test_power_margin_uses_squared_voltage_and_fix_suggestion():
    r1 = make_comp(
        designator="R1",
        value="1kΩ",
        kind="resistor",
        resistance_ohm=1000.0,
        power_limit_w=0.1,
        pins={"1": "GND", "2": "VIN_48V"},
    )
    power = [f for f in evaluate({"cid": r1}, CFG) if f["rule"] == "power"][0]
    assert power["severity"] == "violation"
    assert power["ratio"] == pytest.approx(23.04)
    assert "2.88 W" in power["suggestion"]


def test_current_margin_only_runs_when_rating_available():
    rated = make_comp(
        designator="R1",
        value="1kΩ",
        kind="resistor",
        resistance_ohm=1000.0,
        voltage_limit_v=75.0,
        power_limit_w=0.1,
        current_limit_a=0.001,
        pins={"1": "GND", "2": "VCC_5V"},
    )
    findings = evaluate({"cid": rated}, CFG)
    current = [f for f in findings if f["rule"] == "current"][0]
    assert current["severity"] == "violation"
    assert current["ratio"] == pytest.approx(5.0)

    unrated = make_comp(
        designator="R2",
        value="1kΩ",
        kind="resistor",
        resistance_ohm=1000.0,
        voltage_limit_v=75.0,
        power_limit_w=0.1,
        pins={"1": "GND", "2": "VCC_5V"},
    )
    assert not [f for f in evaluate({"cid": unrated}, CFG) if f["rule"] == "current"]


def test_unknown_stress_and_missing_rating_are_never_silently_passed():
    unknown_rail = make_comp(
        designator="R3",
        value="100kΩ",
        kind="resistor",
        resistance_ohm=100000.0,
        voltage_limit_v=75.0,
        power_limit_w=0.1,
        pins={"1": "GND", "2": "SENSE"},
    )
    findings = evaluate({"cid": unknown_rail}, CFG)
    assert {f["rule"] for f in findings} == {"voltage", "power"}
    assert all(f["severity"] == "unknown" for f in findings)
    assert "SENSE" in findings[0]["basis"]
    assert "未配置 rail 电压" in findings[0]["basis"]

    missing = make_comp(designator="R4", pins={"1": "GND", "2": "VCC_5V"})
    missing_findings = evaluate({"cid": missing}, CFG)
    assert missing_findings[0]["severity"] == "unknown"
    assert "缺少最大额定电压" in missing_findings[0]["basis"]


def test_summarize_verdicts():
    assert summarize([])["verdict"] == "pass"

    critical = make_comp(
        designator="C1", pins={"1": "GND", "2": "VIN_40V"}, voltage_limit_v=50.0
    )
    assert summarize(evaluate({"cid": critical}, CFG))["verdict"] == "warn"

    violation = make_comp(
        designator="C1", pins={"1": "GND", "2": "VIN_48V"}, voltage_limit_v=40.0
    )
    summary = summarize(evaluate({"cid": violation}, CFG))
    assert summary["verdict"] == "fail"
    assert summary["by_severity"]["violation"] == 1


def test_operating_limit_does_not_apply_80_percent_derating():
    assert classify(0.92, CFG, "operating") == "pass"
    assert classify(1.0, CFG, "operating") == "pass"
    assert classify(1.01, CFG, "operating") == "violation"

    comp = make_comp(
        designator="U5",
        kind="module",
        pins={"1": "GND", "2": "3V3"},
        voltage_limit_v=3.6,
        voltage_limit_class="operating",
    )
    finding = evaluate({"cid": comp}, CFG)[0]
    assert finding["severity"] == "pass"
    assert finding["limit_class"] == "operating"
    assert "超出 100%" in finding["basis"]


def test_unknown_reason_and_inputs_are_structured():
    comp = make_comp(
        designator="U1",
        kind="ic",
        pins={"1": "GND", "2": "SENSE"},
    )
    finding = evaluate({"cid": comp}, CFG)[0]
    assert finding["unknown_reason"] == "missing_voltage_rating"
    assert finding["unknown_reason_label"] == "缺少最大额定电压属性"
    assert finding["inputs"]["unmapped_nets"] == ["pin 2 net SENSE"]

    unmapped = make_comp(
        designator="R1",
        value="1kΩ",
        kind="resistor",
        resistance_ohm=1000.0,
        power_limit_w=0.1,
        voltage_limit_v=75.0,
        pins={"1": "GND", "2": "SENSE"},
    )
    reasons = {f["rule"]: f["unknown_reason"] for f in evaluate({"cid": unmapped}, CFG)}
    assert reasons == {"voltage": "rail_unmapped", "power": "rail_unmapped"}


def test_unconnected_pins_do_not_block_stress():
    comp = make_comp(
        designator="C1",
        kind="capacitor",
        pins={"1": "GND", "2": "VCC_5V", "3": None, "4": ""},
        voltage_limit_v=50.0,
    )
    finding = evaluate({"cid": comp}, CFG)[0]
    assert finding["severity"] == "pass"
    assert finding["measured"] == "5 V"


def test_current_stress_unavailable_and_estimate():
    inductor = make_comp(
        designator="L1",
        value="4.7uH",
        kind="inductor",
        pins={"1": "GND", "2": "VCC_5V"},
        current_limit_a=2.8,
    )
    finding = [f for f in evaluate({"cid": inductor}, CFG) if f["rule"] == "current"][0]
    assert finding["unknown_reason"] == "current_stress_unavailable"

    inductor.current_estimate_a = 2.9
    finding = [f for f in evaluate({"cid": inductor}, CFG) if f["rule"] == "current"][0]
    assert finding["severity"] == "violation"
    assert finding["ratio"] == pytest.approx(2.9 / 2.8, rel=1e-3)
