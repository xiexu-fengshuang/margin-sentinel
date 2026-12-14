"""Join EDA graphics to the exact component identities used by the rule engine."""
from __future__ import annotations

import base64
from collections import Counter, defaultdict
import math
from pathlib import Path
import re
from typing import Any
import zipfile
import zlib

from .eda import EdaClient, EdaError
from .recheck import read_review
from .review import digest

MAX_SVG_BYTES = 16 * 1024 * 1024


def _coordinate(value: Any) -> bool:
    return type(value) in (float, int) and abs(value) <= 2**53 - 1


def _svg_data(page: dict, remaining: int) -> bytes:
    """Read exactly the matching page, never extract a vendor ZIP to disk."""
    if page.get("bundle"):
        path = Path(page["bundle"])
        if path.stat().st_size > MAX_SVG_BYTES * 2:
            raise ValueError("schematic archive too large")
        # Match both the one-based order and the unmodified sheet and page names.
        # Never fall back to archive order, which could show the wrong circuit.
        stem = f"SCH_{page['sheetName']}_{page['pageNumber']}-{page['page']}"
        pattern = re.compile(re.escape(stem) + r"_\d{4}-\d{2}-\d{2}\.svg")
        with zipfile.ZipFile(path) as archive:
            hits = [i for i in archive.infolist() if pattern.fullmatch(i.filename)]
            if len(hits) != 1 or "/" in stem or "\\" in stem:
                raise ValueError("no unique SVG matching the page name and number")
            info = hits[0]
            if info.file_size > remaining:
                raise ValueError("16 MiB preview budget exceeded")
            if info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError("unsupported SVG archive")
            with archive.open(info) as f:
                return f.read(remaining + 1)
    if not page.get("svg"):
        raise ValueError(page.get("previewError") or "no SVG")
    with Path(page["svg"]).open("rb") as f:
        return f.read(remaining + 1)


def _preview(page: dict, remaining: int) -> tuple[dict, int]:
    raw = _svg_data(page, remaining)
    if len(raw) > remaining:
        raise ValueError("16 MiB preview budget exceeded")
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
    """Index by electrical component, retaining verified split symbol locations."""
    pages = {}
    targets = {}
    remaining = MAX_SVG_BYTES
    groups: dict[str, list[dict]] = defaultdict(list)
    refs = defaultdict(set)
    designators = Counter(c.designator for c in components.values())
    # Local project UUIDs change when the EDA opens a temporary copy.
    project = export.project.get("name")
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
            image, size = _preview(page, remaining)
            remaining -= size
            pages[pid].update(image)
        except (ValueError, OSError, zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as exc:
            warnings.append(f"{title}: schematic preview unavailable ({exc})")
        if page.get("partsError"):
            warnings.append(f"{title}: component locations unavailable ({page['partsError']})")
        for p in page.get("parts") or []:
            uid = p.get("uid")
            refs[p.get("ref")].add(uid)
            groups[uid].append({**p, "page": pid, "sheet": page.get("sheet"), "project": project})

    for uid, symbols in groups.items():
        if not uid or uid not in components:
            continue
        ref = components[uid].designator
        if (not ref or designators[ref] != 1 or refs[ref] != {uid}
                or any(p.get("ref") != ref or not p.get("primitive") or not p["sheet"]
                       or not _coordinate(p.get("x")) or not _coordinate(p.get("y")) for p in symbols)):
            continue
        if len(symbols) > 1:
            units = {p.get("unit") for p in symbols}
            if (len(units) != len(symbols) or not all(isinstance(u, str) and u.strip() for u in units)
                    or len({p["sheet"] for p in symbols}) != 1
                    or len({(p["page"], p["primitive"]) for p in symbols}) != len(symbols)):
                continue
            targets[uid] = {"ref": ref, "uid": uid, "units": symbols}
        else:
            targets[uid] = symbols[0]
    if not targets:
        raise EdaError("no unambiguous schematic targets; rerun without --schematic")
    if len(targets) != len(components):
        warnings.append(f"原理图定位覆盖 {len(targets)}/{len(components)} 个器件，未匹配或重复的位号不定位。")
    return {"pages": pages, "targets": targets}


def _location(target, pages, uid, ref):
    keys = ("project", "sheet", "page", "uid", "primitive", "ref")
    if (not isinstance(target, dict)
            or not all(isinstance(target.get(k), str) and target[k] for k in keys)
            or target["uid"] != uid or target["ref"] != ref
            or not all(_coordinate(target.get(k)) for k in ("x", "y"))):
        raise ValueError("invalid schematic target")
    page = pages.get(target["page"]) if isinstance(pages, dict) else None
    if not isinstance(page, dict) or not page.get("title"):
        raise ValueError("missing schematic page")
    location = {key: target[key] for key in (*keys, "x", "y")}
    if target.get("unit"):
        if not isinstance(target["unit"], str):
            raise ValueError("invalid symbol unit")
        location["unit"] = target["unit"]
    return {"location": location, "page": page["title"]}


def locate(report: Path, ref: str, session: str | None = None, *, unit: str | None = None,
           binary: str | None = None, user: str | None = "user", display: str = ":1") -> dict:
    """Resolve a designator. A live selection must identify exactly one graphical unit."""
    data = read_review(report)
    if "review_sha256" in data or data.get("schema_version") == "1.1":
        expected = data.pop("review_sha256", None)
        if not expected or expected != digest(data):
            raise ValueError("review checksum mismatch; rescan before locating a component")
    index = data.get("schematic") if isinstance(data, dict) else None
    if not isinstance(index, dict) or not isinstance(index.get("targets"), dict):
        raise ValueError("expected a .study.json generated with --schematic")
    matches = [(uid, t) for uid, t in index["targets"].items()
               if isinstance(t, dict) and t.get("ref") == ref]
    if len(matches) != 1:
        raise ValueError(f"missing or ambiguous schematic target: {ref}")
    uid, target = matches[0]
    if target.get("uid") != uid:
        raise ValueError("invalid schematic target")
    symbols = target.get("units", [target])
    if not isinstance(symbols, list) or not symbols:
        raise ValueError("invalid schematic target list")
    locations = [_location(s, index.get("pages"), uid, ref) for s in symbols]
    names = [s["location"].get("unit") for s in locations]
    if len(names) > 1:
        if None in names or len(set(names)) != len(names):
            raise ValueError("missing or ambiguous symbol unit")
        if unit is None and session is None:
            return {"ok": True, "live": False, "ref": ref, "locations": locations}
    if unit is not None or len(names) > 1:
        if not unit or unit not in names:
            raise ValueError(f"specify one --unit for {ref}: {names}")
        locations = [locations[names.index(unit)]]
    result = {"ok": True, "live": False, **locations[0]}
    if session is not None:
        if not session.strip():
            raise ValueError("session must not be blank")
        eda = EdaClient(binary=binary, user=user, display=display)
        point = result["location"]
        proof = eda.invoke(session, Path(__file__).parent / "js/locate.js", point, timeout_s=150)
        if not isinstance(proof, dict) or proof.get("selected") != point["primitive"]:
            raise EdaError("no matching selection returned")
        view = proof.get("viewport")
        if (not isinstance(view, dict)
                or not all(_coordinate(view.get(k)) for k in ("left", "right", "bottom", "top"))
                or not view["left"] <= point["x"] <= view["right"]
                or not view["bottom"] <= point["y"] <= view["top"]):
            raise EdaError("no matching viewport returned")
        result.update(live=True, verification=proof)
    return result
