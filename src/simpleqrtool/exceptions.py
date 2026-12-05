"""Custom exception hierarchy for SimpleQRtool-ReNG."""

from __future__ import annotations


class QRToolError(Exception):
    """Base exception for all SimpleQRtool-ReNG errors."""


class ConfigError(QRToolError):
    """Raised when configuration loading, validation, or saving fails."""


class QREncodeError(QRToolError):
    """Raised when QR code generation fails."""


class QRDecodeError(QRToolError):
    """Raised when QR code decoding fails."""


class QRExportError(QRToolError):
    """Raised when exporting a generated QR code fails."""
