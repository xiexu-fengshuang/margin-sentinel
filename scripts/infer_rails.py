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
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from margin_sentinel.config import load_config  # noqa: E402
from margin_sentinel.netlist import read_netlist  # noqa: E402
from margin_sentinel.normalize import parse_voltage  # noqa: E402

SCHEMA_VERSION = "1.0"

GROUND_NETS = {"GND", "AGND", "DGND", "VSS", "0V", "0"}
OUTPUT_VOLTAGE_ALIASES = (
    "Output Voltage",
    "输出电压",
    "Vout",
    "VOUT",
    "Output Voltage (V)",
)
POWER_SYMBOL_VOLTAGE_ALIASES = (
    "Voltage",
    "Voltage Rating",
    "Rated Voltage",
    "Net Voltage",
    "Value",
)
POWER_SYMBOL_TYPES = {"电源符号", "电源", "power", "power symbol", "power flag"}

CONFIDENCE_NET_NAME = 0.90
CONFIDENCE_OUTPUT_PROPERTY = 0.95
CONFIDENCE_POWER_SYMBOL = 0.80

SOURCE_ORDER = {
    "net_name": 0,
    "component_output_voltage": 1,
    "power_symbol": 2,
}


def _canonical_key(name: Any) -> str:
    return re.sub(r"[\s()（）_\-/]", "", str(name)).lower()


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _is_ground(net: str) -> bool:
    return net.strip().upper().replace(" ", "") in GROUND_NETS


def _is_output_pin(name: str) -> bool:
    token = re.sub(r"[^A-Z0-9]", "", name.upper())
    if token in {"VOUT", "OUT", "OUTPUT", "VO"}:
        return True
    return bool(re.fullmatch(r"(?:VOUT|OUT|OUTPUT|VO)\d+", token))


def _pin_rows(comp: dict[str, Any]) -> list[tuple[str, str, str]]:
    pins: list[tuple[str, str, str]] = []
    for number, pin in (comp.get("pinInfoMap") or {}).items():
        if not isinstance(pin, dict):
            continue
        pins.append((str(number), _text(pin.get("name")), _text(pin.get("net"))))
    return pins


def _pins(comp: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(number, name, net) for number, name, net in _pin_rows(comp) if net]


def _components(
    data: dict[str, Any], warnings: list[str]
) -> list[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    components = data.get("components")
    if not isinstance(components, dict):
        raise ValueError("not a JLCEDA JSON netlist (missing components)")
    out: list[tuple[str, str, dict[str, Any], dict[str, Any]]] = []
    for cid, comp in components.items():
        if not isinstance(comp, dict):
            warnings.append(f"component {cid} is not an object; skipped")
            continue
        props = comp.get("props")
        if not isinstance(props, dict):
            warnings.append(f"component {cid} has no props object; using empty properties")
            props = {}
        designator = _text(props.get("Designator")) or str(cid)
        out.append((designator, str(cid), props, comp))
    out.sort(key=lambda item: (item[0], item[1]))
    return out


def _name_candidate(
    net: str, patterns: list[Any]
) -> tuple[float, int, str] | None:
    upper = net.strip().upper().replace(" ", "")
    if not upper or upper in GROUND_NETS:
        return None
    for index, pattern in enumerate(patterns):
        if not isinstance(pattern, str):
            continue
        try:
            match = re.match(pattern, upper)
        except re.error:
            continue
        if not match:
            continue
        groups = match.groups()
        try:
            if len(groups) == 2:
                value = float(f"{groups[0]}.{groups[1]}")
            elif len(groups) == 1:
                value = float(groups[0])
            else:
                continue
        except (TypeError, ValueError):
            continue
        if math.isfinite(value) and value > 0:
            return value, index, pattern
    return None


def _property_hits(
    props: dict[str, Any], aliases: tuple[str, ...]
) -> list[tuple[str, Any, float | None]]:
    wanted = {_canonical_key(alias) for alias in aliases}
    hits: list[tuple[str, Any, float | None]] = []
    for key in sorted(props, key=lambda item: str(item)):
        if _canonical_key(key) not in wanted:
            continue
        raw = props[key]
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        hits.append((str(key), raw, parse_voltage(raw)))
    return hits


def _is_power_symbol(designator: str, props: dict[str, Any]) -> bool:
    if designator.strip().startswith("#"):
        return True
    for field in ("Type", "DeviceName"):
        value = _text(props.get(field)).lower()
        if value in POWER_SYMBOL_TYPES:
            return True
    return False


def _add_candidate(
    candidates: dict[str, list[dict[str, Any]]],
    net: str,
    voltage: float,
    confidence: float,
    evidence: dict[str, Any],
) -> None:
    for existing in candidates.get(net, []):
        if existing["voltage_v"] == voltage and existing["evidence"] == [evidence]:
            return
    candidates.setdefault(net, []).append(
        {"voltage_v": voltage, "confidence": confidence, "evidence": [evidence]}
    )


def _infer_output_voltage(
    designator: str,
    props: dict[str, Any],
    comp: dict[str, Any],
    candidates: dict[str, list[dict[str, Any]]],
    warnings: list[str],
) -> None:
    hits = _property_hits(props, OUTPUT_VOLTAGE_ALIASES)
    if not hits:
        return
    pins = _pin_rows(comp)
    output_pins = [(number, name, net) for number, name, net in pins if _is_output_pin(name)]
    output_nets = sorted({net for _, _, net in output_pins if net})
    pin_label = ", ".join(f"{number} ({name or '?'})" for number, name, _ in output_pins)

    for key, raw, voltage in hits:
        if voltage is None or voltage <= 0:
            warnings.append(f"{designator} 的 {key}={raw!r} 无法解析为电压，未推断")
            continue
        if not output_pins:
            warnings.append(
                f"{designator} 的 {key}={raw!r} 找不到输出引脚（VOUT/OUT/OUTPUT），未推断"
            )
            continue
        if not output_nets:
            warnings.append(f"{designator} 的输出引脚未连接网络，未推断 {key}={raw!r}")
            continue
        if len(output_nets) > 1:
            warnings.append(
                f"{designator} 的 {key}={raw!r} 对应多个输出网络 "
                f"{', '.join(output_nets)}，未自动映射"
            )
            continue
        net = output_nets[0]
        if _is_ground(net):
            warnings.append(f"{designator} 的输出网络 {net} 是地，未推断电源轨")
            continue
        evidence = {
            "source": "component_output_voltage",
            "confidence": CONFIDENCE_OUTPUT_PROPERTY,
            "designator": designator,
            "property": key,
            "pin": pin_label,
            "detail": f"{designator} 的 {key}={raw}；输出引脚 {pin_label} 连接到网络 {net}",
        }
        _add_candidate(candidates, net, voltage, CONFIDENCE_OUTPUT_PROPERTY, evidence)


def _infer_power_symbol(
    designator: str,
    props: dict[str, Any],
    comp: dict[str, Any],
    candidates: dict[str, list[dict[str, Any]]],
    warnings: list[str],
) -> None:
    hits = _property_hits(props, POWER_SYMBOL_VOLTAGE_ALIASES)
    explicit = [hit for hit in hits if _canonical_key(hit[0]) != "value"]
    if explicit:
        hits = explicit
    if not hits:
        return
    nets = sorted({net for _, _, net in _pins(comp)})
    if not nets:
        warnings.append(f"电源符号 {designator} 未连接网络，未推断")
        return
    if len(nets) > 1:
        warnings.append(
            f"电源符号 {designator} 连接到多个网络 {', '.join(nets)}，未自动映射"
        )
        return
    net = nets[0]
    if _is_ground(net):
        warnings.append(f"电源符号 {designator} 位于地网络 {net}，未推断电源轨")
        return
    for key, raw, voltage in hits:
        if voltage is None or voltage <= 0:
            warnings.append(f"电源符号 {designator} 的 {key}={raw!r} 无法解析为电压，未推断")
            continue
        evidence = {
            "source": "power_symbol",
            "confidence": CONFIDENCE_POWER_SYMBOL,
            "designator": designator,
            "property": key,
            "detail": f"电源符号 {designator} 的 {key}={raw} 位于网络 {net}",
        }
        _add_candidate(candidates, net, voltage, CONFIDENCE_POWER_SYMBOL, evidence)


def _sorted_evidence(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for item in evidence:
        unique[json.dumps(item, ensure_ascii=False, sort_keys=True)] = item
    return sorted(
        unique.values(),
        key=lambda item: (
            SOURCE_ORDER.get(str(item.get("source")), 99),
            str(item.get("designator", "")),
            str(item.get("property", "")),
            str(item.get("pin", "")),
            str(item.get("detail", "")),
        ),
    )


def _resolve(
    candidates: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rails: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    for net in sorted(candidates):
        groups: dict[float, list[dict[str, Any]]] = {}
        for candidate in candidates[net]:
            key = round(float(candidate["voltage_v"]), 6)
            groups.setdefault(key, []).append(candidate)
        if len(groups) == 1:
            key, group = next(iter(groups.items()))
            evidence = _sorted_evidence(
                [item for candidate in group for item in candidate["evidence"]]
            )
            rails[net] = {
                "voltage_v": key,
                "confidence": max(float(candidate["confidence"]) for candidate in group),
                "evidence": evidence,
            }
            continue
        conflict_candidates = []
        for key in sorted(groups):
            group = groups[key]
            evidence = _sorted_evidence(
                [item for candidate in group for item in candidate["evidence"]]
            )
            conflict_candidates.append(
                {
                    "voltage_v": key,
                    "confidence": max(float(candidate["confidence"]) for candidate in group),
                    "evidence": evidence,
                }
            )
        conflicts.append({"net": net, "candidates": conflict_candidates})
    return rails, conflicts


def infer_rails(
    data: dict[str, Any],
    cfg: dict[str, Any],
    *,
    source_netlist: str = "",
) -> dict[str, Any]:
    """Return a deterministic draft rail map for ``data``.

    ``cfg`` supplies ``rail_name_patterns``. No network access or file writes
    happen here; the caller decides where to save the draft.
    """
    warnings: list[str] = []
    components = _components(data, warnings)
    nets = sorted({net for _, _, _, comp in components for _, _, net in _pins(comp)})
    candidates: dict[str, list[dict[str, Any]]] = {}

    patterns = list(cfg.get("rail_name_patterns") or [])
    for net in nets:
        hit = _name_candidate(net, patterns)
        if hit is None:
            continue
        voltage, index, pattern = hit
        evidence = {
            "source": "net_name",
            "confidence": CONFIDENCE_NET_NAME,
            "detail": f"网络名 {net} 匹配 rail_name_patterns[{index}]={pattern!r}",
        }
        _add_candidate(candidates, net, voltage, CONFIDENCE_NET_NAME, evidence)

    for designator, _cid, props, comp in components:
        if _is_power_symbol(designator, props):
            _infer_power_symbol(designator, props, comp, candidates, warnings)
        else:
            _infer_output_voltage(designator, props, comp, candidates, warnings)

    rails, conflicts = _resolve(candidates)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_netlist": source_netlist,
        "rails": rails,
        "conflicts": conflicts,
        "warnings": sorted(warnings),
    }


def build_config_snippet(result: dict[str, Any]) -> dict[str, Any]:
    """Return a paste-ready ``{"rails": {...}}`` draft (not confirmed)."""
    rails = result.get("rails") or {}
    return {"rails": {net: rail["voltage_v"] for net, rail in rails.items()}}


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
        result = infer_rails(data, cfg, source_netlist=args.netlist)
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
