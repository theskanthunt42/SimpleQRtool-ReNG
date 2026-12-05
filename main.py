"""Backward-compatible entry point for running SimpleQRtool-ReNG directly."""

from __future__ import annotations

import sys
from pathlib import Path


def _ensure_src_on_path() -> None:
    src_dir = Path(__file__).resolve().parent / "src"
    if src_dir.is_dir() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))


def main() -> int:
    _ensure_src_on_path()
    from simpleqrtool.ui.main_window import launch_gui

    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
