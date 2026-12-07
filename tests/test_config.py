from __future__ import annotations

import json
from pathlib import Path

import pytest

from margin_sentinel.config import load_config


def _write(tmp_path, payload: dict):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_missing_config_file_has_a_clear_error(tmp_path):
    with pytest.raises(ValueError, match="config file not found"):
        load_config(tmp_path / "missing.json")


def test_config_rejects_non_finite_rail(tmp_path):
    path = _write(tmp_path, {"rails": {"VCC_5V": float("nan")}})
    with pytest.raises(ValueError, match="must be finite"):
        load_config(path)


def test_config_rejects_critical_above_violation(tmp_path):
    path = _write(tmp_path, {"severity": {"critical_at": 1.2, "violation_at": 1.0}})
    with pytest.raises(ValueError, match="must not exceed"):
        load_config(path)


def test_config_rejects_invalid_rail_regex(tmp_path):
    path = _write(tmp_path, {"rail_name_patterns": ["("]})
    with pytest.raises(ValueError, match="not a valid regex"):
        load_config(path)


def test_config_allows_zero_and_negative_rails(tmp_path):
    path = _write(tmp_path, {"rails": {"GND": 0, "VEE": -12}})
    cfg = load_config(path)
    assert cfg["rails"]["GND"] == 0
    assert cfg["rails"]["VEE"] == -12


def test_config_rejects_invalid_llm_settings(tmp_path):
    with pytest.raises(ValueError, match="llm must be an object"):
        load_config(_write(tmp_path, {"llm": "openai"}))
    with pytest.raises(ValueError, match="llm.max_tokens must be an integer"):
        load_config(_write(tmp_path, {"llm": {"max_tokens": 10.5}}))
    with pytest.raises(ValueError, match="llm.timeout_s must be greater than 0"):
        load_config(_write(tmp_path, {"llm": {"timeout_s": 0}}))
    with pytest.raises(ValueError, match="llm.user_agent must be a string"):
        load_config(_write(tmp_path, {"llm": {"user_agent": 123}}))


def test_config_rejects_invalid_part_ratings_cache(tmp_path):
    with pytest.raises(ValueError, match="part_ratings_cache must be an object"):
        load_config(_write(tmp_path, {"part_ratings_cache": "data/parts"}))
    with pytest.raises(ValueError, match="part_ratings_cache.dir must be a non-empty string"):
        load_config(_write(tmp_path, {"part_ratings_cache": {"dir": ""}}))
    with pytest.raises(ValueError, match="max_age_days must be a positive integer or null"):
        load_config(_write(tmp_path, {"part_ratings_cache": {"max_age_days": 1.5}}))
    with pytest.raises(ValueError, match="max_age_days must be greater than 0"):
        load_config(_write(tmp_path, {"part_ratings_cache": {"max_age_days": 0}}))


def test_config_allows_null_cache_max_age(tmp_path):
    cfg = load_config(_write(tmp_path, {"part_ratings_cache": {"dir": "cache", "max_age_days": None}}))
    assert cfg["part_ratings_cache"] == {"dir": "cache", "max_age_days": None}


# ---- capacitor_derating ---------------------------------------------------------

def test_config_accepts_capacitor_derating_profiles(tmp_path):
    path = _write(tmp_path, {"capacitor_derating": {"tantalum": {"critical_at": 0.5}}})
    cfg = load_config(path)
    assert cfg["capacitor_derating"] == {"tantalum": {"critical_at": 0.5}}


def test_config_rejects_invalid_capacitor_derating(tmp_path):
    with pytest.raises(ValueError, match="capacitor_derating must be an object"):
        load_config(_write(tmp_path, {"capacitor_derating": []}))
    with pytest.raises(ValueError, match=r"capacitor_derating\[tantalum\] must be an object"):
        load_config(_write(tmp_path, {"capacitor_derating": {"tantalum": 0.5}}))
    with pytest.raises(ValueError, match="only critical_at is allowed"):
        load_config(_write(tmp_path, {"capacitor_derating": {"tantalum": {"violation_at": 1.0}}}))
    with pytest.raises(ValueError, match=r"capacitor_derating\[tantalum\].critical_at must be greater than 0"):
        load_config(_write(tmp_path, {"capacitor_derating": {"tantalum": {"critical_at": 0}}}))
    with pytest.raises(ValueError, match="must not exceed severity.violation_at"):
        load_config(_write(tmp_path, {"capacitor_derating": {"tantalum": {"critical_at": 1.5}}}))


def test_shipped_strict_derating_config_loads():
    path = Path(__file__).resolve().parent.parent / "configs" / "strict-derating.json"
    cfg = load_config(path)
    assert set(cfg["capacitor_derating"]) == {"aluminum_electrolytic", "tantalum", "ceramic_class2"}
    assert cfg["rails"] == {"GND": 0.0, "VCC_5V": 5.0, "VIN_40V": 40.0, "VIN_48V": 48.0}


# ---- topology switch -------------------------------------------------------------

def test_topology_switch_defaults_to_on_and_is_reported(tmp_path):
    from margin_sentinel.config import dump_effective_config

    cfg = load_config(None)
    assert cfg["topology"] == {"enabled": True, "led_series": True, "divider": True}
    assert dump_effective_config(cfg)["topology"] == cfg["topology"]

    # a partial override keeps the other switches on
    cfg = load_config(_write(tmp_path, {"topology": {"led_series": False}}))
    assert cfg["topology"] == {"enabled": True, "led_series": False, "divider": True}
    assert dump_effective_config(cfg)["topology"]["led_series"] is False


def test_config_rejects_invalid_topology_switch(tmp_path):
    with pytest.raises(ValueError, match="topology must be an object"):
        load_config(_write(tmp_path, {"topology": True}))
    with pytest.raises(ValueError, match="topology has unsupported keys"):
        load_config(_write(tmp_path, {"topology": {"led": False}}))
    with pytest.raises(ValueError, match="topology.enabled must be a boolean"):
        load_config(_write(tmp_path, {"topology": {"enabled": "no"}}))
    with pytest.raises(ValueError, match="topology.divider must be a boolean"):
        load_config(_write(tmp_path, {"topology": {"divider": 0}}))
