"""Host-driven inference and repeated, recorded local model experiments."""
from contextlib import nullcontext
from datetime import datetime
import hashlib
import json

import pytest

from margin_sentinel.llm import EXTRACTION_PROMPT
from margin_sentinel.supply import FIELD
from scripts import agent_matrix as matrix, benchmark_supply as bench, local_supply as local

SUPPLY = matrix.ROOT / "docs/local-runs/retry"


@pytest.fixture(scope="module")
def comparison():
    return matrix.compare()


def test_page_is_generated_from_fresh_mcp_results(comparison):
    assert matrix.render(comparison) == matrix.PAGE.read_text(encoding="utf-8")
    assert comparison["summary"] == {
        "baseline": dict(sessions=4, complete=3, inferences=11, mcp=30, corrected=3,
                         priority=3, retried=0, direct_applied=0),
        "retry": dict(sessions=4, complete=4, inferences=14, mcp=37, corrected=3,
                      priority=4, retried=1, direct_applied=0)
    }
    sample = {"answer": "</script><script>1"}
    html = matrix.render(sample)
    encoded = html.split('<script id="payload" type="application/json">', 1)[1].split("</script>", 1)[0]
    assert "<" not in encoded and json.loads(encoded) == sample


@pytest.mark.parametrize("key,numeric,suggested,applied", [
    ("lfm", 5.5, "BUS", 6), ("ibm", 150, "AUX", 4),
    ("qwen", 5.5, "VLOGIC", 5), ("smol", 5.5, "AUX", 3),
])
def test_followup_is_separate_and_never_turns_the_original_green(comparison, key, numeric, suggested, applied):
    first, second = (next(r for r in comparison[phase] if r["key"] == key)
                     for phase in ("baseline", "retry"))
    assert datetime.fromisoformat(first["started_utc"]) < datetime.fromisoformat(second["started_utc"])
    assert first["sha256"] == second["sha256"] == matrix.load(matrix.SPECS)[key]["sha256"]
    for r in (first, second):
        assert r["inference"]["direct"]["answer"] == {FIELD: numeric}
        events = {e["key"]: e["result"] for e in r["events"]}
        assert not events["direct"]["extractions"][0]["applied"]
        if r is first and key == "lfm":
            assert r["status"] == "no_rating" and r["reason"] == "abstained"
            assert list(events) == ["request", "direct", "focused"]
            assert "priority" not in r
            continue
        assert r["inference"]["priority"]["answer"]["choice"] == suggested
        assert r["priority"]["used"] == "BUS"
        assert r["priority"]["fallback"] is (suggested != "BUS")
        assert events["one"]["change"]["new_violations"] == 2
        assert events["rest"]["by_severity"]["violation"] == 2
        assert events["rest"]["candidate"]["by_severity"]["pass"] == 9
        assert "different review" in events["stale"]["error"]
        assert ("retry" in events) == (key == "lfm")
    score = comparison["excerpts"][key]
    assert score["applied"] == applied
    assert score["wrong_applied"] == score["incomplete"] == 0
    assert (score["calls"], score["retried"]) == ((56, 10) if key == "lfm" else (10, 0))
    assert len(score["rows"]) == 10
    assert sum(row["expected_v"] is not None for row in score["rows"]) == 6
    assert not any(row["applied_v"] is not None and row["expected_v"] is None for row in score["rows"])


@pytest.mark.parametrize("mutation", ["weight", "prompt", "event", "mode", "label", "vote"])
def test_replay_does_not_infer_or_trust_saved_verdicts(tmp_path, monkeypatch, mutation):
    def offline(*args, **kwargs):
        pytest.fail("replay must not launch an inference engine")

    monkeypatch.setattr(matrix, "infer", offline)
    monkeypatch.setattr(matrix, "serve", offline)
    row = matrix.load(matrix.ARCHIVE / "retry/lfm.json")
    if mutation == "weight":
        row["sha256"] = "changed"
    elif mutation == "prompt":
        row["inference"]["line10_0"]["request_sha256"] = "changed"
    elif mutation == "event":
        row["events"][-1]["result"].clear()
    elif mutation == "label":
        row["inference"]["focused"]["answer"]["choice"] = "Y"
    elif mutation == "vote":
        row["inference"]["line10_1"]["answer"]["choice"] = "A"
    with pytest.raises(ValueError):
        matrix.run_trial("lfm", tmp_path, archived=row, retry=mutation != "mode")


@pytest.mark.parametrize("change", ["unexpected", "omitted", "initial", "reversed", "prompt", "no_flag"])
def test_excerpt_retry_requires_valid_trigger_and_both_votes(tmp_path, change):
    key = "ibm" if change == "unexpected" else "lfm"
    data = matrix.load(SUPPLY / f"{key}.json")
    row = data["records"][0]
    if change == "unexpected":
        row["pairs"] = []
    elif change == "omitted":
        row.pop("pairs")
    elif change == "initial":
        row["initial_decision"] = "accepted"
    elif change == "reversed":
        pair = next(r["pairs"][0] for r in data["records"] if r["pairs"])
        pair["first"], pair["second"] = pair["second"], pair["first"]
    elif change == "prompt":
        row["focused"]["request_sha256"] = "bad"
    else:
        data.pop("retry_abstention")
    with pytest.raises(ValueError):
        bench.verify_retry(tmp_path, bench.prepare(tmp_path), key, data)


@pytest.mark.parametrize("choices,expected,decision", [
    (["A"], None, None),  # concrete, unsupported VOUT must not trigger another request
    (["B"], 9, "accepted"),
    (["NONE", "B", "A", "A", "B"], 9, "accepted"),
    (["NONE", "B", "A", "A", "A"], None, "order_sensitive"),
    (["NONE", "A", "B", "B", "A"], None, "no_supported_match"),
    (["NONE", None, "A", "A", "B"], None, "incomplete_output"),
])
def test_local_host_limited_to_one_swap_per_row(tmp_path, monkeypatch, choices, expected, decision):
    text = "Absolute Maximum Ratings\nVOUT 12 V\nVIN 9 V"
    request = {"type": "datasheet_extraction", "part": "X", "id": "datasheet:X",
               "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
               "prompt": EXTRACTION_PROMPT.format(part="X", text=text)}
    pending = iter(choices)

    def send(method, route, body):
        chosen = next(pending)
        return {"choices": [{"finish_reason": "stop" if chosen else "length",
                             "message": {"content": json.dumps({"choice": chosen})}}], "usage": {}}

    monkeypatch.setattr(local, "serve", lambda *_: nullcontext((send, "offline-test")))
    model = tmp_path / "sample"
    model.write_bytes(b"dummy")
    answers, trace = local.run(tmp_path / "server", model, [request], retry_abstention=True)
    assert not list(pending)
    assert answers[request["id"]][FIELD] == expected
    row, = trace["records"]
    assert ("pairs" in row) == (choices[0] == "NONE")
    assert (row["decision"] == decision if decision else row["decision"] != "accepted")
    if "pairs" in row:
        assert [p["line"] for p in row["pairs"]] == [2, 3]


def test_conflicting_strategies_rejected_before_loading_model():
    with pytest.raises(ValueError, match="strategy"):
        local.run(None, None, [], paired=True, retry_abstention=True)
