"""Check minimum changes, including cases where no partial change can be recommended."""
import json
from pathlib import Path

import pytest

from margin_sentinel import options as comparisons
from margin_sentinel.cli import main
from margin_sentinel.options import Experiment, options, subset
from margin_sentinel.recheck import read_review, recheck
from margin_sentinel.review import digest

ROOT = Path(__file__).resolve().parents[1]
BUS = ROOT/"demo/bus.study.html"


def changed(tmp_path, plan):
    study = tmp_path/"plan.json"
    study.write_text(json.dumps(plan), encoding="utf-8")
    return Path(recheck(BUS, tmp_path, study=study)["study"]["json"])


@pytest.mark.parametrize("case,minimum,all_pass", [
    ("bus", ["C1", "R1"], ["C1", "D1", "R1"]),
    ("corners", ["R1"], ["C1", "D1", "R1"]),
    ("marginal", ["C1"], ["C1"]),
])
def test_each_selection_agrees_with_export_and_rescan(tmp_path, case, minimum, all_pass):
    report = ROOT/f"demo/{case}.study.html"
    result = options(report, tmp_path)
    assert result["clear"]["solutions"] == [minimum]
    assert result["pass"]["solutions"] == [all_pass]
    data = Experiment(report).compare()
    assert len(data["choices"]) == result["combinations"] == 2 ** len(data["refs"])
    for item in data["choices"]:
        plan = subset(data["plan"], item["refs"])
        path = tmp_path/"test.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        replay = recheck(report, tmp_path, study=path)
        rebuilt = read_review(Path(replay["study"]["json"]))
        variant = rebuilt["candidate" if item["refs"] else "original"]
        assert variant["summary"]["by_severity"] == item["counts"]
        assert {r["id"]: r["severity"] for r in item["rows"]} == {
            r["id"]: r["severity"] for r in variant["envelope"]}
        assert rebuilt["original"]["summary"]["by_severity"] == result["original"]
    for goal, selected in [("clear", minimum), ("pass", all_pass)]:
        assert json.loads(Path(result[goal]["study"]).read_bytes()) == subset(data["plan"], selected)


def test_unknown_hidden_by_another_condition_never_qualifies(tmp_path):
    run = recheck(ROOT/"demo/review.study.html", tmp_path, study=ROOT/"examples/study/plan.json")
    report = Path(run["study"]["json"])
    data = Experiment(report).compare()
    first = data["choices"][0]
    assert first["unresolved"] == 9 > first["counts"]["unknown"] == 6
    assert any(r["severity"] == "violation" and r["unknown_in"] for r in first["rows"])
    result = options(report, tmp_path)
    for goal in ("pass", "clear"):
        assert result[goal] == {"minimum": None, "solutions": []}


def test_zero_changes_beat_candidate_that_worsens_results(tmp_path):
    plan = {"conditions": {"lower": {"BUS": 30}}, "candidate": {"C1": {"voltage_max_v": 10}}}
    result = options(changed(tmp_path, plan), tmp_path)
    assert result["pass"]["solutions"] == result["clear"]["solutions"] == [[]]
    assert result["pass"]["minimum"] == 0
    assert "candidate" not in json.loads(Path(result["pass"]["study"]).read_bytes())


def test_multi_field_part_is_indivisible(tmp_path):
    plan = read_review(BUS)["plan"]
    plan["candidate"]["R1"]["voltage_max_v"] = 51
    data = Experiment(changed(tmp_path, plan)).compare()
    assert len(data["choices"]) == 8
    assert data["winners"] == {"clear": [], "pass": []}


def test_no_silent_approximation_or_malformed_selection(tmp_path, monkeypatch):
    exp = Experiment(BUS)
    for refs in (["R1", "R1"], ["u1"], "R1", [1], [None]):
        with pytest.raises(ValueError, match="distinct"):
            exp.trial(refs)
    with pytest.raises(ValueError, match="candidate"):
        Experiment(ROOT/"demo/pins.study.html")
    monkeypatch.setattr(comparisons, "MAX_EVALUATIONS", 10)
    with pytest.raises(ValueError, match="too many"):
        options(BUS, tmp_path)
    assert not list(tmp_path.iterdir())


def test_checksum_and_original_result_both_checked(tmp_path):
    data = read_review(BUS)
    data["original"]["summary"]["total"] = 1
    path = tmp_path/"input.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="checksum"):
        options(path, tmp_path)
    data.pop("review_sha256")
    data["review_sha256"] = digest(data)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="reproduced"):
        options(path, tmp_path)


def test_escaping_cli_and_input_preservation(tmp_path, capsys):
    data = read_review(BUS)
    data["project"] = "</script><script>throw 777</script>"
    data.pop("review_sha256")
    data["review_sha256"] = digest(data)
    path = tmp_path/"input.json"
    path.write_text(json.dumps(data))
    assert main(["options", "--report", str(path), "--out", str(tmp_path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] and result["clear"]["minimum"] == 2
    assert data["project"] not in Path(result["html"]).read_text(encoding="utf-8")
    existing = Path(result["pass"]["study"])
    existing.write_bytes(path.read_bytes())
    with pytest.raises(ValueError, match="overwrite"):
        options(existing, tmp_path)
    assert existing.read_bytes() == path.read_bytes()
