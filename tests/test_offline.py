from __future__ import annotations

import json
from pathlib import Path

import pytest

from margin_sentinel.cli import main
from margin_sentinel.pipeline import scan_netlist

ROOT = Path(__file__).resolve().parent.parent
NETLIST = ROOT / "examples" / "offline" / "demo.enet"
BOM = ROOT / "examples" / "offline" / "demo_bom.csv"


def _expected() -> dict:
    return json.loads((ROOT / "examples" / "offline" / "case.json").read_text(encoding="utf-8"))["expected"]


def _get(report: dict, designator: str, rule: str) -> dict:
    hits = [f for f in report["findings"] if f["designator"] == designator and f["rule"] == rule]
    assert len(hits) == 1, hits
    return hits[0]


def test_offline_example_runs_without_eda_and_matches_expected_summary(tmp_path):
    result = scan_netlist(NETLIST, BOM, out_dir=tmp_path, report_name="offline-demo")
    report = result["report"]
    expected = _expected()
    assert report["summary"]["verdict"] == expected["verdict"]
    assert report["summary"]["total"] == expected["total"]
    for severity in ("violation", "critical", "unknown", "pass"):
        assert report["summary"]["by_severity"][severity] == expected[severity]
    assert report["eda"]["version"].startswith("offline")
    assert report["project"]["name"] == "demo"
    assert result["json_path"].exists()
    assert result["markdown_path"].exists()
    assert "待人工确认" in result["markdown"]
    assert "offline" in result["markdown"]


def test_offline_example_specific_findings(tmp_path):
    report = scan_netlist(NETLIST, BOM, out_dir=tmp_path)["report"]
    d1 = _get(report, "D1", "voltage")
    assert d1["severity"] == "violation"
    assert d1["ratio"] == 1.2
    assert d1["measured"] == "48 V"
    assert d1["limit"] == "40 V"

    r1 = _get(report, "R1", "power")
    assert r1["severity"] == "violation"
    assert r1["ratio"] == 23.04

    c1 = _get(report, "C1", "voltage")
    assert c1["severity"] == "critical"
    assert c1["ratio"] == 0.8

    r3 = _get(report, "R3", "voltage")
    assert r3["severity"] == "unknown"
    assert r3["unknown_reason"] == "rail_unmapped"
    assert "$1N5" in r3["basis"]


def test_offline_cli_writes_reports_and_uses_fail_on(tmp_path, capsys):
    out = tmp_path / "reports"
    code = main(
        [
            "scan",
            "--netlist",
            str(NETLIST),
            "--bom",
            str(BOM),
            "--out",
            str(out),
            "--report-name",
            "cli-offline",
            "--fail-on",
            "violation",
        ]
    )
    assert code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["verdict"] == "fail"
    assert (out / "cli-offline.json").exists()
    assert (out / "cli-offline.md").exists()


def test_offline_cli_rejects_missing_project_or_netlist(tmp_path, capsys):
    code = main(["scan", "--out", str(tmp_path)])
    assert code == 2
    assert "exactly one" in capsys.readouterr().err


def test_offline_cli_rejects_bom_without_netlist(tmp_path, capsys):
    code = main(["scan", "--project", "x.eprj3", "--bom", str(BOM)])
    assert code == 2
    assert "--bom" in capsys.readouterr().err


def test_offline_cli_rejects_missing_netlist_file(tmp_path, capsys):
    code = main(["scan", "--netlist", str(tmp_path / "missing.enet")])
    assert code == 2
    assert "netlist file not found" in capsys.readouterr().err


def test_offline_cli_rejects_missing_config_file(tmp_path, capsys):
    code = main(
        [
            "scan",
            "--netlist",
            str(NETLIST),
            "--config",
            str(tmp_path / "missing.json"),
            "--out",
            str(tmp_path),
        ]
    )
    assert code == 2
    assert "config file not found" in capsys.readouterr().err


def test_offline_redaction_removes_components_and_nets(tmp_path):
    report = scan_netlist(NETLIST, BOM, out_dir=tmp_path, redact=True)["report"]
    assert report["components"] == []
    assert report["nets"] == {}
    assert report["project"]["path"] == "（已脱敏）"
    assert report["redaction"]["components_omitted"] == 5
    assert all("pins" not in item["inputs"] for item in report["findings"])


# ---- per-family capacitor derating through the full offline pipeline ----------

def _netlist_with_c1(tmp_path, props: dict) -> Path:
    """Copy the demo netlist and override the C1 library attributes."""
    data = json.loads(NETLIST.read_text(encoding="utf-8-sig"))
    for component in data["components"].values():
        if (component.get("props") or {}).get("Designator") == "C1":
            component["props"].update(props)
    path = tmp_path / "demo-variant.enet"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_family_derating_applies_through_scan_netlist(tmp_path):
    strict = ROOT / "configs" / "strict-derating.json"
    # 40 V on a 52 V part = 76.9%: a pass under the generic 80% threshold.
    netlist = _netlist_with_c1(tmp_path, {"Voltage Rating": "52V", "Type": "贴片铝电解电容"})

    generic = _get(scan_netlist(netlist, BOM, out_dir=tmp_path, report_name="generic")["report"], "C1", "voltage")
    assert generic["severity"] == "pass"
    assert generic["ratio"] == pytest.approx(0.7692)

    derated = _get(
        scan_netlist(netlist, BOM, config_path=strict, out_dir=tmp_path, report_name="derated")["report"],
        "C1",
        "voltage",
    )
    assert derated["severity"] == "critical"
    assert derated["ratio"] == pytest.approx(0.7692)
    assert derated["inputs"]["derating_profile"] == "aluminum_electrolytic"
    assert derated["inputs"]["voltage_critical_at"] == pytest.approx(0.7)
    assert "阈值 70%（铝电解电容）" in derated["basis"]


def test_strict_config_does_not_change_the_shipped_example(tmp_path):
    # The demo capacitor is a generic MLCC (no dielectric code), so the strict
    # config must leave the reference summary untouched.
    strict = ROOT / "configs" / "strict-derating.json"
    report = scan_netlist(NETLIST, BOM, config_path=strict, out_dir=tmp_path, report_name="strict")["report"]
    expected = _expected()
    assert report["summary"]["by_severity"]["violation"] == expected["violation"]
    assert report["summary"]["by_severity"]["critical"] == expected["critical"]
    assert report["summary"]["by_severity"]["pass"] == expected["pass"]
    assert report["summary"]["by_severity"]["unknown"] == expected["unknown"]


