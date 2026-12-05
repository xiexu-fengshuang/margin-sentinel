from __future__ import annotations

import json

import pytest

from margin_sentinel.netlist import (
    merge_boms,
    merge_netlists,
    net_index,
    read_bom,
    read_netlist,
)


def _netlist(cid="c1", designator="R1", net="GND"):
    return {
        "components": {
            cid: {
                "props": {"Designator": designator, "Value": "1kΩ"},
                "pinInfoMap": {"1": {"net": net}},
            }
        }
    }


def test_read_netlist_and_reject_wrong_shape(tmp_path):
    path = tmp_path / "page.enet"
    path.write_text(json.dumps(_netlist()), encoding="utf-8")
    assert "c1" in read_netlist(path)["components"]

    bad = tmp_path / "bad.enet"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="missing components"):
        read_netlist(bad)


def test_read_bom_decodes_utf16le_with_bom(tmp_path):
    path = tmp_path / "bom.csv"
    text = "Designator\tQuantity\tManufacturer Part\tSupplier Part\nR1\t1\t0603WAF1001T5E\tC21190\n"
    path.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    rows = read_bom(path)
    assert rows == [
        {
            "Designator": "R1",
            "Quantity": "1",
            "Manufacturer Part": "0603WAF1001T5E",
            "Supplier Part": "C21190",
        }
    ]


def test_read_bom_decodes_bomless_utf16le_by_nul_bytes(tmp_path):
    path = tmp_path / "bom.csv"
    text = "Designator\tValue\nR1\t1k\n"
    path.write_bytes(text.encode("utf-16-le"))
    assert read_bom(path) == [{"Designator": "R1", "Value": "1k"}]



def test_merge_netlists_reports_duplicate_ids_and_merges_pins():
    first = _netlist()
    second = _netlist()
    second["components"]["c1"]["pinInfoMap"]["2"] = {"net": "VCC_5V"}
    merged, warnings = merge_netlists([first, second])
    assert len(merged["components"]) == 1
    assert warnings and "duplicate component id c1" in warnings[0]
    assert merged["components"]["c1"]["pinInfoMap"] == {
        "1": {"net": "GND"},
        "2": {"net": "VCC_5V"},
    }


def test_merge_boms_deduplicates_by_designator():
    merged = merge_boms(
        [
            [{"Designator": "R1", "Value": "1k"}],
            [{"Designator": "R1", "Value": "2k"}, {"Designator": "C1", "Value": "100nF"}],
        ]
    )
    assert [(row["Designator"], row["Value"]) for row in merged] == [("R1", "1k"), ("C1", "100nF")]


def test_merge_boms_reports_conflicting_duplicate_rows():
    warnings = []
    merge_boms(
        [[{"Designator": "R1", "Value": "1k"}], [{"Designator": "R1", "Value": "2k"}]],
        warnings,
    )
    assert warnings == ["duplicate BOM designator R1; keeping first row"]


def test_net_index_skips_unconnected_pins():
    index = net_index(_netlist()["components"])
    assert index == {"GND": [{"designator": "R1", "pin": "1", "component_id": "c1"}]}
