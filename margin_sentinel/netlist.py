"""Parsing of JLCEDA JSON netlists and BOM files exported by lceda-pro."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any


def read_netlist(path: Path) -> dict[str, Any]:
    """Read a JLCEDA .enet JSON netlist.

    The file is written by the editor and is UTF-8. Components live under
    ``components`` and expose ``props`` plus ``pinInfoMap`` (pin -> net).
    """
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if "components" not in data or not isinstance(data["components"], dict):
        raise ValueError(f"{path} is not a JLCEDA JSON netlist (missing components)")
    return data


def _decode_csv_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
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
    names from different pages are treated as the same net.
    """
    components: dict[str, Any] = {}
    warnings: list[str] = []
    for netlist in netlists:
        for cid, comp in netlist.get("components", {}).items():
            if cid in components:
                warnings.append(f"duplicate component id {cid} across pages; keeping first")
                continue
            components[cid] = comp
    return {"components": components}, warnings


def merge_boms(boms: list[list[dict[str, str]]]) -> list[dict[str, str]]:
    """Merge BOM rows from multiple pages, de-duplicating by designator."""
    merged: dict[str, dict[str, str]] = {}
    for rows in boms:
        for row in rows:
            key = row.get("Designator", "")
            if key and key not in merged:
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
