"""Offline supplier-part rating cache.

The cache is a directory of ``<supplier_part>.json`` files. It is read from
disk only; no network access happens at scan time. Invalid and expired entries
are skipped with a warning instead of silently supplying a rating.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .normalize import RatingInputError, parse_positive_rating

RATING_FIELDS = ("voltage_max_v", "power_w", "current_rating_a")


def _parse_fetched_at(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def _validate_entry(
    data: Any,
    path: Path,
    *,
    max_age_days: int | None,
    today: date,
) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(data, dict):
        return None, "expected a JSON object"
    supplier_part = data.get("supplier_part")
    if not isinstance(supplier_part, str) or not supplier_part.strip():
        return None, "supplier_part must be a non-empty string"
    supplier_part = supplier_part.strip()
    if supplier_part != path.stem:
        return None, f"supplier_part {supplier_part!r} does not match filename {path.stem!r}"

    source_url = data.get("source_url")
    if not isinstance(source_url, str) or not source_url.strip():
        return None, "source_url must be a non-empty string"
    fetched_raw = data.get("fetched_at")
    fetched_at = _parse_fetched_at(fetched_raw)
    if fetched_at is None:
        return None, f"invalid fetched_at={fetched_raw!r} (expected an ISO 8601 date)"
    if max_age_days is not None and (today - fetched_at).days > max_age_days:
        return None, f"expired fetched_at={fetched_raw} (max_age_days={max_age_days})"

    notes = data.get("notes", "")
    if notes is None:
        notes = ""
    if not isinstance(notes, str):
        return None, "notes must be a string or null"

    ratings: dict[str, float | None] = {}
    for field in RATING_FIELDS:
        try:
            ratings[field] = parse_positive_rating(data.get(field), field, supplier_part)
        except RatingInputError as exc:
            return None, str(exc)
    if all(value is None for value in ratings.values()):
        return None, "no non-null ratings"

    constraints = {}
    if "working_voltage_rule" in data:
        if data["working_voltage_rule"] != "min_vmax_sqrt_pr":
            return None, "invalid working_voltage_rule"
        mpn = data.get("manufacturer_part")
        resistance = data.get("resistance_ohm")
        power_cap = data.get("max_applicable_power_w")
        if type(power_cap) not in (int, float) or not 0 < power_cap < float("inf"):
            return None, "working voltage requires max_applicable_power_w"
        if (not isinstance(mpn, str) or not mpn.strip() or type(resistance) not in (int, float)
                or not 0 < resistance < float("inf") or ratings["voltage_max_v"] is None):
            return None, "working voltage requires manufacturer_part, resistance_ohm and voltage_max_v"
        constraints = {
            "working_voltage_rule": data["working_voltage_rule"],
            "manufacturer_part": mpn.strip(),
            "resistance_ohm": resistance,
            "max_applicable_power_w": power_cap,
        }

    return {
        **constraints,
        "supplier_part": supplier_part,
        **ratings,
        "source_url": source_url.strip(),
        "fetched_at": str(fetched_raw).strip(),
        "notes": notes.strip(),
    }, ""


def load_part_cache(
    cache_dir: Path,
    *,
    max_age_days: int | None = 365,
    today: date | None = None,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Load and validate every ``<supplier_part>.json`` in ``cache_dir``.

    Returns ``(entries_by_supplier_part, warnings)``. A missing cache directory
    or an invalid/expired file is reported in ``warnings`` and skipped.
    """
    if max_age_days is not None and (
        isinstance(max_age_days, bool)
        or not isinstance(max_age_days, int)
        or max_age_days <= 0
    ):
        raise ValueError(f"max_age_days must be a positive integer or null, got {max_age_days!r}")

    cache_dir = Path(cache_dir)
    if not cache_dir.exists():
        return {}, [f"part cache directory not found: {cache_dir}"]
    if not cache_dir.is_dir():
        return {}, [f"part cache path is not a directory: {cache_dir}"]

    today = today or datetime.now(timezone.utc).date()
    entries: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    for path in sorted(cache_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            warnings.append(f"part cache {path.name}: invalid JSON: {exc}")
            continue
        except OSError as exc:
            warnings.append(f"part cache {path.name}: cannot read file: {exc}")
            continue
        entry, error = _validate_entry(
            data,
            path,
            max_age_days=max_age_days,
            today=today,
        )
        if entry is None:
            warnings.append(f"part cache {path.name}: {error}")
            continue
        entries[entry["supplier_part"]] = entry
    return entries, warnings
