import uuid
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
from PIL import Image

import main


@pytest.mark.parametrize(
    ("avg", "low", "high", "expected"),
    [
        (50, 50, 255, 10),
        (255, 50, 255, 100),
        (152.5, 50, 255, 50),
        (0, 50, 255, 10),
        (300, 50, 255, 100),
        (75, 50, 150, 25),
    ],
)
def test_compute_screen_brightness(avg, low, high, expected):
    assert main.compute_screen_brightness(avg, low, high) == expected


@pytest.mark.parametrize(
    ("avg", "bound", "expected"),
    [
        (99, 100, 10),
        (100, 100, 100),
        (150, 100, 100),
    ],
)
def test_compute_screen_brightness_equal_bounds(avg, bound, expected):
    assert main.compute_screen_brightness(avg, bound, bound) == expected


def test_compute_screen_brightness_custom_floor():
    assert main.compute_screen_brightness(50, 50, 255, min_brightness=0) == 0


@pytest.mark.parametrize("level", [0, 120, 255])
def test_frame_brightness_solid_frame(level):
    frame = np.full((10, 10, 3), level, dtype=np.uint8)
    assert main.frame_brightness(frame) == float(level)


@pytest.mark.parametrize(
    ("low", "high", "expected"),
    [
        (50, 255, True),
        (50, 50, False),
        (200, 100, False),
    ],
)
def test_is_valid_calibration(low, high, expected):
    assert main.is_valid_calibration(low, high) is expected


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

    assert main.clear_large_log_file(log_file, 10) is True
    assert log_file.read_text() == ""


def test_clear_large_log_file_keeps_under_limit(tmp_path):
    log_file = tmp_path / "log.txt"
    log_file.write_text("x" * 10)

    assert main.clear_large_log_file(log_file, 10) is False
    assert log_file.read_text() == "x" * 10


def test_clear_large_log_file_missing_path(tmp_path):
    assert main.clear_large_log_file(tmp_path / "missing.txt", 10) is False


def test_tray_left_click_restores_window(monkeypatch):
    fake_icon = MagicMock()
    fake_root = MagicMock()
    fake_thread = MagicMock()

    monkeypatch.setattr(main, "root", fake_root, raising=False)
    monkeypatch.setattr(main, "active_icon", None)
    monkeypatch.setattr(main.Image, "open", lambda path: MagicMock())
    monkeypatch.setattr(main.pystray, "Icon", lambda **kwargs: fake_icon)
    monkeypatch.setattr(
        main.threading, "Thread", lambda target, daemon=False: fake_thread
    )

    main.create_tray_icon()
    fake_icon.on_left_click()

    fake_thread.start.assert_called_once()
    fake_root.after.assert_called_once()
    delay, callback = fake_root.after.call_args.args
    assert delay == 0
    callback()
    fake_root.deiconify.assert_called_once()
    fake_icon.stop.assert_called_once()


def test_tray_menu_exposes_open_toggle_and_exit(monkeypatch):
    captured = {}
    fake_icon = MagicMock()
    fake_root = MagicMock()
    fake_thread = MagicMock()
    on_toggle = MagicMock()
    on_exit = MagicMock()

    def fake_icon_ctor(**kwargs):
        captured.update(kwargs)
        return fake_icon

    monkeypatch.setattr(main, "root", fake_root, raising=False)
    monkeypatch.setattr(main, "active_icon", None)
    monkeypatch.setattr(main, "auto_mode", True)
    monkeypatch.setattr(main.Image, "open", lambda path: MagicMock())
    monkeypatch.setattr(main.pystray, "Icon", fake_icon_ctor)
    monkeypatch.setattr(
        main.threading, "Thread", lambda target, daemon=False: fake_thread
    )

    main.create_tray_icon(on_toggle_auto=on_toggle, on_exit=on_exit)
    items = list(captured["menu"].items)
    assert len(items) == 3
    assert items[0].text == "Open"
    assert items[1].text == "Pause Auto Mode"
    assert items[2].text == "Exit"

    monkeypatch.setattr(main, "auto_mode", False)
    assert items[1].text == "Resume Auto Mode"

    items[1](fake_icon)
    items[2](fake_icon)
    assert fake_root.after.call_count == 2
    for call in fake_root.after.call_args_list:
        delay, callback = call.args
        assert delay == 0
        callback()

    on_toggle.assert_called_once()
    on_exit.assert_called_once_with(fake_icon)


def test_exit_program_stops_icon_and_destroys_root(monkeypatch):
    fake_icon = MagicMock()
    fake_root = MagicMock()
    monkeypatch.setattr(main, "root", fake_root, raising=False)
    monkeypatch.setattr(main, "running", True)
    monkeypatch.setattr(main, "active_icon", None)
    main.stop_event.clear()

    main.exit_program(fake_icon)

    assert main.running is False
    assert main.stop_event.is_set() is True
    main.stop_event.clear()
    fake_icon.stop.assert_called_once()
    fake_root.quit.assert_called_once()
    fake_root.destroy.assert_called_once()


def test_exit_program_stops_active_icon_when_none_passed(monkeypatch):
    fake_icon = MagicMock()
    fake_root = MagicMock()
    monkeypatch.setattr(main, "root", fake_root, raising=False)
    monkeypatch.setattr(main, "running", True)
    monkeypatch.setattr(main, "active_icon", fake_icon)
    main.stop_event.clear()

    main.exit_program(None)

    assert main.active_icon is None
    assert main.stop_event.is_set() is True
    main.stop_event.clear()
    fake_icon.stop.assert_called_once()
    fake_root.quit.assert_called_once()
    fake_root.destroy.assert_called_once()


def test_hide_to_tray_skips_duplicate_icon(monkeypatch):
    fake_root = MagicMock()
    create_mock = MagicMock()
    monkeypatch.setattr(main, "root", fake_root, raising=False)
    monkeypatch.setattr(main, "active_icon", MagicMock())
    monkeypatch.setattr(main, "create_tray_icon", create_mock)

    main.hide_to_tray()

    fake_root.withdraw.assert_called_once()
    create_mock.assert_not_called()


def test_schedule_ui_ignores_destroyed_root(monkeypatch):
    fake_root = MagicMock()
    fake_root.after.side_effect = RuntimeError("main thread is not in main loop")
    monkeypatch.setattr(main, "root", fake_root, raising=False)
    monkeypatch.setattr(main, "running", True)
    main.stop_event.clear()

    main._schedule_ui(lambda: None)
    fake_root.after.assert_called_once()


def test_single_instance_mutex_blocks_duplicate():
    mutex_name = f"Local\\AutoBrightnessTest_{uuid.uuid4().hex}"
    first = main.acquire_single_instance(mutex_name)
    try:
        assert first not in (None, False)
        assert main.acquire_single_instance(mutex_name) is False
    finally:
        main.release_single_instance(first)

    reacquired = main.acquire_single_instance(mutex_name)
    try:
        assert reacquired not in (None, False)
    finally:
        main.release_single_instance(reacquired)


def test_resource_path_finds_icon():
    assert main.resource_path("icon.ico").exists()


def test_paths_when_frozen(monkeypatch, tmp_path):
    exe_dir = tmp_path / "dist"
    meipass_dir = tmp_path / "bundle"
    monkeypatch.setattr(main.sys, "frozen", True, raising=False)
    monkeypatch.setattr(main.sys, "executable", str(exe_dir / "app.exe"))
    monkeypatch.setattr(main.sys, "_MEIPASS", str(meipass_dir), raising=False)

    assert main.app_base_dir() == exe_dir.resolve()
    assert main.resource_path("icon.ico") == meipass_dir / "icon.ico"


def test_open_camera_prefers_dshow_on_windows(monkeypatch):
    calls = []
    dshow_cap = MagicMock()
    dshow_cap.isOpened.return_value = True

    def fake_capture(*args):
        calls.append(args)
        return dshow_cap

    monkeypatch.setattr(main.sys, "platform", "win32")
    monkeypatch.setattr(main.cv2, "VideoCapture", fake_capture)

    assert main.open_camera(0) is dshow_cap
    assert calls == [(0, main.cv2.CAP_DSHOW)]
    dshow_cap.release.assert_not_called()


def test_open_camera_falls_back_when_dshow_fails(monkeypatch):
    calls = []
    dshow_cap = MagicMock()
    dshow_cap.isOpened.return_value = False
    default_cap = MagicMock()
    default_cap.isOpened.return_value = True

    def fake_capture(*args):
        calls.append(args)
        return dshow_cap if len(args) == 2 else default_cap

    monkeypatch.setattr(main.sys, "platform", "win32")
    monkeypatch.setattr(main.cv2, "VideoCapture", fake_capture)

    assert main.open_camera(0) is default_cap
    assert calls == [(0, main.cv2.CAP_DSHOW), (0,)]
    dshow_cap.release.assert_called_once()


def test_reopen_camera_releases_previous_and_opens_new(monkeypatch):
    old_cap = MagicMock()
    new_cap = MagicMock()
    monkeypatch.setattr(main, "open_camera", lambda index=0: new_cap)

    assert main.reopen_camera(old_cap, 0) is new_cap
    old_cap.release.assert_called_once()


def test_reopen_camera_handles_none(monkeypatch):
    new_cap = MagicMock()
    monkeypatch.setattr(main, "open_camera", lambda index=0: new_cap)

    assert main.reopen_camera(None, 0) is new_cap


def test_open_camera_uses_default_off_windows(monkeypatch):
    calls = []
    default_cap = MagicMock()

    def fake_capture(*args):
        calls.append(args)
        return default_cap

    monkeypatch.setattr(main.sys, "platform", "linux")
    monkeypatch.setattr(main.cv2, "VideoCapture", fake_capture)

    assert main.open_camera(1) is default_cap
    assert calls == [(1,)]


@pytest.mark.parametrize(
    ("target", "last", "expected"),
    [
        (50, None, True),
        (50, 50, False),
        (51, 50, False),
        (49, 50, False),
        (52, 50, True),
        (48, 50, True),
    ],
)
def test_should_update_brightness(target, last, expected):
    assert main.should_update_brightness(target, last) is expected


def test_icon_file_opens_as_ico():
    icon_path = Path(__file__).resolve().parent.parent / "icon.ico"
    assert icon_path.exists()
    with Image.open(icon_path) as img:
        assert img.format == "ICO"
