"""Join EDA graphics to the exact component identities used by the rule engine."""
from __future__ import annotations

import base64
from collections import Counter
import json
import math
from pathlib import Path
import re
from typing import Any

from .eda import EdaClient, EdaError

MAX_SVG_BYTES = 16 * 1024 * 1024


def _coordinate(value: Any) -> bool:
    return type(value) in (float, int) and abs(value) <= 2**53 - 1


def _preview(path: Path, remaining: int) -> tuple[dict, int]:
    if path.stat().st_size > remaining:
        raise ValueError("16 MiB preview budget exceeded")
    raw = path.read_bytes()
    # The coordinates in the native SVG use the EDA X axis and inverted Y.
    # Keep the SVG opaque: it is only displayed as an image, never as HTML.
    match = re.search(rb'<svg\b[^>]*\bviewBox\s*=\s*["\']([^"\']+)["\']', raw[:4096])
    if not match:
        raise ValueError("missing SVG viewBox")
    box = [float(n) for n in match.group(1).replace(b",", b" ").split()]
    if len(box) != 4 or not all(map(math.isfinite, box)) or min(box[2:]) <= 0:
        raise ValueError("invalid SVG viewBox")
    return {"viewBox": box, "svg": base64.b64encode(raw).decode("ascii")}, len(raw)


def build_schematic(export, components, warnings: list[str]) -> dict:
    """Refuse ambiguous matches, including component IDs duplicated across pages."""
    pages = {}
    targets = {}
    remaining = MAX_SVG_BYTES
    parts = [p for page in export.pages for p in page.get("parts", [])]
    uids = Counter(p.get("uid") for p in parts)
    refs = Counter(p.get("ref") for p in parts)
    # Local project UUIDs change when the EDA opens a temporary copy.
    project = export.project.get("name")
    designators = Counter(c.designator for c in components.values())
    if not project:
        raise EdaError("cannot locate components without a project name")
    for page in export.pages:
        if page.get("skipped"):
            continue
        pid = page.get("pageUuid")
        title = f"{page.get('board')} / {page.get('page')}"
        if not pid or pid in pages:
            raise EdaError(f"{title}: invalid or duplicate page UUID")
        pages[pid] = {"title": title}
        try:
            if not page.get("svg"):
                raise ValueError(page.get("previewError") or "no SVG")
            image, size = _preview(Path(page["svg"]), remaining)
            remaining -= size
            pages[pid].update(image)
        except (ValueError, OSError) as exc:
            warnings.append(f"{title}: schematic preview unavailable ({exc})")
        for p in page.get("parts", []):
            uid, ref = p.get("uid"), p.get("ref")
            if (not page.get("sheet") or not uid or not ref or not p.get("primitive") or uid not in components
                    or designators[ref] != 1 or uids[uid] != 1 or refs[ref] != 1 or components[uid].designator != ref
                    or not _coordinate(p.get("x")) or not _coordinate(p.get("y"))):
                continue
            targets[uid] = {**p, "sheet": page["sheet"], "page": pid, "project": project}
    if not targets:
        raise EdaError("no unambiguous schematic targets; rerun without --schematic")
    if len(targets) != len(components):
        warnings.append(f"原理图定位覆盖 {len(targets)}/{len(components)} 个器件，未匹配或重复的位号不定位。")
    return {"pages": pages, "targets": targets}


def locate(report: Path, ref: str, session: str | None = None, *, binary: str | None = None,
           user: str | None = "user", display: str = ":1") -> dict:
    """Resolve a reported designator. Only an explicit session changes a live view."""
    data = json.loads(report.read_text(encoding="utf-8-sig"))
    index = data.get("schematic") if isinstance(data, dict) else None
    if not isinstance(index, dict) or not isinstance(index.get("targets"), dict):
        raise ValueError("expected a .study.json generated with --schematic")
    matches = [(uid, t) for uid, t in index["targets"].items()
               if isinstance(t, dict) and t.get("ref") == ref]
    if len(matches) != 1:
        raise ValueError(f"missing or ambiguous schematic target: {ref}")
    uid, target = matches[0]
    keys = ("project", "sheet", "page", "uid", "primitive", "ref")
    if (not all(isinstance(target.get(k), str) and target[k] for k in keys)
            or target["uid"] != uid or not all(_coordinate(target.get(k)) for k in ("x", "y"))):
        raise ValueError("invalid schematic target")
    pages = index.get("pages")
    page = pages.get(target["page"]) if isinstance(pages, dict) else None
    if not isinstance(page, dict) or not page.get("title"):
        raise ValueError("missing schematic page")
    target = {key: target[key] for key in (*keys, "x", "y")}
    result = {"ok": True, "location": target, "page": page["title"], "live": False}
    if session is not None:
        if not session.strip():
            raise ValueError("session must not be blank")
        eda = EdaClient(binary=binary, user=user, display=display)
        proof = eda.invoke(session, Path(__file__).parent / "js/locate.js", target, timeout_s=45)
        if not isinstance(proof, dict) or proof.get("selected") != target["primitive"]:
            raise EdaError("no matching selection returned")
        result.update(live=True, verification=proof)
    return result
