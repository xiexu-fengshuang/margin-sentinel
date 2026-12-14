"""Evidence, scale and failure cases for the host and vendor paths."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from margin_sentinel.cli import main
from margin_sentinel.evidence import find_datasheet, match_rating
from margin_sentinel.llm import OpenAICompatAdapter
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.normalize import Component
from margin_sentinel.pipeline import scan_netlist

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/study"
NET = EXAMPLE / "bus.enet"
BOUND = ROOT / "docs/host-run/ip5306-bound.json"
MANUAL = ROOT / "fixtures/datasheets/C181692.txt"


@pytest.fixture(autouse=True)
def no_model_service(monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **kw: pytest.fail("no live requests in this test"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def host(tmp_path, **kwargs):
    return scan_netlist(kwargs.pop("netlist", NET), config_path=EXAMPLE / "config.json",
                        out_dir=tmp_path, llm_mode="host", review=True,
                        llm_responses=kwargs.pop("llm_responses", BOUND), **kwargs)["report"]


def repeat_netlist(tmp_path, count, conflict=False):
    data = json.loads(NET.read_text(encoding="utf-8"))
    prototype = data["components"]["input"]
    data["components"] = {}
    for i in range(count):
        item = deepcopy(prototype)
        item["props"]["Designator"] = f"U{i+1}"
        if i == 0:
            item["props"]["Absolute Maximum Voltage"] = "4V"
        if i == 1 and conflict:
            item["props"]["Manufacturer Part"] = "Not-IP5306"
        data["components"][f"unit-{i}"] = item
    return save(tmp_path / "many.enet", data)


def test_200_copies_one_document_one_request(tmp_path):
    req = tmp_path / "requests.json"
    report = host(tmp_path, netlist=repeat_netlist(tmp_path, 200), llm_requests_out=req)
    request, = json.loads(req.read_text(encoding="utf-8"))["requests"]
    assert request["text_sha256"] == hashlib.sha256(MANUAL.read_text(encoding="utf-8").encode()).hexdigest()
    llm = report["llm"]
    assert llm["matched_components"] == 200 and llm["extraction_requests"] == 1
    assert len(llm["extractions"]) == 200
    assert llm["extractions"][0]["applied"] == []  # a supplied limit wins
    assert all(t["applied"] == ["voltage"] for t in llm["extractions"][1:])
    assert all(t["host_hash_matched"] for t in llm["extractions"])
    assert report["summary"]["by_severity"] == {"violation": 1, "critical": 0, "unknown": 0, "pass": 199}


def test_conflicting_mpn_no_dispatch(tmp_path):
    result = host(tmp_path, netlist=repeat_netlist(tmp_path, 2, conflict=True))
    assert result["llm"]["extraction_requests"] == 0
    assert "conflicting part" in result["warnings"][0]
    assert result["summary"]["by_severity"]["unknown"] == 1


def test_custom_mpn_manual_and_hash_binding(tmp_path):
    folder = tmp_path / "我的手册"
    folder.mkdir()
    assert host(tmp_path, datasheets=folder)["llm"]["extraction_requests"] == 0
    text = MANUAL.read_text(encoding="utf-8")
    doc = folder / "IP5306.md"
    doc.write_text(text, encoding="utf-8-sig")
    trace, = host(tmp_path, datasheets=folder)["llm"]["extractions"]
    assert trace["datasheet"] == "IP5306.md" and trace["host_hash_matched"]
    assert trace["matches"]["voltage_max_v"] == {
        "line": 10, "section_line": 8, "reason": "", "match": "rating_context"}
    doc.write_text(text + "\nRevision 2", encoding="utf-8")
    after = host(tmp_path, datasheets=folder)
    assert after["summary"]["verdict"] == "incomplete"
    assert "text_sha256 mismatch" in after["warnings"][0]
    assert not after["llm"]["extractions"]


def test_false_absolute_claim_rejected_from_real_operating_table(tmp_path):
    bad = json.loads(BOUND.read_text(encoding="utf-8"))
    bad["datasheet:C181692"]["voltage_max_v"] = 5.5
    result = host(tmp_path, llm_responses=save(tmp_path / "bad.json", bad))
    evidence, = result["llm"]["extractions"]
    assert evidence["rejected"]["voltage_max_v"] == "not_absolute_or_rated"
    assert evidence["matches"]["voltage_max_v"]["match"] == "rejected"
    assert evidence["applied"] == [] and result["summary"]["verdict"] == "incomplete"


@pytest.mark.parametrize("text,reason", [
    ("Recommended Operating Conditions\nVIN 6 V", "not_absolute_or_rated"),
    ("建议工作条件\n输入端 6V", "not_absolute_or_rated"),
    ("Electrical characteristics\nVIN typ 6V", "not_absolute_or_rated"),
    ("Surge test\n6 V", "transient_not_continuous"),
    ("ESD 6 V", "transient_not_continuous"),
    ("Absolute Maximum Ratings\nInput 6 V", ""),
    ("额定电压6V", ""),
])
def test_context_matters(text, reason):
    assert match_rating(text, 6.0, "voltage_max_v", "")["reason"] == reason


def test_repeated_quantity_prefers_supported_section():
    text = "Recommended Operating Conditions\nVIN 6V\nAbsolute Maximum Ratings\nOutput 6V"
    assert match_rating(text, 6, "voltage_max_v", "")["line"] == 4
    assert match_rating("VIN 6V", 6, "voltage_max_v", "")["match"] == "quantity_only"
    assert match_rating(text, 6, "voltage_max_v", "Typical characteristics")["reason"]


def test_vendor_cannot_match_unseen_tail_and_only_attempts_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(OpenAICompatAdapter, "_chat", lambda self, prompt: calls.append(prompt) or '{"voltage_max_v":6}')
    prefix = "x" * 12000
    (tmp_path / "C181692.txt").write_text(prefix + "\nVIN 6 V")
    net = repeat_netlist(tmp_path, 3)
    result = scan_netlist(net, config_path=EXAMPLE / "config.json", datasheets=tmp_path,
                          llm_mode="openai", out_dir=tmp_path)["report"]
    assert len(calls) == 1 and "VIN 6 V" not in calls[0]
    assert result["summary"]["by_severity"]["unknown"] == 2
    for trace in result["llm"]["extractions"]:
        assert trace["truncated"] and trace["text_sha256"] == hashlib.sha256(prefix.encode()).hexdigest()
        assert trace["rejected"]["voltage_max_v"] == "quantity_not_in_datasheet"


def test_vendor_error_does_not_repeat_the_call(tmp_path, monkeypatch):
    calls = []

    def fail(self, prompt):
        calls.append(1)
        raise RuntimeError("service unavailable")

    monkeypatch.setattr(OpenAICompatAdapter, "_chat", fail)
    report = scan_netlist(repeat_netlist(tmp_path, 8), config_path=EXAMPLE / "config.json",
                          llm_mode="openai", out_dir=tmp_path)["report"]
    assert calls == [1]
    assert len(report["llm"]["errors"]) == 1 and report["summary"]["by_severity"]["unknown"] == 7


def test_none_mode_does_not_read_manual(tmp_path, monkeypatch):
    monkeypatch.setattr("margin_sentinel.pipeline.read_datasheet_text", lambda p: pytest.fail("must stay offline"))
    scan_netlist(NET, out_dir=tmp_path)


def test_requests_via_mcp(tmp_path):
    args = dict(netlist=str(NET), config=str(EXAMPLE / "config.json"), out_dir=str(tmp_path),
                llm="host", datasheets=str(MANUAL.parent), llm_requests_out=str(tmp_path / "req.json"),
                llm_responses=str(BOUND), review=True)
    reply = MCPServer().handle({"id": 4, "jsonrpc": "2.0", "method": "tools/call",
                                "params": {"name": "margin_sentinel_scan_netlist", "arguments": args}})
    result = json.loads(reply["result"]["content"][0]["text"])
    assert result["ok"] and Path(result["llm"]["request_file"]).is_file()
    assert result["llm"]["extractions"][0]["host_hash_matched"]


@pytest.mark.parametrize("response", ["[]", '{"dup":1,"dup":42}'])
def test_invalid_response_file_rejected(tmp_path, response):
    path = tmp_path / "invalid.json"
    path.write_text(response)
    with pytest.raises(ValueError, match="host response"):
        host(tmp_path, llm_responses=path)


def test_missing_or_colliding_host_files(tmp_path):
    with pytest.raises(ValueError, match="file not found"):
        host(tmp_path, llm_responses=tmp_path / "missing.json")
    path = save(tmp_path / "part.json", {})
    with pytest.raises(ValueError, match="different files"):
        host(tmp_path, llm_requests_out=path, llm_responses=path)
    assert path.read_text() == "{}"


def test_directories_and_basenames_checked_before_reports(tmp_path, capsys):
    for args in (["--datasheets", str(tmp_path / "missing")], ["--report-name", "../leak"],
                 ["--report-name", "bad\\name"], ["--report-name", ""]):
        assert main(["scan", "--netlist", str(NET), "--out", str(tmp_path/"out"), *args]) == 2
        assert not json.loads(capsys.readouterr().err)["ok"]
    assert not (tmp_path/"out").exists()
    private = tmp_path / "outside.txt"
    private.write_text("private")
    assert find_datasheet(tmp_path/"out", Component("1", "U1", supplier_part="../outside")) is None
