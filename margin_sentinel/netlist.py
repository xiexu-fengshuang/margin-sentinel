"""Parsing of JLCEDA JSON netlists and BOM files exported by lceda-pro."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from .config import _unique_fields


def read_netlist(path: Path) -> dict[str, Any]:
    """Read a JLCEDA .enet JSON netlist.

    The file is written by the editor and is UTF-8. Components live under
    ``components`` and expose ``props`` plus ``pinInfoMap`` (pin -> net).
    """
    data = json.loads(path.read_text(encoding="utf-8-sig"),
                      object_pairs_hook=lambda pairs: _unique_fields(pairs, source="netlist"))
    if not isinstance(data, dict) or not isinstance(data.get("components"), dict):
        raise ValueError(f"{path} is not a JLCEDA JSON netlist (missing components)")
    for cid, item in data["components"].items():
        if not isinstance(item, dict):
            raise ValueError(f"invalid component {cid}: expected an object")
        for key in ("props", "pinInfoMap"):
            if item.get(key) is not None and not isinstance(item[key], dict):
                raise ValueError(f"invalid component {cid}: {key} must be an object")
        for pin, info in (item.get("pinInfoMap") or {}).items():
            if not isinstance(info, dict) or not isinstance(info.get("net"), (str, type(None))):
                raise ValueError(f"invalid component {cid}: invalid pin {pin}")
    return data


def _decode_csv_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    # BOM-less UTF-16 is common when a script rewrites an exported BOM. A NUL
    # byte is not valid in a tab-delimited CSV, so use it to detect wide text
    # before trying the single-byte fallbacks (gb18030 otherwise accepts the
    # NULs and silently produces an empty/garbled table).
    if b"\x00" in raw:
        even_nuls = raw[0::2].count(0)
        odd_nuls = raw[1::2].count(0)
        encoding = "utf-16-be" if even_nuls > odd_nuls else "utf-16-le"
        return raw.decode(encoding)
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def read_bom(path: Path) -> list[dict[str, str]]:
    """Read a BOM CSV exported by lceda-pro.

    The desktop client writes CSV as UTF-16LE with a BOM; ``File.text()``
    returns proper text but on-disk files must be decoded explicitly.
    """
    text = _decode_csv_bytes(path.read_bytes())
    reader = csv.DictReader(io.StringIO(text), delimiter="\t")
    rows: list[dict[str, str]] = []
    for row in reader:
        cleaned = {str(k).strip(): (v or "").strip() for k, v in row.items() if k is not None}
        if cleaned.get("Designator"):
            rows.append(cleaned)
    return rows


def merge_netlists(netlists: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    """Merge per-page netlists into one component map.

    Returns (merged_components, warnings). Net names are kept as-is; identical
    names from different pages are treated as the same net. A component that
    appears on several pages has its pin map merged instead of being dropped,
    so a multi-page part does not lose pins.
    """
    components: dict[str, Any] = {}
    warnings: list[str] = []
    for netlist in netlists:
        for cid, comp in netlist.get("components", {}).items():
            if cid not in components:
                components[cid] = comp
                continue
            warnings.append(f"duplicate component id {cid} across pages; merging pins and keeping first properties")
            existing = components[cid]
            existing.setdefault("props", {})
            for key, value in (comp.get("props") or {}).items():
                existing["props"].setdefault(key, value)
            pins = existing.setdefault("pinInfoMap", {})
            for number, pin in (comp.get("pinInfoMap") or {}).items():
                pins.setdefault(str(number), pin)
    return {"components": components}, warnings


def merge_boms(
    boms: list[list[dict[str, str]]], warnings: list[str] | None = None
) -> list[dict[str, str]]:
    """Merge BOM rows from multiple pages, de-duplicating by designator.

    The first row wins, matching :func:`normalize_components`; conflicting
    later rows are reported instead of silently replacing an earlier one.
    """
    merged: dict[str, dict[str, str]] = {}
    for rows in boms:
        for row in rows:
            key = row.get("Designator", "")
            if not key:
                continue
            if key in merged:
                if warnings is not None and merged[key] != row:
                    warnings.append(f"duplicate BOM designator {key}; keeping first row")
                continue
            merged[key] = row
    return list(merged.values())


def net_index(components: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    """Build net -> [{designator, pin}] index from raw netlist components."""
    index: dict[str, list[dict[str, str]]] = {}
    for cid, comp in components.items():
        props = comp.get("props") or {}
        designator = str(props.get("Designator") or cid)
        for number, pin in (comp.get("pinInfoMap") or {}).items():
            net = (pin or {}).get("net")
            if not net:
                continue
            index.setdefault(str(net), []).append(
                {"designator": designator, "pin": str(number), "component_id": cid}
            )
    return index
