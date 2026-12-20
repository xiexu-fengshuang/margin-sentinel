"""Exercise the real, offline stdio process and the source-bound local model evidence."""
from copy import deepcopy
import json

import pytest

from scripts import agent_case as agent


@pytest.fixture(scope="module")
def review():
    return agent.replay()


def test_replay_equals_recorded_tool_responses_and_portable_page(review):
    data = review["session"]
    assert data == agent.load(agent.TRACE)
    assert agent.render(review) == agent.read(agent.VIEW)
    assert len(data["inference"]) == 3
    assert [r["id"] for r in data["events"]] == list(range(3, 12))
    assert [r["id"] for r in review["alternatives"]] == [12, 13]
    assert all(not e["arguments"].get("include_findings") for e in data["events"])
    assert all(e["arguments"]["out_dir"] == "$run" for e in data["events"])
    assert all(k not in json.dumps(review) for k in ("127.0.0.1", "Bearer ", str(agent.ROOT)))


def test_only_the_focused_original_line_supplies_the_rating(review):
    data = review["session"]
    request, direct, verified = (e["result"] for e in data["events"][:3])
    assert request["verdict"] == "incomplete" and request["by_severity"]["unknown"] == 9
    assert data["inference"]["direct"]["answer"][agent.FIELD] == 5.5
    assert direct["extractions"][0]["rejected"] == {agent.FIELD: "not_absolute_or_rated"}
    assert not direct["extractions"][0]["applied"]
    evidence, = verified["extractions"]
    assert data["inference"]["focused"]["answer"]["choice"] == "A"
    assert evidence["host_hash_matched"] and evidence["source_lines"][agent.FIELD] == 10
    assert evidence["values"][agent.FIELD] == 6 and verified["by_severity"]["unknown"] == 9
    assert evidence["text_sha256"] == data["source_sha256"]
    assert "5.5" in review["source_rows"]["23"] and "VIN" in review["source_rows"]["10"]


def test_parent_snapshots_match_and_the_old_file_is_refused(review):
    data = review["session"]
    events = {r["key"]: r for r in data["events"]}
    assert [e["key"] for e in events.values() if e["isError"]] == ["stale"]
    assert "different review" in events["stale"]["result"]["error"]
    checked = events["focused"]["result"]["review_sha256"]
    assert checked != review["stale_parent"]
    for source in [events["one"], *review["alternatives"]]:
        assert source["result"]["change"]["parent_sha256"] == checked
        assert source["arguments"]["report"] == "$run/focused.study.html"
    rest = events["rest"]["result"]
    assert rest["change"]["parent_sha256"] == events["one"]["result"]["review_sha256"]
    assert rest["verdict"] == "fail" and rest["candidate"]["verdict"] == "pass"
    for key in ("candidate", "original"):
        assert events[key]["result"]["review_sha256"] == rest["review_sha256"]


def test_recorded_model_choice_and_counterfactuals_are_separate(review):
    data = review["session"]
    assert data["inference"]["priority"]["answer"] == {"choice": "VLOGIC"}
    assert data["priority"]["fallback"] and data["priority"]["used"] == "BUS"
    trials = [data["events"][5], *review["alternatives"]]
    assert {next(iter(e["arguments"]["rails"])):
            (e["result"]["change"]["resolved"], e["result"]["change"]["new_violations"]) for e in trials
            } == {"BUS": (4, 2), "VLOGIC": (4, 0), "AUX": (1, 0)}
    a, b = [r["result"]["focus"]["connected_checks"] for r in data["events"][-2:]]
    assert a["by_severity"]["violation"] == 2 and b["by_severity"]["pass"] == 4


@pytest.mark.parametrize("field", ["direct", "focused", "priority"])
def test_changed_prompt_refuses_replay_before_the_result_can_be_used(tmp_path, field):
    stored = agent.load(agent.TRACE)
    stored["inference"][field]["request_sha256"] = "0"*64
    with pytest.raises(ValueError, match="model request mismatch"):
        agent.run_session(tmp_path, archived=stored)


def test_fabricated_output_cannot_pass_mcp_comparison(tmp_path):
    data = agent.load(agent.TRACE)
    data["events"][5]["result"]["by_severity"]["violation"] = 0
    with pytest.raises(ValueError, match="differ from"):
        agent.run_session(tmp_path, archived=data)


def test_replay_never_launches_model_server(tmp_path, monkeypatch):
    def invalid(*args, **kwargs):
        raise AssertionError("live inference is forbidden in offline mode")
    monkeypatch.setattr(agent, "serve", invalid)
    monkeypatch.setattr(agent, "infer", invalid)
    data = agent.load(agent.TRACE)
    assert agent.run_session(tmp_path, archived=data) == data


def test_choice_only_allows_listed_explicit_test_inputs():
    top = [{"net": "N1", "sole": 3}, {"net": "N2", "sole": 3}, {"net": "N3", "sole": 4}]
    query, options = agent.priority_query(top, {"N1": -1, "N2": 2})
    assert query[2]["enum"] == ["N1", "N2"]
    with pytest.raises(ValueError, match="approved"):
        agent.choose_net("N3", options)
    assert agent.choose_net("N1", options) == agent.choose_net("N2", options) == "N2"
    _, options = agent.priority_query(top, {"N1": 1, "N2": 2, "N3": 0})
    assert agent.choose_net("N2", options) == "N3"
    with pytest.raises(ValueError, match="no missing net"):
        agent.priority_query(top, {"UNKNOWN": 42})


def test_untrusted_text_in_record_stays_embedded_as_data(review):
    payload = deepcopy(review)
    marker = "</script><h1>not a header</h1>"
    payload["source_rows"]["10"] = marker
    html = agent.render(payload)
    assert marker not in html
    raw = html.split('<script id="payload" type="application/json">')[1].split("</script>")[0]
    assert json.loads(raw)["source_rows"]["10"] == marker
