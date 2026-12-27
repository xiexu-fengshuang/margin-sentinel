"""Inverse DC limits must agree with the original forward checks."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from margin_sentinel.cli import main
from margin_sentinel.config import load_config
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.normalize import Component
from margin_sentinel.recheck import read_review
from margin_sentinel.review import digest
from margin_sentinel.triage import analyze, triage

DEMO = Path(__file__).resolve().parents[1] / "demo"
CORNERS = DEMO / "corners.study.html"
PINS = {"1": "HI", "2": "LO"}


def resistor(**kw):
    params = dict(kind="resistor", pins=PINS, resistance_ohm=10000, voltage_limit_v=100,
                  power_limit_w=0.25, current_limit_a=0.010)
    return Component("r", "R1", **(params | kw))


def sheet(comp, rails=None):
    cfg = load_config(None)
    cfg["rails"] = rails or {}
    return analyze({comp.component_id: comp}, cfg)


def test_unknown_rail_does_not_prevent_inverse_or_get_a_guessed_value():
    result = sheet(resistor())
    assert result["summary"]["by_severity"]["unknown"] == 3
    assert result["coverage"]["missing_rails"] == 2
    assert all(r["sole"] == 0 and r["affected"] == 3 for r in result["rails"])
    pair, = result["pairs"]
    assert pair["delta_v"] is None and pair["voltages_v"] == [None, None]
    assert pair["violation_v"] == 50
    assert pair["critical_v"] == pytest.approx(math.sqrt(2000))
    assert len(pair["constraints"]) == 3


@pytest.mark.parametrize("rule", ["voltage", "power", "current"])
@pytest.mark.parametrize("ratio_key", ["critical_v", "violation_v"])
@pytest.mark.parametrize("sign", [1, -1])
def test_forward_agrees_at_both_sides_and_on_threshold(rule, ratio_key, sign):
    c = resistor()
    def constraint(x):
        pair, = sheet(c, {"LO": -2, "HI": -2 + sign*x})["pairs"]
        return next(f for f in pair["constraints"] if f["rule"] == rule)
    threshold = constraint(1)[ratio_key]
    before, after = ("pass", "critical") if ratio_key == "critical_v" else ("critical", "violation")
    assert constraint(threshold * .99999)["severity"] == before
    assert constraint(threshold)["severity"] == after
    assert constraint(threshold * 1.00001)["severity"] == after


def test_operator_and_thresholds_follow_the_same_capacitor_profile():
    cfg = load_config(None)
    cfg["capacitor_derating"] = {"ceramic_class2": {"critical_at": 0.55}}
    cfg["severity"] = {"critical_at": .72, "violation_at": .95}
    c = Component("c", "C1", pins=PINS, kind="capacitor", voltage_limit_v=20,
                  capacitor_profile="ceramic_class2")
    data = analyze({"c": c}, cfg)["pairs"][0]
    assert (data["critical_v"], data["violation_v"], data["violation_operator"]) == (11, 19, ">=")
    c.voltage_limit_class = "operating"
    cfg["rails"] = {"HI": 12, "LO": -8}
    pair, = analyze({"c": c}, cfg)["pairs"]
    assert (pair["critical_v"], pair["violation_v"], pair["violation_operator"]) == (None, 20, ">")
    assert pair["constraints"][0]["severity"] == "pass"


@pytest.mark.parametrize("props", [
    {"kind": "ic"}, {"kind": "connector"}, {"kind": "switch"}, {"kind": "diode"},
    {"pins": {"1": "A", "2": None}}, {"pins": {"1": "A", "2": "A"}},
    {"pins": {**PINS, "3": "HI"}}, {"pins": {**PINS, "3": "A"}},
])
def test_no_inversion_for_unsupported_or_ambiguous_pin_models(props):
    assert sheet(resistor(**props))["pairs"] == []


def test_external_current_zero_resistance_overload_and_zero_delta():
    c = resistor(current_estimate_a=.02, voltage_limit_v=None, overload_voltage_v=150)
    result = sheet(c, {"LO": 5, "HI": 5})
    assert result["ratings"][0]["reason"] == "overload_only"
    assert result["coverage"]["inverted"] == 1
    pair, = result["pairs"]
    assert pair["delta_v"] == 0 and pair["constraints"][0]["severity"] == "unknown"
    assert result["summary"]["by_severity"]["violation"] == 1
    c.resistance_ohm = 0
    assert sheet(c)["pairs"] == []


def test_disabled_checks_do_not_impose_bounds():
    cfg = load_config(None)
    cfg["checks"] = {"voltage": False, "power": False, "current": True}
    result = analyze({"r": resistor()}, cfg)
    assert result["coverage"]["checks"] == result["coverage"]["inverted"] == 1
    assert result["pairs"][0]["violation_v"] == 100


def test_catalogue_groups_keep_mpn_rating_and_anonymous_parts_separate():
    items = {}
    for i in range(1, 7):
        c = resistor(voltage_limit_v=None, overload_voltage_v=150)
        c.component_id, c.designator = str(i), "R"+str(i)
        if i <= 4:
            c.supplier_part, c.part = "C123", "ABC"
        if i == 3:
            c.part = "DEF"
        if i == 4:
            c.resistance_ohm = 20000
        c.footprint = "R0402_"+str(i)
        items[str(i)] = c
    result = analyze(items, load_config(None))
    groups = result["ratings"]
    assert len(groups) == 5 and sum(g["checks"] for g in groups) == 6
    assert groups[0]["footprints"] == ["R0402_1", "R0402_2"]
    assert groups[0]["refs"] == ["R1", "R2"]


def test_ties_use_inclusive_bound_first():
    cfg = load_config(None)
    same = {"a": Component("a","C2",kind="capacitor",pins=PINS,voltage_limit_v=50,
                           voltage_limit_class="operating"), "r": resistor()}
    pair, = analyze(same, cfg)["pairs"]
    assert pair["violation_operator"] == ">=" and pair["constraints"][0]["ref"] == "R1"


def test_actual_scenario_recovered_with_tolerance_candidate_and_networks(tmp_path):
    args = dict(report=CORNERS, out=tmp_path, condition="边界 3")
    original = triage(**args)
    alt = triage(**args, candidate=True)
    assert original["json"] != alt["json"]
    main_pair = original["top_pairs"][0]
    assert main_pair["delta_v"] == 49
    assert main_pair["first_violation"]["ref"] == "R1"
    assert main_pair["first_violation"]["severity"] == "violation"
    assert main_pair["violation_v"] == pytest.approx(math.sqrt(9500 * .25))
    assert alt["top_pairs"][0]["violation_v"] == pytest.approx(math.sqrt(9500 * .5))
    assert alt["summary"]["verdict"] == "pass"
    assert read_review(Path(original["html"])) == read_review(Path(original["json"]))
    assert Path(original["html"]).read_text(encoding="utf-8") == (DEMO/"thresholds.html").read_text(encoding="utf-8")
    assert original["review_sha256"] == read_review(CORNERS)["review_sha256"]


def test_cli_mcp_equivalence_and_input_errors(tmp_path, capsys):
    report = str(DEMO / "review.study.html")
    assert main(["triage", "--report", report, "--out", str(tmp_path)]) == 0
    cli = json.loads(capsys.readouterr().out)
    server = MCPServer()
    def invoke(**kw):
        return server.handle({"jsonrpc":"2.0", "id":1, "method":"tools/call",
                              "params":{"name":"margin_sentinel_triage",
                                        "arguments":{"report": report, "out_dir": str(tmp_path), **kw}}})["result"]
    assert json.loads(invoke()["content"][0]["text"]) == cli
    assert cli["top_rails"][0]["net"] == "BUS"
    assert invoke(candidate="yes")["isError"] and invoke(candidate=True)["isError"]
    assert invoke(condition="unlisted")["isError"]
    assert main(["triage","--report",report,"--condition","边界 999","--out",str(tmp_path)]) == 2


def test_untrusted_labels_render_only_as_data_and_digest_is_verified(tmp_path):
    file = tmp_path/"local.json"
    data = read_review(CORNERS)
    data.pop("review_sha256")
    label = "</script><h1>Injected label</h1>"
    data["project"] = label
    data["review_sha256"] = digest(data)
    file.write_text(json.dumps(data), encoding="utf-8")
    page = Path(triage(file, tmp_path)["html"])
    assert label not in page.read_text(encoding="utf-8")
    assert read_review(page)["project"] == label
    data["config"]["rails"]["BUS"] = -200
    file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        triage(file, tmp_path)


def test_prevent_overwriting_input(tmp_path):
    result = triage(CORNERS, tmp_path)
    same = Path(result["html"])
    same.write_bytes(CORNERS.read_bytes())
    with pytest.raises(ValueError, match="overwrite"):
        triage(same, tmp_path)
    assert same.read_bytes() == CORNERS.read_bytes()


def test_browser_trial_inputs_follow_the_selected_component_groups(tmp_path):
    from scripts.trial_reference import board_vectors

    payload, counts = board_vectors(DEMO / "review.study.html", tmp_path)
    assert counts == {"pairs": 2, "checks": 7, "inputs": 10, "comparisons": 70}
    sheet = tmp_path / "synthetic.html"
    sheet.write_text(payload["html"], encoding="utf-8")
    data = read_review(sheet)
    assert len(payload["vectors"]) == len(data["pairs"])
    for group, runs in zip(data["pairs"], payload["vectors"]):
        assert len(runs) == 5
        zero, below, edge, over, negative = runs
        assert zero == [0, 0, ["unknown"] * group["checks"]]
        assert below[0] < edge[0] == group["violation_v"] < over[0]
        assert edge[1] == below[1] == over[1] == 0
        assert negative == [0, edge[0], edge[2]]
        assert below[2][0] != "violation"
        assert edge[2][0] == ("pass" if group["violation_operator"] == ">" else "violation")
        assert over[2][0] == "violation"


def test_browser_reference_only_uses_revalidated_reports(tmp_path):
    from scripts.trial_reference import board_vectors

    content = read_review(DEMO / "review.study.html")
    content["config"]["rails"]["BUS"] = 48
    changed = tmp_path / "invalid.json"
    changed.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        board_vectors(changed, tmp_path)
