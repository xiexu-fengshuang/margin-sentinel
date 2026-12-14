import json
from pathlib import Path

import pytest

from margin_sentinel.cli import main
from margin_sentinel.config import load_config
from margin_sentinel.corners import expand, validate_axes
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.normalize import Component
from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.recheck import read_review, recheck
from margin_sentinel.schematic import locate
from margin_sentinel.study import load_study, run_study, validate_targets

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/study"
DEMO = ROOT / "demo"
HOST = ROOT / "docs/host-run/ip5306-bound.json"


def find(run, key="power:bleed"):
    return next(f for f in run["findings"] if f["id"] == key)


def save(tmp_path, plan):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def test_exact_corner_powers_and_gate(tmp_path, capsys):
    args = ["scan", "--netlist", str(EXAMPLE/"bus.enet"), "--config", str(EXAMPLE/"config.json"),
            "--study", str(EXAMPLE/"corners.json"), "--llm", "host", "--llm-responses", str(HOST),
            "--out", str(tmp_path), "--fail-on", "violation"]
    assert main(args) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["baseline"]["verdict"] == "pass" and out["verdict"] == "fail"
    info = out["study"]["corners"]
    assert info["count"] == 4 and info["additional_violations"] == 1
    assert info["examples"][0]["condition"] == "边界 3"
    assert out["study"]["candidate"]["verdict"] == "pass"
    data = read_review(Path(out["study"]["json"]))
    nominal, high, *runs = data["original"]["runs"]
    assert find(nominal)["inputs"]["resistance_ohm"] == 10000
    assert find(high)["ratio"] == 0.9604
    for (v, r), run in zip([(45,9500),(45,10500),(49,9500),(49,10500)], runs, strict=True):
        power = find(run)
        assert power["ratio"] == round(v**2 / r / 0.25, 4)
        assert power["inputs"]["voltage_v"] == v
        assert power["inputs"]["resistance_ohm"] == r
    assert find(data["candidate"]["runs"][4])["ratio"] == 0.5055
    assert read_review(Path(out["study"]["html"])) == read_review(DEMO/"corners.study.html")


def test_recheck_produces_the_same_corners_without_editor_or_model(tmp_path):
    out = recheck(DEMO/"bus.study.html", tmp_path, study=EXAMPLE/"corners.json")
    a, b = read_review(Path(out["study"]["json"])), read_review(DEMO/"corners.study.html")
    for key in ("corners", "corner_axes", "corner_summary", "candidate", "original", "snapshot"):
        assert a[key] == b[key]
    assert out["recheck"]["plan_changed"]
    assert main(["recheck", "--report", out["study"]["html"], "--out", str(tmp_path),
                 "--rail", "BUS=36", "--fail-on", "violation"]) == 1


def test_real_project_two_independent_tolerances_and_schematic(tmp_path):
    plan = save(tmp_path, {"corners": {"rails": {"VIN_40V": [36,52]},
                                       "resistors": {"R1":"property", "R2":"property"}}})
    path = DEMO / "marginal.study.html"
    old = read_review(path)
    out = recheck(path, tmp_path, study=plan)
    data = read_review(Path(out["study"]["html"]))
    assert len(data["corners"]) == 8 and len(data["original"]["runs"]) == 9
    pair = data["corners"]["边界 2"]["resistors"]
    assert pair["R1"]["ohm"] == 99000 and pair["R2"]["ohm"] == 101000
    assert "±1%" in pair["R1"]["source"]
    assert old["schematic"] == data["schematic"]
    assert locate(path, "R2") == locate(Path(out["study"]["html"]), "R2")


def test_resistance_recalculates_topology_without_double_counting(tmp_path):
    plan = save(tmp_path, {"conditions": {"known": {"VLOGIC":12}},
                           "corners": {"resistors": {"R2":20}, "rails": {"VLOGIC":[5,12]}}})
    result = scan_netlist(EXAMPLE/"bus.enet", config_path=EXAMPLE/"config.json", study_path=plan,
                          out_dir=tmp_path, llm_mode="host", llm_responses=HOST)
    data = read_review(Path(result["study"]["json"]))
    currents = [find(r, "current:load") for r in data["original"]["runs"]]
    assert [f["ratio"] for f in currents] == [0.5, 1.2, 0.625, 0.4167, 1.5, 1.0]
    assert "未考虑电阻容差" in "".join(currents[0]["assumptions"])
    assert "采用工况指定" in "".join(currents[-1]["assumptions"])
    assert data["corner_summary"]["additional_violations"] == 0


def test_series_led_reacts_to_the_resistor_not_just_its_own_ratings():
    cfg = load_config(None)
    led = Component("led", "D1", kind="led", pins={"1":"X", "2":"GND"}, current_limit_a=0.02,
                    pin_names={"1":"A", "2":"K"}, props={"Forward Voltage":"2.5V"})
    res = Component("r", "R1", kind="resistor", resistance_ohm=125, pins={"1":"5V","2":"X"})
    parts = {"led":led,"r":res}
    plan = {"conditions": {}, "corners": {"resistors":{"R1":20}}}
    validate_targets(plan, parts, cfg)
    data = run_study(plan, parts, cfg)
    currents = [find(r, "current:led") for r in data["original"]["runs"]]
    assert [f["ratio"] for f in currents] == [1, 1.25, 0.8333]
    assert res.resistance_ohm == 125 and led.current_estimate_a is None
    assert all(f["estimated"] for f in currents)


def test_two_supplies_keep_opposite_endpoint_combinations(tmp_path):
    cfg = load_config(None)
    cap = Component("c", "C1", kind="capacitor", voltage_limit_v=10, pins={"1":"A", "2":"B"})
    plan = {"conditions": {}, "corners": {"rails": {"B":[-4,1], "A":[1,6]}}}
    data = run_study(plan, {"c":cap}, cfg)
    assert data["corner_axes"]["rails"] == ["A","B"]
    assert data["original"]["envelope"][0]["condition"] == "边界 3"
    assert data["original"]["summary"]["verdict"] == "fail"
    assert data["original"]["summary"]["unresolved_checks"] == 1
    assert data["original"]["envelope"][0]["unknown_in"] == ["基准","边界 2"]


@pytest.mark.parametrize("bad", [
    {}, None, [], {"bad": {}}, {"rails": []}, {"resistors": ["R1"]},
    {"rails": {"BUS":[3,2]}}, {"rails":{"BUS":[3,3]}}, {"rails":{"BUS":[3]}},
    {"rails":{"BUS":[True,4]}}, {"rails":{"":[3,4]}}, {"rails":{"BUS":[3,float("inf")]}},
    {"resistors":{"R1":0}}, {"resistors":{"R1":-5}}, {"resistors":{"R1":100}},
    {"resistors":{"R1":"5%"}}, {"rails": {str(n):[1,2] for n in range(6)}},
])
def test_reject_ambiguous_or_excessive_cases(bad, tmp_path):
    with pytest.raises(ValueError):
        load_study(save(tmp_path, {"corners":bad}), False)


def test_corner_names_and_combination_budget():
    five = {"rails": {str(k):[1,2] for k in range(5)}}
    validate_axes(five, {})
    with pytest.raises(ValueError):
        validate_axes(five, {"extra":{"A":2}})
    with pytest.raises(ValueError, match="collides"):
        validate_axes({"resistors":{"R1":5}}, {"边界 1":{"A":2}})


@pytest.mark.parametrize("spec", [{"rails":{"typo":[3,4]}}, {"resistors":{"C1":2}},
                                   {"resistors":{"R1":"property"}}, {"resistors":{"R3":1}}])
def test_missing_property_or_target_aborts_before_model(spec, tmp_path, monkeypatch):
    monkeypatch.setattr("margin_sentinel.pipeline.build_adapter", lambda *a, **k: pytest.fail("unexpected model"))
    with pytest.raises(ValueError, match="corners"):
        scan_netlist(EXAMPLE/"bus.enet", study_path=save(tmp_path, {"corners":spec}), out_dir=tmp_path)
    assert not (tmp_path/"bus.study.html").exists()


def test_zero_ohm_and_duplicate_reference():
    spec = {"resistors":{"R1":5}}
    r = Component("r", "R1", kind="resistor", resistance_ohm=0)
    with pytest.raises(ValueError, match="positive"):
        expand(spec, {"r":r})
    with pytest.raises(ValueError, match="one resistor"):
        expand(spec, {"r":r, "r2":r})


def test_mcp_reports_extra_violations(tmp_path):
    call = {"id":1, "method":"tools/call", "jsonrpc":"2.0", "params":{
        "name":"margin_sentinel_recheck", "arguments":{
            "report":str(DEMO/"bus.study.html"), "study":str(EXAMPLE/"corners.json"), "out_dir":str(tmp_path)}}}
    result = json.loads(MCPServer().handle(call)["result"]["content"][0]["text"])
    assert result["study"]["corners"]["examples"][0]["id"] == "power:bleed"
