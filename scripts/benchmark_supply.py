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
from margin_sentinel.supply import (FIELD, bind_choice, candidates, focused_query, paired_decision,
                                    paired_queries, queries, request_text)
from scripts.local_supply import OPTIONS, body_for, file_hash, run, validate_answer

CASE = ROOT / "examples/supply"
EXCERPTS = ("C427602.txt", "C11337.txt", *(f"SYN-{letter}.txt" for letter in "ABCDEFG"))


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def scan(work: Path, answers=None):
    sources = work / "sources"
    sources.mkdir(exist_ok=True, parents=True)
    for path in [ROOT / "fixtures/datasheets/C181692.txt", *(CASE / f for f in EXCERPTS)]:
        if path.resolve() != path or not path.is_file():
            raise ValueError("expected a regular sample excerpt")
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


def records_by_id(requests: list, key: str, trace: dict) -> dict:
    spec = read(CASE / "models.json")[key]
    if (trace["version"] != __version__ or trace["options"] != OPTIONS
            or trace["sha256"] != spec["sha256"] or trace["model"] != spec["filename"]):
        raise ValueError("mismatched model or tool version")
    by_id = {r["id"]: r for r in trace["records"]}
    if len(by_id) != len(trace["records"]) or set(by_id) != {r["id"] for r in requests}:
        raise ValueError("incomplete run or duplicate record")
    return by_id


def verify(work: Path, requests: list, key: str, trace: dict) -> dict:
    expected = read(CASE / "expected.json")
    by_id = records_by_id(requests, key, trace)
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
            if not validate_answer(row[method]["answer"], query):
                raise ValueError("invalid recorded response")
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
                       "correct_line": focus_answer[0] == ref["line"],
                       "applied_v": answer[FIELD], "expected_v": ref[FIELD]})
    report = replay_scan(work, answers, expected, scores)
    result = summarize(key, scores, report)
    result.update(direct_correct=sum(s["direct_correct"] for s in scores),
                  choice_correct=sum(s["choice_correct"] for s in scores),
                  focus_correct=sum(s["focus_correct"] for s in scores))
    return result


def replay_scan(work, answers, expected, scores):
    result = scan(work, answers)
    report = result["report"]
    actual = {c["supplier_part"]: c["voltage_limit_v"] for c in report["components"]}
    if set(actual) != set(expected) or len(report["llm"]["extractions"]) != len(expected):
        raise ValueError("host replay is incomplete")
    findings = {f["supplier_part"]: f for f in report["findings"]}
    if len(report["findings"]) != len(expected) or set(findings) != set(expected):
        raise ValueError("expected one voltage check per test part")
    for score in scores:
        if actual[score["part"]] != score["applied_v"]:
            raise ValueError("observed rating differs from the local selection")
        finding = findings[score["part"]]
        score["check"] = {k: finding[k] for k in ("severity", "severity_label", "measured", "ratio_text")}
    return report


def summarize(key, scores, report):
    return {"model": key,
            "applied": sum(s["applied_v"] is not None for s in scores),
            "wrong_applied": sum(s["applied_v"] is not None and (
                s["applied_v"] != s["expected_v"] or not s["correct_line"]) for s in scores),
            "checks": report["summary"]["by_severity"], "rows": scores}


def read_vote(record: dict, query: tuple) -> str:
    if record["request_sha256"] != digest(body_for(query)):
        raise ValueError("paired prompt mismatch")
    if record["answer"] is None:
        if "finish" not in record or "raw" not in record:
            raise ValueError("missing failure record")
        return "?"
    if not validate_answer(record["answer"], query):
        raise ValueError("invalid paired response")
    return record["answer"]["choice"]


def verified_pair(row, req, options):
    questions = paired_queries(options)
    if row["text_sha256"] != req["text_sha256"]:
        raise ValueError("source changed")
    if list(questions) != [item["line"] for item in row["pairs"]]:
        raise ValueError("expected a complete ordered set of rating lines")
    votes = {}
    for pair in row["pairs"]:
        line = pair["line"]
        first, second = questions[line]
        votes[line] = read_vote(pair["first"], first) + read_vote(pair["second"], second)
    answer, reason, pick = paired_decision(req, votes)
    if row["decision"] != reason or row["choice"] != pick:
        raise ValueError("recorded paired decision mismatch")
    return answer, reason, pick, votes


def verify_paired(work: Path, requests: list, key: str, trace: dict) -> dict:
    """Score raw classifications and checked ratings independently, before and after binding."""
    by_id = records_by_id(requests, key, trace)
    expected = read(CASE / "expected.json")
    answers, scores = {}, []
    for req in requests:
        row = by_id[req["id"]]
        options = candidates(request_text(req))
        answer, reason, pick, votes = verified_pair(row, req, options)
        answers[req["id"]] = answer
        part = req["part"]
        ref = expected[part]
        chosen = next((r for r in options if r["id"] == pick), None)
        eligible = [r for r in options if not r["issue"]]
        baseline = eligible[0] if len(eligible) == 1 else None
        scores.append({"part": part, "decision": reason, "votes": [
            {"line": line, "pair": pair, "target": line == ref["line"]} for line, pair in votes.items()
        ], "line": chosen["line"] if chosen else None, "applied_v": answer[FIELD],
            "correct_line": chosen is not None and chosen["line"] == ref["line"],
            "expected_v": ref[FIELD], "rules_only_v": baseline["value"] if baseline else None})
    report = replay_scan(work, answers, expected, scores)
    metrics = summarize(key, scores, report)
    items = [v for row in scores for v in row["votes"]]
    metrics.update(lines=len(items),
                   positive_supply=sum(i["pair"] == "AB" and i["target"] for i in items),
                   positive_other=sum(i["pair"] == "AB" and not i["target"] for i in items),
                   negative=sum(i["pair"] == "BA" for i in items),
                   unstable=sum(i["pair"] in ("AA", "BB") for i in items),
                   incomplete=sum("?" in i["pair"] for i in items))
    return metrics


def verify_retry(work: Path, requests: list, key: str, trace: dict) -> dict:
    """Check the trigger independently and replay the selected line into the host."""
    if trace.get("retry_abstention") is not True:
        raise ValueError("expected a conditional retry trace")
    by_id = records_by_id(requests, key, trace)
    expected = read(CASE / "expected.json")
    answers, scores = {}, []
    calls, incomplete = 0, 0
    for req in requests:
        row = by_id[req["id"]]
        options = candidates(request_text(req))
        prompt, labels = focused_query(options)
        selected = row["focused"]
        if (row["text_sha256"] != req["text_sha256"]
                or selected["request_sha256"] != digest(body_for(prompt))
                or not validate_answer(selected["answer"], prompt)):
            raise ValueError("invalid focused result for conditional retry")
        label = selected["answer"]["choice"]
        calls += 1
        if label == "NONE":
            if row.get("initial_decision") != "abstained" or "pairs" not in row:
                raise ValueError("expected a recorded retry after NONE")
            answer, reason, pick, votes = verified_pair(row, req, options)
            calls += 2 * len(votes)
            incomplete += sum(pair.count("?") for pair in votes.values())
        else:
            if {"pairs", "choice", "initial_decision"} & row.keys():
                raise ValueError("unexpected retry after a concrete answer")
            pick = labels[label]
            answer, reason = bind_choice(req, pick)
            if row["decision"] != reason:
                raise ValueError("unexpected decision for a direct selection")
        answers[req["id"]] = answer
        target = expected[req["part"]]
        chosen = next((r for r in options if r["id"] == pick), None)
        line = chosen["line"] if chosen else None
        scores.append({"part": req["part"], "initial": label, "decision": reason, "line": line,
                       "correct_line": line == target["line"], "applied_v": answer[FIELD],
                       "expected_v": target[FIELD]})
    report = replay_scan(work, answers, expected, scores)
    return {**summarize(key, scores, report), "calls": calls, "incomplete": incomplete,
            "retried": sum(s["initial"] == "NONE" for s in scores)}


def main():
    models = read(CASE / "models.json")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--model", choices=list(models), action="append")
    parser.add_argument("--out", type=Path, default=ROOT / "demo/out/supply")
    parser.add_argument("--replay", type=Path, help="read saved model traces instead of running inference")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--paired", action="store_true", help="compare both A/B orders for each rating row")
    mode.add_argument("--retry-abstention", action="store_true", help="only run both A/B orders after NONE")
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
            _, trace = run(args.server, weights, requests, compare=not (args.paired or args.retry_abstention),
                           paired=args.paired, retry_abstention=args.retry_abstention)
            write(work / "trace.json", trace)
        verify_trace = verify_retry if args.retry_abstention else verify_paired if args.paired else verify
        metrics = verify_trace(work, requests, key, trace)
        write(work / "scores.json", metrics)
        print(key, {k: v for k, v in metrics.items() if k not in ("model", "rows")}, flush=True)
        if metrics["wrong_applied"]:
            raise ValueError("at least one incorrect rating reached the rule engine")


if __name__ == "__main__":
    main()
