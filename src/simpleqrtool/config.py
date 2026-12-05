"""Typed configuration management with legacy simpleQRtool-NG compatibility."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import qrcode.constants
from PIL import ImageColor

from simpleqrtool.exceptions import ConfigError


class ErrorCorrection(str, Enum):
    """Supported QR code error correction levels.

    Preserves compatibility with legacy ``qrcode.constants`` integers stored in
    original ``simpleQRtool-NG`` ``config.json`` files:
      * ``1`` -> ``L`` (~7%)
      * ``0`` -> ``M`` (~15%)
      * ``3`` -> ``Q`` (~25%)
      * ``2`` -> ``H`` (~30%)
    """

    L = "L"
    M = "M"
    Q = "Q"
    H = "H"

    @classmethod
    def from_any(cls, value: ErrorCorrection | str | int) -> ErrorCorrection:
        """Parse an ErrorCorrection from an enum, letter string, or legacy integer."""
        if isinstance(value, cls):
            return value
        if isinstance(value, bool):
            raise ConfigError(f"Invalid error_correction value: {value!r}")
        if isinstance(value, int):
            legacy_map = {
                1: cls.L,
                0: cls.M,
                3: cls.Q,
                2: cls.H,
            }
            if value in legacy_map:
                return legacy_map[value]
            raise ConfigError(
                f"Invalid integer error_correction {value!r}; "
                "expected 0 (M), 1 (L), 2 (H), or 3 (Q)."
            )
        if isinstance(value, str):
            normalized = value.strip().upper()
            if normalized in cls._value2member_map_:
                return cls(normalized)
            if normalized.isdigit():
                return cls.from_any(int(normalized))
            raise ConfigError(
                f"Invalid error_correction {value!r}; expected one of L, M, Q, H or 0..3."
            )
        raise ConfigError(f"Unsupported error_correction type: {type(value).__name__}")

    def to_qrcode_constant(self) -> int:
        """Return the corresponding ``qrcode.constants.ERROR_CORRECT_*`` integer."""
        mapping = {
            ErrorCorrection.L: qrcode.constants.ERROR_CORRECT_L,
            ErrorCorrection.M: qrcode.constants.ERROR_CORRECT_M,
            ErrorCorrection.Q: qrcode.constants.ERROR_CORRECT_Q,
            ErrorCorrection.H: qrcode.constants.ERROR_CORRECT_H,
        }
        return mapping[self]

    @property
    def label(self) -> str:
        """Human-readable label for UI display."""
        labels = {
            ErrorCorrection.L: "L (7%)",
            ErrorCorrection.M: "M (15%)",
            ErrorCorrection.Q: "Q (25%)",
            ErrorCorrection.H: "H (30%)",
        }
        return labels[self]


def validate_color(value: Any, field_name: str = "color") -> str:
    """Validate that *value* is a non-empty color string accepted by Pillow."""
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{field_name} must be a non-empty color string.")
    cleaned = value.strip()
    try:
        ImageColor.getrgb(cleaned)
    except ValueError as exc:
        raise ConfigError(f"Invalid {field_name} value {value!r}: {exc}") from exc
    return cleaned


def color_to_hex(value: str) -> str:
    """Normalize any valid Pillow color string to lowercase ``#rrggbb``."""
    rgb = ImageColor.getrgb(validate_color(value))
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


@dataclass
class AppConfig:
    """Application settings for QR code rendering and styling."""

    background_color: str = "#ffffff"
    color: str = "#000000"
    error_correction: ErrorCorrection = ErrorCorrection.M
    box_size: int = 10
    border: int = 4

    def __post_init__(self) -> None:
        self.background_color = validate_color(self.background_color, "background_color")
        self.color = validate_color(self.color, "color")
        self.error_correction = ErrorCorrection.from_any(self.error_correction)

        if isinstance(self.box_size, bool) or not isinstance(self.box_size, int):
            raise ConfigError(f"box_size must be an integer, got {self.box_size!r}")
        if not 1 <= self.box_size <= 100:
            raise ConfigError(f"box_size must be between 1 and 100, got {self.box_size}")

        if isinstance(self.border, bool) or not isinstance(self.border, int):
            raise ConfigError(f"border must be an integer, got {self.border!r}")
        if not 0 <= self.border <= 20:
            raise ConfigError(f"border must be between 0 and 20, got {self.border}")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        """Construct an AppConfig from a dictionary, filling missing keys with defaults."""
        if not isinstance(data, dict):
            raise ConfigError("Configuration JSON root must be an object.")
        defaults = cls()
        return cls(
            background_color=data.get("background_color", defaults.background_color),
            color=data.get("color", defaults.color),
            error_correction=data.get("error_correction", defaults.error_correction),
            box_size=data.get("box_size", defaults.box_size),
            border=data.get("border", defaults.border),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to a JSON-friendly dictionary."""
        return {
            "background_color": self.background_color,
            "color": self.color,
            "error_correction": self.error_correction.value,
            "box_size": self.box_size,
            "border": self.border,
        }


def _user_config_dir() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "simpleqrtool-reng"
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config) if xdg_config else Path.home() / ".config"
    return base / "simpleqrtool-reng"


def default_config_path() -> Path:
    """Resolve the active ``config.json`` path.

    Checks ``./config.json`` first, then the repository root ``config.json`` (if present),
    and finally falls back to the user's configuration directory.
    """
    cwd_config = Path.cwd() / "config.json"
    if cwd_config.is_file():
        return cwd_config

    repo_config = Path(__file__).resolve().parents[2] / "config.json"
    if repo_config.is_file():
        return repo_config

    return _user_config_dir() / "config.json"


def load_config(path: Path | str | None = None, *, strict: bool = False) -> AppConfig:
    """Load configuration from *path* (or :func:`default_config_path`).

    When ``strict=False`` and the file does not exist, returns default :class:`AppConfig`.
    Invalid JSON or invalid field values always raise :class:`ConfigError`.
    """
    target = Path(path) if path is not None else default_config_path()
    if not target.exists():
        if strict:
            raise ConfigError(f"Configuration file not found: {target}")
        return AppConfig()

    try:
        raw_text = target.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Failed to read configuration file {target}: {exc}") from exc

    return AppConfig.from_dict(data)


def save_config(config: AppConfig, path: Path | str | None = None) -> Path:
    """Persist *config* as formatted JSON to *path* (or :func:`default_config_path`)."""
    target = Path(path) if path is not None else default_config_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(config.to_dict(), indent=4) + "\n", encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Failed to save configuration file {target}: {exc}") from exc
    return target
