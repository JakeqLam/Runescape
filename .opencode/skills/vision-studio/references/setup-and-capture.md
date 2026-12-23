# Setup, capture & coordinate systems

## Environment (verified)

- Windows 10/11, Python **3.12.16** (uv), Node **24.24.0** (fnm).
- `uv sync --locked`; `cd frontend; npm ci`.
- Dependencies: `opencv-python`, `numpy`, `fastapi`, `uvicorn`, `mss`, `pyautogui`, `pywin32`
  (dev: `pytest`, `ruff`, `httpx`).
- Run app: `powershell -ExecutionPolicy Bypass -File .\start.ps1` (backend
  `http://127.0.0.1:8000`, frontend `http://127.0.0.1:5173`; `-NoBrowser` optional).
- Checks: `uv run --locked pytest -q`, `uv run --locked ruff check backend`,
  `cd frontend && npm run build`.

## Window discovery & capture

- `WindowService` (`windows.py`) enumerates visible top-level windows; returns id/pid/title/
  minimized/bounds; `resolve(window_id, pid)` validates identity and reads client-area `Bounds`
  (`ClientToScreen` + `GetClientRect`) in physical pixels. DPI awareness is set process-wide
  (`SetProcessDpiAwarenessContext(-4)`).
- `capture.grab_client_area(service, window_id, pid)` validates window, checks bounds are inside
  the virtual desktop, rejects >16 MP, and grabs visible screen pixels via MSS (occluded content
  is not captured). Returns `(BGR ndarray, Bounds)`.
- Capture never injects or reads game memory; screenshots are not persisted automatically.

## Coordinate spaces (`coordinates.py`)

| Space | Definition |
|---|---|
| preview | CSS pixel inside rendered preview element (`object-fit: contain`); letterbox possible |
| image | pixel in original captured client-area frame |
| roi | pixel relative to a selected ROI in image space |
| client | pixel relative to target client area (physical px) |
| desktop | absolute Windows desktop physical px (may be negative) |

Functions: `fit_contain(image, container)` → `Letterbox(scale, offset_x, offset_y,
rendered_width, rendered_height)`; `preview_to_image` / `image_to_preview` (bounds check + optional
clamp); `image_to_roi` / `roi_to_image`; `image_to_client` / `client_to_image` (capture scale);
`client_to_desktop` / `desktop_to_client`; `inside_client`; `resolve_spaces` validates and returns
all spaces; `dpi_info(hwnd)` returns DPI/scale/aware best-effort.

For an uncropped client-area capture image == client. Tests in `backend/tests/test_coordinates.py`
cover letterboxing, ROI, negative desktop coordinates, scaled captures, invalid bounds. The single
`Bounds` dataclass lives in `coordinates.py` and is re-exported by `windows.py`.
