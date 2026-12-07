from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from margin_sentinel.part_cache import load_part_cache
from margin_sentinel.pipeline import _load_cached_ratings, scan_netlist

ROOT = Path(__file__).resolve().parent.parent

BASE_ENTRY = {
    "supplier_part": "C14663",
    "voltage_max_v": 50,
    "power_w": None,
    "current_rating_a": None,
    "source_url": "https://example.com/C14663.pdf",
    "fetched_at": "2026-12-05",
    "notes": "fixture",
}


def _write_entry(cache_dir: Path, filename: str, **overrides) -> Path:
    data = {**BASE_ENTRY, "supplier_part": Path(filename).stem, **overrides}
    path = cache_dir / filename
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_load_part_cache_reads_valid_entry(tmp_path):
    _write_entry(tmp_path, "C14663.json", current_rating_a=1.5)
    entries, warnings = load_part_cache(tmp_path, today=date(2026, 12, 7))
    assert warnings == []
    entry = entries["C14663"]
    assert entry["voltage_max_v"] == 50.0
    assert entry["power_w"] is None
    assert entry["current_rating_a"] == 1.5
    assert entry["source_url"] == "https://example.com/C14663.pdf"
    assert entry["fetched_at"] == "2026-12-05"
    assert entry["notes"] == "fixture"


def test_load_part_cache_missing_directory_is_reported(tmp_path):
    entries, warnings = load_part_cache(tmp_path / "missing")
    assert entries == {}
    assert "not found" in warnings[0]


def test_load_part_cache_skips_invalid_json(tmp_path):
    (tmp_path / "C1.json").write_text("{not json", encoding="utf-8")
    entries, warnings = load_part_cache(tmp_path)
    assert entries == {}
    assert "invalid JSON" in warnings[0]


@pytest.mark.parametrize(
    ("filename", "overrides", "message"),
    [
        ("C1.json", {"supplier_part": "C2"}, "does not match filename"),
        ("C1.json", {"source_url": ""}, "source_url"),
        ("C1.json", {"fetched_at": "yesterday"}, "invalid fetched_at"),
        ("C1.json", {"fetched_at": "2025-01-01"}, "expired"),
        ("C1.json", {"voltage_max_v": None, "power_w": None, "current_rating_a": None}, "no non-null ratings"),
        ("C1.json", {"voltage_max_v": -5}, "voltage_max_v"),
        ("C1.json", {"notes": 123}, "notes"),
    ],
)
def test_load_part_cache_skips_invalid_entries(tmp_path, filename, overrides, message):
    _write_entry(tmp_path, filename, **overrides)
    entries, warnings = load_part_cache(tmp_path, max_age_days=365, today=date(2026, 12, 7))
    assert entries == {}
    assert message in warnings[0]


def test_expiry_check_can_be_disabled(tmp_path):
    _write_entry(tmp_path, "C14663.json", fetched_at="2020-01-01")
    entries, warnings = load_part_cache(tmp_path, max_age_days=None, today=date(2026, 12, 7))
    assert warnings == []
    assert "C14663" in entries


def test_invalid_max_age_days_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="max_age_days"):
        load_part_cache(tmp_path, max_age_days=0)


def test_repository_cache_entries_are_valid():
    entries, warnings = load_part_cache(ROOT / "data" / "part_ratings", max_age_days=None)
    assert warnings == []
    assert {"C14663", "C181692"} <= set(entries)
    assert entries["C14663"]["voltage_max_v"] == 50.0
    assert entries["C181692"]["voltage_max_v"] == 6.0


def test_null_cache_config_disables_cache():
    warnings: list[str] = []
    assert _load_cached_ratings({"part_ratings_cache": None}, ROOT, warnings) == {}
    assert warnings == []


def test_scan_netlist_applies_cache_and_reports_source(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    _write_entry(
        cache_dir,
        "C-TEST.json",
        supplier_part="C-TEST",
        voltage_max_v=75,
        power_w=0.5,
    )

    netlist = {
        "version": "2.0.0",
        "projectId": "cache-test",
        "components": {
            "r1": {
                "props": {"Designator": "R1", "Value": "10kΩ"},
                "pinInfoMap": {
                    "1": {"name": "1", "number": "1", "net": "GND"},
                    "2": {"name": "2", "number": "2", "net": "VCC_5V"},
                },
            }
        },
    }
    netlist_path = tmp_path / "cache.enet"
    netlist_path.write_text(json.dumps(netlist, ensure_ascii=False), encoding="utf-8")

    bom_path = tmp_path / "cache_bom.csv"
    bom_path.write_text(
        "No.\tQuantity\tComment\tDesignator\tFootprint\tValue\t"
        "Manufacturer Part\tManufacturer\tSupplier Part\tSupplier\n"
        "1\t1\t10kΩ\tR1\tR0603\t10kΩ\tTEST-R1\tTest\tC-TEST\tLCSC\n",
        encoding="utf-8",
    )

    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "rails": {"GND": 0, "VCC_5V": 5},
                "part_ratings_cache": {"dir": str(cache_dir), "max_age_days": 365},
            }
        ),
        encoding="utf-8",
    )

    report = scan_netlist(
        netlist_path,
        bom_path,
        config_path=config_path,
        out_dir=tmp_path / "reports",
        report_name="cache-test",
    )["report"]

    def find(rule: str) -> dict:
        hits = [f for f in report["findings"] if f["designator"] == "R1" and f["rule"] == rule]
        assert len(hits) == 1, hits
        return hits[0]

    voltage = find("voltage")
    assert voltage["limit"] == "75 V"
    assert voltage["limit_source"] == "cache:C-TEST"
    assert voltage["severity"] == "pass"

    power = find("power")
    assert power["limit"] == "500 mW"
    assert power["limit_source"] == "cache:C-TEST"
    assert power["severity"] == "pass"
    assert report["diagnostics"]["limit_source_counts"]["料号缓存"] >= 2
