"""Compare pinned local weights with the same MCP host, prompts and project.

Keep partial transcripts when a model cannot establish a supply rating. A failed
MCP contract, however, is a failed test and must never become a model score.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__
from margin_sentinel.review import digest
from margin_sentinel.ui import page_template
from scripts.agent_case import Review, SupplyNotVerified, dump, load, require
from scripts.local_supply import OPTIONS, body_for, classify_rows, file_hash, infer, serve
from scripts.mcp_client import session

SPECS = ROOT / "examples/supply/models.json"
ARCHIVE = ROOT / "docs/agent-runs"
PAGE = ROOT / "demo/agents.html"


class UnfinishedReply(ValueError):
    pass


class Trial(Review):
    retry_abstention = False

    def on_abstention(self, request):
        if not self.retry_abstention:
            return super().on_abstention(request)

        def vote(key, query):
            self.ask(key, query)
            return self.outputs[key]

        value, reason, _, _ = classify_rows(request, vote)
        if reason != "accepted":
            raise SupplyNotVerified(reason)
        return self.scan("retry", {request["id"]: value})

    def ask(self, key, query):
        record = (infer(self.send, query, capture_failure=True) if self.send
                  else self.archived["inference"][key])
        if record.get("answer") is None:
            require(record["request_sha256"] == digest(body_for(query)), "failed request mismatch")
            require("finish" in record and "raw" in record, "missing interrupted output")
            self.outputs[key] = record
            raise UnfinishedReply(key)
        # Share the answer schema and prompt verification with the single-model demo.
        return self.verify_answer(key, query, record)


def run_trial(key, work, *, server=None, models=None, archived=None, retry=False):
    spec = load(SPECS)[key]
    meta = {"version": __version__, "key": key, "model": spec["filename"],
            "sha256": spec["sha256"], "options": OPTIONS}
    if retry:
        meta["retry_abstention"] = True
    if archived is None:
        require(server and models, "expected --server and --models-dir")
        model = models / spec["filename"]
        require(model.stat().st_size == spec["size"] and file_hash(model) == spec["sha256"],
                f"weight file differs for {key}")
        runner = serve(server, model)
        meta["started_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    else:
        require(not server and not models, "cannot mix saved and live answers")
        require(all(archived.get(k) == v for k, v in meta.items()), f"metadata mismatch for {key}")
        runner = nullcontext((None, archived["engine"]))
        meta["started_utc"] = archived["started_utc"]

    with runner as (send, engine), session() as client:
        trial = Trial(client, work, send, archived)
        trial.retry_abstention = retry
        try:
            result = trial.run()
            status, reason = "complete", None
        except (SupplyNotVerified, UnfinishedReply) as exc:
            status = "no_rating" if isinstance(exc, SupplyNotVerified) else "no_reply"
            reason = str(exc)
            result = {"inference": trial.outputs, "events": trial.events}
        row = {**meta, "engine": engine, "status": status, "reason": reason, **result}
    if archived is not None:
        require(row == archived, f"tool replay changed for {key}")
    return row


def replay(folder, *, retry=False):
    rows = []
    for key in load(SPECS):
        with TemporaryDirectory(prefix="compare-agent-") as path:
            row = run_trial(key, Path(path), archived=load(folder / f"{key}.json"), retry=retry)
            rows.append(row)
    return rows


def capture(server, models, out, retry):
    out.mkdir(parents=True, exist_ok=True)
    for key in load(SPECS):
        dest = out / f"{key}.json"
        require(not dest.exists() and not dest.is_symlink(), f"choose a new output directory: {dest}")
    for key in load(SPECS):
        with TemporaryDirectory(prefix="compare-agent-", dir=out) as path:
            row = run_trial(key, Path(path), server=server, models=models, retry=retry)
        dump(out / f"{key}.json", row)
        print(key, row["status"], row["reason"], len(row["events"]), "calls",
              {k: v["answer"] for k, v in row["inference"].items()}, flush=True)
    return replay(out, retry=retry)


def summarize(rows):
    return {
        "sessions": len(rows),
        "complete": sum(r["status"] == "complete" for r in rows),
        "inferences": sum(len(r["inference"]) for r in rows),
        "mcp": sum(len(r["events"]) for r in rows),
        "corrected": sum(r.get("priority", {}).get("fallback", False) for r in rows),
        "priority": sum("priority" in r for r in rows),
        "retried": sum("line10_0" in r["inference"] for r in rows),
        "direct_applied": sum(bool(e["result"]["extractions"][0]["applied"])
                              for r in rows for e in r["events"] if e["key"] == "direct"),
    }


def compare():
    """Replay all tool calls. The ten-excerpt run is a separate measurement."""
    from scripts.benchmark_supply import prepare, verify_retry
    from scripts.model_lab import LABELS

    base = replay(ARCHIVE / "baseline")
    retry = replay(ARCHIVE / "retry", retry=True)
    combined = base + retry
    require(len({r["engine"] for r in combined}) == 1, "runner build changed")
    for step in ("direct", "focused", "priority"):
        requests = {r["inference"][step]["request_sha256"] for r in combined if step in r["inference"]}
        require(len(requests) == 1, f"different prompts for {step}")
    require(len({r["events"][0]["result"]["review_sha256"] for r in combined}) == 1,
            "sessions started from different reviews")
    with TemporaryDirectory(prefix="verify-conditional-") as path:
        work = Path(path)
        requests = prepare(work / "source")
        extra = {}
        for key in load(SPECS):
            trace = load(ROOT / "docs/local-runs/retry" / f"{key}.json")
            require(trace["engine"] == base[0]["engine"], "runner build changed")
            extra[key] = verify_retry(work / key, requests, key, trace)
    lines = (ROOT / "fixtures/datasheets/C181692.txt").read_text(encoding="utf-8").splitlines()
    stats = {"baseline": summarize(base), "retry": summarize(retry)}
    return {"baseline": base, "retry": retry, "summary": stats, "labels": LABELS,
            "source": {str(i): " ".join(lines[i-1].split()) for i in (10, 11, 23)}, "excerpts": extra}


def render(payload):
    template = page_template(Path(__file__).with_suffix(".html"))
    marker = "<!--PAYLOAD-->"
    require(template.count(marker) == 1, "expected one data slot")
    raw = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return template.replace(marker, raw.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e"))


def check_page(*, write=False):
    payload = compare()
    html = render(payload)
    if write:
        PAGE.write_text(html, encoding="utf-8", newline="\n")
    else:
        require(html == PAGE.read_text(encoding="utf-8"), "agents.html differs from the verified sessions")
    extra = payload["excerpts"].values()
    return {**payload["summary"], "excerpts": {
        field: sum(item[field] for item in extra)
        for field in ("calls", "retried", "applied", "wrong_applied", "incomplete")
    }}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--retry-abstention", action="store_true")
    parser.add_argument("--models-dir", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "demo/out/matrix")
    parser.add_argument("--write", action="store_true", help="refresh the published page from the archive")
    parser.add_argument("--replay", type=Path, help="verify a single local four-model run without inference")
    args = parser.parse_args()
    if bool(args.server) != bool(args.models_dir):
        parser.error("provide both --server and --models-dir for fresh inference")
    if args.server and args.replay or args.write and (args.server or args.replay):
        parser.error("choose one of live inference, --replay, or --write")
    if args.server:
        rows = capture(args.server, args.models_dir, args.out, args.retry_abstention)
    elif args.replay:
        rows = replay(args.replay, retry=args.retry_abstention)
    else:
        if args.retry_abstention:
            parser.error("--retry-abstention only applies to a fresh run or --replay")
        print("Verified both strategies", check_page(write=args.write))
        return
    print("Verified", summarize(rows))


if __name__ == "__main__":
    main()
