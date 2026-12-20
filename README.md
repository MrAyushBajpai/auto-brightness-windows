# Auto Brightness Windows

[![CI](https://github.com/MrAyushBajpai/auto-brightness-windows/actions/workflows/ci.yml/badge.svg)](https://github.com/MrAyushBajpai/auto-brightness-windows/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/MrAyushBajpai/auto-brightness-windows)](https://github.com/MrAyushBajpai/auto-brightness-windows/releases)

Desktop utility for Windows that adjusts display brightness based on ambient light measured from your webcam.

<p align="center">
  <img src="docs/screenshot.png" alt="Auto Brightness Windows main window" width="360">
</p>

## Features

- Reads ambient light from the default webcam every 250 ms on a background thread so the UI stays responsive.
- Opens the camera with DirectShow (`CAP_DSHOW`) on Windows and falls back to OpenCV's default backend if needed.
- Skips display writes when the calculated brightness changes by less than 2%.
- Dark-mode CustomTkinter window showing live room light (`0-255`), display brightness percentage, progress bar, and monitor name.
- Inline **Set dark** and **Set bright** calibration buttons with step-by-step capture prompts.
- System tray integration with **Open**, **Pause / Resume Auto Mode**, and **Exit**.
- Persists calibration in `brightness_calibration.txt` and rotates `log.txt` past 1 MB.

## Install

### Windows Release (recommended)

Download the latest release from [GitHub Releases](https://github.com/MrAyushBajpai/auto-brightness-windows/releases):

- `AutoBrightness-vX.Y.Z-setup.exe` - per-user installer (no admin prompt) with Start Menu shortcut and uninstaller.
- `AutoBrightness-vX.Y.Z-windows-x64.zip` - portable folder bundle.
- `SHA256SUMS.txt` - SHA-256 checksums for verifying downloads.

> Builds are packaged with a source-compiled PyInstaller bootloader, `--onedir` layout (no runtime temp extraction), and embedded PE version metadata. Because binaries are not code-signed, Windows SmartScreen may still warn on first run.

### Run from source

Requires Windows and Python 3.12+ (webcam required for live adjustment).

```bash
git clone https://github.com/MrAyushBajpai/auto-brightness-windows.git
cd auto-brightness-windows
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Usage

1. Launch the app. It opens the default webcam and starts adjusting brightness automatically.
2. Click **Set dark** (cover the camera or point it at a dark area) and **Set bright** (point it at a bright light) to match your room. Values save to `brightness_calibration.txt` beside the app.
3. Use the switch to pause or resume automatic updates, or click **Hide to tray** (or the close button) to keep it running in the system tray.
4. Right-click the tray icon to **Open**, **Pause / Resume Auto Mode**, or **Exit**.

## How It Works

1. `open_camera()` tries `cv2.VideoCapture(0, cv2.CAP_DSHOW)` on Windows and falls back to `cv2.VideoCapture(0)`.
2. A background worker thread reads frames every 250 ms, converts BGR to grayscale, and computes the mean pixel value (`0-255`).
3. `compute_screen_brightness()` linearly maps that reading between `low_brightness` and `high_brightness` and clamps the result to `10-100`.
4. `screen_brightness_control` updates the display only when `abs(target - last) >= 2`.

## Benchmarks

Run the local hardware benchmark on Windows with a webcam:

```bash
python benchmarks/benchmark.py
```

Raw per-trial results are stored in [benchmarks/results.json](benchmarks/results.json). Measured on Windows 11 (`10.0.26300`), Intel Core i5-11400H (12 logical CPUs), Python 3.12.10, `640x480` webcam, `BOE Display Technology 0AE4`:

| Metric | Median | Range / p95 | Runs |
| --- | --- | --- | --- |
| Camera open, default (`MSMF`) | 37095.05 ms | 36341.06 - 37179.46 ms | 3 |
| Camera open, `CAP_DSHOW` | 424.82 ms | 390.39 - 459.76 ms | 3 |
| Open + first frame + release (`MSMF`) | 37775.07 ms | 37015.28 - 37919.67 ms | 3 |
| Open + first frame + release (`DSHOW`) | 906.31 ms | 903.72 - 976.93 ms | 3 |
| Frame compute (`frame_brightness` + mapping) | 0.3963 ms | p95 0.5506 ms | 1000 |
| Camera read (`CAP_DSHOW`) | 63.33 ms | p95 79.28 ms | 30 |
| `sbc.set_brightness()` | 42.23 ms | p95 46.7 ms | 10 |
| Process RSS (after import / camera open) | 57.19 MB / 79.8 MB | - | 1 |

`CAP_DSHOW` opened the camera **87.32x faster** than the default `MSMF` backend on this machine. The live `main.py` app now uses `CAP_DSHOW` by default (opening in 424 ms in local testing, 1.55 s total cold launch to calibration loaded).

## Development

```bash
pip install -r requirements.txt pytest ruff
ruff check --select E,F,B,W --ignore E501 .
python -m py_compile main.py tests/test_main.py benchmarks/benchmark.py packaging/version_info.py
python -m pytest -v
```

GitHub Actions workflows:

- [ci.yml](.github/workflows/ci.yml) - runs lint, syntax check, and unit tests on `windows-latest` for pushes and PRs to `main`.
- [release.yml](.github/workflows/release.yml) - triggered on `v*` tags (or manual dispatch) to build the custom-bootloader PyInstaller bundle, Inno Setup installer, portable zip, and SHA-256 checksums.

## Contributors

Designed by Anjali Shakya and Ayush Bajpai with 💓

## License

MIT - see [LICENSE](LICENSE).
