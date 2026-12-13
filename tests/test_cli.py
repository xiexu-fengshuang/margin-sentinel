from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path

import pytest

from margin_sentinel import __version__
from margin_sentinel.cli import main

ROOT = Path(__file__).resolve().parent.parent
OFFLINE = ROOT / "examples" / "offline"


def test_cli_version_matches_package_metadata(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    assert capsys.readouterr().out.strip() == f"margin-sentinel {__version__}"


def test_cli_rejects_bad_rail_value(capsys):
    code = main(["scan", "--project", "x.eprj3", "--rail", "VCC=abc"])
    assert code == 2
    assert "not a number" in capsys.readouterr().err


def test_cli_rejects_non_finite_rail_value(capsys):
    code = main(["scan", "--project", "x.eprj3", "--rail", "VCC=nan"])
    assert code == 2
    assert "must be finite" in capsys.readouterr().err


def test_cli_reports_structured_error_for_missing_project(capsys):
    code = main(["scan", "--project", "/nonexistent/x.eprj3"])
    assert code == 2
    err = capsys.readouterr().err
    assert '"ok": false' in err
    assert "not an .eprj3 folder project" in err


def test_cli_doctor_reports_missing_editor_as_structured_error(monkeypatch, capsys):
    # Without lceda-pro on PATH (e.g. on Windows) doctor must not raise a traceback.
    monkeypatch.delenv("MARGIN_EDA_BINARY", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    code = main(["doctor"])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["binary"] == "lceda-pro"
    assert "lceda-pro not found" in payload["error"]


def test_cli_doctor_reports_the_binary_it_tried(monkeypatch, capsys):
    monkeypatch.delenv("MARGIN_EDA_BINARY", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    code = main(["doctor", "--eda-binary", "easyeda-pro"])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["binary"] == "easyeda-pro"
    assert "easyeda-pro not found" in payload["error"]


def test_cli_print_markdown_survives_non_utf8_stdout(tmp_path, monkeypatch):
    # A redirected Windows stdout defaults to the ANSI code page; the report contains
    # characters GBK cannot encode, so the CLI must switch stdout to UTF-8.
    buffer = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buffer, encoding="gbk"))

    code = main(
        [
            "scan",
            "--netlist",
            str(OFFLINE / "demo.enet"),
            "--out",
            str(tmp_path),
            "--report-name",
            "gbk",
            "--print-markdown",
        ]
    )
    sys.stdout.flush()

    assert code == 0
    text = buffer.getvalue().decode("utf-8")
    assert "裕量哨兵审查报告" in text
    assert "−" in text


def test_cli_no_topology_switch_records_the_choice_and_adds_no_estimates(tmp_path):
    common = ["--netlist", str(OFFLINE / "demo.enet"), "--out", str(tmp_path)]

    assert main(["scan", *common, "--report-name", "on"]) == 0
    assert main(["scan", *common, "--report-name", "off", "--no-topology"]) == 0

    on = json.loads((tmp_path / "on.json").read_text(encoding="utf-8"))
    off = json.loads((tmp_path / "off.json").read_text(encoding="utf-8"))
    assert on["config"]["topology"]["enabled"] is True
    assert off["config"]["topology"]["enabled"] is False
    assert not [f for f in off["findings"] if f.get("estimated")]
    # switching estimation off never adds or hides anything else
    assert [f["id"] for f in on["findings"]] == [f["id"] for f in off["findings"]]
    assert [f["severity"] for f in on["findings"]] == [f["severity"] for f in off["findings"]]
