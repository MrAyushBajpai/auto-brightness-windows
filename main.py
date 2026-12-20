import ctypes
import ctypes.wintypes
import logging
import os
import sys
import threading
import webbrowser
from pathlib import Path
from tkinter import TclError, messagebox

import customtkinter as ctk
import cv2
import numpy as np
import pystray
import screen_brightness_control as sbc
from PIL import Image

running = True
auto_mode = True
stop_event = threading.Event()
active_icon = None

DEFAULT_LOW_BRIGHTNESS = 50
DEFAULT_HIGH_BRIGHTNESS = 255
MIN_SCREEN_BRIGHTNESS = 10
POLL_INTERVAL_MS = 250
CAMERA_RETRY_INTERVAL_MS = 2000
BRIGHTNESS_MIN_DELTA = 2
ERROR_ALREADY_EXISTS = 183
SINGLE_INSTANCE_MUTEX = "Local\\AutoBrightnessWindowsMutex"

WINDOW_BG = "#18181b"
SURFACE_BG = "#222226"
BORDER_COLOR = "#323238"
TEXT_PRIMARY = "#f4f4f5"
TEXT_MUTED = "#a1a1aa"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
STATUS_ACTIVE = "#22c55e"
STATUS_PAUSED = "#f59e0b"
STATUS_ERROR = "#ef4444"

GITHUB_URL = "https://github.com/MrAyushBajpai/auto-brightness-windows"


def app_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_path(filename):
    base = Path(getattr(sys, "_MEIPASS", app_base_dir()))
    return base / filename


def acquire_single_instance(name=SINGLE_INSTANCE_MUTEX):
    if sys.platform != "win32":
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [
        ctypes.wintypes.LPVOID,
        ctypes.wintypes.BOOL,
        ctypes.wintypes.LPCWSTR,
    ]
    kernel32.CreateMutexW.restype = ctypes.wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
    kernel32.CloseHandle.restype = ctypes.wintypes.BOOL
    handle = kernel32.CreateMutexW(None, False, name)
    if not handle:
        return None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return False
    return handle


def release_single_instance(handle):
    if not handle or sys.platform != "win32":
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
    kernel32.CloseHandle.restype = ctypes.wintypes.BOOL
    kernel32.CloseHandle(handle)


def exit_program(icon=None):
    global running, active_icon
    running = False
    stop_event.set()
    target_icon = icon or active_icon
    active_icon = None
    if target_icon:
        target_icon.stop()
    root.quit()
    root.destroy()


def _schedule_ui(callback):
    if not running or stop_event.is_set():
        return
    try:
        root.after(0, callback)
    except (RuntimeError, TclError):
        return


def hide_to_tray(on_toggle_auto=None):
    root.withdraw()
    if active_icon is None:
        create_tray_icon(on_toggle_auto=on_toggle_auto)


def restore_from_tray(icon):
    global active_icon
    logging.info("Restoring window from tray")
    active_icon = None
    root.after(0, root.deiconify)
    icon.stop()


def default_function(icon):
    logging.info("Default function triggered")
    restore_from_tray(icon)


def _tray_toggle_label(_item):
    return "Pause Auto Mode" if auto_mode else "Resume Auto Mode"


def create_tray_icon(on_toggle_auto=None, on_exit=None):
    global active_icon
    image = Image.open(resource_path("icon.ico"))

    def handle_toggle(_icon, _item):
        if on_toggle_auto is not None:
            root.after(0, on_toggle_auto)

    def handle_exit(icon, _item):
        if on_exit is not None:
            root.after(0, lambda: on_exit(icon))
        else:
            root.after(0, lambda: exit_program(icon))

    icon = pystray.Icon(
        name="Auto Brightness",
        icon=image,
        title="Auto Brightness",
        menu=pystray.Menu(
            pystray.MenuItem(text="Open", action=default_function, default=True),
            pystray.MenuItem(text=_tray_toggle_label, action=handle_toggle),
            pystray.MenuItem(text="Exit", action=handle_exit),
        ),
    )

    icon.on_left_click = lambda: default_function(icon)
    active_icon = icon

    icon_thread = threading.Thread(target=icon.run, daemon=True)
    icon_thread.start()
    return icon_thread


def clear_large_log_file(log_path, max_size_in_bytes):
    try:
        if os.path.getsize(log_path) > max_size_in_bytes:
            with open(log_path, "w"):
                pass
            return True
    except FileNotFoundError:
        return False
    except OSError as e:
        logging.error("Error while clearing log file: %s", str(e))
    return False


def frame_brightness(frame):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(np.mean(gray))


def compute_screen_brightness(
    avg_brightness,
    low_brightness,
    high_brightness,
    min_brightness=MIN_SCREEN_BRIGHTNESS,
):
    brightness_range = high_brightness - low_brightness
    if brightness_range == 0:
        return 100 if avg_brightness >= high_brightness else min_brightness
    screen_brightness = int(((avg_brightness - low_brightness) / brightness_range) * 100)
    return max(min(screen_brightness, 100), min_brightness)


def open_camera(index=0):
    if sys.platform == "win32":
        capture = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if capture.isOpened():
            return capture
        capture.release()
    return cv2.VideoCapture(index)


def reopen_camera(current_cap, index=0):
    if current_cap is not None:
        current_cap.release()
    return open_camera(index)


def should_update_brightness(target, last, min_delta=BRIGHTNESS_MIN_DELTA):
    if last is None:
        return True
    return abs(target - last) >= min_delta


def is_valid_calibration(low_brightness, high_brightness):
    return low_brightness < high_brightness


def save_calibration(calibration_file, low_brightness, high_brightness):
    with open(calibration_file, "w") as f:
        f.write("# Calibration data for Adaptive Brightness Control\n")
        f.write(f"low_brightness = {low_brightness}\n")
        f.write(f"high_brightness = {high_brightness}\n")


def load_calibration(
    calibration_file,
    default_low=DEFAULT_LOW_BRIGHTNESS,
    default_high=DEFAULT_HIGH_BRIGHTNESS,
):
    values = {
        "low_brightness": float(default_low),
        "high_brightness": float(default_high),
    }

    if not os.path.exists(calibration_file):
        save_calibration(
            calibration_file, values["low_brightness"], values["high_brightness"]
        )
        logging.info("Default calibration data saved.")
        return values["low_brightness"], values["high_brightness"]

    with open(calibration_file, "r") as f:
        for line in f:
            if "=" not in line:
                continue
            key, raw_value = line.split("=", 1)
            key = key.strip()
            if key not in values:
                continue
            try:
                values[key] = float(raw_value.strip())
            except ValueError:
                logging.warning("Ignoring invalid %s value: %s", key, raw_value.strip())

    logging.info("Calibration data loaded.")
    return values["low_brightness"], values["high_brightness"]


def _get_monitor_name():
    try:
        monitors = sbc.list_monitors()
        return monitors[0] if monitors else "Default display"
    except Exception:
        return "Default display"


def _get_initial_brightness():
    try:
        values = sbc.get_brightness()
        return values[0] if values else 50
    except Exception:
        return 50


def center_window(window, width, height):
    screen_width = window.winfo_screenwidth()
    screen_height = window.winfo_screenheight()
    x = (screen_width // 2) - (width // 2)
    y = (screen_height // 2) - (height // 2)
    window.geometry(f"{width}x{height}+{x}+{y}")


def main():
    global root, cap, running, auto_mode

    running = True
    auto_mode = True
    stop_event.clear()

    base_dir = app_base_dir()
    log_file = base_dir / "log.txt"
    log_cleared = clear_large_log_file(log_file, 1024 * 1024)
    logging.basicConfig(
        filename=str(log_file), level=logging.INFO, format="[%(asctime)s]: %(message)s"
    )
    if log_cleared:
        logging.info("Log file cleared due to large size")

    instance_handle = acquire_single_instance()
    if instance_handle is False:
        logging.info("Another instance is already running")
        messagebox.showinfo("Auto Brightness", "Auto Brightness is already running.")
        return

    logging.info("Program started")

    cap_lock = threading.Lock()
    cap = open_camera(0)
    last_brightness = None
    calibration_file = base_dir / "brightness_calibration.txt"
    calibration_data_updated = False
    low_brightness, high_brightness = load_calibration(calibration_file)

    monitor_name = _get_monitor_name()
    shown_brightness = _get_initial_brightness()
    camera_ok = bool(cap.isOpened())

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    root = ctk.CTk(fg_color=WINDOW_BG)
    root.title("Auto Brightness")

    window_width = 360
    window_height = 445
    root.geometry(f"{window_width}x{window_height}")
    center_window(root, window_width, window_height)
    root.resizable(False, False)

    icon_path = resource_path("icon.ico")
    if icon_path.exists():
        root.iconbitmap(str(icon_path))

    container = ctk.CTkFrame(root, fg_color="transparent")
    container.pack(fill="both", expand=True, padx=20, pady=16)

    status_row = ctk.CTkFrame(container, fg_color="transparent")
    status_row.pack(fill="x")

    status_left = ctk.CTkFrame(status_row, fg_color="transparent")
    status_left.pack(side="left", fill="x", expand=True)

    status_line = ctk.CTkFrame(status_left, fg_color="transparent")
    status_line.pack(anchor="w")

    status_dot = ctk.CTkFrame(
        status_line,
        width=9,
        height=9,
        corner_radius=5,
        fg_color=STATUS_ACTIVE if camera_ok else STATUS_ERROR,
    )
    status_dot.pack(side="left", padx=(0, 8))

    status_label = ctk.CTkLabel(
        status_line,
        text="Auto adjusting" if camera_ok else "Camera unavailable",
        font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        text_color=TEXT_PRIMARY,
    )
    status_label.pack(side="left")

    subtitle_label = ctk.CTkLabel(
        status_left,
        text="Reading ambient light..." if camera_ok else "Could not open webcam",
        font=ctk.CTkFont(family="Segoe UI", size=12),
        text_color=TEXT_MUTED,
    )
    subtitle_label.pack(anchor="w", pady=(2, 0))

    auto_var = ctk.BooleanVar(value=True)

    def apply_status_ui(ambient=None, display_pct=None, has_camera_error=False):
        if not running:
            return
        if has_camera_error:
            status_dot.configure(fg_color=STATUS_ERROR)
            status_label.configure(text="Camera unavailable")
            subtitle_label.configure(text="Could not read webcam frame")
        elif auto_mode:
            status_dot.configure(fg_color=STATUS_ACTIVE)
            status_label.configure(text="Auto adjusting")
            if ambient is not None:
                subtitle_label.configure(text=f"Room light {ambient:.0f} / 255")
            else:
                subtitle_label.configure(text="Reading ambient light...")
        else:
            status_dot.configure(fg_color=STATUS_PAUSED)
            status_label.configure(text="Paused")
            if ambient is not None:
                subtitle_label.configure(text=f"Last reading {ambient:.0f} / 255")
            else:
                subtitle_label.configure(text="Brightness updates paused")

        if display_pct is not None:
            brightness_value_label.configure(text=f"{display_pct}%")
            brightness_bar.set(max(0.0, min(1.0, display_pct / 100.0)))

    def toggle_auto_mode(from_switch=False):
        global auto_mode
        if from_switch:
            auto_mode = bool(auto_var.get())
        else:
            auto_mode = not auto_mode
            auto_var.set(auto_mode)
        logging.info("Auto brightness %s", "resumed" if auto_mode else "paused")
        apply_status_ui(has_camera_error=not camera_ok)

    auto_switch = ctk.CTkSwitch(
        status_row,
        text="",
        width=44,
        switch_width=40,
        switch_height=20,
        variable=auto_var,
        progress_color=ACCENT,
        button_color=TEXT_PRIMARY,
        button_hover_color="#ffffff",
        fg_color=BORDER_COLOR,
        command=lambda: toggle_auto_mode(from_switch=True),
    )
    auto_switch.pack(side="right", padx=(12, 0))

    gauge_block = ctk.CTkFrame(container, fg_color="transparent")
    gauge_block.pack(fill="x", pady=(22, 0))

    gauge_header = ctk.CTkFrame(gauge_block, fg_color="transparent")
    gauge_header.pack(fill="x")

    ctk.CTkLabel(
        gauge_header,
        text="Display brightness",
        font=ctk.CTkFont(family="Segoe UI", size=12),
        text_color=TEXT_MUTED,
    ).pack(side="left")

    brightness_value_label = ctk.CTkLabel(
        gauge_header,
        text=f"{shown_brightness}%",
        font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
        text_color=TEXT_PRIMARY,
    )
    brightness_value_label.pack(side="right")

    brightness_bar = ctk.CTkProgressBar(
        gauge_block,
        height=10,
        corner_radius=5,
        fg_color=SURFACE_BG,
        progress_color=ACCENT,
        border_width=1,
        border_color=BORDER_COLOR,
    )
    brightness_bar.pack(fill="x", pady=(8, 6))
    brightness_bar.set(max(0.0, min(1.0, shown_brightness / 100.0)))

    ctk.CTkLabel(
        gauge_block,
        text=monitor_name,
        font=ctk.CTkFont(family="Segoe UI", size=11),
        text_color=TEXT_MUTED,
    ).pack(anchor="w")

    ctk.CTkFrame(container, height=1, fg_color=BORDER_COLOR).pack(fill="x", pady=(16, 14))

    ctk.CTkLabel(
        container,
        text="Calibration",
        font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        text_color=TEXT_PRIMARY,
    ).pack(anchor="w", pady=(0, 8))

    cal_row = ctk.CTkFrame(container, fg_color="transparent")
    cal_row.pack(fill="x")
    cal_row.grid_columnconfigure((0, 1), weight=1)

    def refresh_calibration_labels():
        dark_btn.configure(text=f"Set dark\n{low_brightness:.0f}")
        bright_btn.configure(text=f"Set bright\n{high_brightness:.0f}")

    def capture_calibration_frame():
        with cap_lock:
            ret, frame = cap.read()
        if not ret or frame is None:
            return None
        return frame_brightness(frame)

    def calibrate_low():
        nonlocal low_brightness, calibration_data_updated, last_brightness
        messagebox.showinfo(
            "Dark Calibration",
            "Cover the camera or point it at the darkest part of the room, then click OK.",
        )
        reading = capture_calibration_frame()
        if reading is None:
            logging.error("Failed to capture frame for low brightness calibration")
            messagebox.showerror("Error", "Could not capture a frame from the camera.")
            return
        if not is_valid_calibration(reading, high_brightness):
            messagebox.showwarning(
                "Invalid Calibration",
                f"Dark reading ({reading:.1f}) must be lower than the bright point ({high_brightness:.1f}).",
            )
            return
        low_brightness = reading
        calibration_data_updated = True
        last_brightness = None
        save_calibration(calibration_file, low_brightness, high_brightness)
        refresh_calibration_labels()
        logging.info("Low brightness calibrated to: %f", low_brightness)
        messagebox.showinfo("Dark Calibration", f"Dark point saved: {low_brightness:.1f}")

    def calibrate_high():
        nonlocal high_brightness, calibration_data_updated, last_brightness
        messagebox.showinfo(
            "Bright Calibration",
            "Point the camera at the brightest part of the room or shine a light near it, then click OK.",
        )
        reading = capture_calibration_frame()
        if reading is None:
            logging.error("Failed to capture frame for high brightness calibration")
            messagebox.showerror("Error", "Could not capture a frame from the camera.")
            return
        if not is_valid_calibration(low_brightness, reading):
            messagebox.showwarning(
                "Invalid Calibration",
                f"Bright reading ({reading:.1f}) must be higher than the dark point ({low_brightness:.1f}).",
            )
            return
        high_brightness = reading
        calibration_data_updated = True
        last_brightness = None
        save_calibration(calibration_file, low_brightness, high_brightness)
        refresh_calibration_labels()
        logging.info("High brightness calibrated to: %f", high_brightness)
        messagebox.showinfo("Bright Calibration", f"Bright point saved: {high_brightness:.1f}")

    dark_btn = ctk.CTkButton(
        cal_row,
        text=f"Set dark\n{low_brightness:.0f}",
        height=54,
        corner_radius=8,
        fg_color=SURFACE_BG,
        hover_color="#2c2c32",
        border_width=1,
        border_color=BORDER_COLOR,
        text_color=TEXT_PRIMARY,
        font=ctk.CTkFont(family="Segoe UI", size=12),
        command=calibrate_low,
    )
    dark_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))

    bright_btn = ctk.CTkButton(
        cal_row,
        text=f"Set bright\n{high_brightness:.0f}",
        height=54,
        corner_radius=8,
        fg_color=SURFACE_BG,
        hover_color="#2c2c32",
        border_width=1,
        border_color=BORDER_COLOR,
        text_color=TEXT_PRIMARY,
        font=ctk.CTkFont(family="Segoe UI", size=12),
        command=calibrate_high,
    )
    bright_btn.grid(row=0, column=1, sticky="ew", padx=(6, 0))

    ctk.CTkLabel(
        container,
        text="Each button shows instructions before capturing a frame.",
        font=ctk.CTkFont(family="Segoe UI", size=11),
        text_color=TEXT_MUTED,
    ).pack(anchor="w", pady=(8, 0))

    ctk.CTkFrame(container, height=1, fg_color=BORDER_COLOR).pack(fill="x", pady=(16, 12))

    footer = ctk.CTkFrame(container, fg_color="transparent")
    footer.pack(fill="x")

    ctk.CTkButton(
        footer,
        text="Hide to tray",
        width=96,
        height=30,
        corner_radius=6,
        fg_color=SURFACE_BG,
        hover_color="#2c2c32",
        border_width=1,
        border_color=BORDER_COLOR,
        text_color=TEXT_PRIMARY,
        font=ctk.CTkFont(family="Segoe UI", size=12),
        command=lambda: hide_to_tray(on_toggle_auto=toggle_auto_mode),
    ).pack(side="left")

    github_label = ctk.CTkLabel(
        footer,
        text="GitHub",
        font=ctk.CTkFont(family="Segoe UI", size=11),
        text_color=ACCENT,
        cursor="hand2",
    )
    github_label.pack(side="left", padx=(12, 0))
    github_label.bind("<Button-1>", lambda _e: webbrowser.open(GITHUB_URL))

    ctk.CTkButton(
        footer,
        text="Exit",
        width=60,
        height=30,
        corner_radius=6,
        fg_color="transparent",
        hover_color="#2f1f22",
        text_color=STATUS_ERROR,
        font=ctk.CTkFont(family="Segoe UI", size=12),
        command=lambda: exit_program(None),
    ).pack(side="right")

    credit_row = ctk.CTkFrame(container, fg_color="transparent")
    credit_row.pack(fill="x", pady=(12, 0))

    ctk.CTkLabel(
        credit_row,
        text="Designed by Anjali Shakya and Ayush Bajpai with love",
        font=ctk.CTkFont(family="Segoe UI", size=11),
        text_color=TEXT_MUTED,
    ).pack(anchor="center")

    def worker_loop():
        global cap
        nonlocal last_brightness, camera_ok
        camera_error_logged = False
        while not stop_event.is_set() and running:
            if not auto_mode:
                stop_event.wait(POLL_INTERVAL_MS / 1000.0)
                continue

            with cap_lock:
                ret, frame = cap.read()

            if not ret or frame is None:
                camera_ok = False
                if not camera_error_logged:
                    logging.error(
                        "Failed to capture frame from camera; retrying every %ss",
                        CAMERA_RETRY_INTERVAL_MS / 1000.0,
                    )
                    camera_error_logged = True
                _schedule_ui(lambda: apply_status_ui(has_camera_error=True))
                if stop_event.wait(CAMERA_RETRY_INTERVAL_MS / 1000.0):
                    break
                if running and not stop_event.is_set():
                    with cap_lock:
                        cap = reopen_camera(cap, 0)
                continue

            if camera_error_logged:
                logging.info("Camera reconnected")
                camera_error_logged = False
            camera_ok = True
            avg_brightness = frame_brightness(frame)
            target_brightness = compute_screen_brightness(
                avg_brightness, low_brightness, high_brightness
            )

            applied = last_brightness
            if should_update_brightness(target_brightness, last_brightness):
                try:
                    sbc.set_brightness(target_brightness)
                    last_brightness = target_brightness
                    applied = target_brightness
                except sbc.ScreenBrightnessError as e:
                    logging.error("Failed to set screen brightness: %s", str(e))

            _schedule_ui(
                lambda a=avg_brightness, d=applied: apply_status_ui(
                    ambient=a, display_pct=d, has_camera_error=False
                )
            )

            stop_event.wait(POLL_INTERVAL_MS / 1000.0)

    worker = threading.Thread(target=worker_loop, daemon=True)
    worker.start()

    root.protocol("WM_DELETE_WINDOW", lambda: hide_to_tray(on_toggle_auto=toggle_auto_mode))
    root.mainloop()

    stop_event.set()
    worker.join(timeout=1.0)

    if calibration_data_updated:
        logging.info("Using new calibration data")
    else:
        logging.info("Using previous calibration data")

    logging.info("Program ended")
    cap.release()
    cv2.destroyAllWindows()
    release_single_instance(instance_handle)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logging.error("Exception occurred", exc_info=True)
        messagebox.showerror("Error", f"An error occurred: {e!s}")
        if sys.stdin is not None and sys.stdin.isatty():
            input("Press Enter to exit...")
        sys.exit(1)
