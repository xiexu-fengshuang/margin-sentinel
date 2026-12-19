"""An absolute VIN ceiling and an operating interval answer different questions."""
from pathlib import Path
import json

import pytest

from margin_sentinel.config import validate_pin_limits
from margin_sentinel.pin_limits import operating_margin
from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.recheck import read_review, recheck

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/operating"


def scan(tmp_path, *, rails=None):
    return scan_netlist(CASE/"bench.enet", config_path=CASE/"config.json", study_path=CASE/"plan.json",
                        llm_mode="host", llm_responses=ROOT/"docs/host-run/ip5306-bound.json",
                        out_dir=tmp_path, rail_overrides=rails)


@pytest.fixture(scope="module")
def review(tmp_path_factory):
    out = tmp_path_factory.mktemp("operating")
    return read_review(Path(scan(out)["study"]["html"]))


@pytest.mark.parametrize("name,severity,margin,ceiling", [
    ("基准", "pass", .35, "critical"),
    ("压降过大", "violation", -.2, "pass"),
    ("工作下限", "critical", 0, "pass"),
    ("工作上限", "critical", 0, "critical"),
    ("过高", "violation", -.1, "critical"),
    ("超过极限", "violation", -.6, "violation"),
])
def test_rails_have_distinct_functional_and_absolute_outcomes(review, name, severity, margin, ceiling):
    case = next(r for r in review["original"]["runs"] if r["name"] == name)
    rows = {f["id"]: f for f in case["findings"]}
    window = rows["pin.VIN:charger"]
    assert window["severity"] == severity and window["inputs"]["margin_v"] == margin
    assert window["limit_class"] == "operating" and window["ratio"] is None
    assert rows["voltage:charger"]["severity"] == ceiling
    assert rows["voltage:charger"]["limit_source"] == "llm extraction"


def test_envelope_prefers_most_negative_clearance(review):
    window = next(f for f in review["original"]["envelope"] if f["id"] == "pin.VIN:charger")
    assert window["condition"] == "超过极限" and window["inputs"]["margin_v"] == -.6
    assert review["original"]["summary"]["by_severity"]["violation"] == 2


@pytest.mark.parametrize("key,value", [
    ("min_v", True), ("min_v", "4"), ("min_v", None), ("min_v", 5.5), ("min_v", 5.6),
    ("min_v", float("nan")), ("max_v", float("inf")), ("max_v", 4), ("mode", "upper"),
])
def test_invalid_operating_interval(key, value):
    cfg = json.loads((CASE/"config.json").read_text(encoding="utf-8"))
    cfg["pin_limits"]["U1"]["limits"]["VIN"][key] = value
    with pytest.raises(ValueError, match="pin_limits"):
        validate_pin_limits(cfg)


def test_boundary_at_nonzero_reference_is_not_a_rounding_failure():
    data = operating_margin(4.95, .3, 4.65, 5.5)
    assert data == {"margin_v": 0, "signed_v": 4.65, "lower_margin_v": 0, "upper_margin_v": .85,
                    "nearest": "lower"}
    assert operating_margin(-1.5, 1, -3, -2)["nearest"] == "both"


def test_offline_recheck_respects_operating_minimum(tmp_path):
    result = scan(tmp_path)
    changed = recheck(Path(result["study"]["html"]), tmp_path/"again", rails={"ADAPTER": 4.25})
    item = read_review(Path(changed["study"]["json"]))["original"]["runs"][0]
    window = next(i for i in item["findings"] if i["id"] == "pin.VIN:charger")
    assert window["severity"] == "violation" and window["inputs"]["margin_v"] == -.4


def edited_case(tmp_path, *, voltage=None, return_net="GND", use_pair=True, pin="PowerPAD", rails=None, redact=False):
    cfg = json.loads((CASE/"config.json").read_text(encoding="utf-8"))
    net = json.loads((CASE/"bench.enet").read_text(encoding="utf-8"))
    cfg["rails"] = rails if rails is not None else {"ADAPTER": 5}
    if use_pair:
        cfg["pin_limits"]["U1"]["limits"]["VIN"]["negative"][1] = pin
    else:
        cfg.pop("pin_limits")
    pins = net["components"]["charger"]["pinInfoMap"]
    pins["EP"].update(name=pin, net=return_net)
    if voltage is not None:
        cfg["rails"]["ADAPTER"] = voltage
    path, config = tmp_path/"case.enet", tmp_path/"case.json"
    path.write_text(json.dumps(net), encoding="utf-8")
    config.write_text(json.dumps(cfg), encoding="utf-8")
    result = scan_netlist(path, config_path=config, llm_mode="host",
                          llm_responses=ROOT/"docs/host-run/ip5306-bound.json", out_dir=tmp_path, redact=redact)
    return {f["rule"]: f for f in result["report"]["findings"]}


@pytest.mark.parametrize("options", [
    {"use_pair": False}, {"return_net": "B", "rails": {"ADAPTER": 5, "B": 0}},
    {"pin": "VOUT"}, {"pin": "GPIO"}, {"voltage": -5},
])
def test_only_a_documented_ground_pad_can_support_the_supply_check(tmp_path, options):
    device = edited_case(tmp_path, **options)["voltage"]
    assert device["severity"] == "unknown" and device["unknown_reason"] == "unconfirmed_supply"


@pytest.mark.parametrize("net,reason", [
    (None, "insufficient_pins"), ("<unconnected>", "insufficient_pins"), ("UNMAPPED", "rail_unmapped")
])
def test_missing_return_does_not_create_a_zero_volt_reading(tmp_path, net, reason):
    item = edited_case(tmp_path, return_net=net)["pin_voltage"]
    assert item["severity"] == "unknown" and item["unknown_reason"] == reason
    assert "margin_v" not in item["inputs"] and item["ratio_text"] is None


def test_biased_return_requires_signed_voltage(tmp_path):
    item = edited_case(tmp_path, return_net="REF", rails={"ADAPTER": 5.7, "REF": .7})
    assert item["pin_voltage"]["inputs"]["signed_v"] == 5
    assert item["pin_voltage"]["inputs"]["margin_v"] == .35
    assert item["pin_voltage"]["severity"] == "pass" and item["voltage"]["severity"] == "unknown"


@pytest.mark.parametrize("v,margin,side", [
    (0, -4.65, "lower"), (-1, -5.65, "lower"), (4.6499999, -1e-7, "lower"),
    (5.5000001, -1e-7, "upper"), (6, -.5, "upper"),
])
def test_window_does_not_apply_absolute_value_or_display_rounding(tmp_path, v, margin, side):
    item = edited_case(tmp_path, voltage=v)["pin_voltage"]
    assert item["severity"] == "violation" and item["inputs"]["margin_v"] == margin
    assert item["inputs"]["nearest"] == side


def test_redaction_hides_pin_identity_and_voltage_sources(tmp_path):
    item = edited_case(tmp_path, redact=True)["pin_voltage"]
    text = json.dumps(item, ensure_ascii=False)
    assert all(s not in text for s in ("ADAPTER", "PowerPAD", "EP", "GND", "szlcsc"))
    assert item["inputs"]["margin_v"] == .35 and item["limit_class"] == "operating"


def test_signed_margin_overflow_refused():
    with pytest.raises(ValueError, match="numeric range"):
        operating_margin(1e308, -1e308, 0, 1)


def test_regulator_window_is_independent_of_any_candidate_ceiling(tmp_path):
    result = scan(tmp_path)
    candidate = tmp_path / "candidate.json"
    candidate.write_text(json.dumps({"conditions": {"high": {"ADAPTER": 5.8}},
                                     "candidate": {"U1": {"voltage_max_v": 8}}}), encoding="utf-8")
    rerun = recheck(Path(result["study"]["json"]), tmp_path/"rerun", study=candidate)
    data = read_review(Path(rerun["study"]["json"]))
    for variant in ("original", "candidate"):
        pair, = [f for f in data[variant]["envelope"] if f["rule"] == "pin_voltage"]
        assert pair["severity"] == "violation" and pair["inputs"]["margin_v"] == -.3
