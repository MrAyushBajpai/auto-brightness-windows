from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
from PIL import Image

import main


@pytest.mark.parametrize(
    ("avg", "low", "high", "expected"),
    [
        (50, 50, 255, 0),
        (255, 50, 255, 100),
        (152.5, 50, 255, 50),
        (0, 50, 255, 0),
        (300, 50, 255, 100),
        (75, 50, 150, 25),
    ],
)
def test_compute_screen_brightness(avg, low, high, expected):
    assert main.compute_screen_brightness(avg, low, high) == expected


@pytest.mark.parametrize(
    ("avg", "bound", "expected"),
    [
        (99, 100, 0),
        (100, 100, 100),
        (150, 100, 100),
    ],
)
def test_compute_screen_brightness_equal_bounds(avg, bound, expected):
    assert main.compute_screen_brightness(avg, bound, bound) == expected


@pytest.mark.parametrize("level", [0, 120, 255])
def test_frame_brightness_solid_frame(level):
    frame = np.full((10, 10, 3), level, dtype=np.uint8)
    assert main.frame_brightness(frame) == float(level)


def test_load_calibration_creates_defaults(tmp_path):
    cal_file = tmp_path / "brightness_calibration.txt"
    low, high = main.load_calibration(cal_file)

    assert (low, high) == (50.0, 255.0)
    assert cal_file.exists()
    content = cal_file.read_text()
    assert "low_brightness = 50.0" in content
    assert "high_brightness = 255.0" in content


def test_save_and_load_calibration_round_trip(tmp_path):
    cal_file = tmp_path / "brightness_calibration.txt"
    main.save_calibration(cal_file, 23.4, 210.7)

    assert main.load_calibration(cal_file) == (23.4, 210.7)


def test_load_calibration_ignores_malformed_lines(tmp_path):
    cal_file = tmp_path / "brightness_calibration.txt"
    cal_file.write_text(
        "# comment\n"
        "bad_line_without_equals\n"
        "low_brightness = nope\n"
        "other_key = 99\n"
        "high_brightness = 180\n"
    )

    assert main.load_calibration(cal_file) == (50.0, 180.0)


def test_clear_large_log_file_truncates_over_limit(tmp_path):
    log_file = tmp_path / "log.txt"
    log_file.write_text("x" * 20)

    main.clear_large_log_file(log_file, 10)

    assert log_file.read_text() == ""


def test_clear_large_log_file_keeps_under_limit(tmp_path):
    log_file = tmp_path / "log.txt"
    log_file.write_text("x" * 10)

    main.clear_large_log_file(log_file, 10)

    assert log_file.read_text() == "x" * 10


def test_clear_large_log_file_missing_path(tmp_path):
    main.clear_large_log_file(tmp_path / "missing.txt", 10)


def test_tray_left_click_restores_window(monkeypatch):
    fake_icon = MagicMock()
    fake_root = MagicMock()
    fake_thread = MagicMock()

    monkeypatch.setattr(main, "root", fake_root, raising=False)
    monkeypatch.setattr(main.Image, "open", lambda path: MagicMock())
    monkeypatch.setattr(main.pystray, "Icon", lambda **kwargs: fake_icon)
    monkeypatch.setattr(
        main.threading, "Thread", lambda target: fake_thread
    )

    main.create_tray_icon()
    fake_icon.on_left_click()

    fake_thread.start.assert_called_once()
    fake_root.deiconify.assert_called_once()
    fake_icon.stop.assert_called_once()


def test_exit_program_stops_icon_and_destroys_root(monkeypatch):
    fake_icon = MagicMock()
    fake_root = MagicMock()
    monkeypatch.setattr(main, "root", fake_root, raising=False)
    monkeypatch.setattr(main, "running", True)

    main.exit_program(fake_icon)

    assert main.running is False
    fake_icon.stop.assert_called_once()
    fake_root.quit.assert_called_once()
    fake_root.destroy.assert_called_once()


def test_icon_file_opens_as_ico():
    icon_path = Path(__file__).resolve().parent.parent / "icon.ico"
    assert icon_path.exists()
    with Image.open(icon_path) as img:
        assert img.format == "ICO"
