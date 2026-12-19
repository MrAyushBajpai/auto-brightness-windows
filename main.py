import cv2
import numpy as np
import screen_brightness_control as sbc
import os
import logging
import tkinter as tk
from tkinter import messagebox
from tkinter import ttk
from ttkthemes import ThemedTk
from PIL import Image
import pystray
import threading
import webbrowser
import sys

running = True
auto_mode = True
DEFAULT_LOW_BRIGHTNESS = 50
DEFAULT_HIGH_BRIGHTNESS = 255
POLL_INTERVAL_MS = 250
BRIGHTNESS_MIN_DELTA = 2


def exit_program(icon=None):
    global running
    running = False
    if icon:
        icon.stop()
    root.quit()
    root.destroy()


def hide_to_tray():
    root.withdraw()
    create_tray_icon()


def restore_from_tray(icon):
    logging.info("Restoring window from tray")
    root.deiconify()
    icon.stop()


def default_function(icon):
    logging.info("Default function triggered")
    restore_from_tray(icon)


def create_tray_icon():
    image = Image.open("icon.ico")
    icon = pystray.Icon(
        name="Adaptive Brightness Control",
        icon=image,
        title="Adaptive Brightness Control",
        menu=pystray.Menu(
            pystray.MenuItem(text="Launch App", action=default_function, default=True)
        ),
    )

    icon.on_left_click = lambda: default_function(icon)

    icon_thread = threading.Thread(target=icon.run)
    icon_thread.start()
    return icon_thread


def clear_large_log_file(log_path, max_size_in_bytes):
    try:
        if os.path.getsize(log_path) > max_size_in_bytes:
            with open(log_path, "w"):
                pass
            logging.info("Log file cleared due to large size")
    except FileNotFoundError:
        return
    except OSError as e:
        logging.error("Error while clearing log file: %s", str(e))


def frame_brightness(frame):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(np.mean(gray))


def compute_screen_brightness(avg_brightness, low_brightness, high_brightness):
    brightness_range = high_brightness - low_brightness
    if brightness_range == 0:
        return 100 if avg_brightness >= high_brightness else 0
    screen_brightness = int(((avg_brightness - low_brightness) / brightness_range) * 100)
    return max(min(screen_brightness, 100), 0)


def open_camera(index=0):
    if sys.platform == "win32":
        capture = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if capture.isOpened():
            return capture
        capture.release()
    return cv2.VideoCapture(index)


def should_update_brightness(target, last, min_delta=BRIGHTNESS_MIN_DELTA):
    if last is None:
        return True
    return abs(target - last) >= min_delta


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


def main():
    global root, cap

    log_file = "log.txt"
    logging.basicConfig(
        filename=log_file, level=logging.INFO, format="[%(asctime)s]: %(message)s"
    )

    def calibrate_low_brightness():
        nonlocal low_brightness, calibration_data_updated
        messagebox.showinfo("Calibration", "Please aim the camera at a low-light environment and press OK to calibrate.")
        ret, frame = cap.read()
        if not ret:
            logging.error("Failed to capture frame for low brightness calibration")
            messagebox.showerror("Error", "Failed to capture frame for low brightness calibration")
            return
        low_brightness = frame_brightness(frame)
        logging.info("Low brightness calibrated to: %f", low_brightness)
        calibration_data_updated = True
        messagebox.showinfo("Calibration", f"Low brightness calibrated to: {low_brightness:.2f}")

    def calibrate_high_brightness():
        nonlocal high_brightness, calibration_data_updated
        messagebox.showinfo("Calibration", "Please aim the camera at a well-lit environment and press OK to calibrate.")
        ret, frame = cap.read()
        if not ret:
            logging.error("Failed to capture frame for high brightness calibration")
            messagebox.showerror("Error", "Failed to capture frame for high brightness calibration")
            return
        high_brightness = frame_brightness(frame)
        logging.info("High brightness calibrated to: %f", high_brightness)
        calibration_data_updated = True
        messagebox.showinfo("Calibration", f"High brightness calibrated to: {high_brightness:.2f}")

    def save_calibration_data():
        save_calibration(calibration_file, low_brightness, high_brightness)
        logging.info("Calibration data saved.")
        messagebox.showinfo("Calibration", "Calibration data saved.")

    def start_calibration():
        calibrate_low_brightness()
        calibrate_high_brightness()
        save_calibration_data()

    clear_large_log_file(log_file, 1024 * 1024)

    logging.info("Program started")

    cap = open_camera(0)
    last_brightness = None

    calibration_file = "brightness_calibration.txt"
    calibration_data_updated = False
    low_brightness, high_brightness = load_calibration(calibration_file)


    def center_window(window, width, height):
        screen_width = window.winfo_screenwidth()
        screen_height = window.winfo_screenheight()

        x = (screen_width // 2) - (width // 2)
        y = (screen_height // 2) - (height // 2)

        window.geometry(f"{width}x{height}+{x}+{y}")

    root = ThemedTk(theme="black")
    root.title("Adaptive Brightness Control Calibration")

    window_width = 400
    window_height = 350
    root.geometry(f"{window_width}x{window_height}")  # Set the initial size
    center_window(root, window_width, window_height)  # Center the window

    # Set window icon
    root.iconbitmap("icon.ico")

    # Disable the maximize button
    root.resizable(False, False)  # Disable resizing in both directions

    style = ttk.Style()
    style.configure('TButton', font=('Helvetica', 12), padding=10)

    frame = ttk.Frame(root, padding="10")
    frame.pack(fill=tk.BOTH, expand=True)

    calibrate_button = ttk.Button(frame, text="Start Calibration", command=start_calibration)
    calibrate_button.pack(pady=10, fill=tk.X)

    hide_button = ttk.Button(frame, text="Hide to Tray", command=hide_to_tray)
    hide_button.pack(pady=10, fill=tk.X)

    def toggle_auto_mode():
        global auto_mode
        auto_mode = not auto_mode
        if auto_mode:
            auto_button.config(text="Pause Auto Mode")
            logging.info("Auto brightness resumed")
        else:
            auto_button.config(text="Resume Auto Mode")
            logging.info("Auto brightness paused")

    auto_button = ttk.Button(frame, text="Pause Auto Mode", command=toggle_auto_mode)
    auto_button.pack(pady=10, fill=tk.X)

    exit_button = ttk.Button(frame, text="Exit", command=lambda: exit_program(None))
    exit_button.pack(pady=10, fill=tk.X)

    def open_github_link(event):
        webbrowser.open("https://github.com/MrAyushBajpai/auto-brightness-windows")

    bottom_frame = ttk.Frame(root)
    bottom_frame.pack(side=tk.BOTTOM, fill=tk.X)

    footer_label = tk.Label(bottom_frame, text="Designed by Anjali Shakya. ", fg="white", bg="#424242")
    footer_label.pack(anchor=tk.CENTER)

    github_link = tk.Label(bottom_frame, text="GitHub", fg="#0096FF", bg="#424242", cursor="hand2")
    github_link.pack(anchor=tk.CENTER)
    github_link.bind("<Button-1>", open_github_link)

    def main_loop():
        nonlocal last_brightness
        if running:
            if not auto_mode:
                root.after(POLL_INTERVAL_MS, main_loop)
                return

            ret, frame = cap.read()
            if not ret:
                logging.error("Failed to capture frame from camera")
                root.after(POLL_INTERVAL_MS, main_loop)
                return

            avg_brightness = frame_brightness(frame)
            screen_brightness = compute_screen_brightness(
                avg_brightness, low_brightness, high_brightness
            )
            if should_update_brightness(screen_brightness, last_brightness):
                try:
                    sbc.set_brightness(screen_brightness)
                    last_brightness = screen_brightness
                except sbc.ScreenBrightnessError as e:
                    logging.error("Failed to set screen brightness: %s", str(e))

            root.after(POLL_INTERVAL_MS, main_loop)

    root.after(POLL_INTERVAL_MS, main_loop)

    # Override the close button to minimize to tray
    root.protocol("WM_DELETE_WINDOW", hide_to_tray)

    root.mainloop()

    # Log whether default, previous, or new data was used
    if calibration_data_updated:
        logging.info("Using new calibration data")
    else:
        logging.info("Using previous calibration data")

    # Log program end
    logging.info("Program ended")

    # Release the camera and close all windows
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logging.error("Exception occurred", exc_info=True)
        messagebox.showerror("Error", f"An error occurred: {str(e)}")
        input("Press Enter to exit...")
        sys.exit()
