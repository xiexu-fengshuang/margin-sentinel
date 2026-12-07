from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent

_spec = importlib.util.spec_from_file_location(
    "diff_reports", ROOT / "scripts" / "diff_reports.py"
)
assert _spec is not None and _spec.loader is not None
diff_reports = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(diff_reports)


def _finding(
    rule: str,
    designator: str,
    severity: str,
    parameter: str = "voltage",
    *,
    with_id: bool = True,
    finding_id: str | None = None,
) -> dict[str, Any]:
    finding: dict[str, Any] = {
        "rule": rule,
        "designator": designator,
        "parameter": parameter,
        "severity": severity,
        "ratio": None,
        "basis": "synthetic",
    }
    if with_id:
        finding["id"] = finding_id or f"{rule}:{designator}"
    return finding


def _report(
    findings: list[dict[str, Any]],
    *,
    name: str = "demo",
    config: dict[str, Any] | None = None,
    generated_at: str = "2026-01-01T00:00:00+00:00",
    path: str = "/tmp/demo.eprj3",
    boards: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": "1.1",
        "generated_at": generated_at,
        "project": {
            "path": path,
            "name": name,
            "boards": ["main"] if boards is None else boards,
            "pages": [],
        },
        "config": config
        if config is not None
        else {"name": "default", "severity": {"critical_at": 0.8}},
        "findings": findings,
    }


def _write(tmp_path: Path, filename: str, report: dict[str, Any]) -> Path:
    path = tmp_path / filename
    path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    return path


def test_compare_classifies_new_worsened_improved_resolved_unchanged() -> None:
    baseline = _report(
        [
            _finding("voltage_margin", "R1", "pass"),
            _finding("power_margin", "R2", "critical"),
            _finding("current_margin", "R3", "violation"),
            _finding("voltage_margin", "R4", "violation"),
            _finding("voltage_margin", "C1", "pass"),
        ]
    )
    current = _report(
        [
            _finding("voltage_margin", "R1", "pass"),
            _finding("power_margin", "R2", "violation"),
            _finding("current_margin", "R3", "pass"),
            _finding("voltage_margin", "C1", "pass"),
            _finding("voltage_margin", "C2", "critical"),
        ]
    )

    result = diff_reports.compare_reports(baseline, current)

    assert result["summary"] == {
        "new": 1,
        "worsened": 1,
        "unknown_added": 0,
        "improved": 1,
        "unknown_resolved": 0,
        "resolved": 1,
        "unchanged": 2,
    }
    categories = {change["key"]: change["category"] for change in result["changes"]}
    assert categories == {
        "id=voltage_margin:R1": "unchanged",
        "id=power_margin:R2": "worsened",
        "id=current_margin:R3": "improved",
        "id=voltage_margin:R4": "resolved",
        "id=voltage_margin:C1": "unchanged",
        "id=voltage_margin:C2": "new",
    }


def test_unknown_transitions_are_separate_categories() -> None:
    baseline = _report(
        [
            _finding("voltage_margin", "U1", "unknown"),
            _finding("voltage_margin", "U2", "pass"),
            _finding("voltage_margin", "U3", "unknown"),
            _finding("voltage_margin", "U4", "unknown"),
        ]
    )
    current = _report(
        [
            _finding("voltage_margin", "U1", "pass"),
            _finding("voltage_margin", "U2", "unknown"),
            _finding("voltage_margin", "U3", "violation"),
            _finding("voltage_margin", "U4", "unknown"),
        ]
    )

    result = diff_reports.compare_reports(baseline, current)

    assert result["summary"]["unknown_resolved"] == 1
    assert result["summary"]["unknown_added"] == 1
    assert result["summary"]["worsened"] == 1
    assert result["summary"]["improved"] == 0
    assert result["summary"]["unchanged"] == 1

    categories = {change["key"]: change["category"] for change in result["changes"]}
    assert categories["id=voltage_margin:U1"] == "unknown_resolved"
    assert categories["id=voltage_margin:U2"] == "unknown_added"
    assert categories["id=voltage_margin:U3"] == "worsened"
    assert categories["id=voltage_margin:U4"] == "unchanged"

    text = diff_reports.render_text(result)
    assert "unknown=0, pass=1, critical=2, violation=3" in text
    assert "unknown_added=1" in text
    assert "不计入 improved" in text


def test_matching_falls_back_to_rule_designator_parameter() -> None:
    baseline = _report(
        [
            _finding("voltage_margin", "R1", "pass", with_id=False),
            _finding("power_margin", "R2", "critical", finding_id="legacy-key"),
        ]
    )
    current = _report(
        [
            _finding("voltage_margin", "R1", "violation", finding_id="renamed-key"),
            _finding("power_margin", "R2", "pass", with_id=False),
        ]
    )

    result = diff_reports.compare_reports(baseline, current)

    assert result["summary"]["new"] == 0
    assert result["summary"]["resolved"] == 0
    assert result["summary"]["worsened"] == 1
    assert result["summary"]["improved"] == 1
    assert {change["category"] for change in result["changes"]} == {
        "worsened",
        "improved",
    }


def test_run_metadata_is_ignored_but_config_and_project_mismatch_warn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    finding = _finding("voltage_margin", "R1", "pass")
    baseline = _report(
        [finding], generated_at="2026-01-01T00:00:00+00:00", path="/tmp/one/demo.eprj3"
    )
    same_design = _report(
        [finding],
        generated_at="2026-06-06T12:00:00+00:00",
        path="/home/other/demo.eprj3",
    )

    result = diff_reports.compare_reports(baseline, same_design)
    assert result["warnings"] == []
    assert result["summary"]["unchanged"] == 1

    changed_config = _report(
        [finding],
        config={"name": "strict", "severity": {"critical_at": 0.9}},
    )
    base_path = _write(tmp_path, "baseline.json", baseline)
    current_path = _write(tmp_path, "current.json", changed_config)
    assert diff_reports.main([str(base_path), str(current_path)]) == 0
    output = capsys.readouterr().out
    assert "警告（不阻断）" in output
    assert "config differs" in output

    renamed = _report([finding], name="other-project")
    result = diff_reports.compare_reports(baseline, renamed)
    assert any("project.name differs" in warning for warning in result["warnings"])

    other_boards = _report([finding], boards=["main", "power"])
    result = diff_reports.compare_reports(baseline, other_boards)
    assert any("project.boards differs" in warning for warning in result["warnings"])

    other_pages = _report([finding])
    other_pages["project"]["pages"] = [{"board": "main", "page": "2", "skipped": False}]
    result = diff_reports.compare_reports(baseline, other_pages)
    assert any("project.pages differs" in warning for warning in result["warnings"])


def test_fail_on_new_returns_1_for_new_or_worsened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = _report(
        [
            _finding("voltage_margin", "R1", "pass"),
            _finding("voltage_margin", "R2", "critical"),
        ]
    )
    current = _report(
        [
            _finding("voltage_margin", "R1", "pass"),
            _finding("voltage_margin", "R2", "violation"),
            _finding("voltage_margin", "R3", "critical"),
        ]
    )
    base_path = _write(tmp_path, "baseline.json", baseline)
    current_path = _write(tmp_path, "current.json", current)

    assert diff_reports.main([str(base_path), str(current_path)]) == 0
    assert diff_reports.main([str(base_path), str(current_path), "--fail-on-new"]) == 1

    output = capsys.readouterr().out
    assert "[FAIL]" in output
    assert "new=1 worsened=1" in output


def test_fail_on_new_ignores_unknown_added(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = _report(
        [
            _finding("voltage_margin", "R1", "pass"),
            _finding("voltage_margin", "R2", "pass"),
        ]
    )
    current = _report(
        [
            _finding("voltage_margin", "R1", "unknown"),
            _finding("voltage_margin", "R2", "pass"),
        ]
    )
    base_path = _write(tmp_path, "baseline.json", baseline)
    current_path = _write(tmp_path, "current.json", current)

    assert diff_reports.main([str(base_path), str(current_path), "--fail-on-new"]) == 0

    output = capsys.readouterr().out
    assert "[OK]" in output
    assert "unknown_added=1" in output
    assert "[!] unknown_added=1" in output


def test_fail_on_new_returns_0_for_improvements_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = _report(
        [
            _finding("voltage_margin", "R1", "violation"),
            _finding("voltage_margin", "R2", "critical"),
            _finding("voltage_margin", "R3", "unknown"),
        ]
    )
    current = _report(
        [
            _finding("voltage_margin", "R1", "pass"),
            _finding("voltage_margin", "R3", "pass"),
        ]
    )
    base_path = _write(tmp_path, "baseline.json", baseline)
    current_path = _write(tmp_path, "current.json", current)

    assert diff_reports.main([str(base_path), str(current_path), "--fail-on-new"]) == 0

    result = diff_reports.compare_reports(baseline, current)
    assert result["summary"]["improved"] == 1
    assert result["summary"]["resolved"] == 1
    assert result["summary"]["unknown_resolved"] == 1
    assert capsys.readouterr().out.count("[OK]") == 1


def test_input_errors_return_exit_code_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    valid = _write(
        tmp_path, "valid.json", _report([_finding("voltage_margin", "R1", "pass")])
    )

    assert diff_reports.main([str(tmp_path / "missing.json"), str(valid)]) == 2
    assert "error:" in capsys.readouterr().err

    invalid = tmp_path / "invalid.json"
    invalid.write_text("{not json", encoding="utf-8")
    assert diff_reports.main([str(invalid), str(valid)]) == 2
    assert "invalid JSON" in capsys.readouterr().err

    no_findings = _write(tmp_path, "no-findings.json", {"schema_version": "1.1"})
    assert diff_reports.main([str(valid), str(no_findings)]) == 2
    assert "no findings array" in capsys.readouterr().err

    bad_severity = _write(
        tmp_path,
        "bad-severity.json",
        _report([_finding("voltage_margin", "R1", "warn")]),
    )
    assert diff_reports.main([str(valid), str(bad_severity)]) == 2
    assert "unsupported severity" in capsys.readouterr().err

    duplicate = _report(
        [
            _finding("voltage_margin", "R1", "pass"),
            _finding("voltage_margin", "R1", "pass", parameter="current"),
        ]
    )
    duplicate_path = _write(tmp_path, "duplicate.json", duplicate)
    assert diff_reports.main([str(duplicate_path), str(valid)]) == 2
    assert "duplicate finding id" in capsys.readouterr().err


def test_ambiguous_fallbacks_raise_diff_error() -> None:
    baseline = _report(
        [
            _finding("voltage_margin", "R1", "pass", with_id=False),
            _finding("voltage_margin", "R1", "critical", with_id=False),
        ]
    )
    current = _report([_finding("voltage_margin", "R1", "pass", with_id=False)])

    with pytest.raises(diff_reports.DiffError, match="cannot match findings"):
        diff_reports.compare_reports(baseline, current)


def test_json_out_contains_full_comparison(tmp_path: Path) -> None:
    baseline = _report([_finding("voltage_margin", "R1", "pass")])
    current = _report([_finding("voltage_margin", "R1", "unknown")])
    base_path = _write(tmp_path, "baseline.json", baseline)
    current_path = _write(tmp_path, "current.json", current)
    out_path = tmp_path / "nested" / "diff.json"

    assert (
        diff_reports.main(
            [str(base_path), str(current_path), "--json-out", str(out_path)]
        )
        == 0
    )

    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["summary"]["unknown_added"] == 1
    assert data["warnings"] == []
    assert data["baseline"]["project"] == "demo"
    assert data["current"]["generated_at"] == current["generated_at"]
    assert data["changes"][0]["category"] == "unknown_added"
    assert data["changes"][0]["key"] == "id=voltage_margin:R1"
    assert data["changes"][0]["baseline_severity"] == "pass"
    assert data["changes"][0]["current_severity"] == "unknown"
