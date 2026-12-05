"""Palette-aware Qt 6 stylesheet for light and dark mode compatibility."""

from __future__ import annotations

APP_STYLESHEET = """
QMainWindow {
    background-color: palette(window);
}

QGroupBox {
    font-weight: 600;
    border: 1px solid palette(mid);
    border-radius: 8px;
    margin-top: 10px;
    padding: 12px 10px 10px 10px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 6px;
}

QPlainTextEdit {
    border: 1px solid palette(mid);
    border-radius: 6px;
    padding: 6px;
    background-color: palette(base);
    selection-background-color: palette(highlight);
}

QPlainTextEdit:focus {
    border: 1px solid #2563eb;
}

QPushButton {
    border: 1px solid palette(mid);
    border-radius: 6px;
    padding: 6px 12px;
    background-color: palette(button);
}

QPushButton:hover:enabled {
    border-color: #3b82f6;
}

QPushButton:disabled {
    opacity: 0.55;
}

QPushButton#primaryButton {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #1d4ed8;
    font-weight: 600;
}

QPushButton#primaryButton:hover:enabled {
    background-color: #1d4ed8;
}

QPushButton#primaryButton:pressed:enabled {
    background-color: #1e40af;
}

QPushButton#primaryButton:disabled {
    background-color: #93c5fd;
    border-color: #93c5fd;
    color: #eff6ff;
}

QLabel#previewFrame {
    border: 2px dashed palette(mid);
    border-radius: 10px;
    background-color: palette(base);
    padding: 12px;
}

QLabel#previewFrame[hasImage="true"] {
    border: 1px solid palette(mid);
}

QLabel#metaLabel {
    color: palette(placeholder-text);
    font-size: 12px;
}

QSpinBox, QComboBox {
    border: 1px solid palette(mid);
    border-radius: 5px;
    padding: 3px 6px;
    background-color: palette(base);
}
"""
