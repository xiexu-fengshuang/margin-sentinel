"""Check the engineering boundary, board projections and recorded experiment offline."""
from __future__ import annotations

import json

import pytest

from margin_sentinel.dividers import _pairs, solve
from margin_sentinel.normalize import Component
from scripts import divider_agent as agent, divider_lab as lab


def component(name, end, value=1000, kind="resistor"):
    return Component(name, name, kind=kind, pins={"1": "MID", "2": end}, resistance_ohm=value)


def test_extra_current_paths_do_not_disappear():
    c = {"a": component("R1", "HI"), "b": component("R2", "LO")}
    c["c"] = component("C1", "LO", kind="capacitor")
    row, = _pairs(c)
    assert not row["capacitors"] and row["other_pins"][0]["ref"] == "C1"
    c["c"].capacitance_f = 1e-8
    row, = _pairs(c)
    assert not row["other_pins"] and row["capacitors"] == ["C1"]
    for v in (0, None, -1, 10, float("nan")):
        assert not list(_pairs({**c, "d": component("R3", "LO", v)}))
    for i in range(3):
        c[str(i)] = component(f"U{i}", "LO", kind="ic")
    assert not list(_pairs(c))


def test_no_parallel_arms_ambiguous_refs_or_dangling_pins():
    top = component("R1", "HI")
    for ref, end in [("R2", "HI"), ("R1", "LO"), ("R2", "MID"), ("", "LO"),
                     ("R2", "<unconnected>"), ("R2", None)]:
        assert not list(_pairs({"top": top, "bottom": component(ref, end)}))


def test_board_counts_and_analytical_limits_are_bracketed():
    boards, cases, rows = lab.prepare()
    assert len(rows) == len(cases) == 260
    assert [sum(b[k] for b in boards) for k in ("pages", "checks", "candidates", "passive")] == [71, 3210, 151, 22]
    assert [b["minimum_ohm"] for b in boards] == [270000, 470000, 27000, 100000]
    for board in boards:
        limit = board["limit"]
        assert limit["corner"] == "+1/-1"
        assert board["other_pins"]
        minimum = limit["minimum_ohm"]
        assert board["rejected_ohm"] < minimum <= board["minimum_ohm"]
        upper, lower = board["upper"], board["lower"]
        a = upper["ohm"] * 1.01
        b = lower["ohm"] * .99
        target = limit["target_v"]
        assert limit["sink_at_target_a"] == pytest.approx((upper["volts"] - target)/a - target/b)
        assert solve(upper["volts"], 0, a, b, minimum)["mid_v"] == pytest.approx(target)
        assert solve(upper["volts"], 0, a, b, minimum - 1)["mid_v"] < target


def test_decision_uses_unrounded_voltage():
    call = agent.probe(dict(name="RA6E2", load_ohm=220000))
    assert call["ok"] is False
    assert round(call["min_v"], 3) == round(call["target_v"], 3)
    assert (call["target_v"]-call["min_v"])*1e6 == pytest.approx(34.65169713)


def test_simulator_transcript_requires_correct_deck_and_every_quantity():
    record = json.loads(lab.SPICE.read_bytes())
    with pytest.raises(ValueError, match="digest"):
        lab.evaluate({**record, "deck_sha256": "altered"})
    record["results"][-1]["lower_w"] *= 1.1
    with pytest.raises(ValueError, match="lower_w"):
        lab.evaluate(record)


def test_public_evidence_replays_without_cli_or_ngspice():
    result = lab.check_page()
    assert result["calls"] == result["unique"] == 14
    assert result["grid"] == 48 and result["points"] == 260
    assert result["max_abs_v"] < 1e-12


def test_only_allowed_loads_and_public_identifiers_accepted():
    args = dict(name="H610", load_ohm=100000)
    for extra in ({"path": "secret"}, {"name": "other"}, {"load_ohm": True},
                  {"load_ohm": 1e5}, {"load_ohm": 0}, {"load_ohm": 3}):
        with pytest.raises(ValueError):
            agent.probe({**args, **extra})
    with pytest.raises(ValueError, match="calculation"):
        agent.checked_call(args, {**agent.probe(args), "ok": False})


def test_untested_or_modified_answers_are_rejected():
    record = json.loads(agent.TRACE.read_bytes())
    record["answer"]["RA6E2"] = 330000
    with pytest.raises(ValueError, match="nonminimal"):
        agent.verify(record)
    record["answer"]["RA6E2"] = 270000
    record["calls"] = [c for c in record["calls"] if not (c["name"] == "RA6E2" and c["load_ohm"] == 220000)]
    with pytest.raises(ValueError, match="boundary"):
        agent.verify(record)
    record["calls"][0]["min_v"] += .01
    with pytest.raises(ValueError, match="replay"):
        agent.verify(record)
    with pytest.raises(ValueError, match="number"):
        agent.verify({**record, "calls": record["calls"]*2})
