"""Regression checks for the read-only rail and capacitor audit."""
from base64 import b64encode
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from margin_sentinel.banks import screen
from margin_sentinel.cli import main
from margin_sentinel.workbench import Review

ROOT = Path(__file__).resolve().parents[1]
NET = ROOT / "examples/banks/bench.enet"


def load():
    return Review.load({"netlist": b64encode(NET.read_bytes()).decode()})


def test_first_crossing_and_independent_full_recheck():
    review = load()
    before = review.current.raw
    banks = review.current.view["banks"]
    assert (banks["total"], banks["screened"], banks["changed"]) == (3, 2, 1)
    g, unresolved = banks["groups"]
    assert g["net"] == "+5V_DUAL" and g["critical_v"] == 5.04
    assert unresolved["voltage_v"] is None and unresolved["rows"][0]["high"] is None
    assert g["rows"][0]["ref"] == "C1" and g["rows"][0]["high"] == "critical"
    for key, field in (("voltage_v", "nominal"), ("high_v", "high")):
        current = review.apply({g["net"]: {"volts": g[key], "note": "test"}})
        index = {r["id"]: r["severity"] for r in current.current.view["checks"]}
        for row in g["rows"]:
            assert row[field] == index[row["id"]]
    assert before == review.current.raw and review.edits == {}
    with ZipFile(io.BytesIO(review.bundle())) as archive:
        assert json.loads(archive.read("banks.json")) == banks


def test_threshold_and_polarity_are_not_rounded():
    doc = json.loads(load().base.raw)
    net = "+5V_DUAL"
    for v, result in [(-5.04, "critical"), (5.039999, "pass"), (-6.3, "violation")]:
        doc["config"]["rails"][net] = v
        out = screen(doc, rise_pct=0)
        assert out["groups"][0]["rows"][0]["nominal"] == result
        assert out["changed"] == 0
    doc["config"]["rails"][net] = -5
    assert screen(doc)["groups"][0]["high_v"] == -5.25
    doc["config"]["rails"]["GND"] = .1
    assert screen(doc)["screened"] == 0
    doc["config"]["checks"]["voltage"] = False
    assert not screen(doc)["groups"]


def test_conflict_and_unsupported_capacitor_do_not_count_as_screened():
    doc = json.loads(load().base.raw)
    assert screen(doc, disputed={"+5V_DUAL"})["screened"] == 0
    assert screen(doc, drafts={})["screened"] == 0
    caps = doc["snapshot"]["components"]
    caps[0]["pins"]["3"] = "EXTRA"
    caps[1]["voltage_limit_v"] = None
    caps[2]["capacitance_f"] = None
    assert screen(doc)["total"] == 0
    for invalid in (True, -1, 101, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            screen(doc, rise_pct=invalid)


def test_cli_frozen_report_and_tamper_check(tmp_path, capsys):
    p = tmp_path/"a.study.json"
    p.write_bytes(load().base.raw)
    args = ["banks", "--report", str(p)]
    assert main(args) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["screened"] == 2 and not out["writeback"]
    assert main([*args, "--rise-pct", "0"]) == 0
    assert json.loads(capsys.readouterr().out)["changed"] == 0
    p.write_bytes(p.read_bytes().replace(b"5V_DUAL", b"9V_DUAL"))
    assert main(args) == 2
    assert "checksum" in capsys.readouterr().err


def test_published_evidence():
    from scripts.benchmark_banks import SHA256, VIEWER_REVISION
    data = json.loads((ROOT / "docs/bank-review.json").read_bytes())
    assert data["viewer_commit"] == VIEWER_REVISION and data["pager_archive_sha256"] == SHA256
    cases = data["cases"]
    assert [sum(b[k] for b in cases.values()) for k in
            ("pages", "checks", "eligible", "before", "after", "changed")] == [71, 3210, 642, 110, 183, 10]
    for b in cases.values():
        assert b["after"] == sum(g["count"] for g in b["active"])
        assert b["after"] - b["before"] == sum(g["count"] for g in b["active"] if g["pin_count"] >= 2)
        assert b["changed"] == sum(len(g["changed"]) for g in b["active"])
        for g in b["active"]:
            assert g["high_v"] == pytest.approx(g["v"]*1.05)
            for r in g["changed"]:
                assert r["nominal"] == "pass" and r["high"] == "critical"
                assert abs(g["v"]) < .8*r["rating_v"] <= abs(g["high_v"]) < r["rating_v"]
