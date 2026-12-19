# Auto Brightness Windows

This Python application adjusts the screen brightness based on the average brightness of the camera frame. It can be useful in situations where the ambient lighting conditions change frequently, such as in a room with windows or in an outdoor environment.

## Installation

1. Clone the repository or download the source code.
2. Install the required Python modules using `pip`: `pip install -r requirements.txt`
3. Run the application using the following command: `python main.py`


## Usage

The application will open the default camera and adjust the screen brightness based on the average brightness of the camera frame.

## Benchmarks

Run the local hardware benchmark on Windows with a webcam:

```bash
python benchmarks/benchmark.py
```

Raw per-trial results are saved in `benchmarks/results.json`. Measured on Windows 11 (`10.0.26300`), Intel Core i5-11400H (12 logical CPUs), Python 3.12.10, `640x480` webcam, `BOE Display Technology 0AE4`:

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

`CAP_DSHOW` opened the camera 87.32x faster than the default `MSMF` backend on this machine. The sum of median hardware I/O plus compute is 105.96 ms, slightly over the 100 ms timer interval in `main.py`.

## License

This project is licensed under the MIT License - see the LICENSE file for details.
