"""Local inference stays optional. Replay recorded public outputs through the real scan."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from margin_sentinel.llm import EXTRACTION_PROMPT
from margin_sentinel.supply import (FIELD, bind_choice, candidates, focused_query, paired_decision,
                                    paired_queries, request_text)
from scripts.benchmark_supply import prepare, read, verify, verify_paired
from scripts.local_supply import infer

TRACES = Path(__file__).resolve().parents[1] / "docs/local-runs"


def request(text):
    return {"type": "datasheet_extraction", "part": "X", "id": "datasheet:X",
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "prompt": EXTRACTION_PROMPT.format(part="X", text=text)}


@pytest.mark.parametrize("key,expected", [
    ("lfm", (2, 2, 4, 0)),
    ("ibm", (0, 3, 4, 4)),
    ("qwen", (3, 4, 5, 5)),
    ("smol", (0, 4, 3, 3)),
])
def test_recorded_models_through_host_and_rules(tmp_path, key, expected):
    trace = read(TRACES / (key + ".json"))
    data = verify(tmp_path, prepare(tmp_path), key, trace)
    assert tuple(data[k] for k in ("direct_correct", "choice_correct", "focus_correct", "applied")) == expected
    assert data["wrong_applied"] == 0
    assert sum(data["checks"].values()) == len(data["rows"]) == 10
    assert data["checks"]["unknown"] == 10 - data["applied"]
    assert all(r["applied_v"] is None for r in data["rows"] if r["expected_v"] is None)
    first = data["rows"][0]
    if key == "qwen":
        assert first["part"] == "C181692" and first["applied_v"] == 6 and first["direct"] == 5.5
    if key in ("ibm", "lfm"):
        assert len({r["focused"] for r in data["rows"]}) == 1


@pytest.mark.parametrize("field", ["text_sha256", "prompt", "id", "type"])
def test_changed_request_rejected(field):
    req = request("Absolute maximum ratings\nVIN 9 V")
    req[field] += "extra"
    with pytest.raises(ValueError):
        request_text(req)


@pytest.mark.parametrize("line", [
    "VOUT 9 V", "VIN transient 9 V", "Gate voltage 9 V", "ESD VIN 9 V",
    "VIN logic pin 9 V", "VIN 9 V/s", "VIN input slew rate 9 V/µs",
    "VIN = VOUT + 9 V", "VIN recommended voltage 9 V", "VDD 9 V/V",
])
def test_selected_non_supply_value_cannot_enter_review(line):
    req = request("Absolute Maximum Ratings\n" + line)
    result, reason = bind_choice(req, "V1")
    assert result[FIELD] is None and reason != "accepted"


def test_conflicting_input_domains_require_human_review():
    req = request("极限参数\nVDD 3.6 V\nVIN 9 V")
    for choice in ("V1", "V2"):
        assert bind_choice(req, choice)[1] == "multiple_supply_limits"


def test_focused_query_does_not_see_reasons_or_ground_truth():
    text = "Recommended Operating Conditions\nVIN 1.8 V\nAbsolute maximum ratings\nVOUT 12 V\nVIN 9000 mV"
    rows = candidates(text)
    query, labels = focused_query(rows)
    assert labels == {"A": "V2", "B": "V3"}
    assert "VOUT 12 V" in query[0] and "VIN 9000 mV" in query[0] and "VIN 1.8 V" not in query[0]
    assert "not_input_supply" not in query[0]
    assert bind_choice(request(text), labels["A"])[0][FIELD] is None
    assert bind_choice(request(text), labels["B"])[0][FIELD] == 9
    assert bind_choice(request(text), "NONE")[0][FIELD] is None
    with pytest.raises(ValueError, match="choice"):
        bind_choice(request(text), "V42")


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "source", "weights", "prompt", "decision"])
def test_inconsistent_replay_refused(tmp_path, mutation):
    trace = read(TRACES / "qwen.json")
    row = trace["records"][0]
    if mutation == "missing":
        trace["records"].pop()
    elif mutation == "duplicate":
        trace["records"].append(row)
    elif mutation == "source":
        row["text_sha256"] = "wrong"
    elif mutation == "weights":
        trace["sha256"] = "wrong"
    elif mutation == "prompt":
        row["selection"]["request_sha256"] = "wrong"
    else:
        row["decision"] = "abstained"
    with pytest.raises(ValueError):
        verify(tmp_path, prepare(tmp_path), "qwen", trace)


@pytest.mark.parametrize("key,counts", [
    ("lfm", (6, 15, 0, 2, 0, 6)),
    ("ibm", (1, 1, 0, 18, 3, 1)),
    ("qwen", (6, 3, 11, 3, 0, 6)),
    ("smol", (6, 17, 0, 0, 0, 6)),
])
def test_recorded_paired_runs_separate_model_from_rules(tmp_path, key, counts):
    trace = read(TRACES / "paired" / (key + ".json"))
    data = verify_paired(tmp_path, prepare(tmp_path), key, trace)
    fields = ("positive_supply", "positive_other", "negative", "unstable", "incomplete", "applied")
    assert tuple(data[k] for k in fields) == counts
    assert sum(counts[:-1]) == data["lines"] == 23
    assert data["wrong_applied"] == 0 and data["checks"]["unknown"] == 10 - counts[-1]
    assert all(s["rules_only_v"] == s["expected_v"] for s in data["rows"])
    if key == "qwen":
        assert data["rows"][0]["check"]["ratio_text"] == "83.3%"
        assert data["rows"][3]["check"]["severity"] == "violation"


def test_paired_classification_hides_parser_decisions_and_swaps_labels():
    rows = candidates("Absolute Maximum Ratings\nVIN 9 V\nOutput VOUT 5 V\nCE 0.3 V to VIN + 0.3 V")
    pairs = paired_queries(rows)
    assert list(pairs) == [2, 3, 4]
    for line, (first, second) in pairs.items():
        assert first[1:] == second[1:]
        a, b = first[0].splitlines(), second[0].splitlines()
        assert a[:-3] == b[:-3] and a[-3][3:] == b[-2][3:] and a[-2][3:] == b[-3][3:]
        assert not any(r["issue"] and r["issue"] in first[0] for r in rows)
    assert "VOUT" in pairs[3][0][0]


@pytest.mark.parametrize("pair,reason", [("AA", "order_sensitive"), ("BB", "order_sensitive"),
                                          ("BA", "abstained"), ("AB", "accepted"),
                                          ("?B", "incomplete_output")])
def test_paired_behavior(pair, reason):
    req = request("极限参数\n输入电压 VIN 6500 mV")
    answer, actual, choice = paired_decision(req, {2: pair})
    assert actual == reason
    assert answer[FIELD] == (6.5 if pair == "AB" else None)
    assert choice == ("V1" if pair == "AB" else "NONE")


def test_failed_output_blocks_entire_excerpt_even_with_positive_vote():
    req = request("极限参数\nVIN 6 V\nVOUT 3 V")
    assert paired_decision(req, {2: "AB", 3: "A?"})[1] == "incomplete_output"
    assert paired_decision(req, {2: "BA", 3: "AB"})[1] == "no_supported_match"
    assert paired_decision(req, {2: "AB", 3: "AB"})[0][FIELD] == 6
    assert paired_decision(request("Operating conditions\nVIN 9 V"), {})[1] == "no_rating_rows"


@pytest.mark.parametrize("votes", [{}, {2: "AA", 3: "BA"}, {2: "C"}, {2: "ABA"}, {2: 3}])
def test_paired_vote_set_is_exact(votes):
    with pytest.raises(ValueError):
        paired_decision(request("Absolute maximum ratings\nVIN 6 V"), votes)


@pytest.mark.parametrize("change", ["missing", "duplicate", "reverse", "invalid", "failure", "choice", "decision"])
def test_paired_trace_requires_both_orders(tmp_path, change):
    trace = read(TRACES / "paired/qwen.json")
    row = trace["records"][0]
    pair = row["pairs"][0]
    if change == "missing":
        row["pairs"].clear()
    elif change == "duplicate":
        row["pairs"].append(pair)
    elif change == "reverse":
        pair["first"], pair["second"] = pair["second"], pair["first"]
    elif change == "invalid":
        pair["second"]["answer"]["choice"] = "C"
    elif change == "failure":
        pair["second"]["answer"] = None
    else:
        row[change] = "changed"
    with pytest.raises(ValueError):
        verify_paired(tmp_path, prepare(tmp_path), "qwen", trace)


@pytest.mark.parametrize("finish,raw", [
    ("length", '{"choice":"A"}'), ("stop", '{"choice":"B"'), ("stop", '{"choice":2}'),
    ("stop", '{"choice":"A","text":"unexpected"}'),
])
def test_invalid_model_output_never_becomes_a_vote(finish, raw):
    query = paired_queries(candidates("极限参数\nVIN 6 V"))[2][0]

    def send(*_):
        return {"choices": [{"finish_reason": finish, "message": {"content": raw}}], "usage": {}}

    with pytest.raises(ValueError):
        infer(send, query)
    record = infer(send, query, capture_failure=True)
    assert record["answer"] is None and record["finish"] == finish and record["raw"] == raw
