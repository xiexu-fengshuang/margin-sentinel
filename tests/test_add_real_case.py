from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

_spec = importlib.util.spec_from_file_location("add_real_case", ROOT / "scripts" / "add_real_case.py")
assert _spec is not None and _spec.loader is not None
add_real_case_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(add_real_case_module)

add_real_case = add_real_case_module.add_real_case

FINDINGS = [
    {"id": "voltage:c1", "designator": "C1", "rule": "voltage", "severity": "critical"},
    {"id": "voltage:u1", "designator": "U1", "rule": "voltage", "severity": "unknown"},
]


def _fake_scan(monkeypatch, tmp_path: Path, calls: list[dict]):
    """Stand in for scan_project: write a report and leave exports in the work dir."""

    def fake(**kwargs):
        calls.append(kwargs)
        out_dir = Path(kwargs["out_dir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "summary": {"verdict": "warn", "total": 2, "by_severity": {"violation": 0, "critical": 1, "pass": 0, "unknown": 1}},
            "findings": FINDINGS,
        }
        json_path = out_dir / f"{kwargs['report_name']}.json"
        json_path.write_text(json.dumps(report), encoding="utf-8")
        (out_dir / f"{kwargs['report_name']}.md").write_text("# report", encoding="utf-8")
        exports = Path(kwargs["work_root"]) / "board-abcdef12" / "exports"
        exports.mkdir(parents=True, exist_ok=True)
        (exports / "board_netlist.enet").write_text("{}", encoding="utf-8")
        (exports / "board_bom.csv").write_text("BOM", encoding="utf-8")
        (exports / "board_other.txt").write_text("ignored", encoding="utf-8")
        return {
            "report": report,
            "json_path": json_path,
            "markdown_path": out_dir / f"{kwargs['report_name']}.md",
            "markdown": "# report",
        }

    monkeypatch.setattr(add_real_case_module, "scan_project", fake)


def test_add_real_case_writes_reports_exports_and_labels(tmp_path, monkeypatch):
    calls: list[dict] = []
    _fake_scan(monkeypatch, tmp_path, calls)
    config = tmp_path / "configs" / "board.json"
    config.parent.mkdir()
    config.write_text("{}", encoding="utf-8")

    result = add_real_case(tmp_path / "Board.eprj3", "board", config, out_root=tmp_path / "real-cases")

    case_dir = tmp_path / "real-cases" / "board"
    # both runs scan the same project, with redaction, keeping exports
    assert [call["report_name"] for call in calls] == ["board-default", "board-mapped"]
    assert all(call["project"] == tmp_path / "Board.eprj3" for call in calls)
    assert all(call["redact"] for call in calls)
    assert calls[0]["config_path"] is None
    assert calls[1]["config_path"] == config
    assert Path(result["reports"][0]).name == "board-default.json"
    assert (case_dir / "reports" / "board-mapped.md").exists()
    # only netlist + BOM are copied, the working copies are removed
    assert sorted(p.name for p in (case_dir / "exports").iterdir()) == ["board_bom.csv", "board_netlist.enet"]
    assert not (case_dir / "work").exists()
    source = json.loads((case_dir / "source.json").read_text(encoding="utf-8"))
    assert source["redacted"] is True
    assert source["runs"]["mapped"]["config"] == str(config)
    assert source["runs"]["default"]["verdict"] == "warn"
    assert source["source_url"] == "" and source["license"] == ""
    # the labels sheet covers both reports and is deduplicated by finding id
    with Path(result["labels"]).open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["id"] for row in rows] == ["voltage:c1", "voltage:u1"]
    assert result["label_rows"] == 2


def test_add_real_case_without_config_runs_only_the_baseline(tmp_path, monkeypatch):
    calls: list[dict] = []
    _fake_scan(monkeypatch, tmp_path, calls)

    result = add_real_case(tmp_path / "Board.eprj3", "board", None, out_root=tmp_path / "real-cases", redact=False)

    assert [call["report_name"] for call in calls] == ["board-default"]
    assert all(not call["redact"] for call in calls)
    source = json.loads((tmp_path / "real-cases" / "board" / "source.json").read_text(encoding="utf-8"))
    assert list(source["runs"]) == ["default"]
    assert source["redacted"] is False


def test_add_real_case_cleans_work_dir_when_scan_fails(tmp_path, monkeypatch):
    def failing(**kwargs):
        raise RuntimeError("lceda-pro not found")

    monkeypatch.setattr(add_real_case_module, "scan_project", failing)

    with pytest.raises(RuntimeError, match="lceda-pro not found"):
        add_real_case(tmp_path / "Board.eprj3", "board", None, out_root=tmp_path / "real-cases")
    assert not (tmp_path / "real-cases" / "board" / "work").exists()


def test_cli_reports_errors_as_exit_code_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(add_real_case_module, "scan_project", lambda **kwargs: (_ for _ in ()).throw(ValueError("bad")))
    code = add_real_case_module.main(
        ["--project", str(tmp_path / "Board.eprj3"), "--name", "board", "--display", ":7"]
    )
    assert code == 2
    assert "error: bad" in capsys.readouterr().err
