import argparse
import ctypes
import ctypes.wintypes
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
import winreg
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import cv2
import screen_brightness_control as sbc

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import main  # noqa: E402

STARTUP_TRIALS = 3
COMPUTE_WARMUP = 50
COMPUTE_ITERATIONS = 1000
READ_WARMUP = 5
READ_ITERATIONS = 30
BRIGHTNESS_ITERATIONS = 10
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"

BACKENDS = {
    "default": None,
    "dshow": cv2.CAP_DSHOW,
}


class ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_rss_mb():
    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
    kernel32.K32GetProcessMemoryInfo.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.POINTER(ProcessMemoryCounters),
        ctypes.wintypes.DWORD,
    ]
    kernel32.K32GetProcessMemoryInfo.restype = ctypes.wintypes.BOOL
    ok = kernel32.K32GetProcessMemoryInfo(
        kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    )
    if not ok:
        return None
    return round(counters.WorkingSetSize / (1024 * 1024), 2)


def get_cpu_name():
    try:
        key_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except OSError:
        return platform.processor() or "unknown"


def get_environment():
    packages = ["opencv-python", "numpy", "screen_brightness_control", "Pillow", "pystray", "customtkinter"]
    versions = {name: version(name) for name in packages}
    try:
        monitors = sbc.list_monitors()
    except Exception:
        monitors = []

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "cpu": get_cpu_name(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "monitors": monitors,
        "packages": versions,
    }


def percentile(sorted_values, pct):
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_values[low]
    weight = rank - low
    return sorted_values[low] * (1 - weight) + sorted_values[high] * weight


def summarize(samples, digits=3):
    values = [round(v, digits) for v in samples]
    ordered = sorted(values)
    return {
        "n": len(values),
        "median": round(statistics.median(ordered), digits),
        "mean": round(statistics.mean(ordered), digits),
        "min": round(ordered[0], digits),
        "max": round(ordered[-1], digits),
        "p95": round(percentile(ordered, 95), digits),
        "samples": values,
    }


def probe_camera(backend_name):
    backend = BACKENDS[backend_name]
    t0 = time.perf_counter()
    cap = cv2.VideoCapture(0) if backend is None else cv2.VideoCapture(0, backend)
    t_open = time.perf_counter()
    opened = bool(cap.isOpened())
    first_frame_ms = None
    frame_shape = None
    resolved_backend = None
    if opened:
        try:
            resolved_backend = cap.getBackendName()
        except cv2.error:
            resolved_backend = None
        t_read0 = time.perf_counter()
        ret, frame = cap.read()
        t_read1 = time.perf_counter()
        if ret and frame is not None:
            first_frame_ms = round((t_read1 - t_read0) * 1000.0, 2)
            frame_shape = list(frame.shape)
    cap.release()
    t_end = time.perf_counter()
    return {
        "backend_requested": backend_name,
        "backend_resolved": resolved_backend,
        "opened": opened,
        "frame_shape": frame_shape,
        "open_ms": round((t_open - t0) * 1000.0, 2),
        "first_frame_ms": first_frame_ms,
        "total_ms": round((t_end - t0) * 1000.0, 2),
    }


def benchmark_camera_startup(trials):
    results = {"default": [], "dshow": []}
    for trial in range(trials):
        for name in ("default", "dshow"):
            proc = subprocess.run(
                [sys.executable, __file__, "--probe-camera", name],
                capture_output=True,
                text=True,
                check=True,
            )
            entry = json.loads(proc.stdout.strip().splitlines()[-1])
            entry["trial"] = trial + 1
            results[name].append(entry)
            print(
                f"startup trial {trial + 1}/{trials} [{name}]: "
                f"open={entry['open_ms']}ms first_frame={entry['first_frame_ms']}ms "
                f"total={entry['total_ms']}ms backend={entry['backend_resolved']}",
                flush=True,
            )

    summary = {}
    for name, entries in results.items():
        open_vals = [e["open_ms"] for e in entries if e["opened"]]
        total_vals = [e["total_ms"] for e in entries if e["first_frame_ms"] is not None]
        resolved = next((e["backend_resolved"] for e in entries if e["backend_resolved"]), None)
        summary[name] = {
            "backend_resolved": resolved,
            "open_ms": summarize(open_vals, digits=2) if open_vals else None,
            "total_ms": summarize(total_vals, digits=2) if total_vals else None,
            "raw_trials": entries,
        }

    default_med = summary["default"]["open_ms"]["median"] if summary["default"]["open_ms"] else None
    dshow_med = summary["dshow"]["open_ms"]["median"] if summary["dshow"]["open_ms"] else None
    speedup = round(default_med / dshow_med, 2) if (default_med and dshow_med) else None
    summary["open_speedup_dshow_vs_default"] = speedup
    return summary


def benchmark_frame_and_reads():
    rss_after_import_mb = get_rss_mb()
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise RuntimeError("Could not open camera with CAP_DSHOW")

    try:
        frame = None
        for _ in range(READ_WARMUP):
            ret, sample = cap.read()
            if ret and sample is not None:
                frame = sample
        if frame is None:
            raise RuntimeError("Could not read warm-up frame from camera")

        read_ms = []
        levels = []
        for _ in range(READ_ITERATIONS):
            t0 = time.perf_counter()
            ret, sample = cap.read()
            t1 = time.perf_counter()
            if ret and sample is not None:
                read_ms.append((t1 - t0) * 1000.0)
                levels.append(main.frame_brightness(sample))

        rss_with_camera_mb = get_rss_mb()
    finally:
        cap.release()

    for _ in range(COMPUTE_WARMUP):
        avg = main.frame_brightness(frame)
        main.compute_screen_brightness(avg, 50, 255)

    compute_ms = []
    for _ in range(COMPUTE_ITERATIONS):
        t0 = time.perf_counter()
        avg = main.frame_brightness(frame)
        main.compute_screen_brightness(avg, 50, 255)
        t1 = time.perf_counter()
        compute_ms.append((t1 - t0) * 1000.0)

    return {
        "frame_shape": list(frame.shape),
        "frame_compute_ms": summarize(compute_ms, digits=4),
        "camera_read_ms": summarize(read_ms, digits=2),
        "ambient_brightness": {
            "n": len(levels),
            "mean": round(statistics.mean(levels), 2),
            "stdev": round(statistics.stdev(levels), 2) if len(levels) > 1 else 0.0,
            "min": round(min(levels), 2),
            "max": round(max(levels), 2),
            "samples": [round(v, 2) for v in levels],
        },
        "rss_mb": {
            "after_import": rss_after_import_mb,
            "with_camera_open": rss_with_camera_mb,
        },
    }


def benchmark_brightness_writes():
    initial = sbc.get_brightness()[0]
    alt = initial - 1 if initial > 0 else 1
    write_ms = []
    try:
        for i in range(BRIGHTNESS_ITERATIONS):
            target = alt if i % 2 == 0 else initial
            t0 = time.perf_counter()
            sbc.set_brightness(target)
            t1 = time.perf_counter()
            write_ms.append((t1 - t0) * 1000.0)
    finally:
        sbc.set_brightness(initial)

    return {
        "initial_percent": initial,
        "set_brightness_ms": summarize(write_ms, digits=2),
    }


def run_all():
    env = get_environment()
    print(f"Environment: {env['os']} | {env['cpu']} | Python {env['python']}", flush=True)

    startup = benchmark_camera_startup(STARTUP_TRIALS)
    frame_and_reads = benchmark_frame_and_reads()
    brightness = benchmark_brightness_writes()

    read_med = frame_and_reads["camera_read_ms"]["median"]
    compute_med = frame_and_reads["frame_compute_ms"]["median"]
    write_med = brightness["set_brightness_ms"]["median"]
    cycle_estimate_ms = round(read_med + compute_med + write_med, 2)

    data = {
        "environment": env,
        "camera_startup": startup,
        "frame_and_reads": frame_and_reads,
        "brightness_io": brightness,
        "estimated_loop_cycle_ms": cycle_estimate_ms,
        "loop_interval_ms": 100,
    }

    RESULTS_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved raw results to {RESULTS_PATH}")
    print(
        f"Camera open median: default={startup['default']['open_ms']['median']}ms "
        f"vs dshow={startup['dshow']['open_ms']['median']}ms "
        f"(speedup={startup['open_speedup_dshow_vs_default']}x)"
    )
    print(
        f"Frame compute median={compute_med}ms p95={frame_and_reads['frame_compute_ms']['p95']}ms "
        f"| camera read median={read_med}ms "
        f"| set_brightness median={write_med}ms"
    )
    print(f"Estimated loop cycle (sum of medians): {cycle_estimate_ms}ms / 100ms budget")
    print(
        f"RSS memory: {frame_and_reads['rss_mb']['after_import']} MB (after import), "
        f"{frame_and_reads['rss_mb']['with_camera_open']} MB (camera open)"
    )


def parse_args():
    parser = argparse.ArgumentParser(description="Benchmark auto-brightness-windows on local Windows hardware.")
    parser.add_argument("--probe-camera", choices=sorted(BACKENDS))
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.probe_camera:
        print(json.dumps(probe_camera(args.probe_camera)))
    else:
        run_all()
