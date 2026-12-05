"""Command-line interface for SimpleQRtool-ReNG."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from simpleqrtool import __version__
from simpleqrtool.config import AppConfig, ErrorCorrection, load_config
from simpleqrtool.core import decode_qr, encode_qr, export_qr
from simpleqrtool.exceptions import QRToolError


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="simpleqrtool",
        description="SimpleQRtool-ReNG: generate and decode QR codes from GUI or CLI.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"simpleqrtool {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command")

    # gui subcommand
    gui_parser = subparsers.add_parser("gui", help="Launch the Qt 6 desktop GUI.")
    gui_parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to a custom config.json file.",
    )

    # encode subcommand
    enc_parser = subparsers.add_parser("encode", help="Encode text into a QR code file.")
    enc_parser.add_argument(
        "text",
        nargs="?",
        default=None,
        help="Text to encode, or '-' to read from standard input.",
    )
    enc_parser.add_argument(
        "--stdin",
        action="store_true",
        help="Read input text from standard input.",
    )
    enc_parser.add_argument(
        "-o",
        "--output",
        required=True,
        type=Path,
        help="Output image path (.png, .svg, .webp, .jpg, .bmp).",
    )
    enc_parser.add_argument(
        "--encoding",
        default="utf-8",
        help="Payload encoding: utf-8 (default), ascii, or shift_jis.",
    )
    enc_parser.add_argument(
        "--qr-version",
        "--version",
        dest="qr_version",
        type=int,
        default=None,
        help="Manual QR version (1-40). Omit for automatic sizing.",
    )
    enc_parser.add_argument(
        "--ec",
        default=None,
        help="Error correction level: L, M, Q, or H.",
    )
    enc_parser.add_argument(
        "--color",
        default=None,
        help="Foreground color (hex like #000000 or CSS color name).",
    )
    enc_parser.add_argument(
        "--bg",
        default=None,
        help="Background color (hex like #ffffff or CSS color name).",
    )
    enc_parser.add_argument(
        "--box-size",
        type=int,
        default=None,
        help="Pixels per QR module (1-100).",
    )
    enc_parser.add_argument(
        "--border",
        type=int,
        default=None,
        help="Quiet zone border in modules (0-20).",
    )
    enc_parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to a custom config.json file.",
    )

    # decode subcommand
    dec_parser = subparsers.add_parser("decode", help="Decode QR code(s) from an image file.")
    dec_parser.add_argument("image", type=Path, help="Path to the input image file.")
    dec_parser.add_argument(
        "--encoding",
        default=None,
        help="Force payload decoding as utf-8, ascii, or shift_jis.",
    )
    dec_parser.add_argument(
        "--all",
        action="store_true",
        dest="decode_all",
        help="Print all QR codes found in the image (one per line).",
    )

    return parser


def _handle_encode(args: argparse.Namespace) -> int:
    if args.stdin or args.text == "-":
        text = sys.stdin.read()
    elif args.text is not None:
        text = args.text
    else:
        print("Error: provide TEXT, '-', or --stdin to encode.", file=sys.stderr)
        return 2

    cfg = load_config(args.config, strict=(args.config is not None))
    cfg = AppConfig(
        background_color=args.bg if args.bg is not None else cfg.background_color,
        color=args.color if args.color is not None else cfg.color,
        error_correction=(
            ErrorCorrection.from_any(args.ec) if args.ec is not None else cfg.error_correction
        ),
        box_size=args.box_size if args.box_size is not None else cfg.box_size,
        border=args.border if args.border is not None else cfg.border,
    )

    result = encode_qr(
        text,
        cfg,
        version=args.qr_version,
        encoding=args.encoding,
    )
    exported_path = export_qr(result, args.output)
    print(
        f"Exported QR code (v{result.version}, {result.module_count}x{result.module_count}) "
        f"to {exported_path}"
    )
    return 0


def _handle_decode(args: argparse.Namespace) -> int:
    results = decode_qr(args.image, preferred_encoding=args.encoding)
    if args.decode_all:
        for item in results:
            print(item.text)
    else:
        print(results[0].text)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command is None or args.command == "gui":
        from simpleqrtool.ui.main_window import launch_gui

        config_path = getattr(args, "config", None)
        return launch_gui(config_path=config_path)

    try:
        if args.command == "encode":
            return _handle_encode(args)
        if args.command == "decode":
            return _handle_decode(args)
    except QRToolError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    parser.print_help()
    return 2
