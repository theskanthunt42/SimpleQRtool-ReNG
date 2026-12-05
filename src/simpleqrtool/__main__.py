"""Allow ``python -m simpleqrtool`` execution."""

from __future__ import annotations

from simpleqrtool.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
