from __future__ import annotations

import json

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
