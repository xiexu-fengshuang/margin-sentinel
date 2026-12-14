from __future__ import annotations

import json
from pathlib import Path

import pytest

from margin_sentinel import __version__
from margin_sentinel.cli import main
from margin_sentinel.config import load_config
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.normalize import Component
from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.recheck import read_review, recheck
from margin_sentinel.review import priorities
from margin_sentinel.rules import evaluate
from margin_sentinel.study import export_study, run_study

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/study"
NET = EXAMPLE / "bus.enet"
RAILS = {"BUS": 52, "VLOGIC": 5, "AUX": 4.7}


def load(output):
    return read_review(Path(output["study"]["json"]))


@pytest.fixture
def original(tmp_path):
    res = scan_netlist(NET, out_dir=tmp_path, review=True)
    return Path(res["study"]["json"])


def test_missing_voltages_ranked_once_for_each_check(original):
    doc = read_review(original)
    assert doc["original"]["summary"]["unresolved_checks"] == 9
    assert [(n["net"], n["sole"]) for n in doc["priorities"]] == [("BUS", 4), ("VLOGIC", 4), ("AUX", 1)]
    assert doc["config"]["rails"]["GND"] == 0
    assert read_review(original.with_suffix(".html")) == doc


def test_pins_repeated_on_same_net_do_not_inflate_rank():
    comp = Component("x", "U1", voltage_limit_v=3, pins={"1": "A", "2": "B", "3": "B"})
    parts = {"x": comp}
    cfg = load_config(None)
    ranks = priorities(parts, cfg, evaluate(parts, cfg))
    assert [(r["net"], r["sole"], r["affected"]) for r in ranks] == [("A", 0, 1), ("B", 0, 1)]
    cfg["rails"]["A"] = 3
    assert priorities(parts, cfg, evaluate(parts, cfg))[0]["sole"] == 1


@pytest.mark.parametrize("html", [False, True])
def test_recheck_matches_a_fresh_scan(original, tmp_path, html):
    first = original.read_bytes()
    plan = EXAMPLE / "plan.json"
    report = original.with_suffix(".html") if html else original
    payload = recheck(report, tmp_path, rails=RAILS, study=plan)
    fresh = scan_netlist(NET, out_dir=tmp_path/"fresh", rail_overrides=RAILS, study_path=plan)
    after = load(payload)
    for key in ("original", "candidate", "snapshot", "config", "priorities", "plan_sha256"):
        assert after[key] == load(fresh)[key]
    assert after["recheck"]["resolved"] == 9
    assert after["recheck"]["new_violations"] == 2
    assert after["recheck"]["plan_changed"]
    assert len(after["recheck"]["changes"]) == 9
    assert payload["verdict"] == "fail" and payload["study"]["candidate"]["verdict"] == "pass"
    assert original.read_bytes() == first
    assert after["review_sha256"] != after["recheck"]["parent_sha256"]
    assert read_review(Path(payload["study"]["html"])) == after


def test_replay_is_offline_and_recomputes_topology(original, tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("unexpected external dependency")

    for name in ("build_adapter", "load_part_cache", "EdaClient", "read_netlist"):
        monkeypatch.setattr("margin_sentinel.pipeline."+name, unexpected)
    low = recheck(original, tmp_path, rails={"VLOGIC": 5})
    high = recheck(Path(low["study"]["json"]), tmp_path, rails={"VLOGIC": 12})
    for result, expected in [(low, 0.5), (high, 1.2)]:
        current, = [f for f in load(result)["original"]["envelope"] if f["rule"] == "current"]
        assert current["estimated"] and current["ratio"] == expected
    assert high["recheck"]["new_violations"] >= 1


def test_led_metadata_is_minimal_and_preserved(tmp_path):
    led = Component("l", "LED1", kind="led", pins={"1": "X", "2": "GND"}, current_limit_a=0.02,
                    pin_names={"1": "A", "2": "K"}, props={"Forward Voltage": "2.5V", "private": "secret"})
    resistor = Component("r", "R1", kind="resistor", resistance_ohm=100, pins={"1": "5V", "2": "X"})
    parts = {"l": led, "r": resistor}
    cfg = load_config(None)
    data = run_study({"conditions": {}}, parts, cfg)
    outputs = export_study(data, {"project": {"name": "test"}, "config": cfg, "warnings": [],
                                  "llm": {"extractions": []}}, tmp_path, "led")
    path = Path(outputs["json"])
    assert "secret" not in path.read_text(encoding="utf-8")
    rerun = load(recheck(path, tmp_path, rails={"5V": 4}))
    f, = [f for f in rerun["original"]["envelope"] if f["rule"] == "current"]
    assert f["estimated"] and f["ratio"] == pytest.approx(0.75)


def test_rails_file_bound_to_report_and_gate(original, tmp_path, capsys):
    inputs = tmp_path / "rails.json"
    inputs.write_text(json.dumps({"review_sha256": read_review(original)["review_sha256"], "rails": RAILS}))
    code = main(["recheck", "--report", str(original), "--inputs", str(inputs),
                 "--out", str(tmp_path), "--fail-on", "violation"])
    output = json.loads(capsys.readouterr().out)
    assert code == 1 and output["ok"] and output["summary"]["by_severity"]["violation"] == 2
    with pytest.raises(ValueError, match="different review"):
        recheck(Path(output["study"]["json"]), tmp_path, inputs=inputs)
    with pytest.raises(ValueError, match="duplicate"):
        recheck(original, tmp_path, rails=RAILS, inputs=inputs)


@pytest.mark.parametrize("change", ["tampered", "older", "no_snapshot", "duplicate"])
def test_invalid_review_fails_before_writing(original, tmp_path, change):
    data = read_review(original)
    if change == "tampered":
        data["snapshot"]["components"][0]["pins"]["1"] = "other"
    if change == "older":
        data["version"] = "0.1.0"
    if change == "no_snapshot":
        del data["snapshot"]
    content = json.dumps(data)
    if change == "duplicate":
        content = '{"version":"' + __version__ + '",' + content[1:]
    original.write_text(content)
    with pytest.raises(ValueError):
        recheck(original, tmp_path/"bad", rails=RAILS)
    assert not (tmp_path/"bad").exists()


@pytest.mark.parametrize("rails", [{}, {"typo": 4}, {"BUS": True}, {"BUS": float("nan")}, {"BUS": "12"}])
def test_invalid_rails(original, tmp_path, rails):
    with pytest.raises(ValueError):
        recheck(original, tmp_path, rails=rails)


def test_mcp_and_cli_match(original, tmp_path):
    response = MCPServer().handle({"id": 1, "jsonrpc": "2.0", "method": "tools/call",
        "params": {"name": "margin_sentinel_recheck", "arguments": {
            "report": str(original), "out_dir": str(tmp_path), "rails": RAILS}}})
    actual = json.loads(response["result"]["content"][0]["text"])
    assert actual == recheck(original, tmp_path, rails={k: float(v) for k,v in RAILS.items()})


def test_review_mutually_exclusive_with_redaction(tmp_path):
    with pytest.raises(ValueError, match="redact"):
        scan_netlist(NET, out_dir=tmp_path, review=True, redact=True)
