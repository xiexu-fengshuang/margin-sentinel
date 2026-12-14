"""Offline reruns of a frozen review, without consulting EDA, caches or a model."""
from __future__ import annotations

import json
from pathlib import Path

from . import __version__
from .config import _finite_number
from .normalize import Component
from .review import comparison, digest
from .study import _unique, export_study, load_study, run_study, validate_targets


def read_review(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".html":
        # Treat the file as text only. No scripts, resources or paths are followed.
        marker = '<script id="payload" type="application/json">'
        if raw.count(marker) != 1:
            raise ValueError("not a MarginSentinel review HTML file")
        raw, end, _ = raw.partition(marker)[2].partition("</script>")
        if not end:
            raise ValueError("incomplete review HTML")
    data = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object in {path.name}")
    return data


def _read_rails(path: Path, expected: str) -> dict:
    payload = read_review(path)
    if set(payload) != {"review_sha256", "rails"} or not isinstance(payload["rails"], dict):
        raise ValueError("inputs must contain review_sha256 and rails")
    if payload["review_sha256"] != expected:
        raise ValueError("inputs belong to a different review")
    return payload["rails"]


def verified_review(report: Path) -> tuple[dict, str]:
    old = read_review(report)
    expected = old.pop("review_sha256", None)
    if old.get("schema_version") != "1.1" or not expected or "snapshot" not in old:
        raise ValueError("use a .study.json from scan --review, --schematic or --study (v0.9+)")
    if old.get("version") != __version__:
        raise ValueError(f"review version differs from {__version__}; rescan the design")
    if digest(old) != expected:
        raise ValueError("review checksum mismatch; rescan the design")
    return old, expected


def restore_components(snapshot: dict) -> dict[str, Component]:
    records = snapshot["components"]
    components = {r["component_id"]: Component(**r) for r in records}
    if not components or len(components) != len(records):
        raise ValueError("empty or duplicate components")
    return components


def recheck(report: Path, out: Path, *, rails: dict | None = None,
            inputs: Path | None = None, study: Path | None = None) -> dict:
    """Recalculate under the same rule version and retain the source digest."""
    old, expected = verified_review(report)
    updates = _read_rails(inputs, expected) if inputs else {}
    if rails:
        if updates.keys() & rails.keys():
            raise ValueError("duplicate network in --inputs and --rail")
        updates.update(rails)
    if not updates and not study:
        raise ValueError("supply --rail, --inputs or a replacement --study")
    for net, value in updates.items():
        if not isinstance(net, str) or not net.strip():
            raise ValueError("empty rail name")
        _finite_number(value, f"rail {net}", positive=False)
    replacement = load_study(study, False)
    try:
        snapshot = old["snapshot"]
        components = restore_components(snapshot)
        nets = {n for c in components.values() for n in c.pins.values() if n and n != "<unconnected>"}
        if missing := updates.keys() - nets:
            raise ValueError(f"unknown nets: {sorted(missing)}")
        plan = replacement or old["plan"]
        settings = {**old["config"], "rails": {**old["config"]["rails"], **updates}}
        cfg = {**settings, "_review_defaults": snapshot["defaults"]}
        validate_targets(plan, components, cfg)
        data = run_study(plan, components, cfg)
        if "schematic" in old:
            data["schematic"] = old["schematic"]
        change = comparison(old["original"], data["original"])
        change.update(parent_sha256=expected, rails=updates,
                      plan_changed=old["plan_sha256"] != data["plan_sha256"],
                      previous=old["original"]["summary"])
        data["recheck"] = change
        metadata = {"project": {"name": old["project"]}, "config": settings,
                    "warnings": old["warnings"], "llm": {"extractions": old["extractions"]}}
    except (KeyError, IndexError, TypeError, AttributeError, ArithmeticError) as exc:
        raise ValueError(f"invalid review snapshot: {exc}") from exc

    name = "review-" + digest([expected, updates, plan])[:16]
    out = out.resolve()
    for ext in ("json", "html"):
        target = out / f"{name}.study.{ext}"
        if target.exists() and any(p and target.samefile(p) for p in (report, inputs, study)):
            raise ValueError("refusing to overwrite review inputs")
    out.mkdir(parents=True, exist_ok=True)
    files = export_study(data, metadata, out, name)
    return {
        "ok": True, "verdict": files["original"]["verdict"], "summary": files["original"],
        "baseline": data["original"]["runs"][0]["summary"], "study": files,
        "recheck": {k: v for k, v in change.items() if k != "changes"},
        "warnings": old["warnings"],
    }
