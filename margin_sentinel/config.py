"""Configuration loading and defaults."""

from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path

TOPOLOGY_KEYS = ("enabled", "led_series", "divider")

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
    "capacitor_derating": {},
    # Series-circuit current estimation (topology.py). On by default; each
    # kind can be switched off, or all of them with ``enabled``.
    "topology": {"enabled": True, "led_series": True, "divider": True},
    "part_ratings_cache": {
        "dir": "data/part_ratings",
        "max_age_days": 365,
    },
    "llm": {
        "mode": "none",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key_env": "MARGIN_LLM_API_KEY",
        "timeout_s": 60,
        "max_tokens": 1024,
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


def _finite_number(value: object, where: str, positive: bool) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where} must be a number, got {value!r}")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{where} is outside the numeric range") from exc
    if not math.isfinite(number):
        raise ValueError(f"{where} must be finite, got {value!r}")
    if positive and number <= 0:
        raise ValueError(f"{where} must be greater than 0, got {value!r}")
    return number


def _positive_number(value: object, where: str) -> None:
    if value is None:
        return
    _finite_number(value, where, positive=True)


PIN_IDENTITY = ("supplier_part", "manufacturer", "part", "footprint")


def validate_pin_limits(cfg: dict) -> dict:
    """Only accept explicit, documented pin pairs. No expressions or URL fetching."""
    targets = cfg.get("pin_limits", {})
    if not isinstance(targets, dict):
        raise ValueError("pin_limits must be an object keyed by designator")
    if targets and not cfg.get("checks", {}).get("voltage", True):
        raise ValueError("pin_limits requires checks.voltage")

    def text(value):
        return isinstance(value, str) and bool(value.strip()) and value == value.strip() and value.isprintable()

    for ref, target in targets.items():
        where = f"pin_limits[{ref}]"
        fields = (*PIN_IDENTITY, "source", "section")
        if not text(ref) or not isinstance(target, dict) or set(target) != {*fields, "limits"}:
            raise ValueError(f"{where} requires {', '.join(fields)} and limits")
        for key in fields:
            if not text(target[key]):
                raise ValueError(f"{where}.{key} must be non-empty text")
        if not isinstance(target["limits"], dict) or not target["limits"]:
            raise ValueError(f"{where}.limits must contain named constraints")
        for name, limit in target["limits"].items():
            label = f"{where}.limits[{name}]"
            if not isinstance(name, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,31}", name):
                raise ValueError(f"invalid pin limit name {label}")
            limit_fields = {"positive", "negative", "mode", "max_v"}
            operating = isinstance(limit, dict) and limit.get("mode") == "operating"
            if operating:
                limit_fields.add("min_v")
            if not isinstance(limit, dict) or set(limit) != limit_fields:
                raise ValueError(f"{label} requires exactly {', '.join(sorted(limit_fields))}")
            for side in ("positive", "negative"):
                pin = limit[side]
                if not isinstance(pin, list) or len(pin) != 2 or not all(text(s) for s in pin):
                    raise ValueError(f"{label}.{side} must be [pin number, pin name] as strings")
            if limit["positive"][0] == limit["negative"][0]:
                raise ValueError(f"{label} requires two distinct pins")
            if limit["mode"] not in ("magnitude", "forward", "upper", "operating"):
                raise ValueError(f"{label}.mode must be magnitude, forward, upper or operating")
            high = _finite_number(limit["max_v"], f"{label}.max_v", positive=not operating)
            if operating:
                low = _finite_number(limit["min_v"], f"{label}.min_v", positive=False)
                if low >= high or not math.isfinite(high - low):
                    raise ValueError(f"{label} requires a finite range with min_v < max_v")
    return targets


def _unique_fields(pairs: list, *, source: str = "config") -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate {source} key: {key}")
        result[key] = value
    return result


def _validate(cfg: dict) -> None:
    validate_pin_limits(cfg)
    severity = cfg.get("severity") or {}
    critical_at = _finite_number(severity.get("critical_at"), "severity.critical_at", positive=True)
    violation_at = _finite_number(severity.get("violation_at"), "severity.violation_at", positive=True)
    if critical_at > violation_at:
        raise ValueError(
            f"severity.critical_at ({critical_at}) must not exceed severity.violation_at ({violation_at})"
        )

    for net, value in (cfg.get("rails") or {}).items():
        _finite_number(value, f"rails[{net}]", positive=False)
    if not isinstance(cfg.get("rail_name_patterns"), list):
        raise ValueError("rail_name_patterns must be a list of regular expressions")
    for pattern in cfg["rail_name_patterns"]:
        if not isinstance(pattern, str):
            raise ValueError(f"rail_name_patterns entries must be strings, got {pattern!r}")
        try:
            compiled = re.compile(pattern)
            if compiled.groups not in (1, 2):
                raise ValueError("each rail_name_patterns expression must have one or two capture groups")
        except re.error as exc:
            raise ValueError(f"rail_name_patterns entry {pattern!r} is not a valid regex: {exc}") from exc

    for part, ratings in (cfg.get("part_ratings") or {}).items():
        if not isinstance(ratings, dict):
            raise ValueError(f"part_ratings[{part}] must be an object")
        for field_name in ("voltage_max_v", "power_w", "current_rating_a"):
            _positive_number(ratings.get(field_name), f"part_ratings[{part}].{field_name}")
    cache = cfg.get("part_ratings_cache")
    if cache is not None:
        if not isinstance(cache, dict):
            raise ValueError(f"part_ratings_cache must be an object, got {cache!r}")
        cache_dir = cache.get("dir", "data/part_ratings")
        if not isinstance(cache_dir, str) or not cache_dir.strip():
            raise ValueError(f"part_ratings_cache.dir must be a non-empty string, got {cache_dir!r}")
        max_age_days = cache.get("max_age_days")
        if max_age_days is not None:
            if isinstance(max_age_days, bool) or not isinstance(max_age_days, int):
                raise ValueError(
                    f"part_ratings_cache.max_age_days must be a positive integer or null, "
                    f"got {max_age_days!r}"
                )
            if max_age_days <= 0:
                raise ValueError(
                    f"part_ratings_cache.max_age_days must be greater than 0, got {max_age_days!r}"
                )
    for designator, estimate in (cfg.get("current_estimates") or {}).items():
        _positive_number(estimate, f"current_estimates[{designator}]")

    # Optional per-family capacitor voltage thresholds. Empty by default, so the
    # generic severity.critical_at applies to every capacitor unless configured.
    derating = cfg.get("capacitor_derating")
    if derating is not None:
        if not isinstance(derating, dict):
            raise ValueError(f"capacitor_derating must be an object, got {derating!r}")
        for profile, rule in derating.items():
            where = f"capacitor_derating[{profile}]"
            if not isinstance(rule, dict):
                raise ValueError(f"{where} must be an object, got {rule!r}")
            unknown = set(rule) - {"critical_at"}
            if unknown:
                raise ValueError(f"{where} has unsupported keys {sorted(unknown)}; only critical_at is allowed")
            critical = _finite_number(rule.get("critical_at"), f"{where}.critical_at", positive=True)
            if critical > violation_at:
                raise ValueError(
                    f"{where}.critical_at ({critical}) must not exceed severity.violation_at ({violation_at})"
                )

    topology = cfg.get("topology")
    if topology is not None:
        if not isinstance(topology, dict):
            raise ValueError(f"topology must be an object, got {topology!r}")
        unknown = set(topology) - set(TOPOLOGY_KEYS)
        if unknown:
            raise ValueError(f"topology has unsupported keys {sorted(unknown)}; allowed: {sorted(TOPOLOGY_KEYS)}")
        for key in TOPOLOGY_KEYS:
            if key in topology and not isinstance(topology[key], bool):
                raise ValueError(f"topology.{key} must be a boolean, got {topology[key]!r}")

    llm = cfg.get("llm")
    if llm is not None and not isinstance(llm, dict):
        raise ValueError(f"llm must be an object, got {llm!r}")
    llm = llm or {}
    if llm.get("timeout_s") is not None:
        _positive_number(llm.get("timeout_s"), "llm.timeout_s")
    if llm.get("max_tokens") is not None:
        tokens = _finite_number(llm.get("max_tokens"), "llm.max_tokens", positive=True)
        if tokens != int(tokens):
            raise ValueError(f"llm.max_tokens must be an integer, got {llm.get('max_tokens')!r}")
    if llm.get("user_agent") is not None and not isinstance(llm.get("user_agent"), str):
        raise ValueError(f"llm.user_agent must be a string, got {llm.get('user_agent')!r}")


def load_config(path: str | Path | None) -> dict:
    if path is None:
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        _validate(cfg)
        return cfg
    config_path = Path(path)
    if not config_path.exists():
        raise ValueError(f"config file not found: {config_path}")
    try:
        data = json.loads(config_path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_fields)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in config {config_path}: {exc}") from exc
    except OSError as exc:
        raise ValueError(f"cannot read config {config_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("config must be a JSON object")
    for name in ("checks", "rails", "part_ratings", "severity", "current_estimates"):
        if name in data and not isinstance(data[name], dict):
            raise ValueError(f"{name} must be an object")
    for key, value in data.get("checks", {}).items():
        if not isinstance(value, bool):
            raise ValueError(f"checks.{key} must be a boolean")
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
        "rail_name_patterns": cfg.get("rail_name_patterns"),
        "part_ratings": cfg.get("part_ratings"),
        **({"pin_limits": cfg["pin_limits"]} if cfg.get("pin_limits") else {}),
        "current_estimates": cfg.get("current_estimates"),
        "capacitor_derating": cfg.get("capacitor_derating"),
        "topology": cfg.get("topology"),
        "part_ratings_cache": cfg.get("part_ratings_cache"),
    }
