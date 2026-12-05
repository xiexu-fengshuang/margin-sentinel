"""Configuration loading and defaults."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

DEFAULT_CONFIG: dict = {
    "name": "default",
    "severity": {"violation_at": 1.0, "critical_at": 0.8},
    "checks": {"voltage": True, "power": True, "current": True},
    "rails": {},
    "rail_name_patterns": [
        r"^(?:VCC|VDD|VIN|VBUS|VSYS|VOUT|VREF|\+)?[_-]?(\d+)V(\d+)$",
        r"^(?:VCC|VDD|VIN|VBUS|VSYS|VOUT|VREF|\+)?[_-]?(\d+(?:\.\d+)?)V$",
    ],
    "part_ratings": {},
    "current_estimates": {},
    "llm": {
        "mode": "none",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key_env": "MARGIN_LLM_API_KEY",
        "timeout_s": 60,
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _positive_number(value: object, where: str) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where} must be a positive number or null, got {value!r}")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{where} must be greater than 0, got {value!r}")


def _validate(cfg: dict) -> None:
    for part, ratings in (cfg.get("part_ratings") or {}).items():
        if not isinstance(ratings, dict):
            raise ValueError(f"part_ratings[{part}] must be an object")
        for field_name in ("voltage_max_v", "power_w", "current_rating_a"):
            _positive_number(ratings.get(field_name), f"part_ratings[{part}].{field_name}")
    for designator, estimate in (cfg.get("current_estimates") or {}).items():
        _positive_number(estimate, f"current_estimates[{designator}]")


def load_config(path: str | Path | None) -> dict:
    if path is None:
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        _validate(cfg)
        return cfg
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    cfg = _deep_merge(DEFAULT_CONFIG, data)
    _validate(cfg)
    return cfg


def dump_effective_config(cfg: dict) -> dict:
    """Return a JSON-safe subset of the config for report metadata."""
    return {
        "name": cfg.get("name"),
        "severity": cfg.get("severity"),
        "checks": cfg.get("checks"),
        "rails": cfg.get("rails"),
        "part_ratings": cfg.get("part_ratings"),
        "current_estimates": cfg.get("current_estimates"),
    }
