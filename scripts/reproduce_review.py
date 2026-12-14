"""Build or check the public two-step review from the synthetic netlist."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.recheck import read_review, recheck


def reproduce(work: Path, publish: bool) -> None:
    case = ROOT / "examples/study"
    first = scan_netlist(
        case / "bus.enet", config_path=case / "missing.json", out_dir=work,
        llm_mode="host", llm_responses=ROOT / "docs/host-run/ip5306-responses.json",
        review=True, report_name="review",
    )["study"]
    assert first["original"]["unresolved_checks"] == 9
    assert [r["net"] for r in first["unmapped"]["top"]] == ["BUS", "VLOGIC", "AUX"]
    inputs = work / "rails.json"
    # Identical to the browser's JSON.stringify when filled in priority order.
    values = {"review_sha256": first["review_sha256"], "rails": {"BUS": 52, "VLOGIC": 5, "AUX": 4.7}}
    inputs.write_text(json.dumps(values, indent=2), encoding="utf-8")
    result = recheck(Path(first["html"]), work, inputs=inputs)
    assert result["summary"]["by_severity"] == {"violation": 2, "critical": 1, "pass": 6, "unknown": 0}
    assert result["recheck"]["resolved"] == 9 and result["recheck"]["new_violations"] == 2
    assert read_review(Path(result["study"]["html"]))["recheck"]["parent_sha256"] == values["review_sha256"]
    for src, name in [(Path(first["html"]), "review.study.html"), (inputs, "rails.json"),
                      (Path(result["study"]["html"]), "rechecked.study.html")]:
        target = ROOT / "demo" / name
        if publish:
            shutil.copyfile(src, target)
        if src.read_text(encoding="utf-8") != target.read_text(encoding="utf-8"):
            raise SystemExit(f"demo/{name} differs from a fresh run")
    print("OK: 9 unresolved -> 2 violations, 1 critical and 6 passing. Source SHA-256", values["review_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="refresh the tracked local demo files")
    with TemporaryDirectory(prefix="review-demo-") as temp:
        reproduce(Path(temp), parser.parse_args().publish)
