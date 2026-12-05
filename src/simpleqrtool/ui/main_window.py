"""Modern PySide6 Qt 6 main window for SimpleQRtool-ReNG."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from simpleqrtool import __version__
from simpleqrtool.config import (
    AppConfig,
    ErrorCorrection,
    default_config_path,
    load_config,
    save_config,
)
from simpleqrtool.core import (
    MAX_QR_VERSION,
    MIN_QR_VERSION,
    QREncodeResult,
    TextEncoding,
    decode_qr_first,
    encode_qr,
    export_qr,
)
from simpleqrtool.exceptions import ConfigError, QRToolError
from simpleqrtool.ui.styles import APP_STYLESHEET
from simpleqrtool.ui.widgets import ColorPickerButton, QRPreviewWidget, extract_dropped_image_path

logger = logging.getLogger("simpleqrtool")


class MainWindow(QMainWindow):
    """Main desktop window for generating and decoding QR codes."""

    def __init__(self, config_path: Path | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config_path = config_path if config_path is not None else default_config_path()
        self.last_directory = Path.cwd()
        self.last_result: QREncodeResult | None = None
        self.current_mode = "t2q"
        self.current_encoding = TextEncoding.UTF8
        self.is_auto_size = True

        self._initial_config_warning: str | None = None
        try:
            self._config = load_config(self.config_path, strict=False)
        except ConfigError as exc:
            logger.warning("Failed to load config %s: %s", self.config_path, exc)
            self._config = AppConfig()
            self._initial_config_warning = f"Loaded default settings ({exc})"

        self.setWindowTitle("SimpleQRtool-ReNG")
        self.resize(840, 560)
        self.setMinimumSize(680, 480)
        self.setAcceptDrops(True)

        self._build_ui()
        self._build_menus()
        self._connect_signals()
        self._apply_config_to_widgets(self._config)
        self._apply_mode("t2q")
        self._update_text_counter()

        if self._initial_config_warning:
            self.statusBar().showMessage(self._initial_config_warning, 5000)
        else:
            self.statusBar().showMessage("Ready", 2500)

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(16, 14, 16, 14)
        root_layout.setSpacing(16)

        # --- Left column: Mode, Text Input/Output, Encoding/Version, Appearance ---
        left_layout = QVBoxLayout()
        left_layout.setSpacing(10)

        # Mode switcher
        mode_row = QHBoxLayout()
        mode_label = QLabel("Mode:")
        mode_label.setStyleSheet("font-weight: 600;")
        self.mode_t2q_radio = QRadioButton("Text → QR")
        self.mode_q2t_radio = QRadioButton("QR → Text")
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.mode_t2q_radio)
        self.mode_group.addButton(self.mode_q2t_radio)
        self.mode_t2q_radio.setChecked(True)

        mode_row.addWidget(mode_label)
        mode_row.addWidget(self.mode_t2q_radio)
        mode_row.addWidget(self.mode_q2t_radio)
        mode_row.addStretch()
        left_layout.addLayout(mode_row)

        # Text editor header + quick clipboard buttons
        text_header = QHBoxLayout()
        self.text_label = QLabel("Text Payload (Input / Decoded Output)")
        self.text_label.setStyleSheet("font-weight: 600;")
        self.text_count_label = QLabel("0 chars · 0 bytes")
        self.text_count_label.setObjectName("metaLabel")
        text_header.addWidget(self.text_label)
        text_header.addStretch()
        text_header.addWidget(self.text_count_label)
        left_layout.addLayout(text_header)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText("Enter text, URL, or payload to encode…")
        self.text_edit.setMinimumHeight(110)
        left_layout.addWidget(self.text_edit, stretch=1)

        text_tools = QHBoxLayout()
        self.copy_text_btn = QPushButton("Copy Text")
        self.paste_text_btn = QPushButton("Paste")
        self.clear_text_btn = QPushButton("Clear")
        text_tools.addWidget(self.copy_text_btn)
        text_tools.addWidget(self.paste_text_btn)
        text_tools.addWidget(self.clear_text_btn)
        text_tools.addStretch()
        left_layout.addLayout(text_tools)

        # Encoding + QR Version row
        enc_ver_row = QHBoxLayout()
        enc_ver_row.setSpacing(12)

        self.encoding_group = QGroupBox("Encoding")
        enc_layout = QVBoxLayout(self.encoding_group)
        self.encoding_utf8_radio = QRadioButton("UTF-8")
        self.encoding_ascii_radio = QRadioButton("ASCII")
        self.encoding_shift_radio = QRadioButton("Shift JIS")
        self.encoding_btn_group = QButtonGroup(self)
        self.encoding_btn_group.addButton(self.encoding_utf8_radio)
        self.encoding_btn_group.addButton(self.encoding_ascii_radio)
        self.encoding_btn_group.addButton(self.encoding_shift_radio)
        self.encoding_utf8_radio.setChecked(True)
        enc_layout.addWidget(self.encoding_utf8_radio)
        enc_layout.addWidget(self.encoding_ascii_radio)
        enc_layout.addWidget(self.encoding_shift_radio)
        enc_layout.addStretch()
        enc_ver_row.addWidget(self.encoding_group)

        self.size_group = QGroupBox("QR Version (Size)")
        size_layout = QVBoxLayout(self.size_group)
        size_radio_row = QHBoxLayout()
        self.size_auto_radio = QRadioButton("Auto")
        self.size_manual_radio = QRadioButton("Manual")
        self.size_btn_group = QButtonGroup(self)
        self.size_btn_group.addButton(self.size_auto_radio)
        self.size_btn_group.addButton(self.size_manual_radio)
        self.size_auto_radio.setChecked(True)
        size_radio_row.addWidget(self.size_auto_radio)
        size_radio_row.addWidget(self.size_manual_radio)
        size_radio_row.addStretch()
        size_layout.addLayout(size_radio_row)

        slider_row = QHBoxLayout()
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(MIN_QR_VERSION, MAX_QR_VERSION)
        self.size_slider.setValue(1)
        self.size_slider.setEnabled(False)
        self.size_spin = QSpinBox()
        self.size_spin.setRange(MIN_QR_VERSION, MAX_QR_VERSION)
        self.size_spin.setValue(1)
        self.size_spin.setEnabled(False)
        slider_row.addWidget(self.size_slider, stretch=1)
        slider_row.addWidget(self.size_spin)
        size_layout.addLayout(slider_row)
        size_layout.addStretch()
        enc_ver_row.addWidget(self.size_group, stretch=1)

        left_layout.addLayout(enc_ver_row)

        # Appearance & Options
        self.style_group = QGroupBox("Appearance & Options")
        style_form = QFormLayout(self.style_group)
        style_form.setSpacing(8)

        colors_row = QHBoxLayout()
        self.fg_color_btn = ColorPickerButton("#000000")
        self.bg_color_btn = ColorPickerButton("#ffffff")
        self.swap_colors_btn = QPushButton("Swap")
        self.reset_style_btn = QPushButton("Reset")
        colors_row.addWidget(QLabel("FG:"))
        colors_row.addWidget(self.fg_color_btn)
        colors_row.addWidget(QLabel("BG:"))
        colors_row.addWidget(self.bg_color_btn)
        colors_row.addWidget(self.swap_colors_btn)
        colors_row.addWidget(self.reset_style_btn)
        colors_row.addStretch()
        style_form.addRow("Colors:", colors_row)

        opts_row = QHBoxLayout()
        self.ec_combo = QComboBox()
        for level in ErrorCorrection:
            self.ec_combo.addItem(level.label, userData=level)

        self.box_size_spin = QSpinBox()
        self.box_size_spin.setRange(1, 40)
        self.box_size_spin.setSuffix(" px")

        self.border_spin = QSpinBox()
        self.border_spin.setRange(0, 20)
        self.border_spin.setSuffix(" mod")

        self.save_config_btn = QPushButton("Save Config")

        opts_row.addWidget(self.ec_combo)
        opts_row.addWidget(QLabel("Box:"))
        opts_row.addWidget(self.box_size_spin)
        opts_row.addWidget(QLabel("Border:"))
        opts_row.addWidget(self.border_spin)
        opts_row.addStretch()
        opts_row.addWidget(self.save_config_btn)
        style_form.addRow("Error Corr.:", opts_row)

        left_layout.addWidget(self.style_group)
        root_layout.addLayout(left_layout, stretch=3)

        # --- Right column: Preview & Primary Actions ---
        right_layout = QVBoxLayout()
        right_layout.setSpacing(10)

        preview_title = QLabel("QR Code Preview")
        preview_title.setStyleSheet("font-weight: 600;")
        right_layout.addWidget(preview_title)

        self.preview_widget = QRPreviewWidget()
        right_layout.addWidget(self.preview_widget, stretch=1)

        self.meta_label = QLabel("No QR code generated yet")
        self.meta_label.setObjectName("metaLabel")
        self.meta_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.meta_label.setWordWrap(True)
        right_layout.addWidget(self.meta_label)

        primary_row = QHBoxLayout()
        self.generate_btn = QPushButton("Generate QR")
        self.generate_btn.setObjectName("primaryButton")
        self.export_btn = QPushButton("Export…")
        self.export_btn.setEnabled(False)
        self.copy_qr_btn = QPushButton("Copy QR")
        self.copy_qr_btn.setEnabled(False)
        primary_row.addWidget(self.generate_btn, stretch=2)
        primary_row.addWidget(self.copy_qr_btn, stretch=1)
        primary_row.addWidget(self.export_btn, stretch=1)
        right_layout.addLayout(primary_row)

        decode_row = QHBoxLayout()
        self.import_btn = QPushButton("Import Image…")
        self.import_btn.setEnabled(False)
        self.paste_image_btn = QPushButton("Paste Image")
        self.paste_image_btn.setEnabled(False)
        decode_row.addWidget(self.import_btn)
        decode_row.addWidget(self.paste_image_btn)
        right_layout.addLayout(decode_row)

        root_layout.addLayout(right_layout, stretch=2)

    def _build_menus(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("File")
        self.action_import = QAction("Import Image…", self)
        self.action_import.setShortcut(QKeySequence.StandardKey.Open)
        self.action_export = QAction("Export QR…", self)
        self.action_export.setShortcut(QKeySequence.StandardKey.Save)
        self.action_save_config = QAction("Save Config", self)
        self.action_reload_config = QAction("Reload Config", self)
        self.action_exit = QAction("Exit", self)
        self.action_exit.setShortcut(QKeySequence.StandardKey.Quit)

        file_menu.addAction(self.action_import)
        file_menu.addAction(self.action_export)
        file_menu.addSeparator()
        file_menu.addAction(self.action_save_config)
        file_menu.addAction(self.action_reload_config)
        file_menu.addSeparator()
        file_menu.addAction(self.action_exit)

        edit_menu = menu_bar.addMenu("Edit")
        self.action_generate = QAction("Generate QR", self)
        self.action_generate.setShortcut(QKeySequence("Ctrl+Return"))
        self.action_copy_qr = QAction("Copy QR Image", self)
        self.action_paste_image = QAction("Paste Image to Decode", self)
        self.action_paste_image.setShortcut(QKeySequence("Ctrl+Shift+V"))
        self.action_copy_text = QAction("Copy Text", self)
        self.action_clear_text = QAction("Clear Text", self)

        edit_menu.addAction(self.action_generate)
        edit_menu.addAction(self.action_copy_qr)
        edit_menu.addAction(self.action_paste_image)
        edit_menu.addSeparator()
        edit_menu.addAction(self.action_copy_text)
        edit_menu.addAction(self.action_clear_text)

        help_menu = menu_bar.addMenu("Help")
        self.action_about = QAction("About SimpleQRtool-ReNG", self)
        help_menu.addAction(self.action_about)

    def _connect_signals(self) -> None:
        self.mode_t2q_radio.toggled.connect(self._on_mode_toggled)
        self.mode_q2t_radio.toggled.connect(self._on_mode_toggled)

        self.encoding_utf8_radio.toggled.connect(self._on_encoding_toggled)
        self.encoding_ascii_radio.toggled.connect(self._on_encoding_toggled)
        self.encoding_shift_radio.toggled.connect(self._on_encoding_toggled)

        self.size_auto_radio.toggled.connect(self._on_size_mode_toggled)
        self.size_manual_radio.toggled.connect(self._on_size_mode_toggled)
        self.size_slider.valueChanged.connect(self.size_spin.setValue)
        self.size_spin.valueChanged.connect(self.size_slider.setValue)

        self.text_edit.textChanged.connect(self._update_text_counter)
        self.copy_text_btn.clicked.connect(self.copy_text_to_clipboard)
        self.paste_text_btn.clicked.connect(self.paste_text_from_clipboard)
        self.clear_text_btn.clicked.connect(self.text_edit.clear)

        self.swap_colors_btn.clicked.connect(self.swap_colors)
        self.reset_style_btn.clicked.connect(self.reset_style_defaults)
        self.save_config_btn.clicked.connect(self.save_current_config)

        self.generate_btn.clicked.connect(self.generate_qr)
        self.import_btn.clicked.connect(lambda: self.import_and_decode(None))
        self.paste_image_btn.clicked.connect(self.paste_and_decode)
        self.copy_qr_btn.clicked.connect(self.copy_qr_to_clipboard)
        self.export_btn.clicked.connect(lambda: self.export_qr_dialog(None))

        self.preview_widget.file_dropped.connect(self.import_and_decode)
        self.preview_widget.copy_requested.connect(self.copy_qr_to_clipboard)
        self.preview_widget.export_png_requested.connect(
            lambda: self.export_qr_dialog("PNG Image (*.png)")
        )
        self.preview_widget.export_svg_requested.connect(
            lambda: self.export_qr_dialog("SVG Vector (*.svg)")
        )

        self.action_import.triggered.connect(lambda: self.import_and_decode(None))
        self.action_export.triggered.connect(lambda: self.export_qr_dialog(None))
        self.action_save_config.triggered.connect(self.save_current_config)
        self.action_reload_config.triggered.connect(self.reload_config)
        self.action_exit.triggered.connect(self.close)

        self.action_generate.triggered.connect(self.generate_qr)
        self.action_copy_qr.triggered.connect(self.copy_qr_to_clipboard)
        self.action_paste_image.triggered.connect(self.paste_and_decode)
        self.action_copy_text.triggered.connect(self.copy_text_to_clipboard)
        self.action_clear_text.triggered.connect(self.text_edit.clear)
        self.action_about.triggered.connect(self._show_about)

    def _on_mode_toggled(self, checked: bool) -> None:
        if not checked:
            return
        if self.mode_t2q_radio.isChecked():
            self._apply_mode("t2q")
        elif self.mode_q2t_radio.isChecked():
            self._apply_mode("q2t")

    def _apply_mode(self, mode: str) -> None:
        self.current_mode = mode
        is_t2q = mode == "t2q"

        self.generate_btn.setEnabled(is_t2q)
        self.action_generate.setEnabled(is_t2q)

        self.encoding_group.setEnabled(is_t2q)
        self.encoding_utf8_radio.setEnabled(is_t2q)
        self.encoding_ascii_radio.setEnabled(is_t2q)
        self.encoding_shift_radio.setEnabled(is_t2q)

        self.size_group.setEnabled(is_t2q)
        self.size_auto_radio.setEnabled(is_t2q)
        self.size_manual_radio.setEnabled(is_t2q)
        self.size_slider.setEnabled(is_t2q and not self.is_auto_size)
        self.size_spin.setEnabled(is_t2q and not self.is_auto_size)

        self.style_group.setEnabled(is_t2q)
        self.save_config_btn.setEnabled(is_t2q)

        has_qr = self.last_result is not None
        self.export_btn.setEnabled(is_t2q and has_qr)
        self.copy_qr_btn.setEnabled(is_t2q and has_qr)
        self.action_export.setEnabled(is_t2q and has_qr)
        self.action_copy_qr.setEnabled(is_t2q and has_qr)

        self.import_btn.setEnabled(not is_t2q)
        self.paste_image_btn.setEnabled(not is_t2q)
        self.action_paste_image.setEnabled(not is_t2q)

    def _on_encoding_toggled(self, checked: bool) -> None:
        if not checked:
            return
        if self.encoding_utf8_radio.isChecked():
            self.current_encoding = TextEncoding.UTF8
        elif self.encoding_ascii_radio.isChecked():
            self.current_encoding = TextEncoding.ASCII
        elif self.encoding_shift_radio.isChecked():
            self.current_encoding = TextEncoding.SHIFT_JIS
        self._update_text_counter()

    def _on_size_mode_toggled(self, checked: bool) -> None:
        if not checked:
            return
        self.is_auto_size = self.size_auto_radio.isChecked()
        enable_manual = self.current_mode == "t2q" and not self.is_auto_size
        self.size_slider.setEnabled(enable_manual)
        self.size_spin.setEnabled(enable_manual)

    def _update_text_counter(self) -> None:
        text = self.text_edit.toPlainText()
        char_count = len(text)
        try:
            byte_len = len(text.encode(self.current_encoding.value))
            byte_info = f"{byte_len} bytes ({self.current_encoding.label})"
        except UnicodeEncodeError:
            byte_info = f"incompatible with {self.current_encoding.label}"
        self.text_count_label.setText(f"{char_count} chars · {byte_info}")

    def _apply_config_to_widgets(self, config: AppConfig) -> None:
        self.fg_color_btn.set_color(config.color)
        self.bg_color_btn.set_color(config.background_color)
        idx = self.ec_combo.findData(config.error_correction)
        if idx >= 0:
            self.ec_combo.setCurrentIndex(idx)
        self.box_size_spin.setValue(min(max(config.box_size, 1), 40))
        self.border_spin.setValue(min(max(config.border, 0), 20))

    def current_config(self) -> AppConfig:
        """Build an :class:`AppConfig` from current UI control values."""
        ec = self.ec_combo.currentData() or ErrorCorrection.M
        return AppConfig(
            background_color=self.bg_color_btn.color(),
            color=self.fg_color_btn.color(),
            error_correction=ec,
            box_size=self.box_size_spin.value(),
            border=self.border_spin.value(),
        )

    def swap_colors(self) -> None:
        """Swap foreground and background colors."""
        fg = self.fg_color_btn.color()
        bg = self.bg_color_btn.color()
        self.fg_color_btn.set_color(bg)
        self.bg_color_btn.set_color(fg)
        self.statusBar().showMessage("Swapped foreground and background colors.", 2000)

    def reset_style_defaults(self) -> None:
        """Reset appearance controls to built-in defaults."""
        self._apply_config_to_widgets(AppConfig())
        self.statusBar().showMessage("Reset style options to defaults.", 2000)

    def save_current_config(self) -> bool:
        """Persist current UI appearance settings to ``config.json``."""
        try:
            cfg = self.current_config()
            saved_path = save_config(cfg, self.config_path)
        except ConfigError as exc:
            self.statusBar().showMessage(f"Config error: {exc}", 4000)
            return False
        self._config = cfg
        self.statusBar().showMessage(f"Saved config to {saved_path}", 3000)
        return True

    def reload_config(self) -> bool:
        """Reload ``config.json`` from disk and update UI controls."""
        try:
            cfg = load_config(self.config_path, strict=True)
        except ConfigError as exc:
            self.statusBar().showMessage(f"Failed to reload config: {exc}", 4000)
            return False
        self._config = cfg
        self._apply_config_to_widgets(cfg)
        self.statusBar().showMessage(f"Reloaded config from {self.config_path}", 3000)
        return True

    def generate_qr(self) -> bool:
        """Encode the text box content into a QR code and update preview."""
        text = self.text_edit.toPlainText()
        if not text:
            self.statusBar().showMessage("Please enter some text first.", 3000)
            return False

        version = None if self.is_auto_size else self.size_slider.value()
        try:
            result = encode_qr(
                text,
                self.current_config(),
                version=version,
                encoding=self.current_encoding,
            )
        except QRToolError as exc:
            logger.warning("QR generation failed: %s", exc)
            self.meta_label.setText(f"Error: {exc}")
            self.statusBar().showMessage(str(exc), 4500)
            return False

        pixmap = QPixmap()
        if not pixmap.loadFromData(result.png_bytes, "PNG"):
            self.statusBar().showMessage("Failed to render generated QR image.", 4000)
            return False

        self.last_result = result
        self.preview_widget.set_qr_pixmap(pixmap)
        self.meta_label.setText(
            f"Version {result.version} · {result.module_count}×{result.module_count} modules · "
            f"{result.byte_length} bytes · EC: {result.error_correction.value}"
        )
        self.export_btn.setEnabled(self.current_mode == "t2q")
        self.copy_qr_btn.setEnabled(self.current_mode == "t2q")
        self.action_export.setEnabled(self.current_mode == "t2q")
        self.action_copy_qr.setEnabled(self.current_mode == "t2q")
        self.statusBar().showMessage("QR code generated.", 2500)
        return True

    def import_and_decode(self, file_path: Path | str | None = None) -> bool:
        """Open an image file (via dialog if *file_path* is None) and decode its QR code."""
        if file_path is None:
            selected, _ = QFileDialog.getOpenFileName(
                self,
                "Open QR Image",
                str(self.last_directory),
                "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;All Files (*)",
            )
            if not selected:
                return False
            path = Path(selected)
        else:
            path = Path(file_path)

        if self.current_mode != "q2t":
            self.mode_q2t_radio.setChecked(True)

        self.last_directory = path.parent

        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            self.preview_widget.set_qr_pixmap(pixmap)

        try:
            decoded = decode_qr_first(path)
        except QRToolError as exc:
            logger.warning("QR decoding failed for %s: %s", path, exc)
            self.meta_label.setText(f"Decode failed: {exc}")
            self.statusBar().showMessage(str(exc), 4500)
            return False

        self.text_edit.setPlainText(decoded.text)
        self.meta_label.setText(
            f"Decoded ({decoded.encoding_used}) · {len(decoded.raw_bytes)} bytes"
        )
        self.statusBar().showMessage(f"Decoded QR code from {path.name}", 3000)
        return True

    def paste_and_decode(self) -> bool:
        """Decode a QR code directly from an image on the system clipboard."""
        clipboard = QApplication.clipboard()
        image = clipboard.image()
        if image.isNull():
            self.statusBar().showMessage("Clipboard does not contain an image.", 3000)
            return False

        if self.current_mode != "q2t":
            self.mode_q2t_radio.setChecked(True)

        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buf, "PNG")
        png_bytes = bytes(buf.data())
        buf.close()

        self.preview_widget.set_qr_pixmap(QPixmap.fromImage(image))

        try:
            decoded = decode_qr_first(png_bytes)
        except QRToolError as exc:
            self.meta_label.setText(f"Decode failed: {exc}")
            self.statusBar().showMessage(str(exc), 4500)
            return False

        self.text_edit.setPlainText(decoded.text)
        self.meta_label.setText(
            f"Decoded from clipboard ({decoded.encoding_used}) · {len(decoded.raw_bytes)} bytes"
        )
        self.statusBar().showMessage("Decoded QR code from clipboard image.", 3000)
        return True

    def copy_qr_to_clipboard(self) -> bool:
        """Copy the generated QR code image to the system clipboard."""
        if self.last_result is None:
            self.statusBar().showMessage("Please generate a QR code first.", 3000)
            return False
        qimage = QImage.fromData(self.last_result.png_bytes, "PNG")
        if qimage.isNull():
            self.statusBar().showMessage("Failed to prepare QR image for clipboard.", 3000)
            return False
        QApplication.clipboard().setImage(qimage)
        self.statusBar().showMessage("QR code image copied to clipboard.", 2500)
        return True

    def copy_text_to_clipboard(self) -> None:
        """Copy text box content to the system clipboard."""
        text = self.text_edit.toPlainText()
        if not text:
            self.statusBar().showMessage("Text box is empty.", 2000)
            return
        QApplication.clipboard().setText(text)
        self.statusBar().showMessage("Text copied to clipboard.", 2000)

    def paste_text_from_clipboard(self) -> None:
        """Paste clipboard text into the text box."""
        clip_text = QApplication.clipboard().text()
        if not clip_text:
            self.statusBar().showMessage("Clipboard does not contain text.", 2000)
            return
        self.text_edit.setPlainText(clip_text)
        self.statusBar().showMessage("Pasted text from clipboard.", 2000)

    def export_qr_dialog(self, preferred_filter: str | None = None) -> Path | None:
        """Prompt for an export path and save the generated QR code."""
        if self.last_result is None:
            self.statusBar().showMessage("Please generate a QR code first.", 3000)
            return None

        filters = (
            "PNG Image (*.png);;"
            "SVG Vector (*.svg);;"
            "WebP Image (*.webp);;"
            "JPEG Image (*.jpg)"
        )
        default_name = (
            "qrcode.svg" if preferred_filter and "SVG" in preferred_filter else "qrcode.png"
        )
        dest, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export QR Code",
            str(self.last_directory / default_name),
            filters,
            preferred_filter or "PNG Image (*.png)",
        )
        if not dest:
            return None

        dest_path = Path(dest)
        if not dest_path.suffix and selected_filter:
            if "SVG" in selected_filter:
                dest_path = dest_path.with_suffix(".svg")
            elif "WebP" in selected_filter:
                dest_path = dest_path.with_suffix(".webp")
            elif "JPEG" in selected_filter:
                dest_path = dest_path.with_suffix(".jpg")
            else:
                dest_path = dest_path.with_suffix(".png")

        try:
            exported = export_qr(self.last_result, dest_path)
        except QRToolError as exc:
            self.statusBar().showMessage(str(exc), 4500)
            return None

        self.last_directory = exported.parent
        self.statusBar().showMessage(f"Exported QR code to {exported}", 4000)
        return exported

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if extract_dropped_image_path(event.mimeData()) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        path = extract_dropped_image_path(event.mimeData())
        if path is not None:
            event.acceptProposedAction()
            self.import_and_decode(path)
        else:
            event.ignore()

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About SimpleQRtool-ReNG",
            (
                f"<b>SimpleQRtool-ReNG {__version__}</b><br><br>"
                "A modernized PySide6 (Qt 6) recreation of "
                "<a href='https://github.com/theskanthunt42/simpleQRtool-NG'>simpleQRtool-NG</a>.<br>"
                "Licensed under GPL-3.0-or-later."
            ),
        )


def launch_gui(config_path: Path | None = None) -> int:
    """Create the Qt 6 application, show :class:`MainWindow`, and enter the event loop."""
    app = QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QApplication(sys.argv)
    app.setApplicationName("SimpleQRtool-ReNG")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)

    window = MainWindow(config_path=config_path)
    window.show()
    if owns_app:
        return int(app.exec())
    return 0
