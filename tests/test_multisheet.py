"""Exercise the multi-page format without distributing third-party diagrams."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from margin_sentinel import schematic
from margin_sentinel.cli import main
from margin_sentinel.eda import EdaClient, EdaError


@pytest.fixture
def board(tmp_path):
    bundle = tmp_path / "sheets.zip"
    pages = []
    for i, name in enumerate(["供电", "时钟"], 1):
        part = dict(uid="u", ref="U1", x=10 * i, y=-25, unit=name, primitive=f"e{i}")
        pages.append(dict(pageUuid=f"p{i}", board="主板", page=name, pageNumber=i,
                          sheetName="主图", sheet="s", bundle=str(bundle), parts=[part]))
    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for page in reversed(pages):
            i = page["pageNumber"]
            archive.writestr(f"SCH_主图_{i}-{page['page']}_2026-12-14.svg", f'<svg viewBox="0 0 {100*i} 80"/>')
        archive.writestr("../unexpected.svg", "ignored")
    return SimpleNamespace(project={"name": "example"}, pages=pages)


def build(board, warnings):
    return schematic.build_schematic(board, {"u": SimpleNamespace(designator="U1")}, warnings)


def test_match_exact_member_by_sheet_number_and_name(board, tmp_path):
    warnings = []
    idx = build(board, warnings)
    assert not warnings
    assert idx["pages"]["p1"]["viewBox"][2] == 100
    assert idx["pages"]["p2"]["viewBox"][2] == 200
    assert not list(tmp_path.glob("*.svg"))
    assert len(idx["targets"]) == 1
    assert len(idx["targets"]["u"]["units"]) == 2


@pytest.mark.parametrize("case", ["swapped", "duplicate", "oversize", "corrupt"])
def test_bundle_errors_preserve_symbol_coordinates(board, monkeypatch, case):
    page = board.pages[0]
    if case == "swapped":
        page["pageNumber"] = 2
    if case == "duplicate":
        with zipfile.ZipFile(page["bundle"], "a") as archive:
            archive.writestr("SCH_主图_1-供电_2025-01-01.svg", "wrong")
    if case == "oversize":
        monkeypatch.setattr(schematic, "MAX_SVG_BYTES", 10)
    if case == "corrupt":
        with open(page["bundle"], "wb") as file:
            file.write(b"broken zip")
    warnings = []
    idx = build(board, warnings)
    assert warnings
    assert "svg" not in idx["pages"]["p1"]
    assert idx["targets"]["u"]["units"][0]["x"] == 10


def test_ambiguous_unit_names_never_merge(board):
    board.pages[1]["parts"][0]["unit"] = "供电"
    with pytest.raises(EdaError, match="unambiguous"):
        build(board, [])


def test_list_and_choose_split_units(board, tmp_path, monkeypatch, capsys):
    report = tmp_path / "test.study.json"
    report.write_text(json.dumps({"schematic": build(board, [])}), encoding="utf-8")
    result = schematic.locate(report, "U1")
    assert [v["location"]["unit"] for v in result["locations"]] == ["供电", "时钟"]
    assert main(["locate", "--report", str(report), "--ref", "U1", "--unit", "时钟"]) == 0
    assert json.loads(capsys.readouterr().out)["location"]["page"] == "p2"
    calls = []

    def invoke(self, session, file, target, **kwargs):
        calls.append(target["unit"])
        return {"selected": target["primitive"], "viewport": dict(left=10, right=30, bottom=-30, top=-20)}

    monkeypatch.setattr(EdaClient, "invoke", invoke)
    for unit in (None, "unknown"):
        with pytest.raises(ValueError, match="--unit"):
            schematic.locate(report, "U1", "existing", unit=unit)
    assert not calls
    assert schematic.locate(report, "U1", "existing", unit="时钟")["live"]
    assert calls == ["时钟"]


def test_board_requires_project(capsys):
    assert main(["scan", "--netlist", "test.enet", "--board", "Board1"]) == 2
    assert "--board requires" in capsys.readouterr().err


def test_reject_unverified_viewport(monkeypatch):
    demo = Path(__file__).resolve().parents[1] / "demo/marginal.study.json"

    def fake(self, session, file, target, **kwargs):
        return {"selected": target["primitive"], "viewport": dict(left=-1, right=1, bottom=-1, top=1)}

    monkeypatch.setattr(EdaClient, "invoke", fake)
    with pytest.raises(EdaError, match="viewport"):
        schematic.locate(demo, "C1", "existing")
