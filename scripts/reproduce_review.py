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
from margin_sentinel.triage import render_sheet, triage
from scripts.bridge_example import CASES, sweep
from scripts.paired_example import paired_runs


def reproduce(work: Path, publish: bool) -> None:
    case = ROOT / "examples/study"
    first = scan_netlist(
        case / "bus.enet", config_path=case / "missing.json", out_dir=work,
        llm_mode="host", llm_responses=ROOT / "docs/host-run/ip5306-bound.json",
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
    corner = scan_netlist(case / "bus.enet", config_path=case / "config.json", out_dir=work,
                          llm_mode="host", llm_responses=ROOT / "docs/host-run/ip5306-bound.json",
                          study_path=case / "corners.json", report_name="corners")["study"]
    assert corner["corners"]["additional_violations"] == 1
    assert corner["candidate"]["verdict"] == "pass"
    checklist = triage(Path(first["html"]), work)
    thresholds = triage(Path(corner["html"]), work, condition="边界 3")
    assert checklist["coverage"]["missing_rails"] == 3
    assert thresholds["top_pairs"][0]["first_violation"]["ref"] == "R1"
    pins = ROOT / "examples/pins"
    extra = scan_netlist(pins / "bench.enet", config_path=pins / "config.json", out_dir=work,
                         study_path=pins / "plan.json", report_name="pins")["study"]
    assert extra["original"]["by_rule"]["pin_voltage"]["violation"] == 3
    vin = ROOT / "examples/operating"
    window = scan_netlist(vin / "bench.enet", config_path=vin / "config.json", out_dir=work,
                          study_path=vin / "plan.json", report_name="operating", llm_mode="host",
                          llm_responses=ROOT / "docs/host-run/ip5306-bound.json")["study"]
    assert window["original"]["by_severity"]["violation"] == 2
    paired = ROOT / "examples/paired"
    start = scan_netlist(paired / "bench.enet", config_path=paired / "config.json", out_dir=work,
                         review=True, report_name="paired")["study"]
    budget = triage(Path(start["html"]), work)
    assert budget["rail_plan"]["best"]["nets"] == ["HI", "LO"]
    assert budget["rail_plan"]["gain"] == 1
    demo = read_review(Path(budget["json"]))
    demo["paired_runs"] = paired_runs(Path(start["html"]), work)
    pairs_page = work / "paired.html"
    pairs_page.write_text(render_sheet(demo), encoding="utf-8", newline="\n")
    bridge = ROOT / "examples/bridge"
    floating = scan_netlist(bridge / "bench.enet", config_path=bridge / "config.json", out_dir=work,
                            study_path=bridge / "plan.json", report_name="bridge")["study"]
    source = Path(floating["html"])
    cases = []
    for label, condition, candidate in CASES:
        proof = triage(source, work, condition=condition, candidate=candidate)
        assert proof["summary"]["by_severity"]["unknown"] == 2
        cases.append({"label": label, "sheet": read_review(Path(proof["json"])),
                      "sweep": sweep(source, condition, candidate)})
    preview = work / "bridge.html"
    preview.write_text(render_sheet({"cases": cases}), encoding="utf-8", newline="\n")
    for src, name in [(pairs_page, "paired.html"), (source, "bridge.study.html"), (preview, "bridge.html"),
                      (Path(window["html"]), "operating.study.html"), (Path(extra["html"]), "pins.study.html"), (Path(first["html"]), "review.study.html"), (inputs, "rails.json"),
                      (Path(checklist["html"]), "checklist.html"), (Path(thresholds["html"]), "thresholds.html"),
                      (Path(corner["html"]), "corners.study.html"),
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
