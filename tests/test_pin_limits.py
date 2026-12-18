"""Static signed terminal constraints stay independent of a part-wide rating."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from margin_sentinel.cli import main
from margin_sentinel.config import load_config
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.recheck import recheck, verified_review
from margin_sentinel.triage import triage

CASE = Path(__file__).resolve().parents[1] / "examples/pins"


def read(name):
    return json.loads((CASE / name).read_text(encoding="utf-8"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def scan(work, *, cfg=None, net=None, **kwargs):
    config = CASE / "config.json" if cfg is None else save(work / "config.json", cfg)
    bench = CASE / "bench.enet" if net is None else save(work / "bench.enet", net)
    return scan_netlist(bench, config_path=config, out_dir=work, **kwargs)


def rows(items):
    return {f["id"]: f for f in items}


def test_original_checks_identical_alongside_seven_terminal_limits(tmp_path):
    cfg = read("config.json")
    cfg.pop("pin_limits")
    without = scan(tmp_path, cfg=cfg)["report"]
    assert "pin_limits" not in without["config"]
    result = scan(tmp_path, study_path=CASE / "plan.json")
    doc, _ = verified_review(Path(result["study"]["html"]))
    assert doc["config"]["pin_limits"] == read("config.json")["pin_limits"]
    assert result["report"]["summary"]["by_rule"]["pin_voltage"]["pass"] == 7
    runs = {r["name"]: rows(r["findings"]) for r in doc["original"]["runs"]}
    assert len(runs) == 6 and all(len(r) == 9 for r in runs.values())
    assert [f for f in runs["基准"].values() if f["rule"] != "pin_voltage"] == without["findings"]
    assert runs["基准"]["voltage:regulator"]["unknown_reason"] == "multi_rail_understated"
    assert runs["源极下移"]["voltage:switch"]["severity"] == "pass"
    assert runs["源极下移"]["pin.VGS:switch"]["ratio"] == 1.0833
    assert runs["源极下移"]["pin.VDS:switch"]["severity"] == "pass"
    assert runs["栅极负偏"]["pin.VGS:switch"]["inputs"]["signed_v"] == -13
    assert runs["栅极负偏"]["pin.VGS:switch"]["inputs"]["stress_v"] == 13
    assert runs["源极抬升"]["pin.VGS:switch"]["severity"] == "critical"
    assert runs["基准"]["pin.VOUT_HI:regulator"]["inputs"]["signed_v"] == -1.7
    assert runs["基准"]["pin.VOUT_HI:regulator"]["ratio"] == 0
    assert runs["输入掉电"]["pin.VOUT_HI:regulator"]["ratio"] == 11
    assert runs["输入掉电"]["pin.VOUT_LO:regulator"]["severity"] == "pass"
    assert runs["输出负偏"]["pin.VOUT_LO:regulator"]["severity"] == "violation"
    assert runs["输出负偏"]["pin.VOUT_HI:regulator"]["severity"] == "pass"
    assert doc["original"]["summary"]["by_severity"] == {
        "pass": 3, "violation": 3, "critical": 0, "unknown": 3,
    }


@pytest.mark.parametrize("rails,key,expected,reason", [
    ({"DRIVE": 9.5999}, "VGS", "pass", None),
    ({"DRIVE": 9.6}, "VGS", "critical", None),
    ({"DRIVE": -12}, "VGS", "violation", None),
    ({"DRIVE": 0}, "VGS", "unknown", "zero_voltage_differential"),
    ({"LOAD": -1}, "VDS", "unknown", "reverse_pin_polarity"),
    ({"LOAD": 30}, "VDS", "violation", None),
    ({"FEED": -1}, "VIN", "unknown", "reverse_pin_polarity"),
    ({"FEED": 7}, "VIN", "violation", None),
    ({"HOLD": 5.239}, "VOUT_HI", "pass", None),
    ({"HOLD": 5.24}, "VOUT_HI", "critical", None),
    ({"HOLD": 5.3}, "VOUT_HI", "violation", None),
    ({"HOLD": -.3}, "VOUT_LO", "violation", None),
    ({"ENABLE": 5}, "CE_HI", "pass", None),
    ({"ENABLE": 5.31}, "CE_HI", "violation", None),
    ({"ENABLE": -.31}, "CE_LO", "violation", None),
])
def test_modes_and_inclusive_thresholds(tmp_path, rails, key, expected, reason):
    items = scan(tmp_path, rail_overrides=rails)["report"]["findings"]
    f, = (f for f in items if f["id"].startswith(f"pin.{key}:"))
    assert f["severity"] == expected and f["unknown_reason"] == reason
    assert (f["ratio"] is None) == (expected == "unknown")


def test_pin_dependencies_are_local_and_recheck_uses_frozen_rules(tmp_path):
    cfg = read("config.json")
    for net in ("DRIVE", "LOAD"):
        del cfg["rails"][net]
    result = scan(tmp_path, cfg=cfg, review=True)
    source = Path(result["study"]["html"])
    doc, sha = verified_review(source)
    tasks = {r["net"]: r for r in doc["priorities"]}
    assert set(tasks) == {"DRIVE", "LOAD"}
    for name, key in (("DRIVE", "VGS"), ("LOAD", "VDS")):
        assert tasks[name]["sole"] == 1 and tasks[name]["affected"] == 2
        assert set(tasks[name]["examples"]) == {"voltage:switch", f"pin.{key}:switch"}
    (tmp_path / "config.json").unlink()
    result = recheck(source, tmp_path, rails={"DRIVE": -13})
    assert result["recheck"]["parent_sha256"] == sha
    assert result["recheck"]["new_violations"] == result["recheck"]["resolved"] == 1
    updated = Path(result["study"]["json"])
    again, _ = verified_review(updated)
    f = rows(again["original"]["envelope"])
    assert f["pin.VGS:switch"]["severity"] == "violation"
    assert f["pin.VDS:switch"]["severity"] == "unknown"
    assert f["voltage:switch"]["severity"] == "unknown"
    analysis = triage(updated, tmp_path)
    assert analysis["coverage"]["missing_rails"] == 1 and not analysis["top_pairs"]


def test_rating_only_candidate_cannot_relax_pin_limit(tmp_path):
    plan = {"conditions": {"edge": {"DRIVE": 13}}, "candidate": {"Q1": {"voltage_max_v": 100}}}
    result = scan(tmp_path, study_path=save(tmp_path / "plan.json", plan))
    doc, _ = verified_review(Path(result["study"]["json"]))
    for mode in ("original", "candidate"):
        item = rows(doc[mode]["envelope"])["pin.VGS:switch"]
        assert item["severity"] == "violation" and item["inputs"]["max_v"] == 12
        assert "UMW" in item["limit_source"]


@pytest.mark.parametrize("net_name", [None, "", "<unconnected>"])
def test_disconnected_pin_is_not_a_request_for_voltage(tmp_path, net_name):
    net = read("bench.enet")
    net["components"]["switch"]["pinInfoMap"]["1"]["net"] = net_name
    report = scan(tmp_path, net=net, review=True)
    f = rows(report["report"]["findings"])
    assert f["pin.VGS:switch"]["unknown_reason"] == "insufficient_pins"
    assert f["pin.VDS:switch"]["severity"] == "pass"
    assert not report["study"].get("unmapped")


@pytest.mark.parametrize("field,value", [
    ("source", ""), ("section", " "), ("manufacturer", None), ("part", 123),
    ("limits", []), ("limits", {}), ("other", True),
])
def test_rejects_incomplete_binding(tmp_path, field, value):
    cfg = read("config.json")
    cfg["pin_limits"]["Q1"][field] = value
    with pytest.raises(ValueError, match="pin_limits"):
        scan(tmp_path, cfg=cfg)


@pytest.mark.parametrize("field,value", [
    ("max_v", 0), ("max_v", -1), ("max_v", True), ("max_v", "12V"),
    ("max_v", float("inf")), ("max_v", float("nan")), ("mode", "abs"),
    ("negative", ["1", "G"]), ("positive", ["G"]), ("positive", [1, "G"]),
    ("negative", ["2", ""]), ("unrecognized", "ignore"),
])
def test_rejects_invalid_constraints_before_export(tmp_path, field, value):
    cfg = read("config.json")
    cfg["pin_limits"]["Q1"]["limits"]["VGS"][field] = value
    with pytest.raises(ValueError, match="pin_limits"):
        load_config(save(tmp_path / "config.json", cfg))


def test_duplicate_key_and_disabled_rule(tmp_path):
    p = tmp_path / "duplicate.json"
    p.write_text('{"pin_limits":{"Q1":{},"Q1":{}}}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate config key"):
        load_config(p)
    cfg = read("config.json")
    cfg["checks"] = {"voltage": False}
    with pytest.raises(ValueError, match="checks.voltage"):
        scan(tmp_path, cfg=cfg)


@pytest.mark.parametrize("discrepancy", [
    "Designator", "Manufacturer", "Manufacturer Part", "Supplier Part", "Footprint",
    "duplicate", "number", "name", "pin absent",
])
def test_refuses_binding_change_before_llm(tmp_path, monkeypatch, discrepancy):
    net = read("bench.enet")
    q = net["components"]["switch"]
    if discrepancy == "duplicate":
        net["components"]["second"] = q
    elif discrepancy == "pin absent":
        del q["pinInfoMap"]["1"]
    elif discrepancy in ("number", "name"):
        q["pinInfoMap"]["1"][discrepancy] = "S"
    else:
        q["props"][discrepancy] = "changed"
    monkeypatch.setattr("margin_sentinel.pipeline.build_adapter", lambda *a, **kw: pytest.fail("too early"))
    with pytest.raises(ValueError, match="pin_limits"):
        scan(tmp_path, net=net, llm_mode="host")


def test_redaction_covers_inputs_and_manual_source(tmp_path):
    cfg = read("config.json")
    cfg["pin_limits"]["Q1"]["source"] = "private-notebook"
    del cfg["rails"]["DRIVE"]
    result = scan(tmp_path, cfg=cfg, redact=True)
    assert "pin_limits" not in result["report"]["config"]
    public = json.dumps(result["report"], ensure_ascii=False) + result["markdown"]
    for secret in ("private-notebook", "DRIVE", "RETURN", "pin_pair", "VOUT(5)", "umw-ic.com"):
        assert secret not in public


def test_scan_and_mcp_both_report_gate_failure(tmp_path, capsys):
    code = main(["scan", "--netlist", str(CASE / "bench.enet"), "--config", str(CASE / "config.json"),
                 "--study", str(CASE / "plan.json"), "--out", str(tmp_path), "--fail-on", "violation"])
    assert code == 1
    assert json.loads(capsys.readouterr().out)["summary"]["by_severity"]["violation"] == 3
    args = dict(netlist=str(CASE / "bench.enet"), config=str(CASE / "config.json"),
                study=str(CASE / "plan.json"), out_dir=str(tmp_path))
    req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "margin_sentinel_scan_netlist", "arguments": args}}
    stdout = io.StringIO()
    MCPServer(stdin=io.StringIO(json.dumps(req) + "\n"), stdout=stdout).serve()
    result = json.loads(json.loads(stdout.getvalue())["result"]["content"][0]["text"])
    assert result["verdict"] == "fail" and result["baseline"]["verdict"] == "incomplete"
    assert rows(result["findings"])["pin.VGS:switch"]["severity"] == "violation"


@pytest.mark.parametrize("mode", ["stale netlist", "conflicting BOM"])
def test_matching_first_bom_row_does_not_mask_different_parts(tmp_path, mode):
    net = read("bench.enet")
    tab = "Designator\tManufacturer Part\tSupplier Part\nQ1\tAO3400A\tC347475\n"
    if mode == "stale netlist":
        net["components"]["switch"]["props"]["Supplier Part"] = "C000"
    else:
        tab += "Q1\tAO3400A\tC000\n"
    bom = tmp_path / "parts.csv"
    bom.write_text(tab, encoding="utf-8")
    with pytest.raises(ValueError, match="supplier_part conflicts"):
        scan(tmp_path, net=net, bom=bom)


def test_markdown_reports_configured_thresholds_and_source(tmp_path):
    cfg = read("config.json")
    cfg["severity"] = {"critical_at": .7275, "violation_at": .91}
    report = scan(tmp_path, cfg=cfg, rail_overrides={"DRIVE": 11})
    assert rows(report["report"]["findings"])["pin.VGS:switch"]["severity"] == "violation"
    assert "临界 72.75%，违规 91%" in report["markdown"]
    assert "违规 100%" not in report["markdown"]
    assert "UMW AO3400A" in report["markdown"] and "MICRONE ME6217" in report["markdown"]


@pytest.mark.parametrize("length", [16, 32])
@pytest.mark.parametrize("with_bom", [True, False])
def test_real_eda_footprint_id_and_display_name(tmp_path, length, with_bom):
    net = read("bench.enet")
    props = net["components"]["switch"]["props"]
    props["FootprintName"] = props["Footprint"]
    props["Footprint"] = "a" * length
    bom = None
    if with_bom:
        bom = tmp_path / "parts.csv"
        bom.write_text("Designator\tFootprint\nQ1\t" + props["FootprintName"] + "\n", encoding="utf-8")
    result = scan(tmp_path, net=net, bom=bom)
    assert rows(result["report"]["findings"])["pin.VGS:switch"]["footprint"] == props["FootprintName"]
    props["FootprintName"] = "other"
    with pytest.raises(ValueError, match="footprint"):
        scan(tmp_path, net=net, bom=bom)
