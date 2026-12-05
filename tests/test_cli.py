"""Tests for the SimpleQRtool-ReNG CLI."""

from __future__ import annotations

import io
from pathlib import Path

from simpleqrtool import cli


def test_cli_encode_and_decode_png(tmp_path: Path, capsys) -> None:
    out_png = tmp_path / "cli test.png"
    rc = cli.main(["encode", "Hello CLI QR!", "-o", str(out_png), "--ec", "H"])
    assert rc == 0
    assert out_png.is_file()
    capsys.readouterr()

    rc_dec = cli.main(["decode", str(out_png)])
    assert rc_dec == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "Hello CLI QR!"


def test_cli_encode_svg_and_stdin(tmp_path: Path, monkeypatch, capsys) -> None:
    out_svg = tmp_path / "from_stdin.svg"
    monkeypatch.setattr("sys.stdin", io.StringIO("Stdin payload 123"))

    rc = cli.main(
        ["encode", "--stdin", "-o", str(out_svg), "--color", "#111827", "--bg", "#f8fafc"]
    )
    assert rc == 0
    assert out_svg.is_file()
    content = out_svg.read_text(encoding="utf-8")
    assert "<svg" in content
    assert "#111827" in content
    capsys.readouterr()


def test_cli_error_exit_codes(tmp_path: Path, capsys) -> None:
    missing = tmp_path / "nope.png"
    assert cli.main(["decode", str(missing)]) == 1

    out_png = tmp_path / "bad_ver.png"
    assert cli.main(["encode", "abc", "-o", str(out_png), "--qr-version", "42"]) == 1
    err = capsys.readouterr().err
    assert "Error:" in err
