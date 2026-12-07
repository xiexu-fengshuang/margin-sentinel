from __future__ import annotations

import json
from pathlib import Path

from margin_sentinel.normalize import normalize_components
from margin_sentinel.report import build_report, render_markdown, write_json
from margin_sentinel.rules import evaluate

CFG = {
    "name": "test",
    "severity": {"violation_at": 1.0, "critical_at": 0.8},
    "checks": {"voltage": True, "power": True, "current": True},
    "rails": {"VIN_48V": 48.0},
}


def _report(redact: bool = False, cfg: dict | None = None):
    cfg = cfg or CFG
    raw = {
        "cid-r1": {
            "props": {
                "Designator": "R1",
                "Value": "1kΩ",
                "Voltage-Supply(Max)": "75V",
                "Power(Watts)": "100mW",
            },
            "pinInfoMap": {"1": {"net": "GND"}, "2": {"net": "VIN_48V"}},
        },
        "cid-r3": {
            "props": {"Designator": "R3", "Value": "100kΩ", "Voltage-Supply(Max)": "75V"},
            "pinInfoMap": {"1": {"net": "GND"}, "2": {"net": "$1N5"}},
        },
    }
    components = normalize_components(raw, [], {})
    findings = evaluate(components, cfg)
    pages = [{"board": "Board1", "page": "P1", "skipped": None}]
    return build_report(
        project_path=Path("/tmp/demo.eprj3"),
        project_meta={"friendlyName": "Demo", "boards": ["Board1"]},
        pages=pages,
        components=components,
        findings=findings,
        cfg=cfg,
        eda_version="JLCEDA Pro test",
        llm_meta={"mode": "none", "extractions": [], "request_file": None},
        warnings=[],
        net_index={"GND": [], "VIN_48V": []},
        redact=redact,
    )


def _current_report(redact: bool = False):
    cfg = {**CFG, "rails": {}}
    raw = {
        "cid-l1": {
            "props": {"Designator": "L1", "Value": "4.7uH", "Rated Current": "2.8A"},
            "pinInfoMap": {"1": {"net": "$1N19"}, "2": {"net": "GND"}},
        },
        "cid-r9": {
            "props": {
                "Designator": "R9",
                "Value": "1kΩ",
                "Voltage-Supply(Max)": "75V",
                "Power(Watts)": "100mW",
            },
            "pinInfoMap": {"1": {"net": "GND"}, "2": {"net": "GND"}},
        },
    }
    components = normalize_components(raw, [], {})
    findings = evaluate(components, cfg)
    return build_report(
        project_path=Path("/tmp/current.eprj3"),
        project_meta={"friendlyName": "Current", "boards": ["Board1"]},
        pages=[{"board": "Board1", "page": "P1", "skipped": None}],
        components=components,
        findings=findings,
        cfg=cfg,
        eda_version="JLCEDA Pro test",
        llm_meta={"mode": "none", "extractions": [], "request_file": None},
        warnings=[],
        net_index={},
        redact=redact,
    )


def test_markdown_has_required_sections_and_honest_unknowns():
    report = _report()
    markdown = render_markdown(report)
    assert "## 判定依据" in markdown
    assert "## 结论" in markdown
    assert "## 违规 / 临界项" in markdown
    assert "## 无法判定原因" in markdown
    assert "### 未映射网络" in markdown
    assert "## 待人工确认" in markdown
    assert "## 通过项" in markdown
    assert "## 说明与限制" in markdown
    assert "R1" in markdown
    assert "2304.0%" in markdown
    assert "未静默放过" in markdown
    assert "R3" in markdown
    assert "待确认" in markdown
    assert "$1N5" in markdown
    assert "不替代器件手册" in markdown

    diagnostics = report["diagnostics"]
    assert diagnostics["unknown_reasons"]["rail_unmapped"]["designators"] == ["R3"]
    assert diagnostics["unknown_reasons"]["missing_power_rating"]["designators"] == ["R3"]
    assert diagnostics["unmapped_nets"]["$1N5"]["count"] == 2
    assert diagnostics["limit_source_counts"]["器件属性"] >= 1


def test_json_roundtrip_keeps_findings_and_sources(tmp_path):
    report = _report()
    assert report["summary"]["verdict"] == "fail"
    target = tmp_path / "report.json"
    write_json(report, target)
    loaded = json.loads(target.read_text(encoding="utf-8"))
    assert loaded["summary"]["by_severity"]["violation"] == 1
    assert loaded["summary"]["by_severity"]["unknown"] == 2
    assert loaded["findings"][0]["severity"] == "violation"
    assert loaded["components"][0]["pins"] == {"1": "GND", "2": "VIN_48V"}
    unknown = [f for f in loaded["findings"] if f["severity"] == "unknown"]
    assert all(f.get("unknown_reason") for f in unknown)
    assert any(f["inputs"].get("unmapped_nets") for f in unknown)
    assert loaded["diagnostics"]["unknown_reasons"]


def test_redacted_report_keeps_findings_but_drops_component_and_net_maps():
    report = _report(redact=True)
    assert report["components"] == []
    assert report["nets"] == {}
    assert report["redaction"]["components_omitted"] == 2
    assert report["redaction"]["nets_omitted"] == 2
    assert report["redaction"]["rails_omitted"] == 1
    assert report["project"]["path"] == "（已脱敏）"
    assert report["config"]["rails"] == {}
    assert report["config"]["part_ratings"] == {}
    assert report["config"]["current_estimates"] == {}
    assert report["summary"]["total"] == 4
    assert all("pins" not in f["inputs"] for f in report["findings"])
    text = json.dumps(report, ensure_ascii=False)
    assert "VIN_48V" not in text
    assert "$1N5" not in text
    markdown = render_markdown(report)
    assert "已脱敏" in markdown
    assert "VIN_48V" not in markdown

    plain = _current_report()
    plain_current = next(
        f for f in plain["findings"] if f["designator"] == "L1" and f["rule"] == "current"
    )
    assert plain_current["unknown_reason"] == "current_stress_unavailable"
    assert "$1N19" in plain_current["basis"]
    plain_same_net = next(
        f for f in plain["findings"] if f["designator"] == "R9" and f["rule"] == "voltage"
    )
    assert plain_same_net["unknown_reason"] == "zero_voltage_differential"
    assert "GND" in plain_same_net["basis"]

    current = _current_report(redact=True)
    redacted_current = next(
        f for f in current["findings"] if f["designator"] == "L1" and f["rule"] == "current"
    )
    assert "网络名已脱敏" in redacted_current["basis"]
    assert "$1N19" not in redacted_current["basis"]
    redacted_same_net = next(
        f for f in current["findings"] if f["designator"] == "R9" and f["rule"] == "voltage"
    )
    assert "网络名已脱敏" in redacted_same_net["basis"]
    assert "GND" not in redacted_same_net["basis"]
    current_text = json.dumps(current, ensure_ascii=False)
    assert "$1N19" not in current_text
    assert "GND" not in current_text


def test_markdown_uses_configured_critical_threshold():
    cfg = {
        **CFG,
        "severity": {"violation_at": 1.0, "critical_at": 0.7},
    }
    markdown = render_markdown(_report(cfg=cfg))
    assert "阈值 70%" in markdown
    assert "绝对最大值按 70% 降额" in markdown
    assert "绝对最大值按 80% 降额" not in markdown
