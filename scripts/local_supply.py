"""Answer MarginSentinel host requests with a local GGUF model, offline."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import http.client
import json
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
from margin_sentinel.supply import bind_choice, candidates, focused_query, queries, request_text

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


def infer(send, query: tuple) -> dict:
    body = body_for(query)
    start = time.perf_counter()
    result = send("POST", "/v1/chat/completions", body)
    message = result["choices"][0]
    value = json.loads(message["message"]["content"])
    if message["finish_reason"] != "stop" or not isinstance(value, dict) or set(value) != {query[1]}:
        raise ValueError("missing or truncated model response")
    return {"request_sha256": digest(body), "answer": value,
            "ms": round((time.perf_counter() - start) * 1000), "usage": result["usage"]}


def run(server: Path, model: Path, requests: list, *, compare=False) -> tuple[dict, dict]:
    answers, records = {}, []
    if not requests:
        raise ValueError("no datasheet requests")
    model_hash = file_hash(model)
    with serve(server, model) as (send, build):
        for req in requests:
            text = request_text(req)
            if req["id"] in answers:
                raise ValueError("duplicate request id")
            options = candidates(text)
            prompt, labels = focused_query(options)
            row = {"id": req["id"], "text_sha256": req["text_sha256"]}
            if compare:
                for mode, query in queries(text, options).items():
                    row[mode] = infer(send, query)
            row["focused"] = infer(send, prompt)
            label = row["focused"]["answer"]["choice"]
            choice = "NONE" if label == "NONE" else labels[label]
            answers[req["id"]], row["decision"] = bind_choice(req, choice)
            records.append(row)
    return answers, {"version": __version__, "model": model.name, "sha256": model_hash,
                     "engine": build, "options": OPTIONS, "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True, help="trusted local llama-server executable")
    parser.add_argument("--model", type=Path, required=True, help="trusted local GGUF weights")
    parser.add_argument("--requests", type=Path, required=True, help="scan --llm host --llm-requests-out file")
    parser.add_argument("--out", type=Path, required=True, help="new directory for answers and trace")
    args = parser.parse_args()
    try:
        if args.out.exists():
            raise ValueError("choose a new output directory")
        payload = json.loads(args.requests.read_text(encoding="utf-8-sig"))
        requests = [r for r in payload["requests"] if r.get("type") == "datasheet_extraction"]
        answers, trace = run(args.server, args.model, requests)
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
