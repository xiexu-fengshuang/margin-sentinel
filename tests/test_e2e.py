from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from margin_sentinel.eda import EdaClient, EdaError, prepare_workdir, resolve_binary
from margin_sentinel.schematic import locate
from margin_sentinel.review import digest
from margin_sentinel.pipeline import scan_project

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "cases"
DISPLAY = os.environ.get("MARGIN_TEST_DISPLAY", ":1")


def eda_ready() -> bool:
    if shutil.which(resolve_binary()) is None:
        return False
    if os.name == "nt":
        # Explicit opt-in avoids launching legacy GUI-only installations.
        return bool(os.environ.get("MARGIN_EDA_BINARY"))
    if os.name != "posix":
        return False
    return Path(f"/tmp/.X11-unix/X{DISPLAY.lstrip(':')}").exists()


pytestmark = [pytestmark, pytest.mark.skipif(not eda_ready(), reason="requires MARGIN_EDA_BINARY on Windows or EDA + X11 on Linux")]


def load_case(key: str) -> tuple[Path, dict]:
    directory = CASES / key
    projects = sorted(directory.glob("*.eprj3"))
    assert len(projects) == 1, f"expected one .eprj3 in {directory}, got {projects}"
    meta = json.loads((directory / "case.json").read_text(encoding="utf-8"))
    return projects[0], meta


def get_finding(report: dict, designator: str, rule: str) -> dict:
    hits = [
        f
        for f in report["findings"]
        if f["designator"] == designator and f["rule"] == rule
    ]
    assert len(hits) == 1, f"expected one {rule} finding for {designator}, got {hits}"
    return hits[0]


def assert_expected_summary(report: dict, expected: dict) -> None:
    summary = report["summary"]
    assert summary["verdict"] == expected["verdict"]
    assert summary["by_severity"]["violation"] == expected["violation"]
    assert summary["by_severity"]["critical"] == expected["critical"]
    assert summary["by_severity"]["unknown"] == expected["unknown"]


def test_normal_case_passes_and_fixture_extraction_is_labelled(tmp_path):
    project, meta = load_case("normal")
    result = scan_project(
        project=project,
        config_path=None,
        out_dir=tmp_path,
        llm_mode="fixture",
        report_name="normal",
    )
    report = result["report"]
    assert_expected_summary(report, meta["expected"])
    assert report["summary"]["by_severity"]["pass"] == 5
    assert report["llm"]["mode"] == "fixture"

    assert get_finding(report, "C1", "voltage")["ratio"] == pytest.approx(0.1)
    r1_power = get_finding(report, "R1", "power")
    assert r1_power["severity"] == "pass"
    assert r1_power["ratio"] == pytest.approx(0.25)

    extractions = report["llm"]["extractions"]
    assert len(extractions) == 1
    assert extractions[0]["part"] == "C14663"
    assert extractions[0]["source"] == "llm-fixture"
    assert extractions[0]["datasheet"] == "C14663.txt"
    assert extractions[0]["applied"] == []

    assert result["json_path"].exists()
    assert "待人工确认" in result["markdown"]


def test_marginal_case_hits_exactly_eighty_percent(tmp_path):
    project, meta = load_case("marginal")
    result = scan_project(
        project=project,
        config_path=None,
        out_dir=tmp_path,
        llm_mode="none",
        report_name="marginal",
    )
    report = result["report"]
    assert_expected_summary(report, meta["expected"])
    assert report["summary"]["verdict"] == "warn"

    c1 = get_finding(report, "C1", "voltage")
    assert c1["severity"] == "critical"
    assert c1["ratio"] == pytest.approx(0.8)
    assert c1["measured"] == "40 V"
    assert c1["limit"] == "50 V"
    assert "80.0%" in c1["basis"]


def test_violation_case_fails_and_keeps_unknowns_explicit(tmp_path):
    project, meta = load_case("violation")
    result = scan_project(
        project=project,
        config_path=None,
        out_dir=tmp_path,
        llm_mode="fixture",
        report_name="violation",
        rewrite_suggestions=True,
    )
    report = result["report"]
    assert_expected_summary(report, meta["expected"])
    assert report["summary"]["verdict"] == "fail"

    r1_power = get_finding(report, "R1", "power")
    assert r1_power["severity"] == "violation"
    assert r1_power["ratio"] == pytest.approx(23.04)
    assert r1_power["suggestion_source"] == "llm-fixture"
    assert "2.88 W" in r1_power["suggestion"]

    c1 = get_finding(report, "C1", "voltage")
    assert c1["severity"] == "critical"
    assert c1["ratio"] == pytest.approx(0.96)

    for rule in ("voltage", "power"):
        r3 = get_finding(report, "R3", rule)
        assert r3["severity"] == "unknown"
        assert "未配置 rail 电压" in r3["basis"]
        assert "$1N5" in r3["basis"]
        assert r3["ratio"] is None

    assert "待人工确认" in result["markdown"]
    assert "R3" in result["markdown"]
    assert "未静默放过" in result["markdown"]


def test_host_mode_writes_requests_and_applies_responses(tmp_path):
    project, meta = load_case("violation")
    responses = tmp_path / "responses.json"
    responses.write_text(
        json.dumps(
            {
                "datasheet:C14663": {
                    "voltage_max_v": 50,
                    "power_w": None,
                    "current_rating_a": None,
                    "evidence": "DC voltage 50 V",
                    "confidence": 0.9,
                },
                "finding:power:R1": "更换为额定功率严格大于 2.88 W 的电阻。",
            }
        ),
        encoding="utf-8",
    )
    requests_out = tmp_path / "requests.json"

    result = scan_project(
        project=project,
        config_path=None,
        out_dir=tmp_path,
        llm_mode="host",
        llm_responses=responses,
        llm_requests_out=requests_out,
        report_name="violation-host",
        rewrite_suggestions=True,
    )
    report = result["report"]
    assert_expected_summary(report, meta["expected"])
    assert report["llm"]["mode"] == "host"
    assert report["llm"]["request_file"] == str(requests_out)

    requests = json.loads(requests_out.read_text(encoding="utf-8"))["requests"]
    assert any(item["id"] == "datasheet:C14663" for item in requests)

    extractions = report["llm"]["extractions"]
    assert len(extractions) == 1
    assert extractions[0]["source"] == "llm-host"

    r1_power = get_finding(report, "R1", "power")
    assert r1_power["suggestion_source"] == "llm-host"
    assert r1_power["suggestion"] == "更换为额定功率严格大于 2.88 W 的电阻。"


def test_schematic_cross_probe_in_another_project_copy(tmp_path):
    project, _ = load_case("marginal")
    result = scan_project(project, None, tmp_path, schematic=True, display=DISPLAY)
    assert result["study"]["schematic"] == {"targets": 3, "symbols": 3, "pages": 1, "previews": 1}
    report = Path(result["study"]["json"])
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert len(payload["original"]["runs"]) == 1
    client = EdaClient(display=DISPLAY)
    copied, _ = prepare_workdir(project)
    try:
        session = client.open_project(copied)
        try:
            for ref in ("C1", "R1"):
                result = locate(report, ref, session, display=DISPLAY)
                target = result["location"]
                assert result["live"]
                assert result["verification"]["selected"] == target["primitive"]
                view = result["verification"]["viewport"]
                assert view["left"] <= target["x"] <= view["right"]
                assert view["bottom"] <= target["y"] <= view["top"]
            payload["schematic"]["targets"][target["uid"]]["x"] += 1
            report.write_text(json.dumps(payload), encoding="utf-8")
            with pytest.raises(ValueError, match="checksum"):
                locate(report, ref, session, display=DISPLAY)
            # Even a well-formed snapshot is not proof of current editor state.
            payload.pop("review_sha256")
            payload["review_sha256"] = digest(payload)
            report.write_text(json.dumps(payload), encoding="utf-8")
            with pytest.raises(EdaError, match="component changed"):
                locate(report, ref, session, display=DISPLAY)
        finally:
            assert client.close_session(session) is None
    finally:
        shutil.rmtree(copied.parent, ignore_errors=True)


def test_workbench_project_replay_preserves_coordinates():
    import hashlib
    from margin_sentinel.workbench_input import project_review

    project, _ = load_case("marginal")

    def original():
        return {p: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in project.rglob("*") if p.is_file()}

    initial = original()
    review = project_review(project)
    assert review.source["project"]["targets"] == 3
    assert review.base.view["summary"]["by_severity"]["unknown"] == 5
    check = next(item for item in review.base.view["checks"] if item["designator"] == "C1")
    target, = review.drawings(check["id"])
    assert target["ref"] == "C1" and target["svg"] and target["viewBox"]
    for value, expected in [(40, "critical"), (52, "violation")]:
        updated = review.apply({"VIN_40V": {"volts": value, "note": "假设输入"}})
        row = next(r for r in updated.current.view["checks"] if r["id"] == check["id"])
        assert row["severity"] == expected
        assert updated.drawings(check["id"]) == [target]
        assert json.loads(updated.current.raw)["schematic"] == json.loads(review.base.raw)["schematic"]
    assert original() == initial
