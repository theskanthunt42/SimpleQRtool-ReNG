"""Pure, UI-independent QR code encoding, decoding, and export engine."""

from __future__ import annotations

import io
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import qrcode
import qrcode.exceptions
import zxingcpp
from PIL import Image, UnidentifiedImageError

from simpleqrtool.config import AppConfig, ErrorCorrection, color_to_hex
from simpleqrtool.exceptions import QRDecodeError, QREncodeError, QRExportError

MIN_QR_VERSION = 1
MAX_QR_VERSION = 40
SUPPORTED_IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"})


class TextEncoding(str, Enum):
    """Supported text encodings for QR payload encoding/decoding."""

    UTF8 = "utf-8"
    ASCII = "ascii"
    SHIFT_JIS = "shift_jis"

    @classmethod
    def from_str(cls, value: TextEncoding | str) -> TextEncoding:
        """Normalize an encoding name or alias into a :class:`TextEncoding`."""
        if isinstance(value, cls):
            return value
        if not isinstance(value, str):
            raise ValueError(f"Encoding must be a string, got {type(value).__name__}")

        normalized = value.strip().lower().replace("_", "-")
        aliases = {
            "utf-8": cls.UTF8,
            "utf8": cls.UTF8,
            "ascii": cls.ASCII,
            "us-ascii": cls.ASCII,
            "shift-jis": cls.SHIFT_JIS,
            "shiftjis": cls.SHIFT_JIS,
            "sjis": cls.SHIFT_JIS,
        }
        if normalized in aliases:
            return aliases[normalized]
        raise ValueError(
            f"Unsupported encoding {value!r}; expected utf-8, ascii, or shift_jis."
        )

    @property
    def label(self) -> str:
        """Display name for UI and status messages."""
        labels = {
            TextEncoding.UTF8: "UTF-8",
            TextEncoding.ASCII: "ASCII",
            TextEncoding.SHIFT_JIS: "Shift JIS",
        }
        return labels[self]


@dataclass(frozen=True)
class QREncodeResult:
    """Result returned by :func:`encode_qr`."""

    pil_image: Image.Image
    png_bytes: bytes
    svg_text: str
    version: int
    module_count: int
    byte_length: int
    encoding: TextEncoding
    error_correction: ErrorCorrection


@dataclass(frozen=True)
class QRDecodeResult:
    """Single decoded QR payload returned by :func:`decode_qr`."""

    text: str
    raw_bytes: bytes
    encoding_used: str
    format_name: str


def _build_svg(matrix: list[list[bool]], fg_color: str, bg_color: str, box_size: int) -> str:
    total_modules = len(matrix)
    size_px = total_modules * box_size
    fg_hex = color_to_hex(fg_color)
    bg_hex = color_to_hex(bg_color)

    path_commands = [
        f"M{x},{y}h1v1h-1z"
        for y, row in enumerate(matrix)
        for x, is_dark in enumerate(row)
        if is_dark
    ]
    path_data = "".join(path_commands)

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{size_px}" height="{size_px}" '
        f'viewBox="0 0 {total_modules} {total_modules}" '
        f'shape-rendering="crispEdges">\n'
        f'  <rect width="{total_modules}" height="{total_modules}" fill="{bg_hex}"/>\n'
        f'  <path d="{path_data}" fill="{fg_hex}"/>\n'
        "</svg>\n"
    )


def encode_qr(
    text: str,
    config: AppConfig | None = None,
    *,
    version: int | None = None,
    encoding: TextEncoding | str = TextEncoding.UTF8,
) -> QREncodeResult:
    """Encode *text* into a QR code image and SVG using *config*.

    When *version* is ``None`` (Auto mode), the smallest fitting QR version (1-40)
    is selected automatically. When *version* is an integer 1..40 (Manual mode),
    that exact QR version is enforced.
    """
    if not text:
        raise QREncodeError("Input text cannot be empty.")

    cfg = config if config is not None else AppConfig()

    try:
        enc = TextEncoding.from_str(encoding)
    except ValueError as exc:
        raise QREncodeError(str(exc)) from exc

    if version is not None:
        if isinstance(version, bool) or not isinstance(version, int):
            raise QREncodeError(f"QR version must be an integer between 1 and 40, got {version!r}.")
        if not MIN_QR_VERSION <= version <= MAX_QR_VERSION:
            raise QREncodeError(
                f"QR version must be between {MIN_QR_VERSION} and {MAX_QR_VERSION}, got {version}."
            )

    try:
        raw_bytes = text.encode(enc.value)
    except UnicodeEncodeError as exc:
        raise QREncodeError(
            f"Text cannot be encoded as {enc.label}: {exc.reason} (at position {exc.start})."
        ) from exc

    qr = qrcode.QRCode(
        version=version,
        error_correction=cfg.error_correction.to_qrcode_constant(),
        box_size=cfg.box_size,
        border=cfg.border,
    )
    qr.add_data(raw_bytes)

    try:
        qr.make(fit=(version is None))
    except (qrcode.exceptions.DataOverflowError, ValueError) as exc:
        raise QREncodeError(
            f"Text ({len(raw_bytes)} bytes) exceeds capacity for QR version {version} "
            f"with error correction {cfg.error_correction.value}."
        ) from exc

    pil_image = qr.make_image(fill_color=cfg.color, back_color=cfg.background_color).convert("RGB")
    png_buffer = io.BytesIO()
    pil_image.save(png_buffer, format="PNG")
    svg_text = _build_svg(qr.get_matrix(), cfg.color, cfg.background_color, cfg.box_size)

    resolved_version = int(qr.version)
    return QREncodeResult(
        pil_image=pil_image,
        png_bytes=png_buffer.getvalue(),
        svg_text=svg_text,
        version=resolved_version,
        module_count=int(qr.modules_count),
        byte_length=len(raw_bytes),
        encoding=enc,
        error_correction=cfg.error_correction,
    )


def _open_image(source: Path | str | bytes | Image.Image) -> Image.Image:
    if isinstance(source, Image.Image):
        img = source.copy()
    elif isinstance(source, bytes):
        if not source:
            raise QRDecodeError("Image data is empty.")
        try:
            with Image.open(io.BytesIO(source)) as opened:
                img = opened.copy()
        except (OSError, UnidentifiedImageError) as exc:
            raise QRDecodeError(f"Unable to read image bytes: {exc}") from exc
    elif isinstance(source, (Path, str)):
        path = Path(source)
        if not path.is_file():
            raise QRDecodeError(f"Image file not found: {path}")
        try:
            with Image.open(path) as opened:
                img = opened.copy()
        except (OSError, UnidentifiedImageError) as exc:
            raise QRDecodeError(f"Unable to open image {path}: {exc}") from exc
    else:
        raise QRDecodeError(f"Unsupported image source type: {type(source).__name__}")

    # Composite transparent images over white so dark QR modules aren't lost on black alpha.
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(background, rgba).convert("RGB")

    return img.convert("RGB")


def _decode_payload_bytes(
    raw_bytes: bytes,
    fallback_text: str,
    preferred_encoding: TextEncoding | None,
) -> tuple[str, str]:
    if preferred_encoding is not None:
        try:
            return raw_bytes.decode(preferred_encoding.value, errors="strict"), (
                preferred_encoding.value
            )
        except UnicodeDecodeError as exc:
            raise QRDecodeError(
                f"Decoded QR bytes cannot be decoded as {preferred_encoding.label}: {exc.reason}"
            ) from exc

    for candidate in (TextEncoding.UTF8, TextEncoding.SHIFT_JIS):
        try:
            return raw_bytes.decode(candidate.value, errors="strict"), candidate.value
        except UnicodeDecodeError:
            continue

    if fallback_text:
        return fallback_text, "zxing-auto"

    return raw_bytes.decode("latin-1"), "latin-1"


def decode_qr(
    source: Path | str | bytes | Image.Image,
    *,
    preferred_encoding: TextEncoding | str | None = None,
) -> list[QRDecodeResult]:
    """Decode all QR codes found in *source*.

    Raises :class:`QRDecodeError` if the image cannot be opened, contains no QR code,
    or fails strict decoding under *preferred_encoding*.
    """
    pref_enc: TextEncoding | None = None
    if preferred_encoding is not None:
        try:
            pref_enc = TextEncoding.from_str(preferred_encoding)
        except ValueError as exc:
            raise QRDecodeError(str(exc)) from exc

    rgb_image = _open_image(source)
    barcodes = zxingcpp.read_barcodes(
        rgb_image,
        formats=zxingcpp.BarcodeFormat.QRCode,
        try_rotate=True,
        try_downscale=True,
        try_invert=True,
    )
    if not barcodes:
        raise QRDecodeError("No QR code found in image.")

    results: list[QRDecodeResult] = []
    for barcode in barcodes:
        raw_bytes = bytes(barcode.bytes)
        text, encoding_used = _decode_payload_bytes(raw_bytes, barcode.text, pref_enc)
        results.append(
            QRDecodeResult(
                text=text,
                raw_bytes=raw_bytes,
                encoding_used=encoding_used,
                format_name=str(barcode.format),
            )
        )
    return results


def decode_qr_first(
    source: Path | str | bytes | Image.Image,
    *,
    preferred_encoding: TextEncoding | str | None = None,
) -> QRDecodeResult:
    """Decode and return the first QR code found in *source*."""
    return decode_qr(source, preferred_encoding=preferred_encoding)[0]


def export_qr(result: QREncodeResult, destination: Path | str) -> Path:
    """Export *result* to *destination* (``.png``, ``.svg``, ``.webp``, ``.jpg``, ``.bmp``).

    Defaults to ``.png`` if *destination* has no file extension.
    """
    if not str(destination).strip():
        raise QRExportError("Export destination path cannot be empty.")

    dest_path = Path(destination)
    if not dest_path.suffix:
        dest_path = dest_path.with_suffix(".png")

    suffix = dest_path.suffix.lower()
    try:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        if suffix == ".svg":
            dest_path.write_text(result.svg_text, encoding="utf-8")
        elif suffix == ".png":
            dest_path.write_bytes(result.png_bytes)
        elif suffix in {".jpg", ".jpeg"}:
            result.pil_image.convert("RGB").save(dest_path, format="JPEG", quality=95)
        elif suffix == ".webp":
            result.pil_image.save(dest_path, format="WEBP", lossless=True)
        elif suffix == ".bmp":
            result.pil_image.save(dest_path, format="BMP")
        else:
            raise QRExportError(
                f"Unsupported export format {dest_path.suffix!r}; "
                "use .png, .svg, .webp, .jpg, or .bmp."
            )
    except OSError as exc:
        raise QRExportError(f"Failed to export QR code to {dest_path}: {exc}") from exc

    return dest_path
