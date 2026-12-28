"""Open public board copies in JLCEDA and compare the local UI with fresh CLI scans.

All exports, snapshots and downloads live in the editor's temporary workspace.
Only totals and software versions are written to the requested output file.
"""
from __future__ import annotations

import argparse
from base64 import b64encode
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess
import sys
import threading
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__
from margin_sentinel.config import DEFAULT_CONFIG
from margin_sentinel.eda import EdaClient, prepare_workdir
from margin_sentinel.netlist import read_netlist
from margin_sentinel.rail_drafts import infer_rails
from margin_sentinel.recheck import read_review
from margin_sentinel.workbench import Review, encode, sha
from margin_sentinel.workbench_server import WorkbenchServer
from scripts.benchmark_boards import SAMPLES, VIEWER_REVISION, cache_hash, materialize
from scripts.import_pager import SHA256, import_pager, workspace


def reference(design: Path, bom: Path, values: dict, root: Path, name: str) -> dict:
    """Rescan from export, without using the workbench snapshot or its replay."""
    config = root / f"reference-{name}.json"
    config.write_bytes(encode({"rails": values, "rail_name_patterns": []}))
    cmd = [sys.executable, "-m", "margin_sentinel.cli", "scan", "--netlist", str(design),
           "--bom", str(bom), "--review", "--config", str(config), "--out", str(root / name)]
    result = json.loads(subprocess.check_output(cmd, cwd=ROOT))
    if result["warnings"]:
        raise ValueError("unexpected CLI warning")
    return read_review(Path(result["study"]["json"]))["original"]


def visible(document: dict) -> list:
    keys = ("designator", "rule_label", "severity_label", "measured", "limit", "ratio_text")
    return [[f[k] for k in keys] for f in document["envelope"]]


def verify(design: Path, bom: Path, example: dict, tmp: Path) -> dict:
    inputs = {"netlist": design.read_bytes(), "bom": bom.read_bytes()}
    initial = reference(design, bom, {}, tmp, "before")
    changed = reference(design, bom, example, tmp, "after")
    with WorkbenchServer() as server:
        thread = threading.Thread(target=server.run, args=(180,), daemon=True)
        thread.start()
        net, volts = next(iter(example.items()))
        options = {"url": server.url, "netlist": str(design), "bom": str(bom),
                   "net": net, "volts": volts, "output": str(tmp / "review.zip"),
                   "expected": {"before": visible(initial), "after": visible(changed)}}
        try:
            dom = json.loads(subprocess.check_output(
                ["node", str(ROOT / "scripts/benchmark_workbench.cjs")],
                input=encode(options), cwd=ROOT, timeout=180))
        finally:
            with server.lock:
                server.session.closed = True
            thread.join(5)
    with ZipFile(tmp / "review.zip") as z:
        for row in z.read("SHA256SUMS.txt").decode().splitlines():
            expected, name = row.split("  ", 1)
            if sha(z.read(name)) != expected:
                raise ValueError("download checksum mismatch")
        evidence = json.loads(z.read("evidence.json"))
        if evidence["source"]["sha256"] != {k: sha(v) for k, v in inputs.items()}:
            raise ValueError("download belongs to a different export")
        baseline = json.loads(z.read("base.study.json"))
        output = json.loads(z.read("updated.study.json"))
        edits = json.loads(z.read("inputs.json"))
        if edits != {"review_sha256": baseline["review_sha256"], "rails": example}:
            raise ValueError("unexpected voltage edit")
        if baseline["original"] != initial or output["original"] != changed:
            raise ValueError("download differs from fresh scan")
        for name in ("base.study.json", "inputs.json"):
            (tmp / name).write_bytes(z.read(name))
    replay = json.loads(subprocess.check_output(
        [sys.executable, "-m", "margin_sentinel.cli", "recheck", "--report", str(tmp / "base.study.json"),
         "--inputs", str(tmp / "inputs.json"), "--out", str(tmp / "replay")], cwd=ROOT))
    if read_review(Path(replay["study"]["json"])) != output:
        raise ValueError("download not reproducible")
    # Independent what-if test, never offered as batch acceptance in the product.
    review = Review.load({k: b64encode(v).decode() for k, v in inputs.items()})
    basic = infer_rails(read_netlist(design), DEFAULT_CONFIG)
    fields = ("resolved", "new_violations", "new_unknown")

    def trial(drafts, group):
        proposals = {k: v["voltage_v"] for k, v in drafts.items() if k in review.nets}
        candidate = review.apply({k: {"volts": v, "note": "unconfirmed hypothesis"} for k, v in proposals.items()})
        guess = reference(design, bom, proposals, tmp, group)
        if json.loads(candidate.current.raw)["original"] != guess:
            raise ValueError("draft scenario differs from fresh scan")
        return {"proposed": len(proposals), "after": guess["summary"]["by_severity"],
                **{k: candidate.current.view[k] for k in fields}}

    return {
        "components": review.source["components"], "nets": len(review.nets),
        "checks": initial["summary"]["total"], "before": initial["summary"]["by_severity"],
        "example": {"after": changed["summary"]["by_severity"],
                    **{k: output["recheck"][k] for k in fields}},
        "browser": dom, "download_replayed": True,
        "basic_trial": {**trial(basic["rails"], "basic"), "disputed": len(basic["conflicts"])},
        "draft_trial": {**trial(review.source["drafts"], "extended"),
                        "disputed": len(review.source["disputes"]),
                        "outside_bounds": len(review.base.view["draft_warnings"])},
    }


def run_one(name: str, args, tmp: Path, client: EdaClient) -> dict:
    project = (import_pager(args.pager_archive, tmp / "EDA-Pager.eprj3", tmp, client)
               if name == "EDA-Pager" else materialize(args.viewer, name, tmp))
    board, example = SAMPLES[name]
    copy, exports = prepare_workdir(project, tmp)
    result = client.export_project(copy, exports, board=board)
    if result.warnings or not result.pages:
        raise ValueError("expected a successful board export")
    # JLCEDA includes the same board-wide file pair on every page.
    pairs = set()
    for page in result.pages:
        if page.get("skipped") or not (page.get("bom") or {}).get("saved"):
            raise ValueError("incomplete netlist or BOM export")
        pairs.add((Path(page["netlist"]["file"]), Path(page["bom"]["file"])))
    if len(pairs) != 1:
        raise ValueError("expected a single board-wide netlist and BOM")
    design, bom = pairs.pop()
    print(f"  {len(result.pages)} pages. Comparing all browser rows...", flush=True)
    return {"pages": len(result.pages), **verify(design, bom, example, tmp)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work-root", type=Path, required=True)
    p.add_argument("--viewer", type=Path, default=ROOT / "real-cases/downloads/easyeda-viewer")
    p.add_argument("--pager-archive", type=Path, default=ROOT / "real-cases/downloads/eda-pager.zip")
    p.add_argument("--case", choices=SAMPLES, action="append")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    names = args.case or list(SAMPLES)
    if len(names) != len(set(names)):
        p.error("repeated board")
    client = EdaClient()
    data = {"version": __version__, "platform": platform.system(), "python": platform.python_version(),
            "eda": client.version(), "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "viewer_commit": VIEWER_REVISION, "cache_sha256": cache_hash(), "cases": {}}
    if "EDA-Pager" in names:
        data["pager_archive_sha256"] = SHA256
    for name in names:
        print("Exporting", name, flush=True)
        with workspace(args.work_root, "margin-ui-", client) as tmp:
            data["cases"][name] = run_one(name, args, tmp, client)
        print(name, data["cases"][name], flush=True)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
