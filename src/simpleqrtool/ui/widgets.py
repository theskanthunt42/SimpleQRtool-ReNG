"""Custom PySide6 widgets for QR preview and color selection."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QIcon,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QColorDialog,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from simpleqrtool.config import color_to_hex
from simpleqrtool.core import SUPPORTED_IMAGE_SUFFIXES


def extract_dropped_image_path(mime_data) -> Path | None:
    """Return the first supported local image file path from Qt mime data."""
    if not mime_data or not mime_data.hasUrls():
        return None
    for url in mime_data.urls():
        if not url.isLocalFile():
            continue
        candidate = Path(url.toLocalFile())
        if candidate.is_file() and candidate.suffix.lower() in SUPPORTED_IMAGE_SUFFIXES:
            return candidate
    return None


class QRPreviewWidget(QLabel):
    """Crisp, aspect-preserving QR preview widget with drag-and-drop and context menu."""

    file_dropped = Signal(Path)
    copy_requested = Signal()
    export_png_requested = Signal()
    export_svg_requested = Signal()

    EMPTY_PLACEHOLDER = "Preview appears here\n\nDrop an image file to decode"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("previewFrame")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumSize(QSize(240, 240))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self._source_pixmap: QPixmap | None = None
        self.clear_preview()

    def has_preview(self) -> bool:
        """Return True when a valid QR image is currently displayed."""
        return self._source_pixmap is not None and not self._source_pixmap.isNull()

    def set_qr_pixmap(self, pixmap: QPixmap) -> None:
        """Display *pixmap* scaled crisply to fit the current widget bounds."""
        if pixmap.isNull():
            self.clear_preview()
            return
        self._source_pixmap = pixmap
        self.setProperty("hasImage", True)
        self._refresh_style()
        self._apply_scaled_pixmap()

    def clear_preview(self) -> None:
        """Reset preview to the empty drop-zone placeholder."""
        self._source_pixmap = None
        self.setPixmap(QPixmap())
        self.setText(self.EMPTY_PLACEHOLDER)
        self.setProperty("hasImage", False)
        self._refresh_style()

    def _refresh_style(self) -> None:
        self.style().unpolish(self)
        self.style().polish(self)

    def _apply_scaled_pixmap(self) -> None:
        if self._source_pixmap is None or self._source_pixmap.isNull():
            return
        margins = self.contentsMargins()
        avail_w = max(64, self.width() - margins.left() - margins.right() - 24)
        avail_h = max(64, self.height() - margins.top() - margins.bottom() - 24)
        scaled = self._source_pixmap.scaled(
            avail_w,
            avail_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        super().setPixmap(scaled)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_scaled_pixmap()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if extract_dropped_image_path(event.mimeData()) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        path = extract_dropped_image_path(event.mimeData())
        if path is not None:
            event.acceptProposedAction()
            self.file_dropped.emit(path)
        else:
            event.ignore()

    def _show_context_menu(self, pos) -> None:
        if not self.has_preview():
            return
        menu = QMenu(self)
        act_copy = menu.addAction("Copy QR Image")
        act_png = menu.addAction("Export as PNG…")
        act_svg = menu.addAction("Export as SVG…")

        chosen = menu.exec(self.mapToGlobal(pos))
        if chosen == act_copy:
            self.copy_requested.emit()
        elif chosen == act_png:
            self.export_png_requested.emit()
        elif chosen == act_svg:
            self.export_svg_requested.emit()


class ColorPickerButton(QPushButton):
    """Push button showing a color swatch and hex value that opens QColorDialog."""

    color_changed = Signal(str)

    def __init__(self, initial_color: str = "#000000", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color_hex = color_to_hex(initial_color)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self._choose_color)
        self._update_appearance()

    def color(self) -> str:
        """Return the currently selected color as a ``#rrggbb`` hex string."""
        return self._color_hex

    def set_color(self, value: str, *, emit: bool = False) -> None:
        """Update the button's color from any valid Pillow/Qt color string."""
        normalized = color_to_hex(value)
        if normalized == self._color_hex:
            return
        self._color_hex = normalized
        self._update_appearance()
        if emit:
            self.color_changed.emit(self._color_hex)

    def _update_appearance(self) -> None:
        swatch = QPixmap(14, 14)
        swatch.fill(QColor(self._color_hex))
        self.setIcon(QIcon(swatch))
        self.setIconSize(QSize(14, 14))
        self.setText(self._color_hex)

    def _choose_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._color_hex), self, "Select Color")
        if chosen.isValid():
            self.set_color(chosen.name(), emit=True)
