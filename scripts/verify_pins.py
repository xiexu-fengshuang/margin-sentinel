"""Verify independent terminal constraints on an optional, pinned EDA-Pager import."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.eda import EdaClient, EdaError, prepare_workdir
from margin_sentinel.pipeline import scan_project
from margin_sentinel.recheck import restore_components, verified_review
from margin_sentinel.rules import evaluate, summarize
from margin_sentinel.schematic import locate
from margin_sentinel.study import scenario
from scripts.import_pager import DEFAULT_ARCHIVE, SHA256, import_pager, workspace


def check_reference(data: dict) -> dict:
    """Compare on the same export. Return aggregate counts only."""
    cfg = dict(data["config"])
    del cfg["pin_limits"]
    components = restore_components(data["snapshot"])
    local, settings = scenario(components, cfg, {}, {}, None)
    before = evaluate(local, settings)
    after = data["original"]["runs"][0]["findings"]
    extra = [f for f in after if f["rule"] == "pin_voltage"]
    if [f for f in after if f["rule"] != "pin_voltage"] != before or len(before) != 95:
        raise ValueError("unexpected regression in the 95 original checks")
    expected = {"VGS": 3.3, "VDS": 5, "VIN": 5, "VOUT_HI": -1.7, "VOUT_LO": -3.3, "CE_HI": 0, "CE_LO": -5}
    if len(extra) != len(expected):
        raise ValueError("unexpected pin check count")
    for f in extra:
        key = f["id"].partition(":")[0].removeprefix("pin.")
        ref = "Q1" if key in {"VGS", "VDS"} else "U2"
        if (f["designator"] != ref or f["severity"] != "pass" or key not in expected
                or not math.isclose(f["inputs"]["signed_v"], expected.pop(key), abs_tol=1e-12)):
            raise ValueError(f"verify the configured pin voltage for {ref} {key}")
    return {"original_unchanged": len(before), "extra": summarize(extra)["by_severity"],
            "combined": summarize(after)["by_severity"]}


def verify(archive: Path, root: Path) -> dict:
    client = EdaClient()
    with workspace(root, "margin-pins-", client) as staging:
        project = import_pager(archive, staging / "EDA-Pager.eprj3", staging, client)
        cfg = json.loads((ROOT / "configs/eda-pager.json").read_text(encoding="utf-8"))
        cfg["pin_limits"] = json.loads((ROOT / "examples/pins/config.json").read_text(encoding="utf-8"))["pin_limits"]
        config = staging / "pin-review.json"
        config.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        result = scan_project(project, config, staging, schematic=True, work_root=staging, report_name="source")
        if result["report"]["warnings"]:
            raise ValueError("unexpected EDA export or scan warnings")
        report = Path(result["study"]["json"])
        data, _ = verified_review(report)
        counts = check_reference(data)
        copy, _ = prepare_workdir(project, staging)
        sid = client.open_project(copy)
        try:
            for ref in cfg["pin_limits"]:
                if not locate(report, ref, sid)["live"]:
                    raise EdaError(f"cannot verify native selection for {ref}")
        finally:
            error = client.close_session(sid)
            if error:
                raise EdaError(error)
        return {"case": "EDA-Pager", "archive_sha256": SHA256, "eda": result["report"]["eda"]["version"],
                "assumptions": "configs/eda-pager.json", "limits": "examples/pins/config.json",
                **counts, "live_selections": len(cfg["pin_limits"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--work-root", type=Path, required=True, help="existing EDA projects root")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.archive, args.work_root), indent=2))
    except (OSError, ValueError, EdaError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
