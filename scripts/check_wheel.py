"""Install the local wheel offline and exercise the real CLI outside the source tree."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def check(wheel: Path, work: Path) -> None:
    site = work / "package"
    subprocess.run([sys.executable, "-m", "pip", "--disable-pip-version-check", "install",
                    "--no-index", "--no-deps", "--target", str(site), str(wheel)],
                   check=True, cwd=work)
    resources = site / "margin_sentinel" / "resources"
    expected = {"configs/default.json", "fixtures/extractions/C14663.json",
                "fixtures/datasheets/C14663.txt", "fixtures/datasheets/C181692.txt",
                "fixtures/suggestions/power__R1.md"}
    expected.update(f"data/part_ratings/C{n}.json" for n in (
        14663, 17414, 17606, 181692, 28319, 4328,
        11692, 11702, 22939, 25076, 25077, 25082, 25087, 25092, 25104,
        25117, 25120, 25133, 25741, 25744, 25752, 25756, 25764, 25765,
        25768, 25790, 25798, 25879, 25890, 25900, 25905, 25918, 26083,
    ))
    actual = {p.relative_to(resources).as_posix() for p in resources.rglob("*") if p.is_file()}
    assert actual == expected, (expected - actual, actual - expected)
    for filename in expected:
        assert (resources / filename).read_bytes() == (ROOT / filename).read_bytes(), filename

    # -I -S keeps editable installs, PYTHONPATH and the checkout out of imports.
    def run(*args) -> dict:
        code = ("import runpy,sys;sys.path.insert(0,sys.argv.pop(1));"
                "runpy.run_module('margin_sentinel.cli',run_name='__main__')")
        output = subprocess.check_output([sys.executable, "-I", "-S", "-c", code, str(site), *args], cwd=work)
        result = json.loads(output)
        assert result["ok"], result
        return result

    # The workbench must contain both its page and practice circuit even
    # when the checkout and pip are unavailable.
    subprocess.run([sys.executable, "-I", "-S", "-c",
                    "import sys;sys.path.insert(0,sys.argv[1]);"
                    "from margin_sentinel.workbench_server import WorkbenchServer;"
                    "s=WorkbenchServer();"
                    "r=s.session.request('sample',{'revision':s.session.revision});"
                    "assert len(s.page)>1000 and s.session.review.current.view['summary']['total']==7;"
                    "s.server_close()", str(site)], check=True, cwd=work)
    scan = ["scan", "--netlist", str(ROOT / "examples/study/bus.enet"), "--review"]
    base = run(*scan, "--out", "baseline")
    doc = json.loads(Path(base["study"]["json"]).read_text(encoding="utf-8"))
    assert doc["config"]["rails"]["VIN_40V"] == 40
    assert not any("not found" in w or "does not exist" in w for w in base["warnings"])
    replay = run(*scan, "--config", str(ROOT / "examples/study/config.json"),
                 "--llm", "host", "--llm-responses", str(ROOT / "docs/host-run/ip5306-bound.json"))
    assert replay["llm"]["extractions"][0]["applied"] == ["voltage"]
    reviewed = run("recheck", "--report", replay["study"]["html"], "--rail", "BUS=52",
                   "--study", str(ROOT / "examples/study/plan.json"))
    assert reviewed["summary"]["by_severity"]["violation"] == 2
    assert reviewed["study"]["candidate"]["verdict"] == "pass"
    sheet = run("triage", "--report", reviewed["study"]["html"], "--condition", "上限")
    assert sheet["coverage"]["pairs"] >= 1 and Path(sheet["html"]).is_file()
    assert any(g["delta_v"] == 52 for g in sheet["top_pairs"])
    print("OK: isolated wheel, default configuration, cache, host evidence, HTML, recheck and triage")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="wheel-test-") as temp:
        check(Path(sys.argv[1]).resolve(), Path(temp))
