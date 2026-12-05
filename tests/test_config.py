"""Tests for configuration loading, validation, and legacy compatibility."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from simpleqrtool.config import AppConfig, ErrorCorrection, load_config, save_config
from simpleqrtool.exceptions import ConfigError


@pytest.mark.parametrize(
    ("raw_ec", "expected"),
    [
        (0, ErrorCorrection.M),
        (1, ErrorCorrection.L),
        (2, ErrorCorrection.H),
        (3, ErrorCorrection.Q),
        ("l", ErrorCorrection.L),
        ("M", ErrorCorrection.M),
        ("q", ErrorCorrection.Q),
        ("H", ErrorCorrection.H),
        ("0", ErrorCorrection.M),
    ],
)
def test_error_correction_parsing(raw_ec: int | str, expected: ErrorCorrection) -> None:
    assert ErrorCorrection.from_any(raw_ec) is expected


def test_load_legacy_simpleqrtool_ng_config(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(
        json.dumps(
            {
                "background_color": "white",
                "color": "black",
                "error_correction": 0,
                "box_size": 10,
                "border": 4,
            }
        ),
        encoding="utf-8",
    )

    loaded = load_config(cfg_path, strict=True)
    assert loaded.background_color == "white"
    assert loaded.color == "black"
    assert loaded.error_correction is ErrorCorrection.M
    assert loaded.box_size == 10
    assert loaded.border == 4


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "nested" / "config.json"
    original = AppConfig(
        background_color="#f8fafc",
        color="#0f172a",
        error_correction=ErrorCorrection.H,
        box_size=12,
        border=2,
    )
    saved = save_config(original, cfg_path)
    assert saved == cfg_path
    assert load_config(cfg_path, strict=True) == original


def test_missing_config_non_strict_returns_defaults(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.json"
    assert load_config(missing, strict=False) == AppConfig()
    with pytest.raises(ConfigError):
        load_config(missing, strict=True)


def test_invalid_json_raises_config_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "config.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(bad_file)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"color": "not-a-real-color"},
        {"background_color": ""},
        {"error_correction": 99},
        {"error_correction": "X"},
        {"box_size": 0},
        {"box_size": 101},
        {"border": -1},
        {"border": 21},
    ],
)
def test_invalid_config_values_raise_config_error(kwargs: dict) -> None:
    with pytest.raises(ConfigError):
        AppConfig(**kwargs)
