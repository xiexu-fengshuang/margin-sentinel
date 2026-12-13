#!/usr/bin/env python3
"""Run the same datasheet sample against many vendors and rebuild the summary.

``scripts/verify_vendor.py`` verifies one vendor; this script drives it over a
matrix so every record uses the same sample, the same expectation and the same
command shape. It never handles keys itself: each run reads its key from the
environment variable named in the matrix.

Usage:
    python3 scripts/verify_matrix.py --dry-run          # show the plan and missing keys
    python3 scripts/verify_matrix.py                    # run everything with a key present
    python3 scripts/verify_matrix.py --summarize-only   # rebuild docs/vendor-runs/SUMMARY.md
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from margin_sentinel.llm import VENDOR_REGISTRY, vendor_names  # noqa: E402

DEFAULT_MATRIX = ROOT / "scripts" / "vendor_matrix.json"
DEFAULT_OUT = "docs/vendor-runs"
DEFAULT_SUMMARY = "docs/vendor-runs/SUMMARY.md"
RUN_KEYS = ("vendor", "model", "base_url", "api_key_env", "model_vendor")


def _load_matrix(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError(f"matrix file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        raise ValueError("matrix must be an object with a 'runs' list")
    return data


def _resolve(path_like: str) -> Path:
    path = Path(path_like)
    return path if path.is_absolute() else ROOT / path


def _run_argv(run: dict[str, Any], defaults: dict[str, Any], out: str) -> list[str]:
    if run.get("vendor") not in VENDOR_REGISTRY:
        raise ValueError(f"unknown vendor in matrix: {run.get('vendor')!r}")
    argv = ["--vendor", str(run["vendor"]), "--out", out]
    for key in ("model", "model_vendor"):
        if run.get(key):
            argv += [f"--{key.replace('_', '-')}", str(run[key])]
    if run.get("base_url"):
        argv += ["--llm-base-url", str(run["base_url"])]
    if run.get("api_key_env"):
        argv += ["--api-key-env", str(run["api_key_env"])]
    for key, flag in (
        ("datasheet", "--datasheet"),
        ("part", "--part"),
        ("expected_voltage", "--expected-voltage"),
        ("tolerance", "--tolerance"),
        ("timeout", "--timeout"),
        ("config", "--config"),
    ):
        value = run.get(key, defaults.get(key))
        if value is not None:
            argv += [flag, str(value)]
    if run.get("no_suggestion", defaults.get("no_suggestion")):
        argv.append("--no-suggestion")
    return argv


def _key_env(run: dict[str, Any]) -> tuple[str, bool]:
    spec = VENDOR_REGISTRY[run["vendor"]]
    env = str(run.get("api_key_env") or spec.api_key_env)
    if not spec.requires_key:
        return env, True
    return env, bool(os.environ.get(env))


def _plan(runs: list[dict[str, Any]], defaults: dict[str, Any], out: str) -> list[dict[str, Any]]:
    plan = []
    for run in runs:
        env, has_key = _key_env(run)
        spec = VENDOR_REGISTRY[run["vendor"]]
        plan.append(
            {
                "vendor": run["vendor"],
                "model": run.get("model") or spec.model,
                "base_url": run.get("base_url") or spec.base_url,
                "api_key_env": env if spec.requires_key else "",
                "key_present": has_key,
                "argv": _run_argv(run, defaults, out),
            }
        )
    return plan


def load_records(out_dir: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if not out_dir.is_dir():
        return records
    for path in sorted(out_dir.glob("*.json")):
        if path.name == "annotations.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(data, dict) and "ok" in data and "vendor" in data:
            data["_file"] = path.name
            records.append(data)
    return records


def load_annotations(out_dir: Path) -> dict[str, dict[str, Any]]:
    """Manual metadata for records that predate the schema fields.

    Only ``model_vendor`` is taken from here; transport is always derived from
    the recorded endpoint, so an annotation can never turn a relay run into a
    direct one.
    """
    path = out_dir / "annotations.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    records = data.get("records") if isinstance(data, dict) else None
    return records if isinstance(records, dict) else {}


def _host(url: str) -> str:
    return urllib.parse.urlsplit(url).netloc.lower()


def _cell(value: Any, fallback: str = "—") -> str:
    text = str(value).strip() if value not in (None, "") else ""
    return text.replace("|", "\\|") or fallback


def _transport_of(record: dict[str, Any]) -> tuple[str, str]:
    if record.get("transport"):
        return str(record["transport"]), "记录"
    endpoint = str(record.get("endpoint") or "")
    spec = VENDOR_REGISTRY.get(str(record.get("vendor")))
    if not endpoint or spec is None:
        return "", "未知"
    if spec.kind == "local":
        return "local", "端点推断"
    same_host = _host(endpoint) == _host(spec.base_url)
    return ("direct" if same_host else "relay"), "端点推断"


def _vendor_of(record: dict[str, Any], annotations: dict[str, dict[str, Any]]) -> tuple[str, str]:
    """Return (model vendor, provenance) for one record.

    A relay record without an explicit ``model_vendor`` must not inherit the
    adapter name: an OpenAI-compatible gateway serving another vendor's model
    would otherwise be counted as that adapter's vendor.
    """
    if record.get("model_vendor"):
        return str(record["model_vendor"]), "记录"
    annotation = annotations.get(record["_file"])
    if isinstance(annotation, dict) and annotation.get("model_vendor"):
        return str(annotation["model_vendor"]), "人工标注"
    transport, _ = _transport_of(record)
    spec = VENDOR_REGISTRY.get(str(record.get("vendor")))
    if transport in ("direct", "local"):
        return str(record.get("vendor_label") or (spec.label if spec else "") or record.get("vendor")), "适配器"
    if spec is not None and spec.protocol != "openai_compat" and transport == "relay":
        # A relay that still speaks the vendor's own protocol can only be that
        # vendor's model; an OpenAI-compatible gateway can serve anyone's.
        return spec.label, "适配器（原生协议经中转）"
    return "", "未标注"


def _comparison_groups(records, annotations):
    """Keep incompatible and untraceable runs out of the same-version comparison."""
    groups = {}
    excluded = 0
    for record in records:
        vendor, _ = _vendor_of(record, annotations)
        transport, _ = _transport_of(record)
        expected = record.get("expected") or {}
        key = (
            record.get("project_version"), record.get("datasheet_sha256"), record.get("prompt_sha256"),
            record.get("part"), expected.get("voltage_max_v"), expected.get("tolerance_v"),
        )
        if (not vendor or not record.get("model") or not all(key[:4])
                or None in key[4:] or transport not in ("direct", "relay")
                or record.get("ok") is not True):
            excluded += 1
            continue
        groups.setdefault(key, {}).setdefault(vendor.casefold().strip(), vendor)
    lines = ["", "## 同版本、同样例的可比记录", "",
             f"未纳入可比组的历史成功记录共 {excluded} 条。缺少版本、输入或提示词摘要、厂商归属不明、本地运行时均单列在上方明细中。"]
    if not groups:
        lines += ["", "暂无证据完整的可比组。"]
    for (version, sample, prompt, part, target, tolerance), names in groups.items():
        lines.extend(["", f"- v{_cell(version)} · {_cell(part)} · {target} ± {tolerance} V · "
                      f"组内去重 {len(names)} 家，含有归属标注的中转记录。"
                      + "、".join(sorted(_cell(v) for v in names.values())),
                      f"  - 输入 SHA-256 `{sample}`", f"  - 提示词 SHA-256 `{prompt}`"])
    return lines


def render_summary(
    records: list[dict[str, Any]],
    sample: str,
    annotations: dict[str, dict[str, Any]] | None = None,
) -> str:
    annotations = annotations or {}
    ok_records = [record for record in records if record.get("ok") is True]
    buckets: dict[str, set[str]] = {"direct": set(), "relay": set(), "local": set(), "untagged": set()}
    for record in ok_records:
        transport, _ = _transport_of(record)
        name, _ = _vendor_of(record, annotations)
        if transport in ("direct", "relay", "local") and name:
            buckets[transport].add(name)
        else:
            buckets["untagged"].add(f"{record.get('vendor')}/{record.get('model')}")
    verified = {str(record.get("vendor")) for record in ok_records}
    pending = [spec for name, spec in VENDOR_REGISTRY.items() if name not in verified]

    lines = [
        "# 厂商实测汇总（自动生成）",
        "",
        "> 由 `python3 scripts/verify_matrix.py --summarize-only` 生成，请勿手改。",
        f"> 测试样例：`{sample}`（IP5306 真实手册摘录），预期 `voltage_max_v = 6.0 ± 0.01`。",
        "",
        "## 已实测记录",
        "",
        "| 模型厂商 | 厂商来源 | 模型 | 适配器 | 协议 | 传输 | 传输来源 | ok | voltage_max_v | 耗时 ms | 记录 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for record in sorted(records, key=lambda r: (not r.get("ok"), str(r.get("generated_at")), r["_file"])):
        extraction = record.get("extraction") or {}
        values = extraction.get("values") or {}
        vendor, vendor_source = _vendor_of(record, annotations)
        transport, transport_source = _transport_of(record)
        lines.append(
            "| {vendor} | {vendor_source} | {model} | {adapter} | {protocol} | {transport} | {transport_source} "
            "| {ok} | {voltage} | {latency} | `{file}` |".format(
                vendor=_cell(vendor, "未标注"),
                vendor_source=_cell(vendor_source, "未标注"),
                model=_cell(record.get("model")),
                adapter=_cell(record.get("vendor")),
                protocol=_cell(record.get("protocol"), "未标注"),
                transport=_cell(transport, "未标注"),
                transport_source=_cell(transport_source, "未知"),
                ok="true" if record.get("ok") else "false",
                voltage=_cell(values.get("voltage_max_v")),
                latency=_cell(record.get("latency_ms")),
                file=record["_file"],
            )
        )
    if not records:
        lines.append("| — | — | — | — | — | — | — | — | — | — | — |")

    def _names(values: set[str]) -> str:
        return ("：" + "、".join(sorted(values))) if values else ""

    stats = [
        "",
        "## 统计",
        "",
        f"- 记录 {len(records)} 条，其中 `ok=true` {len(ok_records)} 条。",
        f"- `ok=true` 按模型厂商去重：直连 {len(buckets['direct'])} 家{_names(buckets['direct'])}；"
        f"中转 {len(buckets['relay'])} 家{_names(buckets['relay'])}；"
        f"本地 {len(buckets['local'])} 家{_names(buckets['local'])}。",
    ]
    if buckets["untagged"]:
        stats.append(
            f"- 传输或模型厂商无法确定的 `ok=true` 记录 {len(buckets['untagged'])} 条"
            f"（适配器/模型：{'、'.join(sorted(buckets['untagged']))}）；"
            "这些记录不计入“实测通过的厂商”，重跑或补充标注后会自动归类。"
        )
    stats.append(
        f"- 尚未实测的注册厂商 {len(pending)} 家："
        + ("、".join(f"`{spec.name}`（{spec.label}）" for spec in pending) if pending else "无")
        + "。"
    )

    lines += stats + _comparison_groups(ok_records, annotations) + [
        "",
        "## 口径",
        "",
        "- `传输` 取记录里的 `transport`；旧记录没有该字段时按记录的 `endpoint` 主机与厂商默认端点比对得出（标为“端点推断”）。",
        "- `模型厂商` 优先取记录的 `model_vendor`，其次取 `docs/vendor-runs/annotations.json` 的人工标注（须与 `docs/VENDOR_RUN.md` 的说明一致）；"
        "直连/本地记录回落到适配器厂商，原生协议（Anthropic / Gemini / Cohere）经中转也记为该适配器厂商；"
        "OpenAI 兼容入口的中转记录未标注时显示“未标注”，不做模型名猜测。",
        "- `transport=direct` 表示请求发往该厂商自己的端点；`relay` 表示由其他主机（网关/中转）应答，"
        "只证明适配器与该入口可用，不等同于厂商原生协议验证；`local` 为本机运行时。",
        "- 历史统计按传输方式展示，不能相加作为赛事计数。可比组按作品版本、输入、提示词、料号和目标分组，各组内按厂商名称去重。",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--matrix", default=str(DEFAULT_MATRIX), help="matrix JSON (default: scripts/vendor_matrix.json)")
    parser.add_argument("--out", default=DEFAULT_OUT, help="record directory (default: docs/vendor-runs)")
    parser.add_argument("--summary", default=DEFAULT_SUMMARY, help="summary Markdown path")
    parser.add_argument("--only", help="comma-separated vendor names to run")
    parser.add_argument("--dry-run", action="store_true", help="print the plan and missing keys, call nothing")
    parser.add_argument("--summarize-only", action="store_true", help="only rebuild the summary from existing records")
    parser.add_argument("--require-all", action="store_true", help="fail when a run has no key")
    args = parser.parse_args(argv)

    out_dir = _resolve(args.out)
    summary_path = _resolve(args.summary)

    if args.summarize_only:
        records = load_records(out_dir)
        sample = "fixtures/datasheets/C181692.txt"
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(
            render_summary(records, sample, load_annotations(out_dir)), encoding="utf-8"
        )
        print(json.dumps({"ok": True, "records": len(records), "summary": str(summary_path)}, ensure_ascii=False))
        return 0

    matrix = _load_matrix(_resolve(args.matrix))
    defaults = dict(matrix.get("defaults") or {})
    runs = [run for run in matrix["runs"] if run.get("enabled", True)]
    if args.only:
        wanted = {name.strip() for name in args.only.split(",") if name.strip()}
        unknown = wanted - set(vendor_names())
        if unknown:
            print(f"unknown vendor(s): {sorted(unknown)}", file=sys.stderr)
            return 2
        runs = [run for run in runs if run.get("vendor") in wanted]
    if not runs:
        print("matrix has no runs to execute", file=sys.stderr)
        return 2

    plan = _plan(runs, defaults, args.out)
    if args.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "runs": plan}, ensure_ascii=False, indent=2))
        return 0

    missing = [item for item in plan if not item["key_present"]]
    if missing and args.require_all:
        print(
            "missing API keys: "
            + ", ".join(f"{item['vendor']} ({item['api_key_env']})" for item in missing),
            file=sys.stderr,
        )
        return 2

    results = []
    for item in plan:
        if not item["key_present"]:
            results.append({"vendor": item["vendor"], "model": item["model"], "status": "skipped", "reason": "missing key"})
            continue
        command = [sys.executable, str(ROOT / "scripts" / "verify_vendor.py"), *item["argv"]]
        proc = subprocess.run(command, capture_output=True, text=True)
        payload: dict[str, Any] = {}
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError:
            payload = {"error": (proc.stderr or proc.stdout).strip()[-400:]}
        results.append(
            {
                "vendor": item["vendor"],
                "model": item["model"],
                "status": "ok" if proc.returncode == 0 else "failed",
                "exit_code": proc.returncode,
                "record": payload.get("record"),
                "transport": payload.get("transport"),
                "model_vendor": payload.get("model_vendor"),
                "error": payload.get("error"),
            }
        )

    records = load_records(out_dir)
    sample = str(defaults.get("datasheet") or "fixtures/datasheets/C181692.txt")
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        render_summary(records, sample, load_annotations(out_dir)), encoding="utf-8"
    )

    failed = [item for item in results if item["status"] == "failed"]
    print(
        json.dumps(
            {
                "ok": not failed,
                "ran": len([item for item in results if item["status"] != "skipped"]),
                "skipped": len([item for item in results if item["status"] == "skipped"]),
                "failed": len(failed),
                "results": results,
                "summary": str(summary_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
