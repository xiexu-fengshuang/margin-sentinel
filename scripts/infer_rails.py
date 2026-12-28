#!/usr/bin/env python3
"""Infer draft power-rail voltages from a JLCEDA .enet netlist.

This script is read-only: it never changes configs or reports and is not
called by ``scan``. The result is a draft for a human to confirm, with one
piece of evidence per candidate. When two sources disagree for the same net,
the net is listed under ``conflicts`` and omitted from ``rails`` instead of
picking a value.

Usage:
    python3 scripts/infer_rails.py \
        --netlist examples/offline/demo.enet \
        --out /tmp/rails-draft.json \
        --config-snippet /tmp/rails-snippet.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from margin_sentinel.config import load_config  # noqa: E402
from margin_sentinel.netlist import read_netlist  # noqa: E402
from margin_sentinel.rail_drafts import build_config_snippet, infer_rails  # noqa: E402


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _build_parser() -> argparse.ArgumentParser:
    default_config = ROOT / "configs" / "default.json"
    parser = argparse.ArgumentParser(
        description=(
            "从 .enet 网表推断候选电源轨电压；只读，不修改配置，也不被 scan 调用。"
        )
    )
    parser.add_argument("--domain-hints", action="store_true", help="额外列出含电压标记的分域电源候选，仍须核实")
    parser.add_argument("--netlist", required=True, help="JLCEDA .enet JSON 网表")
    parser.add_argument(
        "--config",
        default=str(default_config) if default_config.exists() else None,
        help="提供 rail_name_patterns 的规则配置（默认 configs/default.json）",
    )
    parser.add_argument("--out", help="草稿 JSON 输出路径；省略时打印到 stdout")
    parser.add_argument(
        "--config-snippet",
        nargs="?",
        const="-",
        metavar="PATH",
        help=(
            "输出可直接粘贴的 {\"rails\": {...}} 草稿；省略 PATH 时打印到 stdout。"
            "内容未经确认。"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        data = read_netlist(Path(args.netlist))
        cfg = load_config(Path(args.config) if args.config else None)
        result = infer_rails(data, cfg, source_netlist=args.netlist, domain_hints=args.domain_hints)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.out:
        out_path = Path(args.out)
        _write_json(out_path, result)
        print(
            json.dumps(
                {
                    "ok": True,
                    "out": str(out_path),
                    "rails": len(result["rails"]),
                    "conflicts": len(result["conflicts"]),
                    "warnings": len(result["warnings"]),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))

    if args.config_snippet:
        if args.config_snippet == "-":
            print(json.dumps(build_config_snippet(result), ensure_ascii=False, indent=2))
            print(
                "配置草稿未经人工确认，不能直接用于正式审查。",
                file=sys.stderr,
            )
        else:
            snippet_path = Path(args.config_snippet)
            _write_json(snippet_path, build_config_snippet(result))
            print(
                "已写出配置草稿；rails 未经人工确认，不能直接用于正式审查。",
                file=sys.stderr,
            )
            print(
                json.dumps({"ok": True, "config_snippet": str(snippet_path)}, ensure_ascii=False)
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
