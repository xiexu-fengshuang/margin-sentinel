from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

_spec = importlib.util.spec_from_file_location(
    "false_positive_report", ROOT / "scripts" / "false_positive_report.py"
)
assert _spec is not None and _spec.loader is not None
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

LabelError = _module.LabelError
init_labels = _module.init_labels
main = _module.main
render_markdown = _module.render_markdown
summarize = _module.summarize


def _finding(fid: str, designator: str, rule: str, severity: str) -> dict:
    return {"id": fid, "designator": designator, "rule": rule, "severity": severity}


def _report(tmp_path, name: str, findings: list[dict]) -> object:
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps({"findings": findings}), encoding="utf-8")
    return path


def _labels(tmp_path, rows: list[dict], name: str = "labels.csv") -> object:
    path = tmp_path / name
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["kind", "id", "designator", "rule", "verdict", "note", "report", "reviewer"],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in writer.fieldnames})
    return path


def _reviewed(rows: list[dict], reviewer: str = "li-si") -> list[dict]:
    """Sign every row with an independent reviewer."""
    return [{**row, "reviewer": reviewer} for row in rows]


FINDINGS = [
    _finding("voltage:c1", "C1", "voltage", "critical"),
    _finding("power:r1", "R1", "power", "violation"),
    _finding("voltage:r2", "R2", "voltage", "pass"),
    _finding("current:u1", "U1", "current", "unknown"),
    _finding("voltage:u2", "U2", "voltage", "unknown"),
]


def test_init_writes_one_row_per_finding_across_reports(tmp_path):
    a = _report(tmp_path, "a", FINDINGS)
    b = _report(tmp_path, "b", FINDINGS[:1] + [_finding("power:r9", "R9", "power", "pass")])
    out = tmp_path / "labels.csv"

    code = main(["init", "--report", str(a), "--report", str(b), "--out", str(out)])

    assert code == 0
    with out.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    # ordered by designator, then rule, so related rows of one part sit together
    assert [row["id"] for row in rows] == ["voltage:c1", "power:r1", "voltage:r2", "power:r9", "current:u1", "voltage:u2"]
    assert {row["verdict"] for row in rows} == {""}
    assert {row["kind"] for row in rows} == {"finding"}
    # Excel-friendly: the BOM is present
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")


def test_labels_apply_to_every_report_of_the_same_project(tmp_path):
    # U2 is unknown in report A (rail not mapped) and critical in report B.
    a = _report(tmp_path, "a", FINDINGS)
    b = _report(tmp_path, "b", FINDINGS[:4] + [_finding("voltage:u2", "U2", "voltage", "critical")])
    labels = _labels(
        tmp_path,
        _reviewed(
            [
                {"id": "voltage:c1", "verdict": "agree"},
                {"id": "power:r1", "verdict": "disagree", "note": "R1 是 2 W 功率电阻，属性里的 100 mW 是旧值"},
                {"id": "voltage:r2", "verdict": "disagree", "note": "R2 实际承受 200 V"},
                {"id": "current:u1", "verdict": "agree"},
                {"id": "voltage:u2", "verdict": "disagree", "note": "手册给出 6 V 绝对最大值，应能判定"},
                {"kind": "missed", "designator": "C7", "rule": "voltage", "note": "25 V 电容用在 24 V 轨，工具因引脚未连接未报告"},
            ]
        ),
    )

    summary = summarize(labels, [a, b])
    total = summary["total"]

    assert summary["provenance"] == "third_party"
    assert summary["reviewers"] == ["li-si"]
    assert total["total"] == 10
    assert total["labelled"] == 10
    assert total["unlabelled"] == 0
    assert total["complete"] is True
    # flagged: C1 critical (agree) and R1 violation (disagree) in both reports,
    # plus U2 critical (disagree) in report B only
    assert total["flagged"] == 5
    assert total["true_positive"] == 2
    assert total["false_positive"] == 3
    assert total["false_positive_rate"] == pytest.approx(0.6)
    assert total["passed"] == 2
    assert total["pass_disputed"] == 2
    # unknown: U1 in both (justified), U2 in report A (unjustified)
    assert total["unknown"] == 3
    assert total["unknown_justified"] == 2
    assert total["unknown_unjustified"] == 1
    assert total["missed"] == 1
    assert [item["report"] for item in summary["reports"]] == ["a.json", "b.json"]


def test_unlabelled_and_uncertain_are_counted_separately(tmp_path):
    report = _report(tmp_path, "a", FINDINGS)
    labels = _labels(
        tmp_path,
        _reviewed(
            [{"id": "voltage:c1", "verdict": "uncertain"}, {"id": "power:r1", "verdict": "agree"}]
        ),
    )

    summary = summarize(labels, [report])
    total = summary["total"]

    assert total["labelled"] == 2
    assert total["unlabelled"] == 3
    assert total["uncertain"] == 1
    assert total["complete"] is False
    # an uncertain label is neither a true nor a false positive
    assert total["true_positive"] == 1
    assert total["false_positive"] == 0
    assert total["false_positive_rate"] == 0.0


def test_rates_are_null_without_labelled_flagged_findings(tmp_path):
    report = _report(tmp_path, "a", [_finding("voltage:r2", "R2", "voltage", "pass")])
    labels = _labels(tmp_path, [{"id": "voltage:r2", "verdict": "agree"}])

    summary = summarize(labels, [report])

    assert summary["total"]["false_positive_rate"] is None
    assert summary["total"]["unjustified_unknown_rate"] is None
    assert "—" in render_markdown(summary)


def test_labels_reject_invalid_values(tmp_path):
    report = _report(tmp_path, "a", FINDINGS)

    with pytest.raises(LabelError, match="verdict must be one of"):
        summarize(_labels(tmp_path, [{"id": "voltage:c1", "verdict": "yes"}]), [report])
    with pytest.raises(LabelError, match="kind must be one of"):
        summarize(_labels(tmp_path, [{"id": "voltage:c1", "kind": "guess", "verdict": "agree"}]), [report])
    with pytest.raises(LabelError, match="duplicate id"):
        summarize(
            _labels(tmp_path, [{"id": "voltage:c1", "verdict": "agree"}, {"id": "voltage:c1", "verdict": "disagree"}]),
            [report],
        )
    with pytest.raises(LabelError, match="a missed row needs a note"):
        summarize(
            _labels(tmp_path, [{"kind": "missed", "designator": "C7", "rule": "voltage", "verdict": "agree"}]),
            [report],
        )
    with pytest.raises(LabelError, match="do not appear in the report they are scoped to"):
        summarize(_labels(tmp_path, [{"id": "voltage:zz", "verdict": "agree"}]), [report])
    with pytest.raises(LabelError, match="labels file not found"):
        summarize(tmp_path / "missing.csv", [report])
    with pytest.raises(LabelError, match="missing columns"):
        path = tmp_path / "bad.csv"
        path.write_text("id,verdict\nvoltage:c1,agree\n", encoding="utf-8")
        summarize(path, [report])


def test_init_refuses_to_overwrite_meaningless_input(tmp_path):
    # a report without findings is not a report
    path = tmp_path / "empty.json"
    path.write_text(json.dumps({"summary": {}}), encoding="utf-8")
    with pytest.raises(LabelError, match="has no findings list"):
        init_labels([path], tmp_path / "labels.csv")


def test_summarize_cli_writes_files_and_enforces_completeness(tmp_path, capsys):
    report = _report(tmp_path, "a", FINDINGS)
    out = tmp_path / "summary.md"
    json_out = tmp_path / "summary.json"

    partial = _labels(tmp_path, [{"id": "voltage:c1", "verdict": "agree"}], "partial.csv")
    code = main(
        [
            "summarize",
            "--labels",
            str(partial),
            "--report",
            str(report),
            "--out",
            str(out),
            "--json-out",
            str(json_out),
            "--require-complete",
        ]
    )
    assert code == 1
    assert "4 of 5 findings are still unlabelled" in capsys.readouterr().err
    assert out.exists() and json_out.exists()
    assert json.loads(json_out.read_text(encoding="utf-8"))["total"]["complete"] is False

    complete = _labels(tmp_path, [{"id": item["id"], "verdict": "agree"} for item in FINDINGS], "complete.csv")
    assert main(["summarize", "--labels", str(complete), "--report", str(report)]) == 0
    assert main(["summarize", "--labels", str(partial), "--report", str(report)]) == 0

    assert main(["summarize", "--labels", str(tmp_path / "nope.csv"), "--report", str(report)]) == 2


def test_markdown_escapes_pipe_characters_in_notes(tmp_path):
    report = _report(tmp_path, "a", FINDINGS)
    labels = _labels(tmp_path, [{"id": "power:r1", "verdict": "disagree", "note": "a|b\nc"}])

    text = render_markdown(summarize(labels, [report]))

    assert "a\\|b c" in text
    assert "| a.json | R1 | power | violation |" in text


# ---- per-report verdicts -----------------------------------------------------------

def test_same_finding_can_be_judged_differently_per_report(tmp_path):
    # U2 is unknown in report a (rail not configured) and critical in report b.
    a = _report(tmp_path, "a", FINDINGS)
    b = _report(tmp_path, "b", FINDINGS[:4] + [_finding("voltage:u2", "U2", "voltage", "critical")])
    labels = _labels(
        tmp_path,
        [
            {"id": "voltage:u2", "verdict": "agree", "report": "a.json"},
            {"id": "voltage:u2", "verdict": "disagree", "note": "6 V 是绝对最大值，83% 判临界正确", "report": "b.json"},
        ] + [{"id": item["id"], "verdict": "agree"} for item in FINDINGS[:4]],
    )

    summary = summarize(labels, [a, b])

    first, second = summary["reports"]
    # U1 (current) and U2 (voltage) are both unknown and both agreed with in report a
    assert first["unknown_justified"] == 2 and first["unknown_unjustified"] == 0
    # report b: C1 and R1 confirmed, U6-as-critical disputed
    assert second["true_positive"] == 2 and second["false_positive"] == 1
    # only report b records the dispute
    assert [item["report"] for item in summary["disputes"]] == ["b.json"]


def test_unscoped_row_applies_to_every_report_and_scoped_row_wins(tmp_path):
    a = _report(tmp_path, "a", FINDINGS)
    b = _report(tmp_path, "b", FINDINGS)
    labels = _labels(
        tmp_path,
        [
            {"id": "voltage:c1", "verdict": "agree"},
            {"id": "voltage:c1", "verdict": "disagree", "report": "b.json", "note": "only wrong in b"},
        ] + [{"id": item["id"], "verdict": "agree"} for item in FINDINGS[1:]],
    )

    summary = summarize(labels, [a, b])

    # report a: C1 critical + R1 violation both confirmed; report b: only R1 confirmed
    assert summary["reports"][0]["true_positive"] == 2 and summary["reports"][0]["false_positive"] == 0
    assert summary["reports"][1]["true_positive"] == 1 and summary["reports"][1]["false_positive"] == 1


def test_scoped_rows_are_validated(tmp_path):
    a = _report(tmp_path, "a", FINDINGS)
    with pytest.raises(LabelError, match="is not one of"):
        summarize(_labels(tmp_path, [{"id": "voltage:c1", "verdict": "agree", "report": "zz.json"}]), [a])
    with pytest.raises(LabelError, match=r"duplicate id 'voltage:c1' for report 'a.json'"):
        summarize(
            _labels(
                tmp_path,
                [
                    {"id": "voltage:c1", "verdict": "agree", "report": "a.json"},
                    {"id": "voltage:c1", "verdict": "disagree", "report": "a.json"},
                ],
            ),
            [a],
        )


# ---- provenance ------------------------------------------------------------------

def test_unsigned_or_self_labels_do_not_produce_a_rate(tmp_path):
    """A sheet nobody independent signed gives counts, never a percentage."""
    report = _report(tmp_path, "a", FINDINGS)
    for reviewer in ("", "self", "author", "unverified", " Self "):
        rows = [{"id": item["id"], "verdict": "agree", "reviewer": reviewer} for item in FINDINGS]
        rows[1]["verdict"] = "disagree"
        summary = summarize(_labels(tmp_path, rows), [report])
        assert summary["provenance"] == "unverified", reviewer
        assert summary["total"]["true_positive"] == 1
        assert summary["total"]["false_positive"] == 1
        assert summary["total"]["false_positive_rate"] is None, reviewer
        assert summary["total"]["unjustified_unknown_rate"] is None, reviewer
        # every per-report rate is suppressed too, so no "0.0%" leaks into a row
        assert all(item["false_positive_rate"] is None for item in summary["reports"])
        text = render_markdown(summary)
        assert "未经独立复核" in text and "%" not in text.split("## 指标定义")[0].replace("—", "")


def test_one_unsigned_row_makes_the_whole_sheet_unverified(tmp_path):
    report = _report(tmp_path, "a", FINDINGS)
    rows = _reviewed([{"id": item["id"], "verdict": "agree"} for item in FINDINGS])
    rows[3]["reviewer"] = "self"
    summary = summarize(_labels(tmp_path, rows), [report])
    assert summary["provenance"] == "unverified"
    assert summary["total"]["false_positive_rate"] is None


def test_third_party_labels_produce_a_rate(tmp_path):
    report = _report(tmp_path, "a", FINDINGS)
    rows = _reviewed([{"id": item["id"], "verdict": "agree"} for item in FINDINGS])
    rows[0]["verdict"] = "disagree"
    summary = summarize(_labels(tmp_path, rows), [report])
    assert summary["provenance"] == "third_party"
    assert summary["reviewers"] == ["li-si"]
    assert summary["total"]["true_positive"] == 1
    assert summary["total"]["false_positive"] == 1
    assert summary["total"]["false_positive_rate"] == pytest.approx(0.5)
    assert summary["reports"][0]["false_positive_rate"] == pytest.approx(0.5)
    text = render_markdown(summary)
    assert "未经独立复核。**" not in text
    assert "独立复核（li-si）" in text
    assert "50.0%" in text


def test_sheets_without_a_reviewer_column_still_load(tmp_path):
    report = _report(tmp_path, "a", FINDINGS)
    path = tmp_path / "old.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["kind", "id", "designator", "rule", "verdict", "note", "report"]
        )
        writer.writeheader()
        for item in FINDINGS:
            writer.writerow({"id": item["id"], "verdict": "agree"})
    summary = summarize(path, [report])
    assert summary["provenance"] == "unverified"
    assert summary["total"]["complete"] is True
    assert summary["total"]["false_positive_rate"] is None


def test_init_writes_an_empty_reviewer_column(tmp_path):
    out = tmp_path / "labels.csv"
    assert main(["init", "--report", str(_report(tmp_path, "a", FINDINGS)), "--out", str(out)]) == 0
    with out.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert {row["reviewer"] for row in rows} == {""}
