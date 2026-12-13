import json

import pytest

from margin_sentinel.cli import main
from margin_sentinel.normalize import Component
from margin_sentinel.rules import evaluate


@pytest.mark.parametrize("rating, expected", [(40, "violation"), (60, "critical"), (63, "pass")])
def test_recheck_voltage_at_suggested_boundary(rating, expected):
    comp = Component("C1", "C1", voltage_limit_v=rating, pins={"1": "VIN", "2": "GND"})
    item, = evaluate({"C1": comp}, {"rails": {"VIN": 48}})
    assert item["severity"] == expected
    if expected != "pass":
        assert "严格大于 60 V" in item["suggestion"]


def test_empty_netlist_does_not_pass(tmp_path, capsys):
    path = tmp_path / "empty.enet"
    path.write_text('{"components": {}}')
    assert main(["scan", "--netlist", str(path), "--out", str(tmp_path), "--fail-on", "incomplete"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["verdict"] == "incomplete"
    assert result["warnings"]


@pytest.mark.parametrize("bad", [None, {"components": {"X": 42}},
                                 {"components": {"X": {"pinInfoMap": {"1": []}}}}])
def test_malformed_netlist_is_structured_error(tmp_path, capsys, bad):
    path = tmp_path / "bad.enet"
    path.write_text(json.dumps(bad))
    assert main(["scan", "--netlist", str(path), "--out", str(tmp_path)]) == 2
    assert json.loads(capsys.readouterr().err)["ok"] is False


@pytest.mark.parametrize("rating, verdict", [(0.338, "critical"), (0.3380001, "pass"), (0.2704, "violation")])
def test_power_boundaries_survive_binary_roundoff(rating, verdict):
    comp = Component("R1", "R1", kind="resistor", resistance_ohm=10000,
                     power_limit_w=rating, pins={"1": "BUS", "2": "GND"})
    power, = evaluate({"R1": comp}, {"rails": {"BUS": 52}, "checks": {"voltage": False}})
    assert power["severity"] == verdict
