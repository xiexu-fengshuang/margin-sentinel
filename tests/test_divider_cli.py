"""Reproduce the synthetic divider review without EDA or a simulator."""
import json
from pathlib import Path

import pytest

from margin_sentinel import spice
from margin_sentinel.cli import main
from margin_sentinel.dividers import solve
from margin_sentinel.review import digest


BENCH = Path(__file__).resolve().parents[1] / "examples/divider/bench.enet"
SENSE = ["--net", "USB_VBUS", "--assume-high-z"]


@pytest.fixture
def report(tmp_path, capsys):
    assert main(["scan", "--netlist", str(BENCH), "--review", "--out", str(tmp_path),
                 "--rail", "USB_VBUS=3.3", "--report-name", "divider"]) == 0
    return Path(json.loads(capsys.readouterr().out)["study"]["json"])


def run(report, capsys, *args, expect=0):
    assert main(["dividers", "--report", str(report), *args]) == expect
    io = capsys.readouterr()
    if expect:
        assert not io.out
        error = json.loads(io.err)
        assert error["ok"] is False and error["error"]
        return error["error"]
    return json.loads(io.out)


def test_list_candidates_and_explicit_high_z(report, capsys):
    data = run(report.with_suffix(".html"), capsys)
    assert data["measured"] is False and data["writeback"] is False
    assert "experiment" not in data and "ngspice" not in data
    rows = {row["net"]: row for row in data["candidates"]}
    assert rows["REF_MID"]["scope"] == "passive"
    assert rows["USB_VBUS"]["scope"] == "external"
    assert rows["USB_VBUS"]["other_pins"][0]["pin"] == "ADC"
    assert rows["USB_VBUS"]["capacitors"] == ["C1"]
    assert "--assume-high-z" in run(report, capsys, "--net", "USB_VBUS", "--load-ohm", "100000", expect=2)


def test_trials_include_open_load_and_delta_without_overwriting(report, capsys):
    original = report.read_bytes()
    data = run(report, capsys, *SENSE, "--load-ohm", "100000", "--load-ohm", "200000")
    exp = data["experiment"]
    assert exp["mapped_v"] == 3.3 and exp["mapped_source"] == "config rails"
    assert exp["upper"]["volts"] == 5 and exp["upper"]["source"] == "rail name"
    assert exp["assume_high_z"] and exp["load_to"] == "GND"
    assert exp["ignored_pins"][0]["ref"] == "U1" and exp["dc_open_capacitors"] == ["C1"]
    assert exp["tolerance_corners"] and len(exp["trials"]) == 15
    trials = [t for t in exp["trials"] if t["corner"] == "nominal"]
    assert [t["load_ohm"] for t in trials] == [None, 100000, 200000]
    assert trials[0]["mid_v"] == pytest.approx(10/3)
    assert trials[1]["mid_v"] == pytest.approx(100/33)
    assert trials[1]["delta_from_mapped_v"] == pytest.approx(100/33 - 3.3)
    assert trials[1]["upper_a"] > trials[1]["lower_a"]
    assert report.read_bytes() == original and "ngspice" not in data


def test_passive_unknown_reference_keeps_nulls(report, capsys):
    data = run(report, capsys, "--net", "REF_MID", "--rail", "REF_HI=5", "--rail", "REF_LO=-1")
    exp = data["experiment"]
    assert exp["mapped_v"] is None and exp["upper"]["source"] == "trial input"
    assert exp["tolerance_corners"] is False
    assert exp["load_to"] == "REF_LO" and len(exp["trials"]) == 1
    assert exp["trials"][0]["mid_v"] == pytest.approx(2)
    assert exp["trials"][0]["delta_from_mapped_v"] is None


def test_rejects_bad_inputs_and_altered_report(report, capsys):
    for args in (["--assume-high-z"], ["--ngspice", "unused"], ["--rail", "GND=0"], ["--load-ohm", "20"],
                 ["--net", "bad"], ["--net", "REF_MID", "--rail", "REF_HI=3"],
                 [*SENSE, "--rail", "USB_VBUS=5"], [*SENSE, "--rail", "GND=5"],
                 [*SENSE, "--rail", "GND=nan"], [*SENSE, "--rail", "+5V=3", "--rail", "+5V=4"],
                 [*SENSE, "--load-ohm", "1e5", "--load-ohm", "100000"]):
        run(report, capsys, *args, expect=2)
    for value in ("0", "-1", "NaN", "inf", "1k"):
        run(report, capsys, *SENSE, "--load-ohm", value, expect=2)
    doc = json.loads(report.read_bytes())
    doc["config"]["rails"]["USB_VBUS"] = 2
    report.write_text(json.dumps(doc), encoding="utf-8")
    assert "checksum" in run(report, capsys, expect=2)
    del doc["review_sha256"], doc["snapshot"]["components"]
    doc["review_sha256"] = digest(doc)
    report.write_text(json.dumps(doc), encoding="utf-8")
    assert "invalid divider snapshot" in run(report, capsys, expect=2)


def test_ngspice_comparison_and_mismatch(report, capsys, monkeypatch):
    def fake(cases, binary):
        assert binary == Path("test-simulator") and len(cases) == 10
        assert cases[0]["high_v"] == 4 and cases[5]["load_ohm"] == 100000
        results = [solve(c["high_v"], c["low_v"], c["upper_ohm"], c["lower_ohm"], c["load_ohm"]) for c in cases]
        results[-1]["mid_v"] += offset
        return {"version": "stub", "results": results}

    monkeypatch.setattr(spice, "simulate", fake)
    args = [*SENSE, "--rail", "+5V=4", "--load-ohm", "100000", "--ngspice", "test-simulator"]
    offset = 0
    run_data = run(report, capsys, *args)["ngspice"]
    assert max(run_data["max_abs_error"].values()) == 0
    offset = 0.1
    assert "mismatch" in run(report, capsys, *args, expect=2)


def test_load_limit_for_a_nonzero_lower_rail(report, capsys):
    args = ["--net", "REF_MID", "--rail", "REF_HI=5", "--rail", "REF_LO=-1", "--min-v"]
    for target in ("-1", "5", "NaN"):
        run(report, capsys, *args, target, expect=2)
    def limit_at(target):
        return run(report, capsys, *args, str(target))["experiment"]["load_limit"]
    assert limit_at(1)["minimum_ohm"] == pytest.approx(10000)
    assert limit_at(2)["status"] == "open_only"
    assert limit_at(2.1)["status"] == "below_at_open"
