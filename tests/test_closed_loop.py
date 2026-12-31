"""No model, credentials or simulator required for closed-loop regression tests."""
import json

import pytest

from scripts import closed_loop as loop


def saved():
    return json.loads(loop.TRACE.read_bytes())


def test_mcp_replay_and_independent_exhaustive_check():
    record = saved()
    assert loop.verify(record) == {"calls": 8, "unique": 8, "grid": 48, "corners": 240}
    assert record["answer"] == {"RA6E2": 39, "EDA-Pager": 22, "H610": 100, "X86-PC": 100}
    rows = {(r["name"], r["scale_pct"]): r for r in record["calls"]}
    best = rows["EDA-Pager", 22]
    assert 0 < best["min_v"] - best["target_v"] < 0.0005
    assert best["nominal_w"] > 4 * rows["EDA-Pager", 100]["nominal_w"]
    for row in rows.values():
        assert row["spice"]["version"] == "ngspice-47"
        assert len(row["spice"]["results"]) == 5
        assert row["nominal_w"] == pytest.approx(row["nominal_a"] * loop.BOARDS[row["name"]]["input_v"])
        assert row["max_total_w"] >= row["nominal_w"]


def test_live_server_invokes_simulator_once_per_probe_and_rejects_untrusted_parameters(monkeypatch, tmp_path):
    log = []
    records = iter(saved()["calls"])

    def simulate(cases, path):
        assert path == tmp_path and len(cases) == 5
        assert all(c["load_ohm"] == 100000 for c in cases)
        log.append(cases)
        return next(records)["spice"]

    monkeypatch.setattr(loop.spice, "simulate", simulate)
    server = loop.Server(tmp_path)
    args = {"name": "H610", "scale_pct": 100}
    for extra in ({"name": "unknown"}, {"path": "example"}, {"scale_pct": 82}, {"scale_pct": 101},
                  {"scale_pct": 100.0}, {"scale_pct": True}, {"load_ohm": 1}):
        with pytest.raises(ValueError):
            server.probe({**args, **extra})
    assert not log
    for row in saved()["calls"]:
        assert server.probe({"name": row["name"], "scale_pct": row["scale_pct"]}) == row
    assert len(log) == 8


def test_missing_or_misordered_probes_and_nonoptimal_choice_fail():
    data = saved()
    data["answer"]["RA6E2"] = 33
    with pytest.raises(ValueError, match="wrong scale"):
        loop.verify(data)
    for scale, message in ((47, "adjacent"), (39, "confirmation"), (100, "ordering")):
        data = saved()
        data["calls"] = [c for c in data["calls"] if (c["name"], c["scale_pct"]) != ("RA6E2", scale)]
        with pytest.raises(ValueError, match=message):
            loop.verify(data)


def test_spice_results_deck_and_summaries_are_recomputed():
    row = saved()["calls"][0]
    args = {"name": row["name"], "scale_pct": row["scale_pct"]}
    for field in ("nominal_w", "min_v", "max_total_w", "max_upper_w", "max_lower_w"):
        with pytest.raises(ValueError, match="unexpected simulation"):
            loop.checked_call(args, {**row, field: row[field] * 1.1})
    with pytest.raises(ValueError, match="deck"):
        loop.checked_call(args, {**row, "spice": {**row["spice"], "deck_sha256": "changed"}})
    row["spice"]["results"][-1]["upper_w"] *= 1.01
    with pytest.raises(ValueError, match="upper_w"):
        loop.checked_call(args, row)


def test_power_rating_can_veto_voltage_success():
    exp, target = loop.setup("H610", 100)
    exp["upper"]["power_limit_w"] = 1e-6
    result = loop.summary("H610", 100, exp, target, exp["trials"])
    assert result["min_v"] >= target and not result["ok"]
