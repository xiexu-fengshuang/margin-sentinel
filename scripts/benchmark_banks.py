"""Check capacitor groups from local EDA exports against independent full rechecks."""
from __future__ import annotations

import argparse
from base64 import b64encode
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.banks import screen
from margin_sentinel.eda import EdaClient, prepare_workdir
from margin_sentinel.workbench import Review
from scripts.benchmark_boards import materialize, SAMPLES, VIEWER_REVISION
from scripts.import_pager import SHA256, import_pager, workspace


def assess(net, bom, pages):
    files = {k: b64encode(p.read_bytes()).decode("ascii") for k, p in (("netlist", net), ("bom", bom))}
    review = Review.load(files)
    report = json.loads(review.base.raw)
    if review.source["warnings"] or report["original"]["summary"]["by_severity"]["unknown"] != len(review.base.view["checks"]):
        raise ValueError("unexpected board baseline")
    data = review.base.view["banks"]
    earlier = screen(report, drafts=review.source["drafts"], use_pins=False,
                     disputed={x["net"] for x in review.source["disputes"]})
    active = [g for g in data["groups"] if g["voltage_v"] is not None]
    for key, field in (("voltage_v", "nominal"), ("high_v", "high")):
        changes = {g["net"]: {"volts": g[key], "note": "conditional test"} for g in active}
        after = review.apply(changes)
        full = {row["id"]: row for row in after.current.view["checks"]}
        for g in active:
            for row in g["rows"]:
                check = full[row["id"]]
                if check["severity"] != row[field] or check["designator"] != row["ref"]:
                    raise ValueError("conditional bank result differs from full recheck")
    def project(g):
        return {"net": g["net"], "v": g["voltage_v"], "high_v": g["high_v"],
                "critical_v": g["critical_v"], "count": len(g["rows"]),
                "pin_count": len(g["pins"]), "source": g["source"],
                "changed": [{"ref": r["ref"], "rating_v": r["limit_v"], "nominal": r["nominal"],
                             "high": r["high"]} for r in g["rows"] if r["high"] != r["nominal"]]}
    return {"pages": pages, "checks": len(review.base.view["checks"]), "groups": len(data["groups"]),
            "eligible": data["total"], "before": earlier["screened"], "after": data["screened"],
            "changed": data["changed"], "active": [project(g) for g in active]}


def run(name, args, client, tmp):
    design = (import_pager(args.archive, tmp/"EDA-Pager.eprj3", tmp, client)
              if name == "EDA-Pager" else materialize(args.viewer, name, tmp))
    copy, exports = prepare_workdir(design, tmp)
    result = client.export_project(copy, exports, board=SAMPLES[name][0])
    if result.warnings or not result.pages or any(p.get("skipped") or not p.get("bom", {}).get("saved")
                                                  for p in result.pages):
        raise ValueError("incomplete board export")
    (net, bom), = {(Path(p["netlist"]["file"]), Path(p["bom"]["file"])) for p in result.pages}
    return assess(net, bom, len(result.pages))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--viewer", type=Path, default=ROOT/"real-cases/downloads/easyeda-viewer")
    parser.add_argument("--archive", type=Path, default=ROOT/"real-cases/downloads/eda-pager.zip")
    parser.add_argument("--output", type=Path, default=ROOT/"demo/out/bank-review.json")
    args = parser.parse_args()
    client = EdaClient()
    data = {"eda": client.version(), "viewer_commit": VIEWER_REVISION,
            "pager_archive_sha256": SHA256, "rise_pct": 5, "cases": {}}
    for name in SAMPLES:
        with workspace(args.work_root, "margin-banks-", client) as tmp:
            result = data["cases"][name] = run(name, args, client, tmp)
            print(name, result["before"], result["after"], result["changed"], flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")
    published = ROOT/"docs/bank-review.json"
    if published.exists() and data != json.loads(published.read_bytes()):
        raise ValueError("capacitor group evidence changed, inspect the local output")
    print("OK four capacitor group reviews and all nominal / upper comparisons")


if __name__ == "__main__":
    main()
