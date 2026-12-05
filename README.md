# SimpleQRtool-ReNG

A bug-fixed, modernized recreation of [simpleQRtool-NG](https://github.com/theskanthunt42/simpleQRtool-NG) built with **Python 3.10+**, **PySide6 (Qt 6)**, **qrcode**, **Pillow**, and **zxing-cpp** via Google Antigravity IDE.

## What Was Fixed & Modernized

Compared to the original `simpleQRtool-NG`:

- **Qt 6 / PySide6 responsive UI**: Replaced the fixed `480×240` PyQt5 layout with a HiDPI-friendly, resizable Qt 6 layout that adapts to light and dark mode.
- **Mode-switching crash fixed**: Fixed `self.export_exec(True)` (`TypeError`) when switching back to `Text → QR`, plus proper enable/disable state tracking.
- **Auto vs. Manual QR version fixed**: Fixed inverted Auto/Manual logic, clamped QR versions to the valid `1–40` range (instead of `1–42`), and enforced `fit=False` when Manual version is selected.
- **Self-contained QR decoding**: Replaced `pyzbar` (and its external `libzbar` requirement) with `zxing-cpp`, supporting PNG, JPEG, WebP, BMP, and GIF images, inverted colors, rotated codes, and automatic UTF-8 / Shift-JIS detection.
- **Safe exports & zero temp-file leaks**: Replaced `tempfile.mktemp` and `os.system('cp ...')` with in-memory PNG rendering (`BytesIO` + `QPixmap.loadFromData`) and `pathlib.Path` exports supporting `.png`, `.svg`, `.webp`, `.jpg`, and `.bmp` (safe with spaces and special characters).
- **Correct error handling & dialogs**: Replaced `type(data) != None`, broken `or` precedence, and `SystemError` catches with typed exceptions (`ConfigError`, `QREncodeError`, `QRDecodeError`, `QRExportError`) and safe cancel handling on file dialogs.
- **In-app styling, drag-and-drop & clipboard**: Edit foreground/background colors, error correction (`L`/`M`/`Q`/`H`), box size, and border directly in the GUI; drag-and-drop images to decode; copy/paste QR images via clipboard.
- **CLI & automated test suite**: Added a full `simpleqrtool` CLI alongside `pytest` / `pytest-qt` tests.

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

### Desktop GUI

Run either via the backward-compatible launcher or installed script:

```bash
python main.py
# or
simpleqrtool
# or
simpleqrtool gui --config path/to/config.json
```

### Command-Line Interface

Encode text to PNG or SVG:

```bash
simpleqrtool encode "https://example.com" -o qr.png
simpleqrtool encode "Hello SVG" -o qr.svg --ec H --color "#0f172a" --bg "#f8fafc"
echo "From stdin" | simpleqrtool encode --stdin -o stdin.png
```

Decode an image:

```bash
simpleqrtool decode qr.png
simpleqrtool decode qr.png --encoding shift_jis
```

## Configuration (`config.json`)

`SimpleQRtool-ReNG` remains backward-compatible with original `simpleQRtool-NG` `config.json` files:

```json
{
    "background_color": "#ffffff",
    "color": "#000000",
    "error_correction": "M",
    "box_size": 10,
    "border": 4
}
```

Legacy integer `error_correction` values from `simpleQRtool-NG` (`1` = `L`, `0` = `M`, `3` = `Q`, `2` = `H`) and CSS color names (e.g., `"white"`, `"black"`) are automatically recognized.

## Development & Tests

```bash
ruff check src tests main.py
QT_QPA_PLATFORM=offscreen pytest -v
```

## License

GNU General Public License v3.0 or later — see [LICENSE](LICENSE).
