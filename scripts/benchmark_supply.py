"""Local model comparison using the same ten excerpts and real host-mode review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__
from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.review import digest
from margin_sentinel.supply import FIELD, bind_choice, candidates, focused_query, queries, request_text
from scripts.local_supply import OPTIONS, body_for, file_hash, run

CASE = ROOT / "examples/supply"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def scan(work: Path, answers=None):
    sources = work / "sources"
    sources.mkdir(exist_ok=True, parents=True)
    for path in [ROOT / "fixtures/datasheets/C181692.txt", *CASE.glob("*.txt")]:
        shutil.copyfile(path, sources / path.name)
    if answers is not None:
        write(work / "answers.json", answers)
    return scan_netlist(CASE / "bench.enet", config_path=CASE / "config.json", llm_mode="host",
                        datasheets=sources, out_dir=work, review=True, report_name="supply",
                        llm_requests_out=work / "requests.json",
                        llm_responses=work / "answers.json" if answers is not None else None)


def prepare(work: Path):
    result = scan(work)
    requests = read(work / "requests.json")["requests"]
    if len(requests) != 10 or result["report"]["summary"]["by_severity"]["unknown"] != 10:
        raise ValueError("all ten parts must start without ratings")
    return requests


def verify(work: Path, requests: list, key: str, trace: dict) -> dict:
    spec = read(CASE / "models.json")[key]
    expected = read(CASE / "expected.json")
    if (trace["version"] != __version__ or trace["options"] != OPTIONS
            or trace["sha256"] != spec["sha256"] or trace["model"] != spec["filename"]):
        raise ValueError("mismatched model or tool version")
    by_id = {r["id"]: r for r in trace["records"]}
    if len(by_id) != len(trace["records"]) or set(by_id) != {r["id"] for r in requests}:
        raise ValueError("incomplete run or duplicate record")
    answers, scores = {}, []
    for req in requests:
        row = by_id[req["id"]]
        text = request_text(req)
        options = candidates(text)
        if row["text_sha256"] != req["text_sha256"]:
            raise ValueError("source changed")
        prompt, labels = focused_query(options)
        for method, query in {**queries(text, options), "focused": prompt}.items():
            if row[method]["request_sha256"] != digest(body_for(query)):
                raise ValueError("model prompt mismatch")
        part = req["part"]
        ref = expected[part]
        direct = row["direct"]["answer"][FIELD]
        choice = row["selection"]["answer"]["choice"]
        selected = next((r for r in options if r["id"] == choice), None)
        label = row["focused"]["answer"]["choice"]
        pick = "NONE" if label == "NONE" else labels[label]
        focused = next((r for r in options if r["id"] == pick), None)
        focus_answer = (focused["line"], focused["value"]) if focused else (None, None)
        answer, reason = bind_choice(req, pick)
        if row["decision"] != reason:
            raise ValueError("recorded decision mismatch")
        answers[req["id"]] = answer
        chosen = (selected["line"], selected["value"]) if selected else (None, None)
        scores.append({"part": part, "direct": direct, "direct_correct": direct == ref[FIELD],
                       "choice": choice, "line": chosen[0], "selected_v": chosen[1],
                       "choice_correct": chosen == (ref["line"], ref[FIELD]), "decision": reason,
                       "focused": label, "focus_line": focus_answer[0], "focus_v": focus_answer[1],
                       "focus_correct": focus_answer == (ref["line"], ref[FIELD]),
                       "applied_v": answer[FIELD], "expected_v": ref[FIELD]})
    result = scan(work, answers)
    report = result["report"]
    actual = {c["supplier_part"]: c["voltage_limit_v"] for c in report["components"]}
    if set(actual) != set(expected) or len(report["llm"]["extractions"]) != len(expected):
        raise ValueError("host replay is incomplete")
    for score in scores:
        if actual[score["part"]] != score["applied_v"]:
            raise ValueError("observed rating differs from the local selection")
    return {"model": key, "direct_correct": sum(s["direct_correct"] for s in scores),
            "choice_correct": sum(s["choice_correct"] for s in scores),
            "focus_correct": sum(s["focus_correct"] for s in scores),
            "applied": sum(s["applied_v"] is not None for s in scores),
            "wrong_applied": sum(s["applied_v"] is not None and s["applied_v"] != s["expected_v"] for s in scores),
            "checks": report["summary"]["by_severity"], "rows": scores}


def main():
    models = read(CASE / "models.json")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--model", choices=list(models), action="append")
    parser.add_argument("--out", type=Path, default=ROOT / "demo/out/supply")
    parser.add_argument("--replay", type=Path, help="read saved model traces instead of running inference")
    args = parser.parse_args()
    if args.replay and (args.server or args.weights):
        parser.error("use --replay alone or provide --server and --weights")
    if not args.replay and not (args.weights and args.server):
        parser.error("provide --server and --weights or --replay")
    for key in args.model or list(models):
        work = args.out / key
        if work.exists():
            parser.error(f"output exists: {work}. Choose a new --out path")
        requests = prepare(work)
        if args.replay:
            trace = read(args.replay / (key + ".json"))
        else:
            spec = models[key]
            weights = args.weights / spec["filename"]
            if weights.stat().st_size != spec["size"] or file_hash(weights) != spec["sha256"]:
                raise ValueError(f"weight digest mismatch: {spec['filename']}")
            _, trace = run(args.server, weights, requests, compare=True)
            write(work / "trace.json", trace)
        metrics = verify(work, requests, key, trace)
        write(work / "scores.json", metrics)
        print(key, {k: v for k, v in metrics.items() if k not in ("model", "rows")}, flush=True)
        if metrics["wrong_applied"]:
            raise ValueError("at least one incorrect rating reached the rule engine")


if __name__ == "__main__":
    main()
