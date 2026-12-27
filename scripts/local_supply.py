"""Answer MarginSentinel host requests with a local GGUF model, offline."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__
from margin_sentinel.review import digest
from margin_sentinel.supply import bind_choice, candidates, focused_query, paired_decision, paired_queries, queries, request_text

OPTIONS = ["--offline", "--no-ui", "--reasoning", "off", "-c", "8192", "-np", "1", "-ngl", "auto"]


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


@contextmanager
def serve(server: Path, model: Path):
    """One local process. Never expose a remote endpoint or inherit model settings."""
    binary = server.resolve(strict=True)
    weights = model.resolve(strict=True)
    if not binary.is_file() or not weights.is_file() or weights.suffix.lower() != ".gguf":
        raise ValueError("specify an installed llama-server and one local .gguf file")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    token = secrets.token_hex(24)
    args = [str(binary), "-m", str(weights), "--alias", "review", "--host", "127.0.0.1",
            "--port", str(port), "--api-key", token, *OPTIONS]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("LLAMA_", "HF_", "MARGIN_"))
           and not k.upper().endswith(("_API_KEY", "_TOKEN", "_PROXY"))}
    hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    def send(method, route, body=None):
        # http.client does not use system proxies or follow redirects.
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        try:
            connection.request(method, route, json.dumps(body, ensure_ascii=False).encode() if body else None,
                               {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
            result = connection.getresponse()
            raw = result.read(2**20)
            if result.status == 503 and method == "GET":
                return None
            if result.status != 200:
                raise RuntimeError(f"local inference HTTP {result.status}")
            return json.loads(raw)
        finally:
            connection.close()

    version = subprocess.run([str(binary), "--version"], cwd=binary.parent, env=env, capture_output=True,
                             check=True, timeout=20, creationflags=hidden)
    build = (version.stdout + version.stderr).decode("utf-8", "replace").splitlines()
    label = next((s for s in build if s.startswith("version:")), "unknown")
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(args, cwd=binary.parent, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, creationflags=hidden)
        try:
            deadline = time.monotonic() + 150
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"llama-server exited with {proc.returncode}. Check its build and model.")
                try:
                    if send("GET", "/health"):
                        break
                except OSError:
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError("local inference startup timeout")
            yield send, label
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def body_for(query: tuple) -> dict:
    prompt, key, schema = query
    structure = {"type": "object", "properties": {key: schema},
                 "required": [key], "additionalProperties": False}
    return {"model": "review", "temperature": 0, "seed": 31, "max_tokens": 128,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object", "schema": structure}}


def validate_answer(value, query):
    _, key, rule = query
    if not isinstance(value, dict) or set(value) != {key}:
        return False
    if "enum" in rule:
        return value[key] in rule["enum"]
    num = value[key]
    return num is None or type(num) is int or (type(num) is float and math.isfinite(num))


def infer(send, query: tuple, *, capture_failure=False) -> dict:
    body = body_for(query)
    start = time.perf_counter()
    result = send("POST", "/v1/chat/completions", body)
    message = result["choices"][0]
    record = {"request_sha256": digest(body), "ms": round((time.perf_counter() - start) * 1000),
              "usage": result["usage"]}
    raw = message["message"]["content"]
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        value = None
    if message["finish_reason"] != "stop" or not validate_answer(value, query):
        if not capture_failure:
            raise ValueError("missing or truncated model response")
        return {**record, "answer": None, "finish": message["finish_reason"], "raw": raw}
    return {**record, "answer": value}


def classify_rows(request, ask):
    """One bounded, two-order pass. No retry loop or model-provided number."""
    votes, records = {}, []
    for line, pair in paired_queries(candidates(request_text(request))).items():
        first, second = (ask(f"line{line}_{i}", query) for i, query in enumerate(pair))
        records.append({"line": line, "first": first, "second": second})
        votes[line] = "".join(r["answer"]["choice"] if r["answer"] else "?" for r in (first, second))
    answer, reason, choice = paired_decision(request, votes)
    return answer, reason, choice, records


def run(server: Path, model: Path, requests: list, *, compare=False, paired=False,
        retry_abstention=False) -> tuple[dict, dict]:
    answers, records = {}, []
    if sum((paired, compare, retry_abstention)) > 1:
        raise ValueError("choose one local review strategy")
    if not requests:
        raise ValueError("no datasheet requests")
    model_hash = file_hash(model)
    with serve(server, model) as (send, build):
        for req in requests:
            text = request_text(req)
            if req["id"] in answers:
                raise ValueError("duplicate request id")
            options = candidates(text)
            row = {"id": req["id"], "text_sha256": req["text_sha256"]}
            def ask(_, query):
                return infer(send, query, capture_failure=True)

            if paired:
                answers[req["id"]], row["decision"], row["choice"], row["pairs"] = classify_rows(req, ask)
                records.append(row)
                continue
            prompt, labels = focused_query(options)
            if compare:
                for mode, query in queries(text, options).items():
                    row[mode] = infer(send, query)
            row["focused"] = infer(send, prompt)
            label = row["focused"]["answer"]["choice"]
            choice = "NONE" if label == "NONE" else labels[label]
            if retry_abstention and label == "NONE":
                row["initial_decision"] = "abstained"
                answers[req["id"]], row["decision"], row["choice"], row["pairs"] = classify_rows(req, ask)
            else:
                answers[req["id"]], row["decision"] = bind_choice(req, choice)
            records.append(row)
    return answers, {"version": __version__, "model": model.name, "sha256": model_hash,
                     "engine": build, "options": OPTIONS, "records": records,
                     **({"retry_abstention": True} if retry_abstention else {})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True, help="trusted local llama-server executable")
    parser.add_argument("--model", type=Path, required=True, help="trusted local GGUF weights")
    parser.add_argument("--requests", type=Path, required=True, help="scan --llm host --llm-requests-out file")
    parser.add_argument("--out", type=Path, required=True, help="new directory for answers and trace")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--paired", action="store_true", help="classify each rating row with both A/B orders")
    mode.add_argument("--retry-abstention", action="store_true",
                      help="after an explicit NONE only, classify each candidate once in both A/B orders")
    args = parser.parse_args()
    try:
        if args.out.exists():
            raise ValueError("choose a new output directory")
        payload = json.loads(args.requests.read_text(encoding="utf-8-sig"))
        requests = [r for r in payload["requests"] if r.get("type") == "datasheet_extraction"]
        answers, trace = run(args.server, args.model, requests, paired=args.paired,
                             retry_abstention=args.retry_abstention)
        args.out.mkdir(parents=True)
        for name, obj in (("answers", answers), ("trace", trace)):
            (args.out / (name + ".json")).write_text(
                json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        print("Completed", len(requests), "requests. Accepted", sum(
            r["decision"] == "accepted" for r in trace["records"]))
    except (RuntimeError, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
            subprocess.SubprocessError, http.client.HTTPException) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
