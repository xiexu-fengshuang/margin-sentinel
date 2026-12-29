"""Validate the IP5306 run offline or request one fresh, public excerpt via Codex CLI."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.codex_cli import SCHEMA, prompt_for
from margin_sentinel.pipeline import scan_netlist

SAVED = ROOT / "docs/codex-run.json"
PART = "C181692"
SAMPLE = ROOT / "examples/study"
TEXT = ROOT / f"fixtures/datasheets/{PART}.txt"
OUTPUT = ROOT / "demo/out/codex-check.json"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def outcome(llm, study):
    require(not llm["errors"] and len(llm["extractions"]) == 1, "expected one successful extraction")
    row = llm["extractions"][0]
    require(row["part"] == PART and row["designator"] == "U1" and row["applied"] == ["voltage"]
            and not row["rejected"] and row["values"] == dict(voltage_max_v=6, power_w=None, current_rating_a=None)
            and row["text_sha256"] == digest(TEXT.read_text(encoding="utf-8"))
            and row["source_lines"] == {"voltage_max_v": 10}
            and row["matches"]["voltage_max_v"]["section_line"] == 8, "expected VIN 6 V on line 10")
    summary = {mode: study[mode]["by_severity"] for mode in ("original", "candidate")}
    require(summary["original"] == {"violation": 2, "critical": 1, "pass": 6, "unknown": 0}
            and summary["candidate"] == {"violation": 0, "critical": 0, "pass": 9, "unknown": 0}, "study result changed")
    return summary


def record(llm, study, timestamp):
    require(llm["protocol"] == "codex_cli" and llm["mode"] == "codex" and llm["vendor"] == "openai",
            "expected Codex CLI transport")
    model = llm["model"]
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", model) and model != "codex-default",
            "name the Codex model explicitly")
    summary = outcome(llm, study)
    row = llm["extractions"][0]
    require(row["source"] == "llm-codex", "expected a Codex response")
    return {
        "transport": "codex_cli", "requested_model": model, "recorded_utc": timestamp,
        "part": PART, "text_sha256": row["text_sha256"],
        "prompt_sha256": digest(prompt_for(PART, TEXT.read_text(encoding="utf-8"))),
        "schema_sha256": digest(json.dumps(SCHEMA)),
        "accepted": {k: row[k] for k in ("values", "source_lines", "source_section", "limit_class")},
        "result": summary,
    }


def review(out, **kwargs):
    return scan_netlist(SAMPLE / "bus.enet", config_path=SAMPLE / "config.json",
                        study_path=SAMPLE / "plan.json", out_dir=out, **kwargs)


def verify(saved, out):
    text = TEXT.read_text(encoding="utf-8")
    require(saved["transport"] == "codex_cli" and saved["part"] == PART
            and saved["text_sha256"] == digest(text) and saved["prompt_sha256"] == digest(prompt_for(PART, text))
            and saved["schema_sha256"] == digest(json.dumps(SCHEMA)), "source, prompt or schema mismatch")
    unassisted = review(out / "baseline", llm_mode="none")
    require(unassisted["study"]["candidate"]["by_severity"]["unknown"] == 1, "missing limit not reproduced")
    item = saved["accepted"]
    response = {**item["values"], "text_sha256": saved["text_sha256"],
                "source_section": item["source_section"], "limit_class": item["limit_class"]}
    bundle = out / "bound.json"
    bundle.write_text(json.dumps({"datasheet:" + PART: response}), encoding="utf-8")
    replay = review(out / "replay", llm_mode="host", llm_responses=bundle)
    row = replay["report"]["llm"]
    require(outcome(row, replay["study"]) == saved["result"] and
            row["extractions"][0]["source_lines"] == item["source_lines"], "saved result mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="send the public example to Codex CLI")
    parser.add_argument("--model", help="model for --live; defaults to the one in the saved example")
    args = parser.parse_args()
    if args.model and not args.live:
        parser.error("--model requires --live")
    saved = json.loads(SAVED.read_text(encoding="utf-8"))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        if args.live:
            run = review(root / "live", llm_mode="codex", llm_model=args.model or saved["requested_model"])
            llm = run["report"]["llm"]
            if llm["errors"]:
                raise ValueError(llm["errors"][0]["error"])
            saved = record(llm, run["study"], datetime.now(timezone.utc).isoformat(timespec="seconds"))
        verify(saved, root)
    if args.live:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("OK", "live Codex CLI" if args.live else "offline replay", saved["requested_model"],
          "VIN 6 V / L10 | original 2 violations | candidate 1 unknown -> 9 passed")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        sys.exit(f"Verification failed: {exc}")
