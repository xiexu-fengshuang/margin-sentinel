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
    assert "耐压严格大于 60 V" in violation["suggestion"]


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
    assert summarize([])["verdict"] == "incomplete"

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


def test_same_net_two_pins_are_unknown_not_zero_stress():
    comp = make_comp(
        designator="R1",
        value="1kΩ",
        kind="resistor",
        resistance_ohm=1000.0,
        voltage_limit_v=50.0,
        power_limit_w=0.1,
        pins={"1": "VCC_5V", "2": "VCC_5V"},
    )
    findings = evaluate({"r1": comp}, CFG)
    assert {f["rule"] for f in findings} == {"voltage", "power"}
    assert all(f["severity"] == "unknown" for f in findings)
    assert all(f["unknown_reason"] == "zero_voltage_differential" for f in findings)
    assert all(f["ratio"] is None for f in findings)
    assert "同一网络" in findings[0]["basis"]


def test_different_nets_at_same_declared_voltage_are_unknown():
    comp = make_comp(
        designator="R2",
        value="10kΩ",
        kind="resistor",
        resistance_ohm=10000.0,
        voltage_limit_v=50.0,
        power_limit_w=0.1,
        pins={"1": "MCU_RST", "2": "3V3"},
    )
    cfg = dict(CFG)
    cfg["rails"] = {"MCU_RST": 3.3}
    findings = evaluate({"r2": comp}, cfg)
    assert all(f["severity"] == "unknown" for f in findings)
    assert all(f["unknown_reason"] == "zero_voltage_differential" for f in findings)
    assert "不同网络的声明电压相同" in findings[0]["basis"]


def test_zero_ohm_resistor_is_unknown_and_never_divides_by_zero():
    comp = make_comp(
        designator="R5",
        value="0Ω",
        kind="resistor",
        resistance_ohm=0.0,
        voltage_limit_v=50.0,
        power_limit_w=0.1,
        current_limit_a=2.0,
        pins={"1": "GND", "2": "VCC_5V"},
    )
    findings = evaluate({"r5": comp}, CFG)
    power = [f for f in findings if f["rule"] == "power"][0]
    current = [f for f in findings if f["rule"] == "current"][0]
    assert power["severity"] == "unknown"
    assert power["unknown_reason"] == "zero_resistance"
    assert current["severity"] == "unknown"
    assert current["unknown_reason"] == "zero_resistance"


def test_current_estimate_takes_precedence_over_zero_ohm():
    comp = make_comp(
        designator="R6",
        value="0Ω",
        kind="resistor",
        resistance_ohm=0.0,
        voltage_limit_v=50.0,
        power_limit_w=0.1,
        current_limit_a=2.0,
        current_estimate_a=2.5,
        current_estimate_source="config current_estimates",
        pins={"1": "GND", "2": "VCC_5V"},
    )
    current = [f for f in evaluate({"r6": comp}, CFG) if f["rule"] == "current"][0]
    assert current["severity"] == "violation"
    assert current["ratio"] == pytest.approx(1.25)


def test_multi_rail_ic_over_single_limit_is_unknown_not_violation():
    comp = make_comp(
        designator="U9",
        component_id="u9",
        kind="ic",
        voltage_limit_v=3.6,
        pins={"1": "VCC_5V", "2": "GND", "3": "3V3"},
    )
    finding = [f for f in evaluate({"u9": comp}, CFG) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "multi_rail_ambiguous"
    assert finding["inputs"]["distinct_potentials"] == 2
    assert finding["inputs"]["stress_mode"] == "to_ground"


def test_multi_rail_between_80_and_100_percent_stays_critical_by_single_limit_rule():
    comp = make_comp(
        designator="U10",
        component_id="u10",
        kind="ic",
        voltage_limit_v=6.0,
        pins={"1": "VCC_5V", "2": "GND", "3": "3V3"},
    )
    finding = [f for f in evaluate({"u10": comp}, CFG) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "critical"
    assert finding["ratio"] == pytest.approx(0.8333)
    assert finding["unknown_reason"] is None
    assert finding["inputs"]["distinct_potentials"] == 2

    comp.voltage_limit_v = 4.0
    finding = [f for f in evaluate({"u10": comp}, CFG) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "multi_rail_ambiguous"


def test_multi_domain_below_critical_is_unknown_not_silent_pass():
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "GND": 0.0, "VDD": 3.0, "IO_A": 3.5, "IO_B": 4.0}
    comp = make_comp(
        designator="U11",
        component_id="u11",
        kind="ic",
        voltage_limit_v=6.0,
        pins={"1": "VDD", "2": "IO_A", "3": "GND"},
    )
    finding = [f for f in evaluate({"u11": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "multi_rail_understated"
    assert finding["ratio"] is None
    assert finding["measured"] == "3.5 V"

    comp.pins = {"1": "VDD", "2": "IO_B", "3": "GND"}
    finding = [f for f in evaluate({"u11": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "multi_rail_understated"
    assert finding["measured"] == "4 V"

    single = make_comp(
        designator="U12",
        component_id="u12",
        kind="ic",
        voltage_limit_v=6.0,
        pins={"1": "VDD", "2": "GND"},
    )
    assert [f for f in evaluate({"u12": single}, cfg) if f["rule"] == "voltage"][0][
        "severity"
    ] == "pass"


def test_multi_domain_guard_has_lower_bound():
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "GND": 0.0, "VCC_5V": 5.0, "3V3": 3.3}
    comp = make_comp(
        designator="U13",
        component_id="u13",
        kind="ic",
        voltage_limit_v=30.0,
        pins={"1": "VCC_5V", "2": "GND", "3": "3V3"},
    )
    finding = [f for f in evaluate({"u13": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "pass"
    assert finding["ratio"] == pytest.approx(0.1667)
    assert finding["unknown_reason"] is None

    comp.voltage_limit_v = 12.0
    comp.voltage_limit_class = "operating"
    finding = [f for f in evaluate({"u13": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "pass"
    assert finding["ratio"] == pytest.approx(0.4167)

    comp.voltage_limit_v = 16.0
    finding = [f for f in evaluate({"u13": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "pass"
    assert finding["ratio"] == pytest.approx(0.3125)


@pytest.mark.parametrize(
    "kind",
    ["resistor", "capacitor", "inductor", "diode", "led", "fuse", "other"],
)
def test_two_pin_load_kinds_use_differential_mode(kind):
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "A": 5.0, "B": 3.3}
    comp = make_comp(
        designator="X2",
        component_id="x2",
        kind=kind,
        voltage_limit_v=6.0,
        pins={"1": "A", "2": "B"},
    )
    finding = [f for f in evaluate({"x2": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "pass"
    assert finding["measured"] == "1.7 V"
    assert finding["ratio"] == pytest.approx(0.2833)
    assert finding["inputs"]["stress_mode"] == "differential"


@pytest.mark.parametrize("kind", ["connector", "switch"])
def test_two_pin_contact_kinds_use_ground_reference(kind):
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "A": 48.0, "B": 33.0}
    comp = make_comp(
        designator="X4",
        component_id="x4",
        kind=kind,
        voltage_limit_v=40.0,
        voltage_limit_class="operating",
        pins={"1": "A", "2": "B"},
    )
    finding = [f for f in evaluate({"x4": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "violation"
    assert finding["measured"] == "48 V"
    assert finding["ratio"] == pytest.approx(1.2)
    assert finding["inputs"]["stress_mode"] == "to_ground"


def test_two_pin_buzzer_uses_terminal_differential():
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "A": 48.0, "B": 33.0}
    comp = make_comp(
        designator="BZ1",
        component_id="bz1",
        kind="buzzer",
        voltage_limit_v=5.0,
        voltage_limit_class="operating",
        pins={"1": "A", "2": "B"},
    )
    finding = [f for f in evaluate({"bz1": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "violation"
    assert finding["measured"] == "15 V"
    assert finding["ratio"] == pytest.approx(3.0)
    assert finding["inputs"]["stress_mode"] == "differential"


@pytest.mark.parametrize(
    "kind",
    ["resistor", "capacitor", "inductor", "diode", "led", "fuse", "other"],
)
@pytest.mark.parametrize("package_pins", [3, 4])
def test_spare_package_pins_do_not_change_two_terminal_stress(kind, package_pins):
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "A": 48.0, "B": 33.0}
    pins = {"1": "A", "2": "B"}
    for number in range(3, package_pins + 1):
        pins[str(number)] = "<unconnected>"
    comp = make_comp(
        designator="X5",
        component_id="x5",
        kind=kind,
        voltage_limit_v=40.0,
        voltage_limit_class="operating",
        pins=pins,
    )
    finding = [f for f in evaluate({"x5": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "pass"
    assert finding["measured"] == "15 V"
    assert finding["ratio"] == pytest.approx(0.375)
    assert finding["inputs"]["stress_mode"] == "differential"


@pytest.mark.parametrize("kind", ["ic", "module", "mosfet"])
def test_supply_domain_kind_with_two_connected_pins_stays_ground_referenced(kind):
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "GND": 0.0, "A": 5.0, "B": 3.3}
    comp = make_comp(
        designator="U20",
        component_id="u20",
        kind=kind,
        voltage_limit_v=3.5,
        pins={"1": "A", "2": "B"},
    )
    finding = [f for f in evaluate({"u20": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["inputs"]["stress_mode"] == "to_ground"
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "multi_rail_ambiguous"


def test_three_pin_connector_with_spare_pin_stays_ground_referenced():
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "A": 48.0, "B": 33.0}
    comp = make_comp(
        designator="J3",
        component_id="j3",
        kind="connector",
        voltage_limit_v=40.0,
        voltage_limit_class="operating",
        pins={"1": "A", "2": "B", "3": "<unconnected>"},
    )
    finding = [f for f in evaluate({"j3": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "violation"
    assert finding["measured"] == "48 V"
    assert finding["ratio"] == pytest.approx(1.2)
    assert finding["inputs"]["stress_mode"] == "to_ground"


@pytest.mark.parametrize("kind", ["capacitor", "other"])
@pytest.mark.parametrize(
    "pins",
    [
        {"1": "A", "2": "<unconnected>"},
        {"1": "A", "2": "<unconnected>", "3": "<unconnected>"},
        {"1": None, "2": None},
    ],
)
def test_fewer_than_two_connected_terminals_is_insufficient(kind, pins):
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "A": 5.0}
    comp = make_comp(
        designator="X6",
        component_id="x6",
        kind=kind,
        voltage_limit_v=6.0,
        pins=pins,
    )
    finding = [f for f in evaluate({"x6": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "insufficient_pins"
    assert finding["inputs"]["stress_mode"] == "to_ground"


@pytest.mark.parametrize("kind", ["ic", "module", "mosfet", "other"])
def test_multi_pin_devices_use_ground_reference(kind):
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "GND": 0.0, "A": 5.0, "B": 3.3}
    comp = make_comp(
        designator="U14",
        component_id="u14",
        kind=kind,
        voltage_limit_v=6.0,
        pins={"1": "A", "2": "B", "3": "GND"},
    )
    finding = [f for f in evaluate({"u14": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["measured"] == "5 V"
    assert finding["inputs"]["stress_mode"] == "to_ground"


def test_multi_pin_connector_stays_ground_referenced():
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "GND": 0.0, "A": 48.0, "B": 33.0}
    comp = make_comp(
        designator="J2",
        component_id="j2",
        kind="connector",
        voltage_limit_v=40.0,
        voltage_limit_class="operating",
        pins={"1": "A", "2": "B", "3": "GND"},
    )
    finding = [f for f in evaluate({"j2": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "violation"
    assert finding["measured"] == "48 V"
    assert finding["ratio"] == pytest.approx(1.2)
    assert finding["inputs"]["stress_mode"] == "to_ground"


def test_single_ended_other_stays_ground_referenced():
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "A": 5.0}
    comp = make_comp(
        designator="X3",
        component_id="x3",
        kind="other",
        voltage_limit_v=6.0,
        pins={"1": "A", "2": None},
    )
    finding = [f for f in evaluate({"x3": comp}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "unknown"
    assert finding["unknown_reason"] == "insufficient_pins"
    assert finding["inputs"]["stress_mode"] == "to_ground"


def test_connector_single_rating_is_not_treated_as_multiple_domains():
    cfg = dict(CFG)
    cfg["rails"] = {**CFG["rails"], "GND": 0.0, "VCC_5V": 5.0, "3V3": 3.3}
    connector = make_comp(
        designator="J1",
        component_id="j1",
        kind="connector",
        voltage_limit_v=50.0,
        voltage_limit_class="operating",
        pins={"1": "GND", "2": "VCC_5V", "3": "3V3"},
    )
    finding = [f for f in evaluate({"j1": connector}, cfg) if f["rule"] == "voltage"][0]
    assert finding["severity"] == "pass"
    assert finding["unknown_reason"] is None


def test_finding_id_uses_component_id_not_designator():
    a = make_comp(designator="R1", component_id="board-a-r1", pins={"1": "GND", "2": "VCC_5V"}, voltage_limit_v=50.0)
    b = make_comp(designator="R1", component_id="board-b-r1", pins={"1": "GND", "2": "VCC_5V"}, voltage_limit_v=50.0)
    ids = {f["id"] for f in evaluate({"a": a, "b": b}, CFG)}
    assert ids == {"voltage:board-a-r1", "voltage:board-b-r1"}


def test_verdict_distinguishes_incomplete_from_warn():
    unknown = make_comp(designator="R7", pins={"1": "GND", "2": "SENSE"})
    assert summarize(evaluate({"r7": unknown}, CFG))["verdict"] == "incomplete"

    critical = make_comp(
        designator="C1", pins={"1": "GND", "2": "VIN_40V"}, voltage_limit_v=50.0
    )
    assert summarize(evaluate({"cid": critical}, CFG))["verdict"] == "warn"


# ---- per-family capacitor derating (opt-in via capacitor_derating) ------------

DERATED_CFG = {
    **CFG,
    "rails": {"VBAT": 3.7, "VIN_7V5": 7.5},
    "capacitor_derating": {
        "aluminum_electrolytic": {"critical_at": 0.7},
        "tantalum": {"critical_at": 0.5},
        "ceramic_class2": {"critical_at": 0.6},
    },
}


def _cap(profile: str, limit: float = 10.0) -> Component:
    return make_comp(
        designator="C1",
        kind="capacitor",
        capacitor_profile=profile,
        pins={"1": "GND", "2": "VIN_7V5"},
        voltage_limit_v=limit,
    )


def test_unconfigured_profile_keeps_generic_threshold():
    # 7.5 V / 10 V = 75%: below the generic 80% boundary, so it stays a pass.
    finding = evaluate({"c1": _cap("ceramic_class2")}, CFG)[0]
    assert finding["severity"] == "pass"
    assert finding["ratio"] == pytest.approx(0.75)
    assert "derating_profile" not in finding["inputs"]


def test_configured_profile_tightens_the_critical_boundary():
    finding = evaluate({"c1": _cap("ceramic_class2")}, DERATED_CFG)[0]
    assert finding["severity"] == "critical"
    assert finding["ratio"] == pytest.approx(0.75)
    assert finding["inputs"]["derating_profile"] == "ceramic_class2"
    assert finding["inputs"]["voltage_critical_at"] == pytest.approx(0.6)
    assert "阈值 60%（二类陶瓷电容）" in finding["basis"]
    # the fix suggestion must use the tightened threshold: 7.5 V / 0.6 = 12.5 V
    assert "严格大于 12.5 V" in finding["suggestion"]


def test_each_family_uses_its_own_threshold():
    assert evaluate({"c1": _cap("aluminum_electrolytic")}, DERATED_CFG)[0]["severity"] == "critical"
    assert evaluate({"c1": _cap("tantalum")}, DERATED_CFG)[0]["severity"] == "critical"


def test_family_threshold_never_loosens_the_generic_threshold():
    cfg = {**CFG, "capacitor_derating": {"ceramic_class2": {"critical_at": 0.9}}}
    # 0.9 would be looser than the generic 0.8; the stricter 0.8 wins.
    finding = evaluate({"c1": _cap("ceramic_class2", limit=40.0)}, cfg)[0]
    assert finding["ratio"] == pytest.approx(7.5 / 40)
    assert finding["severity"] == "pass"
    assert finding["inputs"]["voltage_critical_at"] == pytest.approx(0.8)


def test_operating_limit_ignores_family_threshold():
    comp = Component(
        component_id="c9",
        designator="C9",
        kind="capacitor",
        capacitor_profile="tantalum",
        pins={"1": "GND", "2": "VIN_7V5"},
        voltage_limit_v=10.0,
        voltage_limit_class="operating",
    )
    finding = evaluate({"c9": comp}, DERATED_CFG)[0]
    assert finding["severity"] == "pass"
    assert "derating_profile" not in finding["inputs"]


def test_profile_only_applies_to_capacitors():
    comp = make_comp(
        designator="R1",
        kind="resistor",
        capacitor_profile="tantalum",
        pins={"1": "GND", "2": "VIN_7V5"},
        voltage_limit_v=10.0,
    )
    finding = evaluate({"r1": comp}, DERATED_CFG)[0]
    assert finding["severity"] == "pass"
    assert "derating_profile" not in finding["inputs"]


def test_unknown_profile_key_in_config_is_ignored():
    cfg = {**CFG, "capacitor_derating": {"ceramic_class2": "not-an-object"}}
    assert evaluate({"c1": _cap("ceramic_class2")}, cfg)[0]["severity"] == "pass"
