from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from margin_sentinel.cli import main
from margin_sentinel.eda import EdaClient, EdaError
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.pipeline import scan_project
from margin_sentinel.schematic import build_schematic, locate

DEMO = Path(__file__).resolve().parents[1] / "demo" / "marginal.study.json"


@pytest.fixture
def sample(tmp_path):
    svg = tmp_path / "sheet.svg"
    svg.write_bytes(b'<svg viewBox="-10,-70,90,80"><text>C1</text></svg>')
    part = dict(uid="a", primitive="id1", ref="C1", x=13, y=20)
    page = dict(sheet="s", pageUuid="p", board="A", page="1", svg=str(svg), parts=[part])
    return SimpleNamespace(project={"name": "example"}, pages=[page]), {"a": SimpleNamespace(designator="C1")}


def test_preview_and_coordinates(sample):
    export, components = sample
    warnings = []
    index = build_schematic(export, components, warnings)
    assert not warnings
    assert index["targets"]["a"]["sheet"] == "s"
    assert index["pages"]["p"]["viewBox"] == [-10, -70, 90, 80]
    assert base64.b64decode(index["pages"]["p"]["svg"]) == Path(export.pages[0]["svg"]).read_bytes()


@pytest.mark.parametrize("change", ["same_uid", "same_ref", "duplicate_component", "mismatch", "nan", "missing_id"])
def test_reject_ambiguous_and_invalid_targets(sample, change):
    export, components = sample
    page = export.pages[0]
    part = page["parts"][0]
    if change == "same_uid":
        export.pages.append(dict(page, pageUuid="other", parts=[dict(part, ref="R2")]))
    elif change == "same_ref":
        page["parts"].append(dict(part, uid="b"))
    elif change == "duplicate_component":
        components["b"] = components["a"]
    elif change == "mismatch":
        part["ref"] = "R2"
    elif change == "nan":
        part["x"] = float("nan")
    else:
        del part["primitive"]
    with pytest.raises(EdaError, match="unambiguous"):
        build_schematic(export, components, [])


@pytest.mark.parametrize("content", [b"zip", b'<svg viewBox="0 0 nan 12">', b'<svg viewBox="0 0 10 -1">'])
def test_bad_preview_retains_coordinates(sample, content):
    export, components = sample
    Path(export.pages[0]["svg"]).write_bytes(content)
    warnings = []
    index = build_schematic(export, components, warnings)
    assert index["targets"]["a"]["x"] == 13
    assert index["pages"]["p"] == {"title": "A / 1"}
    assert "unavailable" in warnings[0]


def test_no_implicit_eda_or_embedded_images_in_tool_response(monkeypatch, capsys):
    def unexpected(*args, **kwargs):
        pytest.fail("offline lookup launched EDA")

    monkeypatch.setattr(EdaClient, "__init__", unexpected)
    assert main(["locate", "--report", str(DEMO), "--ref", "C1"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["live"] is False
    assert result["location"]["x"] == 650 and result["location"]["y"] == 610
    response = MCPServer().handle({
        "jsonrpc": "2.0", "method": "tools/call", "id": 1,
        "params": {"name": "margin_sentinel_locate", "arguments": {"report": str(DEMO), "ref": "C1"}},
    })
    assert json.loads(response["result"]["content"][0]["text"]) == result
    assert "svg" not in json.dumps(result)


def test_no_unverified_eda_success(monkeypatch):
    monkeypatch.setattr(EdaClient, "invoke", lambda *a, **kw: {"selected": "wrong"})
    with pytest.raises(EdaError, match="selection"):
        locate(DEMO, "C1", "existing")


@pytest.mark.parametrize("change", ["missing", "duplicate", "bad_y", "bad_uid", "no_page", "no_index"])
def test_bad_report_cannot_start_live_lookup(change, tmp_path, monkeypatch):
    data = json.loads(DEMO.read_text(encoding="utf-8"))
    index = data["schematic"]
    target = index["targets"]["gge1"]
    if change == "duplicate":
        index["targets"]["other"] = target
    elif change == "bad_y":
        target["y"] = True
    elif change == "bad_uid":
        target["uid"] = "different"
    elif change == "no_page":
        del index["pages"]
    elif change == "no_index":
        del data["schematic"]
    else:
        del index["targets"]["gge1"]
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(EdaClient, "invoke", lambda *a, **kw: pytest.fail("unexpected live lookup"))
    with pytest.raises(ValueError):
        locate(path, "C1", "existing")


def test_schematic_requires_unredacted_project(tmp_path, capsys):
    with pytest.raises(ValueError, match="redact"):
        scan_project(tmp_path, None, tmp_path, schematic=True, redact=True)
    assert main(["scan", "--netlist", "offline.enet", "--schematic"]) == 2
    assert "--project" in capsys.readouterr().err


def test_public_report_contains_same_index():
    html = DEMO.with_suffix(".html").read_text(encoding="utf-8")
    embedded = html.split('<script id="payload" type="application/json">')[1].split("</script>")[0]
    assert json.loads(embedded) == json.loads(DEMO.read_text(encoding="utf-8"))
    assert "img-src data:" in html
    assert "innerHTML" not in html
