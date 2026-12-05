"""Tests for QR encoding, decoding, and file export."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PIL import Image

from simpleqrtool.config import AppConfig, ErrorCorrection
from simpleqrtool.core import (
    TextEncoding,
    decode_qr,
    decode_qr_first,
    encode_qr,
    export_qr,
)
from simpleqrtool.exceptions import QRDecodeError, QREncodeError, QRExportError


@pytest.mark.parametrize(
    ("text", "encoding"),
    [
        ("https://github.com/theskanthunt42/simpleQRtool-NG", TextEncoding.ASCII),
        ("Héllo 世界 🚀 QR!", TextEncoding.UTF8),
        ("こんにちは", TextEncoding.SHIFT_JIS),
    ],
)
def test_encode_decode_roundtrip_encodings(text: str, encoding: TextEncoding) -> None:
    encoded = encode_qr(text, encoding=encoding)
    decoded = decode_qr_first(encoded.png_bytes, preferred_encoding=encoding)
    assert decoded.text == text
    assert decoded.encoding_used == encoding.value


def test_auto_vs_manual_version_enforcement() -> None:
    auto_res = encode_qr("hello", version=None)
    assert auto_res.version == 1
    assert auto_res.module_count == 21

    manual_res = encode_qr("hello", version=5)
    assert manual_res.version == 5
    assert manual_res.module_count == 37


@pytest.mark.parametrize("bad_version", [0, -1, 41, 42, True])
def test_invalid_version_raises_encode_error(bad_version: int | bool) -> None:
    with pytest.raises(QREncodeError):
        encode_qr("hello", version=bad_version)  # type: ignore[arg-type]


def test_empty_text_raises_encode_error() -> None:
    with pytest.raises(QREncodeError):
        encode_qr("")


def test_manual_version_overflow_raises_encode_error() -> None:
    long_text = "A" * 200
    with pytest.raises(QREncodeError):
        encode_qr(long_text, version=1)


def test_unencodable_ascii_raises_encode_error() -> None:
    with pytest.raises(QREncodeError):
        encode_qr("こんにちは", encoding=TextEncoding.ASCII)


def test_custom_and_inverted_colors_roundtrip() -> None:
    cfg = AppConfig(
        background_color="#1e293b",
        color="#ffffff",
        error_correction=ErrorCorrection.H,
        box_size=8,
        border=4,
    )
    encoded = encode_qr("Inverted QR payload", cfg)
    decoded = decode_qr_first(encoded.pil_image)
    assert decoded.text == "Inverted QR payload"


def test_svg_export_valid_xml_and_colors(tmp_path: Path) -> None:
    cfg = AppConfig(background_color="white", color="navy", box_size=10, border=4)
    encoded = encode_qr("SVG test", cfg)
    svg_path = export_qr(encoded, tmp_path / "my qr (test) $1.svg")
    assert svg_path.is_file()

    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    assert root.tag.endswith("svg")
    rects = [el for el in root if el.tag.endswith("rect")]
    paths = [el for el in root if el.tag.endswith("path")]
    assert len(rects) == 1
    assert rects[0].attrib["fill"] == "#ffffff"
    assert len(paths) == 1
    assert paths[0].attrib["fill"] == "#000080"
    assert len(paths[0].attrib["d"]) > 0


def test_export_filenames_with_spaces_and_metacharacters(tmp_path: Path) -> None:
    encoded = encode_qr("Safe path test")
    png_path = export_qr(encoded, tmp_path / "my qr (test) $1 & more.png")
    assert png_path.is_file()
    assert decode_qr_first(png_path).text == "Safe path test"


def test_export_unsupported_extension_raises_error(tmp_path: Path) -> None:
    encoded = encode_qr("bad ext")
    with pytest.raises(QRExportError):
        export_qr(encoded, tmp_path / "output.tiff")


def test_decode_blank_image_and_missing_file(tmp_path: Path) -> None:
    blank = tmp_path / "blank.png"
    Image.new("RGB", (120, 120), "white").save(blank)
    with pytest.raises(QRDecodeError):
        decode_qr(blank)

    with pytest.raises(QRDecodeError):
        decode_qr(tmp_path / "missing.png")
