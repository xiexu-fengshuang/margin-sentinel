#!/usr/bin/env python3
"""Run one real vendor model against a real datasheet excerpt and save a record.

The record is intentionally reproducible: vendor, model, endpoint, datasheet
hash, prompt hash, command, latency, parsed values, evidence and a suggestion
rewrite are stored next to the JSON. API keys are read from environment
variables and are never written to disk or printed.

Usage:
    export ANTHROPIC_API_KEY='...'
    python3 scripts/verify_vendor.py \
        --vendor anthropic --model claude-sonnet-4-5
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__  # noqa: E402
from margin_sentinel.config import load_config  # noqa: E402
from margin_sentinel.llm import (  # noqa: E402
    EXTRACTION_PROMPT,
    VENDOR_REGISTRY,
    build_adapter,
    read_datasheet_text,
    scrub_secrets,
    vendor_names,
)
from margin_sentinel.normalize import parse_voltage  # noqa: E402

SAMPLE_FINDING = {
    "id": "power:demo-r1",
    "rule": "power",
    "rule_label": "功率裕量",
    "designator": "R1",
    "part": "TEST-R1",
    "value": "1kΩ",
    "parameter": "额定功率",
    "measured": "2.304 W",
    "limit": "100 mW",
    "ratio": 23.04,
    "severity": "violation",
    "basis": "估算功耗 2.304 W / 额定 100 mW = 2304.0%，阈值 80%",
}


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _safe(text: str) -> str:
    return "".join(char if char.isalnum() or char in "._-" else "_" for char in text)


def _relative(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path.resolve())


def _host(url: str) -> str:
    return urllib.parse.urlsplit(url).netloc.lower()


def _transport(spec_base_url: str, actual_base_url: str, kind: str) -> str:
    """Classify how the request reached the model.

    ``direct`` means the vendor's own endpoint; anything else is a relay or a
    self-hosted gateway, which a record must not present as a native-protocol
    verification of that vendor.
    """
    if kind == "local":
        return "local"
    return "direct" if _host(spec_base_url) == _host(actual_base_url) else "relay"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify one LLM vendor and write a run record")
    parser.add_argument("--vendor", required=True, choices=[*vendor_names(), "openai-responses"])
    parser.add_argument("--model", help="exact model name/version; defaults to the adapter default")
    parser.add_argument(
        "--model-vendor",
        help=(
            "company that trained the model, when it differs from the adapter vendor "
            "(for example a relay serving another vendor's model); only used as record metadata"
        ),
    )
    parser.add_argument("--datasheet", default="fixtures/datasheets/C181692.txt")
    parser.add_argument("--part", default="C181692")
    parser.add_argument("--expected-voltage", type=float, default=6.0)
    parser.add_argument("--tolerance", type=float, default=0.01)
    parser.add_argument("--out", default="docs/vendor-runs")
    parser.add_argument("--config", default="configs/default.json")
    parser.add_argument("--llm-base-url", help="override the vendor API base URL")
    parser.add_argument("--api-key-env", help="environment variable holding the API key")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--no-suggestion", action="store_true", help="skip the remediation rewrite call")
    args = parser.parse_args(argv)

    if args.vendor == "openai-responses" and not args.model:
        parser.error("--vendor openai-responses requires --model")

    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    cfg = load_config(config_path if config_path.exists() else None)
    llm_cfg = dict(cfg.get("llm") or {})
    adapter = build_adapter(
        args.vendor,
        llm_cfg,
        ROOT,
        model=args.model,
        base_url=args.llm_base_url,
        api_key_env=args.api_key_env,
        timeout_s=args.timeout,
    )

    key_env = getattr(adapter, "api_key_env", "")
    requires_key = getattr(adapter, "requires_key", True)
    if requires_key and (not key_env or not os.environ.get(key_env)):
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"environment variable {key_env or '<vendor>'} is not set; set it and re-run",
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    datasheet = Path(args.datasheet)
    if not datasheet.is_absolute():
        datasheet = ROOT / datasheet
    if not datasheet.is_file():
        print(f"datasheet not found: {datasheet}", file=sys.stderr)
        return 2

    text = read_datasheet_text(datasheet)
    request_id = f"datasheet:{args.part}"
    started = time.perf_counter()
    error = ""
    extraction = None
    suggestion = None
    try:
        extraction = adapter.extract_ratings(args.part, text, request_id)
        if not args.no_suggestion:
            suggestion = adapter.rewrite_suggestion(SAMPLE_FINDING)
    except Exception as exc:  # the record keeps the failure for later inspection
        error = scrub_secrets(f"{type(exc).__name__}: {exc}")
    latency_ms = round((time.perf_counter() - started) * 1000, 1)

    voltage = None
    raw_voltage = None
    if extraction is not None:
        raw_voltage = extraction.values.get("voltage_max_v")
        voltage = parse_voltage(raw_voltage)
    voltage_matches = voltage is not None and abs(voltage - args.expected_voltage) <= args.tolerance
    ok = not error and extraction is not None and voltage_matches

    spec = VENDOR_REGISTRY[adapter.vendor]
    transport = _transport(spec.base_url, adapter.base_url, spec.kind)
    model_vendor = args.model_vendor or (spec.label if transport in ("direct", "local") else None)
    if argv is None:
        command_parts = [Path(sys.executable).name, *sys.argv]
    else:
        command_parts = [Path(sys.executable).name, _relative(Path(__file__)), *argv]

    record = {
        "schema_version": "1.2",
        "project_version": __version__,
        "prompt_sha256": _sha256(EXTRACTION_PROMPT.format(part=args.part, text=text[:12000])),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ok": ok,
        "vendor": adapter.vendor,
        "vendor_label": spec.label,
        "protocol": adapter.protocol,
        "transport": transport,
        "model_vendor": model_vendor,
        "model": adapter.model,
        "endpoint": adapter.endpoint,
        "default_base_url": spec.base_url,
        "command": " ".join(command_parts),
        "datasheet": _relative(datasheet),
        "datasheet_sha256": _sha256(text),
        "part": args.part,
        "request_id": request_id,
        "latency_ms": latency_ms,
        "expected": {
            "voltage_max_v": args.expected_voltage,
            "tolerance_v": args.tolerance,
        },
        "checks": {
            "voltage_max_v_matches": voltage_matches,
            "has_evidence": bool(extraction and extraction.evidence),
        },
        "extraction": (
            None
            if extraction is None
            else {
                "values": extraction.values,
                "source_section": extraction.source_section,
                "limit_class": extraction.limit_class,
                "source": extraction.source,
                "evidence": extraction.evidence,
                "confidence": extraction.confidence,
                "raw": extraction.raw,
            }
        ),
        "suggestion": (
            None
            if suggestion is None
            else {"text": suggestion.evidence, "source": suggestion.source}
        ),
        "error": error or None,
        "notes": (
            "transport=direct means the vendor's own endpoint; relay means a different "
            "host answered, so the record proves the adapter and that gateway, not the "
            "vendor's native protocol. model_vendor is null unless it is known. "
            "Known key echo formats are scrubbed before writing (key=/key:, JSON key/token "
            "fields, Authorization, x-api-key, sk-/AIza patterns); Gemini's key query "
            "parameter is excluded from endpoint. Custom gateway error bodies may use "
            "other secret formats and should be checked before publishing."
        ),
    }

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"{args.vendor}-{_safe(adapter.model)}-{stamp}.json"
    out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "ok": ok,
                "record": _relative(out_path),
                "vendor": adapter.vendor,
                "protocol": adapter.protocol,
                "transport": transport,
                "model_vendor": model_vendor,
                "model": adapter.model,
                "voltage_max_v": voltage,
                "expected_voltage_max_v": args.expected_voltage,
                "latency_ms": latency_ms,
                "error": error or None,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
