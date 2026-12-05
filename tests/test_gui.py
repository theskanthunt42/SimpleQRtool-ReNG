"""Headless Qt 6 GUI tests for SimpleQRtool-ReNG."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from PySide6.QtWidgets import QFileDialog

from simpleqrtool.config import ErrorCorrection, load_config
from simpleqrtool.core import decode_qr_first, encode_qr
from simpleqrtool.ui.main_window import MainWindow


def test_initial_state_and_mode_switch_regression(qtbot, tmp_path: Path) -> None:
    window = MainWindow(config_path=tmp_path / "config.json")
    qtbot.addWidget(window)

    assert window.mode_t2q_radio.isChecked()
    assert window.size_auto_radio.isChecked()
    assert not window.size_slider.isEnabled()
    assert window.size_slider.maximum() == 40
    assert not window.export_btn.isEnabled()
    assert not window.copy_qr_btn.isEnabled()

    # Regression test: switching Text->QR -> QR->Text -> Text->QR previously crashed
    # with TypeError: 'QPushButton' object is not callable (self.export_exec(True)).
    window.mode_q2t_radio.setChecked(True)
    assert window.current_mode == "q2t"
    assert window.import_btn.isEnabled()
    assert not window.generate_btn.isEnabled()

    window.mode_t2q_radio.setChecked(True)
    assert window.current_mode == "t2q"
    assert window.generate_btn.isEnabled()
    assert not window.import_btn.isEnabled()
    assert not window.size_slider.isEnabled()

    window.size_manual_radio.setChecked(True)
    assert window.size_slider.isEnabled()
    assert window.size_spin.isEnabled()


def test_generate_and_empty_text_handling(qtbot, tmp_path: Path) -> None:
    window = MainWindow(config_path=tmp_path / "config.json")
    qtbot.addWidget(window)

    assert not window.generate_qr()
    assert not window.preview_widget.has_preview()
    assert "enter some text" in window.statusBar().currentMessage().lower()

    window.text_edit.setPlainText("Hello SimpleQRtool-ReNG GUI!")
    assert window.generate_qr()
    assert window.preview_widget.has_preview()
    assert window.export_btn.isEnabled()
    assert window.copy_qr_btn.isEnabled()
    assert "Version" in window.meta_label.text()


def test_import_decode_and_failure_does_not_insert_none(qtbot, tmp_path: Path) -> None:
    window = MainWindow(config_path=tmp_path / "config.json")
    qtbot.addWidget(window)

    qr_path = tmp_path / "sample.png"
    qr_path.write_bytes(encode_qr("Decoded GUI Text").png_bytes)

    assert window.import_and_decode(qr_path)
    assert window.current_mode == "q2t"
    assert window.text_edit.toPlainText() == "Decoded GUI Text"
    assert window.preview_widget.has_preview()

    # Non-QR image should fail cleanly without setting text_edit to "None"
    blank_path = tmp_path / "blank.png"
    Image.new("RGB", (100, 100), "white").save(blank_path)
    window.text_edit.setPlainText("keep-me")
    assert not window.import_and_decode(blank_path)
    assert window.text_edit.toPlainText() == "keep-me"
    assert "Decode failed" in window.meta_label.text()


def test_canceled_file_dialogs_do_not_crash(qtbot, tmp_path: Path, monkeypatch) -> None:
    window = MainWindow(config_path=tmp_path / "config.json")
    qtbot.addWidget(window)

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **kw: ("", ""))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: ("", ""))

    assert not window.import_and_decode(None)
    window.text_edit.setPlainText("Keep generated")
    assert window.generate_qr()
    assert window.export_qr_dialog() is None


def test_export_png_and_svg_with_spaces(qtbot, tmp_path: Path, monkeypatch) -> None:
    window = MainWindow(config_path=tmp_path / "config.json")
    qtbot.addWidget(window)

    window.text_edit.setPlainText("Export Test Payload")
    assert window.generate_qr()

    png_target = tmp_path / "exported qr code.png"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *a, **kw: (str(png_target), "PNG Image (*.png)"),
    )
    exported_png = window.export_qr_dialog()
    assert exported_png == png_target
    assert exported_png.is_file()
    assert decode_qr_first(exported_png).text == "Export Test Payload"
    assert str(exported_png) in window.statusBar().currentMessage()

    svg_target = tmp_path / "exported qr code.svg"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *a, **kw: (str(svg_target), "SVG Vector (*.svg)"),
    )
    exported_svg = window.export_qr_dialog()
    assert exported_svg == svg_target
    assert "<svg" in exported_svg.read_text(encoding="utf-8")


def test_save_config_persists_style_changes(qtbot, tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    window = MainWindow(config_path=cfg_path)
    qtbot.addWidget(window)

    window.fg_color_btn.set_color("#1d4ed8")
    window.bg_color_btn.set_color("#f8fafc")
    idx_h = window.ec_combo.findData(ErrorCorrection.H)
    window.ec_combo.setCurrentIndex(idx_h)
    window.box_size_spin.setValue(14)
    window.border_spin.setValue(2)

    assert window.save_current_config()
    assert cfg_path.is_file()

    persisted = load_config(cfg_path, strict=True)
    assert persisted.color == "#1d4ed8"
    assert persisted.background_color == "#f8fafc"
    assert persisted.error_correction is ErrorCorrection.H
    assert persisted.box_size == 14
    assert persisted.border == 2

    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert raw["error_correction"] == "H"
