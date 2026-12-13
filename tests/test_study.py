import json
from pathlib import Path

import pytest

from margin_sentinel.cli import main
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.study import load_study

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/study"
HOST = ROOT / "docs/host-run/ip5306-responses.json"


def scan(tmp_path, plan=None, **kwargs):
    path = EXAMPLE / "plan.json"
    if plan is not None:
        path = tmp_path / "plan.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
    return scan_netlist(EXAMPLE / "bus.enet", config_path=EXAMPLE / "config.json",
                        study_path=path, out_dir=tmp_path, **kwargs)


def test_host_replay_and_recheck(tmp_path):
    result = scan(tmp_path, llm_mode="host", llm_responses=HOST, llm_requests_out=tmp_path / "req.json")
    assert len(json.loads((tmp_path / "req.json").read_text("utf-8"))["requests"]) == 1
    assert result["report"]["summary"]["verdict"] == "pass"
    output = result["study"]
    assert output["original"]["by_severity"] == dict(violation=2, critical=1, unknown=0, **{"pass": 6})
    assert output["candidate"]["by_severity"]["pass"] == 9
    data = json.loads(Path(output["json"]).read_text("utf-8"))
    assert len(data["original"]["runs"]) == 4
    assert data["original"]["runs"][0]["findings"] == result["report"]["findings"]
    assert data["original"]["runs"][0]["summary"] == result["report"]["summary"]
    assert "原方案：**不通过**" in result["markdown"]
    assert "基准结论" in result["markdown"]
    worst = {f["id"]: f for f in data["original"]["envelope"]}
    assert worst["voltage:filter"]["condition"] == "上限"
    assert worst["voltage:filter"]["ratio"] == 1.04
    assert worst["power:bleed"]["ratio"] == 1.0816
    assert worst["voltage:input"]["limit_source"] == "llm extraction"
    assert data["extractions"][0]["applied"] == ["voltage"]
    assert data["candidate"]["runs"][-1]["summary"]["verdict"] == "pass"


def test_missing_host_kept_unknown(tmp_path):
    result = scan(tmp_path)
    assert result["study"]["candidate"]["verdict"] == "incomplete"
    assert result["study"]["candidate"]["unresolved_checks"] == 1


def test_divider_current_recomputed_independently(tmp_path):
    result = scan(tmp_path, {"conditions": {"up": {"VLOGIC": 12}, "down": {"VLOGIC": 2}}})
    runs = json.loads(Path(result["study"]["json"]).read_text("utf-8"))["original"]["runs"]
    currents = [next(f for f in r["findings"] if f["rule"] == "current") for r in runs]
    assert [f["ratio"] for f in currents] == [0.5, 1.2, 0.2]
    assert all(f["estimated"] for f in currents)


def test_candidate_at_exact_threshold_still_critical(tmp_path):
    plan = {"conditions": {"high": {"BUS": 40}}, "candidate": {"C1": {"voltage_max_v": 50}}}
    result = scan(tmp_path, plan)
    assert result["study"]["candidate"]["by_severity"]["critical"] == 1


@pytest.mark.parametrize("gate", ["violation", "critical", "unknown", "incomplete"])
def test_gate_can_see_violation_and_unknown_on_same_id(gate, tmp_path, capsys):
    plan = tmp_path / "study.json"
    plan.write_text('{"conditions":{"off":{"BUS":0},"high":{"BUS":52}}}')
    code = main(["scan", "--netlist", str(EXAMPLE / "bus.enet"), "--out", str(tmp_path),
                 "--config", str(EXAMPLE / "config.json"), "--study", str(plan),
                 "--llm", "host", "--llm-responses", str(HOST), "--fail-on", gate])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["verdict"] == "fail"
    assert payload["baseline"]["verdict"] == "pass"
    assert payload["summary"]["unresolved_checks"] == 4
    assert "candidate" not in payload["study"]


@pytest.mark.parametrize("plan", [
    {}, {"conditions": {}}, {"conditions": {"基准": {"BUS": 2}}},
    {"conditions": {"bad": {"BUS": True}}}, {"conditions": {"bad": {"BUS": float("nan")}}},
    {"conditions": {"bad": {"BUZ": 52}}}, {"conditions": {"ok": {"BUS": 52}}, "typo": {}},
    *[{"conditions": {"ok": {"BUS": 52}}, "candidate": candidate}
      for candidate in ({"C0": {"voltage_max_v": 80}}, {"C1": {"power_w": 1}},
                        {"C1": {"voltage_max_v": 0}}, {"C1": {"voltage": 80}},
                        {"C1": {"current_rating_a": 3}})]
])
def test_bad_study_rejected_before_export(plan, tmp_path):
    with pytest.raises(ValueError):
        scan(tmp_path, plan)
    assert not (tmp_path / "bus.study.html").exists()


def test_duplicate_keys_and_redaction(tmp_path):
    path = tmp_path / "x.json"
    path.write_text('{"conditions":{"a":{"BUS":1,"BUS":2}}}')
    with pytest.raises(ValueError, match="duplicate"):
        load_study(path, False)
    with pytest.raises(ValueError, match="redact"):
        scan(tmp_path, redact=True)


def test_html_embeds_exact_data_as_text(tmp_path):
    name = "</script><b>负载</b>"
    out = scan(tmp_path, {"conditions": {name: {"BUS": 12}}})["study"]
    html = Path(out["html"]).read_text("utf-8")
    assert name not in html
    embedded = html.split('type="application/json">')[1].split('</script>')[0]
    assert json.loads(embedded) == json.loads(Path(out["json"]).read_text("utf-8"))


def test_mcp_study(tmp_path):
    import io
    args = dict(netlist=str(EXAMPLE / "bus.enet"), config=str(EXAMPLE / "config.json"),
                study=str(EXAMPLE / "plan.json"), out_dir=str(tmp_path),
                llm="host", llm_responses=str(HOST))
    req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "margin_sentinel_scan_netlist", "arguments": args}}
    stdout = io.StringIO()
    MCPServer(stdin=io.StringIO(json.dumps(req) + "\n"), stdout=stdout).serve()
    payload = json.loads(json.loads(stdout.getvalue())["result"]["content"][0]["text"])
    assert payload["verdict"] == "fail" and payload["baseline"]["verdict"] == "pass"
    assert payload["study"]["candidate"]["verdict"] == "pass"
    assert payload["findings"][0]["condition"] == "上限"
