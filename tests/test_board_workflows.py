"""Portable checks for import isolation and integrity of the published board evidence."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import zipfile

import pytest

from margin_sentinel import __version__
from margin_sentinel.eda import EdaError
from scripts import benchmark_boards as bench, import_pager as pager

ROOT = Path(__file__).resolve().parents[1]


class Editor:
    user = None
    def __init__(self, fail=False):
        self.closed = []
        self.fail = fail

    def open_editor(self):
        return "test-session"

    def close_session(self, sid):
        self.closed.append(sid)

    def invoke(self, sid, script, args, timeout_s):
        assert sid == "test-session"
        if self.fail:
            raise EdaError("no import")
        path = Path(args["path"])
        assert path.name == pager.SOURCE_NAME
        output = Path(args["folderPath"]) / "Test"
        output.mkdir()
        (output/"Test.eprj3").write_text("project")
        (output/"test.esch2").write_text("drawing")
        return {"imported": True, "fileSize": path.stat().st_size}


@pytest.fixture
def sample(tmp_path, monkeypatch):
    archive = tmp_path / "sample.zip"
    with zipfile.ZipFile(archive,"w") as z:
        z.writestr("nested/"+pager.SOURCE_NAME, b"test")
        z.writestr("not-required.txt", b"not needed")
    monkeypatch.setattr(pager, "SHA256", hashlib.sha256(archive.read_bytes()).hexdigest())
    return archive


def test_pinned_import_preserves_existing_data(tmp_path, sample):
    client = Editor()
    out = tmp_path / "project.eprj3"
    assert pager.import_pager(sample, out, tmp_path, client) == out
    assert sorted(p.name for p in out.iterdir()) == ["Test.eprj3","test.esch2"]
    assert not list(tmp_path.glob("margin-pager-*"))
    with pytest.raises(ValueError, match="replace"):
        pager.import_pager(sample, out, tmp_path, client)
    assert (out/"test.esch2").read_text() == "drawing"
    assert client.closed == ["test-session"]


def test_import_exception_closes_session_and_recovers_temporary_space(tmp_path, sample):
    client = Editor(fail=True)
    out = tmp_path / "new.eprj3"
    with pytest.raises(EdaError, match="no import"):
        pager.import_pager(sample, out, tmp_path, client)
    assert client.closed == ["test-session"]
    assert not out.exists() and not list(tmp_path.glob("margin-pager-*"))


def test_changed_zip_never_opens_editor(tmp_path, sample):
    sample.write_bytes(sample.read_bytes()+b"change")
    with pytest.raises(ValueError, match="SHA-256"):
        pager.import_pager(sample, tmp_path/"other.eprj3", tmp_path, Editor())


def test_selects_split_symbol_and_another_page():
    index = {"pages":{"a":{},"b":{}}, "targets":{
        "chip":{"units":[{"page":"a","unit":"power","ref":"U3","primitive":"x"},
                         {"page":"b","unit":"clock","ref":"U3","primitive":"y"}]},
        "cap":{"page":"b","ref":"C8","primitive":"z"}}}
    assert bench.sample_targets(index) == [("U3","power"),("C8",None)]


def test_published_board_benchmark_scopes_and_counts():
    evidence = json.loads((ROOT/"docs/board-benchmark.json").read_text(encoding="utf-8"))
    table = (ROOT / "docs/BOARD_BENCHMARK.md").read_text(encoding="utf-8").splitlines()
    assert evidence["version"] == __version__
    assert evidence["viewer_commit"] == bench.VIEWER_REVISION
    assert evidence["pager_archive_sha256"] == pager.SHA256
    assert Counter(r["case"] for r in evidence["cases"]) == Counter(bench.SAMPLES.keys())
    assert evidence["cache_sha256"] == bench.cache_hash()
    counts = Counter()
    for r in evidence["cases"]:
        name = r["case"]
        cfg = ROOT / "configs" / ("eda-pager.json" if name == "EDA-Pager" else "default.json")
        assert hashlib.sha256(cfg.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == r["config_sha256"]
        assert r["test_inputs_v"] == bench.SAMPLES[name][1]
        assert r["targets"] == r["components"] and r["symbols"] >= r["targets"]
        assert r["pages"] == r["previews"] and r["live_selections"] == 2
        assert r["scan_seconds"] > 0 and r["median_recheck_seconds"] > 0
        assert r["identical_rechecks"] == 3
        time_row, = [line for line in table if line.startswith("| "+name+" ") and line.endswith(" s |")]
        assert time_row.endswith(f"| {r['scan_seconds']:.3f} s | {r['median_recheck_seconds']:.3f} s |")
        for step in ("before","after"):
            assert sum(r[step].values()) == r["checks"]
            assert sum(r[step+"_reasons"].values()) == r[step]["unknown"]
        assert r["before"]["unknown"]-r["after"]["unknown"] == r["resolved"]-r["new_unknown"]
        assert r["after"]["violation"]-r["before"]["violation"] <= r["new_violations"]
        diff = r["ratings_comparison"]
        old, new = diff["earlier_coverage"], diff["coverage"]
        for coverage in (old, new):
            assert coverage["inverted"] + coverage["not_inverted"] == r["checks"]
        for stage in ("earlier_bounds", "bounds", "after_input_bounds"):
            graph = diff[stage]
            assert graph["status"] == ("no_conflict_found" if graph["checks"] else "no_constraints")
            assert graph["one_sided"] == graph["conflicts"] == graph["skipped_nets"] == 0
            assert graph["nets"] == graph["bounded"] + graph["unbounded"]
        assert r["browser_trials"] == {
            "pairs": new["pairs"], "checks": new["inverted"], "inputs": 5 * new["pairs"],
            "comparisons": 10 * new["inverted"],
        }
        displayed = " | ".join(f"{r['browser_trials'][key]:,}" for key in ("pairs", "checks", "inputs", "comparisons"))
        assert f"| {name} | {displayed} |" in table
        planning = diff["two_rail_plan"]
        n = new["missing_rails"]
        assert planning["pairs_tested"] == n * (n-1) // 2
        assert sum(planning[k] for k in ("one_missing", "two_missing", "more_missing")) == (
            r["before_reasons"].get("rail_unmapped", 0))
        assert 0 <= planning["ranked"] <= planning["best"] <= planning["one_missing"] + planning["two_missing"]
        assert planning["gain"] == planning["best"] - planning["ranked"]
        counts.update(planning)
        graph = diff["bounds"]
        assert graph["checks"] <= new["inverted"] and graph["nets"] <= new["missing_rails"]
        assert graph["checks"] - diff["earlier_bounds"]["checks"] == diff["overload_replaced"]
        counts.update({k: graph[k] for k in ("bounded", "unbounded", "groups")})
        counts["included"] += graph["checks"]
        changed = diff["overload_replaced"]
        assert diff["overload_before"] - changed == r["before_reasons"].get("overload_only", 0)
        assert diff["next_reason"] == ({"rail_unmapped": changed} if changed else {})
        assert new["inverted"] - old["inverted"] == old["missing_ratings"] - new["missing_ratings"] == changed
        counts.update({"inverted": new["inverted"], "replaced": changed, "pairs": new["pairs"]})
        for key in ("pages","components","symbols","checks","resolved"):
            counts[key] += r[key]
    assert counts == {"pages":71,"components":2225,"symbols":2296,"checks":3210,"resolved":99,
                      "inverted":2371, "replaced":663, "pairs":1216,
                      "bounded":900, "unbounded":334, "groups":390, "included":2308,
                      "one_missing":876, "two_missing":1497, "more_missing":42, "pairs_tested":386389,
                      "best":159, "ranked":159, "gain":0}
