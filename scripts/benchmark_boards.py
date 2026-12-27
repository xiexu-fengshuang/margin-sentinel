"""Live, board-scale regression. Only the aggregate JSON leaves the temporary runs."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__
from margin_sentinel.eda import EdaClient, EdaError, prepare_workdir
from margin_sentinel.pipeline import scan_netlist, scan_project
from margin_sentinel.triage import triage
from margin_sentinel.review import digest
from margin_sentinel.recheck import read_review, recheck
from margin_sentinel.schematic import locate
from scripts.import_pager import SHA256, import_pager, workspace

VIEWER_REVISION = "6afb7258e8e46bd636240e8113a48a883f9488f8"
SAMPLES = {
    "RA6E2": ("地奇星RA6E2", {"USB_VBUS": 5.0}),
    "X86-PC": (None, {"+VCCCORE": 1.0}),
    "H610": (None, {"+VCCCORE": 1.0}),
    "EDA-Pager": (None, {"+5V": 5.2}),
}


# Freeze the earlier six-record catalogue for a paired measurement on the
# exact same netlist and BOM, without a second editor export.
EARLIER = {"C14663", "C17414", "C17606", "C181692", "C28319", "C4328"}
CACHE = ROOT / "data/part_ratings"


def cache_hash() -> str:
    return digest({p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(CACHE.glob("*.json"))})


def pair_coverage(sheet: dict) -> dict:
    """Verify the sparse result on every pair using only anonymous indices here.

    No electrical results are inferred. Only aggregate counts leave the work
    directory, without board net names or original check identifiers.
    """
    data = read_review(Path(sheet["json"]))
    plan = data["rail_plan"]
    index = {r["net"]: i for i, r in enumerate(data["rails"])}
    singles = [r["sole"] for r in data["rails"]]
    shared = {tuple(index[net] for net in row["nets"]): len(row["ids"])
              for row in plan["joint_checks"]}
    if sum(singles) != plan["one_missing"] or sum(shared.values()) != plan["two_missing"]:
        raise ValueError("inconsistent voltage input counts")
    # Small pinned benchmark only. The actual tool never iterates over all pairs.
    maximum = max(singles, default=0)
    tried = 0
    for i, first in enumerate(singles):
        for j in range(i + 1, len(singles)):
            maximum = max(maximum, first + singles[j] + shared.get((i, j), 0))
            tried += 1
    if maximum != plan["best"]["covered"]:
        raise ValueError("two-rail plan differs from exhaustive coverage")
    return {**{k: plan[k] for k in ("one_missing", "two_missing", "more_missing", "gain")},
            "ranked": plan["first_two"]["covered"], "best": maximum, "pairs_tested": tried}


def compare_ratings(staging: Path, config: Path | None, scan, review: dict) -> dict:
    catalogue = staging / "reference-cache"
    catalogue.mkdir()
    for part in sorted(EARLIER):
        shutil.copyfile(CACHE / (part + ".json"), catalogue / (part + ".json"))
    cfg = json.loads((config or ROOT / "configs/default.json").read_text(encoding="utf-8"))
    cfg["part_ratings_cache"] = {"dir": str(catalogue), "max_age_days": 365}
    path = staging / "earlier.json"
    path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    netlist, = staging.glob("*/exports/*_netlist.enet")
    bom, = netlist.parent.glob("*_bom.csv")
    prior = scan_netlist(netlist, bom=bom, config_path=path, out_dir=staging,
                         review=True, report_name="earlier")
    if prior["report"]["warnings"]:
        raise ValueError("unexpected warning during the reference scan")
    baseline = Path(prior["study"]["json"])
    old = read_review(baseline)
    old_items = {f["id"]: f for f in old["original"]["envelope"]}
    current = {f["id"]: f for f in review["original"]["envelope"]}
    if current.keys() != old_items.keys():
        raise ValueError("rating comparison changed the set of checks")
    replaced = {k for k, f in old_items.items() if f["unknown_reason"] == "overload_only"
                and current[k]["unknown_reason"] != "overload_only"}
    for key in replaced:
        if not current[key]["limit_source"].startswith("cache:"):
            raise ValueError("unverified rating source")
    old_sheet = triage(baseline, staging)
    new_sheet = triage(Path(scan["study"]["json"]), staging)
    return {
        "earlier_coverage": old_sheet["coverage"], "coverage": new_sheet["coverage"],
        "two_rail_plan": pair_coverage(new_sheet),
        "earlier_bounds": old_sheet["bound_summary"], "bounds": new_sheet["bound_summary"],
        "overload_before": sum(f["unknown_reason"] == "overload_only" for f in old_items.values()),
        "overload_replaced": len(replaced),
        "next_reason": dict(sorted(Counter(current[k]["unknown_reason"] or current[k]["severity"]
                                            for k in replaced).items())),
    }


def materialize(viewer: Path, name: str, staging: Path) -> Path:
    """Use only the checked-out design files, ignoring reference screenshots."""
    rel = f"samples/{name}-eprj3"
    source = viewer / rel
    if not source.is_dir():
        raise ValueError(f"missing pinned sample folder: {rel}")
    rev = subprocess.check_output(["git", "-C", str(viewer), "rev-parse", "HEAD"], text=True).strip()
    if rev != VIEWER_REVISION:
        raise ValueError(f"expected viewer revision {VIEWER_REVISION}")
    dirty = subprocess.check_output(
        ["git", "-C", str(viewer), "status", "--porcelain", "--untracked-files=all", "--", rel])
    if dirty:
        raise ValueError(f"modified sample: {rel}")
    metadata, = source.glob("*.eprj3")
    dest = staging / metadata.name
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns("*.png"))
    return dest


def sample_targets(index: dict) -> list[tuple[str, str | None]]:
    """Prefer one split unit and a second target on a distant page."""
    points = []
    split = []
    order = {key: i for i, key in enumerate(index["pages"])}
    for item in index["targets"].values():
        if "units" in item:
            split.extend(item["units"])
        else:
            points.append(item)
    first = min(split or points, key=lambda p: (order[p["page"]], p["ref"], p["primitive"]))
    last = max(points or split, key=lambda p: (order[p["page"]], p["ref"], p["primitive"]))
    return list(dict.fromkeys((p["ref"], p.get("unit")) for p in (first, last)))


def probe(project: Path, work_root: Path, report: Path, index: dict) -> int:
    client = EdaClient()
    copy, _ = prepare_workdir(project, work_root)
    sid = client.open_project(copy)
    try:
        targets = sample_targets(index)
        for ref, unit in targets:
            result = locate(report, ref, sid, unit=unit)
            if not result["live"]:
                raise EdaError("live selection was not verified")
    finally:
        error = client.close_session(sid)
        if error:
            raise EdaError(error)
    return len(targets)


def run_one(name: str, opts, staging: Path) -> dict:
    if name == "EDA-Pager":
        source = (import_pager(opts.pager_archive, staging / "EDA-Pager.eprj3", staging, EdaClient())
                  if opts.pager_archive else opts.pager)
        config = ROOT / "configs/eda-pager.json"
    else:
        source = materialize(opts.viewer, name, staging)
        config = None
    board, rails = SAMPLES[name]
    started = perf_counter()
    scan = scan_project(source, config, staging, board=board, schematic=True,
                        work_root=staging, report_name="source", keep_work=True)
    scan_time = perf_counter() - started
    report = Path(scan["study"]["json"])
    review = read_review(report)
    index = review["schematic"]
    summary = scan["report"]["summary"]
    counts = scan["study"]["schematic"]
    targets = len(scan["report"]["components"])
    if not targets or counts["targets"] != targets or counts["pages"] != counts["previews"]:
        raise ValueError(f"{name}: coverage regression {counts}, expected {targets} components")
    if scan["report"]["warnings"]:
        raise ValueError(f"{name}: warnings, inspect the local scan before publishing results")
    for point in index["targets"].values():
        for symbol in point.get("units", [point]):
            x, y, w, h = index["pages"][symbol["page"]]["viewBox"]
            if not (x <= symbol["x"] <= x+w and y <= -symbol["y"] <= y+h):
                raise ValueError(f"{name}: symbol outside its SVG canvas")
    comparison = compare_ratings(staging, config, scan, review)
    times = []
    reference = None
    for _ in range(3):
        started = perf_counter()
        output = recheck(report, staging, rails=rails)
        times.append(perf_counter() - started)
        checksum = output["study"]["review_sha256"]
        if reference is not None and reference != checksum:
            raise ValueError(f"{name}: inconsistent recheck output")
        reference = checksum
    comparison["after_input_bounds"] = triage(Path(output["study"]["json"]), staging)["bound_summary"]
    print(f"  {name}: {counts['pages']} pages, {counts['symbols']} symbols. Verifying selection...", flush=True)
    selected = probe(source, staging, report, index)
    trials = {}
    if opts.verify_trials:
        from scripts.trial_reference import verify_board

        print(f"  {name}: verifying pair trials against the forward rules...", flush=True)
        trials["browser_trials"] = verify_board(report, staging)
    if selected != 2:
        raise ValueError(f"{name}: could not verify two independent selections")
    def reasons(items):
        return dict(sorted(Counter(f["unknown_reason"] for f in items if f["severity"] == "unknown").items()))
    before_reasons = reasons(review["original"]["envelope"])
    after_reasons = reasons(read_review(Path(output["study"]["json"]))["original"]["envelope"])
    return {
        "case": name, "eda": scan["report"]["eda"]["version"], "components": targets, **counts,
        "split_components": sum("units" in t for t in index["targets"].values()),
        "ratings_comparison": comparison, **trials,
        "live_selections": selected, "checks": summary["total"], "before": summary["by_severity"],
        "before_reasons": before_reasons, "after_reasons": after_reasons,
        "test_inputs_v": rails, "after": output["summary"]["by_severity"],
        "resolved": output["recheck"]["resolved"], "new_unknown": output["recheck"]["new_unknown"],
        "new_violations": output["recheck"]["new_violations"],
        "scan_seconds": round(scan_time, 3), "median_recheck_seconds": round(median(times), 3),
        "identical_rechecks": len(times),
        "config_sha256": hashlib.sha256((config or ROOT/"configs/default.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-root", required=True, type=Path, help="existing EDA projects root")
    parser.add_argument("--viewer", type=Path, default=ROOT / "real-cases/downloads/easyeda-viewer")
    pager = parser.add_mutually_exclusive_group()
    pager.add_argument("--pager", type=Path, help="optional imported EDA-Pager.eprj3 directory")
    pager.add_argument("--pager-archive", type=Path, help="verify and import the pinned upstream ZIP")
    parser.add_argument("--case", choices=SAMPLES, action="append")
    parser.add_argument("--verify-trials", action="store_true",
                        help="compare every differential pair with the browser (Node and jsdom required)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.work_root.is_dir():
        parser.error("work root must already exist")
    has_pager = args.pager or args.pager_archive
    cases = args.case or [k for k in SAMPLES if k != "EDA-Pager" or has_pager]
    if len(set(cases)) != len(cases):
        parser.error("list each case only once")
    if "EDA-Pager" in cases and not has_pager:
        parser.error("--pager-archive or --pager is required for EDA-Pager")
    evidence = {
        "version": __version__, "platform": platform.system(), "python": platform.python_version(),
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "viewer_commit": VIEWER_REVISION, "cache_sha256": cache_hash(), "cases": [],
    }
    if args.pager_archive and "EDA-Pager" in cases:
        evidence["pager_archive_sha256"] = SHA256
    for name in cases:
        print("Scanning", name, flush=True)
        with workspace(args.work_root, "margin-bench-", EdaClient()) as tmp:
            result = run_one(name, args, tmp)
            evidence["cases"].append(result)
            print(json.dumps(result, ensure_ascii=False), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
