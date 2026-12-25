# Camera Viewer – Qt / PySide6

Desktop app for live camera preview, photo capture and FPS measurement. One interface covers a built-in simulator, ordinary webcams and industrial cameras (HikRobot, Daheng, Basler, GenTL).

![Main window running the simulated camera](docs/screenshot.png)

> The interface, code and comments are in Turkish.

## Features

- **Works without hardware.** The simulated camera produces a moving test pattern at 30 FPS.
- **Responsive UI.** Frames are read in a separate `QThread` and passed to the window through signals.
- **Two FPS counters.** Capture rate and actual paint rate are measured separately, so dropped frames are visible.
- **Photo capture** with the button or the space bar, saved as PNG in `fotograflar/`. Paths with non-ASCII characters work on Windows, where `cv2.imwrite` can fail.
- **SDKs load on demand.** If a vendor SDK is missing, the app reports it and the other cameras keep working.

## Run it

```bash
pip install -r requirements.txt
python main.py
```

Open the webcam directly:

```bash
python main.py --arka-uc webcam --otomatik-baslat
```

Smoke test: stream, take a photo, print the measurements and exit (exit code 1 if no frame arrives):

```bash
python main.py --otomatik-test
```

## Camera backends

| Option | Camera | Needs |
|---|---|---|
| `simulasyon` | Simulated | nothing |
| `webcam` | USB / built-in | OpenCV |
| `hik` | HikRobot | MVS SDK; `MVS_PYTHON_PATH` if installed elsewhere |
| `daheng` | Daheng | Galaxy SDK, `iai-gxipy` |
| `basler` | Basler | `pypylon` |
| `gentl` | Any GenTL camera | `harvesters` and the vendor's `.cti` file |

To add a camera, implement the `Kamera` class in `kamera/base.py` and register it in `kamera/fabrika.py`.

## Layout

| Path | Content |
|---|---|
| `arayuz/` | Main window, image widget, capture thread |
| `kamera/` | Camera interface, simulator, webcam, backend registry |
| `camera_sdk/` | Wrappers around the vendor SDKs |
| `tests/` | Tests, no display or camera needed |

## Tests

```bash
python -m unittest discover -s tests -v
```

They cover colour conversion, saving to non-ASCII paths, streaming and capture, closing the camera with frames still queued, a camera failing mid-stream, and a missing SDK.

## Status

Tested on Windows with Python 3.13 and the simulated camera. The industrial backends have **not** been tested with real cameras in this version. The interface has no exposure or gain controls yet, although the backends support both.

## License

MIT
