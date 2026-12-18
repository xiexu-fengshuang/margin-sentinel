"""Local inference stays optional. Replay recorded public outputs through the real scan."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from margin_sentinel.llm import EXTRACTION_PROMPT
from margin_sentinel.supply import FIELD, bind_choice, candidates, focused_query, request_text
from scripts.benchmark_supply import prepare, read, verify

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
