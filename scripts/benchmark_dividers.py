"""Identify local examples from four pinned public designs, publishing only small projections."""
from __future__ import annotations

import argparse
from base64 import b64encode
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.dividers import screen
from margin_sentinel.eda import EdaClient, prepare_workdir
from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.recheck import verified_review
from margin_sentinel.workbench import Session
from scripts.divider_cases import FRACTION, LOADS, sweep
from scripts.benchmark_boards import materialize, SAMPLES, VIEWER_REVISION
from scripts.import_pager import SHA256, import_pager, workspace

# Each voltage below is a test assumption, independent of automatic rail matching.
PICKS = {"RA6E2": ("R2", "R5", "+5V", 5.0),
         "EDA-Pager": ("R4", "R3", "+3.9V", 3.9),
         "H610": ("PR18", "MR3", "+3V3_DUAL", 3.3),
         "X86-PC": ("R375", "R374", "+VCCPRIM_1P05V", 1.05)}


def project(name, report, pages):
    doc, _ = verified_review(report)
    rows = screen(report)
    if rows["warnings"]:
        raise ValueError("unexpected board warnings")
    hi, lo, supply, volts = PICKS[name]
    selected, = [r for r in rows["candidates"] if {a["ref"] for a in r["arms"]} == {hi, lo}]
    arms = {a["ref"]: a for a in selected["arms"]}
    if arms[hi]["net"] != supply or arms[lo]["net"] != "GND":
        raise ValueError("unexpected endpoints")
    for cap in selected["capacitors"]:
        entry, = [x for x in doc["snapshot"]["components"] if x["designator"] == cap]
        if set(entry["pins"].values()) != {supply, selected["net"]}:
            raise ValueError("unexpected capacitor location")
    return {"name": name, "pages": pages, "checks": doc["original"]["summary"]["total"],
            "candidates": len(rows["candidates"]),
            "passive": sum(r["scope"] == "passive" for r in rows["candidates"]),
            "input_v": volts, "divider": selected}


def check_workbench(board, net, bom):
    """Repeat the same trials through the local workbench on the original EDA export."""
    session = Session()
    files = {k: b64encode(p.read_bytes()).decode("ascii") for k, p in (("netlist", net), ("bom", bom))}
    session.request("scan", {"revision": session.revision, "files": files})
    initial = session.state(session.review, session.revision)
    if len(session.review.current.view["dividers"]) != board["candidates"]:
        raise ValueError("workbench candidate count differs")
    row = board["divider"]
    rails = {a["net"]: 0 if a["net"] == "GND" else board["input_v"] for a in row["arms"]}
    expected = sweep(board, LOADS)["trials"]
    minimum = FRACTION * expected[0]["mid_v"]
    for i, load in enumerate(LOADS):
        _, raw = session.request("divider", {"revision": session.revision, "net": row["net"], "rails": rails,
                                 "assume_high_z": True, "load_ohm": load, "min_v": minimum})
        result = json.loads(raw)["experiment"]
        rows = [{k: v for k, v in t.items() if k != "delta_from_mapped_v"} for t in result["trials"]]
        if rows != expected[:5] + expected[(i+1)*5:(i+2)*5]:
            raise ValueError("workbench replay differs from the CLI")
    if initial != session.state(session.review, session.revision):
        raise ValueError("workbench state changed after read-only trials")
    print("OK", board["name"], len(expected), "workbench points")


def export(name, tmp, client, viewer, archive):
    design = (import_pager(archive, tmp/"EDA-Pager.eprj3", tmp, client)
              if name == "EDA-Pager" else materialize(viewer, name, tmp))
    copy, exports = prepare_workdir(design, tmp)
    result = client.export_project(copy, exports, board=SAMPLES[name][0])
    if (result.warnings or not result.pages
            or any(p.get("skipped") or not p.get("bom", {}).get("saved") for p in result.pages)):
        raise ValueError("incomplete EDA export")
    (net, bom), = {(Path(p["netlist"]["file"]), Path(p["bom"]["file"])) for p in result.pages}
    run = scan_netlist(net, bom=bom, out_dir=tmp/"scan", review=True, llm_mode="none")
    board = project(name, Path(run["study"]["json"]), len(result.pages))
    check_workbench(board, net, bom)
    return board


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--viewer", type=Path, default=ROOT/"real-cases/downloads/easyeda-viewer")
    parser.add_argument("--archive", type=Path, default=ROOT/"real-cases/downloads/eda-pager.zip")
    parser.add_argument("--output", type=Path, default=ROOT/"demo/out/divider-boards.json")
    args = parser.parse_args()
    client = EdaClient()
    data = {"eda": client.version(), "viewer_commit": VIEWER_REVISION,
            "pager_archive_sha256": SHA256, "boards": []}
    for name in PICKS:
        with workspace(args.work_root, "margin-div-", client) as temp:
            data["boards"].append(export(name, temp, client, args.viewer, args.archive))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    if data != json.loads((ROOT/"docs/divider-boards.json").read_bytes()):
        raise ValueError("export differs from published board projections. Inspect the local JSON")
    print("OK 4 EDA exports and divider projections")


if __name__ == "__main__":
    main()
