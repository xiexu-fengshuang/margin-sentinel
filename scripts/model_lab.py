"""Build or verify the self-contained Chinese local-model evidence explorer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.review import digest
from margin_sentinel.ui import page_template
from margin_sentinel.supply import FIELD, candidates, request_text
from scripts.benchmark_supply import CASE, prepare, read, verify, verify_paired, verify_retry

OUTPUT = ROOT / "demo/model-lab.html"
SOURCES = ROOT / "docs/local-runs"
NAMES = {"qwen": "Qwen", "ibm": "Granite", "lfm": "LFM", "smol": "SmolLM"}
LABELS = {"qwen": "Qwen2.5 1.5B", "ibm": "IBM Granite 4.0 1B",
          "lfm": "LiquidAI LFM2.5 1.2B", "smol": "SmolLM2 1.7B"}
MARKER = "__MODEL_LAB_JSON__"


def result_rows(metrics):
    if metrics["wrong_applied"]:
        raise ValueError("wrong rating in published experiment")
    return {r["part"]: r for r in metrics["rows"]}


def data_for_lab(work: Path):
    expected = read(CASE / "expected.json")
    if read(CASE / "config.json")["rails"] != {"SUPPLY": 5}:
        raise ValueError("model lab assumes a 5 V synthetic supply")
    specs = read(CASE / "models.json")
    requests = prepare(work / "initial")
    samples = {}
    for req in requests:
        part = req["part"]
        text = request_text(req)
        ref = expected[part]
        options = candidates(text)
        eligible = [row for row in options if not row["issue"]]
        rules = eligible[0] if len(eligible) == 1 else None
        samples[part] = {
            "part": part, "name": ref["part"], "hash": req["text_sha256"], "lines": text.splitlines(),
            "options": options, "expected": ref[FIELD], "line": ref["line"],
            "rules": rules["value"] if rules else None, "rulesLine": rules["line"] if rules else None,
            "models": {},
        }
    models = {}
    for key, name in NAMES.items():
        trace = read(SOURCES / (key + ".json"))
        dual = read(SOURCES / "paired" / (key + ".json"))
        repeat = read(SOURCES / "retry" / (key + ".json"))
        metrics = verify(work / key, requests, key, trace)
        paired = verify_paired(work / (key + "-paired"), requests, key, dual)
        retry = verify_retry(work / (key + "-retry"), requests, key, repeat)
        original, checked, retried = map(result_rows, (metrics, paired, retry))
        # Only display the independent retry trace's votes. An earlier full-pair
        # run for the same part may have had completely different answers.
        request_parts = {req["id"]: req["part"] for req in requests}
        for row in repeat["records"]:
            details = retried[request_parts[row["id"]]]
            details["votes"] = [
                {"line": pair["line"], "pair": "".join(
                    pair[order]["answer"]["choice"] if pair[order]["answer"] is not None else "?"
                    for order in ("first", "second"))}
                for pair in row.get("pairs", [])
            ]
            details["calls"] = 1 + len(details["votes"]) * 2
        if sum(item["calls"] for item in retried.values()) != retry["calls"]:
            raise ValueError("retry call count differs from verified trace")
        calls = len(original) * 3 + 2 * paired["lines"]
        models[key] = {
            "short": name, "label": LABELS[key], "file": specs[key]["filename"],
            "sha": specs[key]["sha256"], "engine": dual["engine"], "calls": calls,
            "baseline": {k: v for k, v in metrics.items() if k != "rows"},
            "paired": {k: v for k, v in paired.items() if k != "rows"},
            "retry": {k: v for k, v in retry.items() if k != "rows"},
            "retryTrace": digest(repeat),
            "trace": digest(trace), "pairs": digest(dual),
        }
        for part, sample in samples.items():
            sample["models"][key] = {"original": original[part], "paired": checked[part], "retry": retried[part]}
    return {"models": models, "samples": list(samples.values())}


def render(data):
    template = page_template(Path(__file__).with_suffix(".html"))
    if template.count(MARKER) != 1:
        raise ValueError("expected exactly one data slot")
    safe = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return template.replace(MARKER, safe.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026"))


def check_page(*, write=False):
    with TemporaryDirectory(prefix="model-lab-") as tmp:
        data = data_for_lab(Path(tmp))
    page = render(data)
    if write:
        OUTPUT.write_text(page, encoding="utf-8", newline="\n")
    elif page != OUTPUT.read_text(encoding="utf-8"):
        raise ValueError("published page differs from traces, run scripts/model_lab.py --write and review")
    calls = sum(m["calls"] for m in data["models"].values())
    return {"samples": len(data["samples"]), "models": len(data["models"]), "calls": calls,
            "applied": sum(m["paired"]["applied"] for m in data["models"].values()),
            "positive_other": sum(m["paired"]["positive_other"] for m in data["models"].values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="replace the published page after replay")
    args = parser.parse_args()
    print("OK: local inference replay", check_page(write=args.write))


if __name__ == "__main__":
    main()
