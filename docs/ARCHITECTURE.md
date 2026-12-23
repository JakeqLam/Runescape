# Architecture — v0.2.0

```text
React / TypeScript (127.0.0.1:5173)
    | same-origin /api via Vite proxy
FastAPI (127.0.0.1:8000)
    |                 |
Win32 HWND + PID      Goblin fixture
Client rect -> MSS    OpenCV source / Canny
    |                 |
    +-> OpenCV encode <-+
           |
      Frame JSON
```

Windows discovery uses standard library ctypes and Win32. No extra pywin32
dependency is required. Window identity consists of a decimal HWND string and PID;
each capture validates identity, visibility and minimized state, computes client
bounds and grabs the current visible pixels with MSS. Physical desktop coordinates
may be negative for secondary monitors. The client area excludes the title bar/borders.
The API refuses rectangles outside the virtual desktop and previews over 16 megapixels.
Multi-monitor layouts with gaps, window occlusion, protected content and DPI edge
cases need Windows validation; no hidden-window capture guarantee is made.

## API contract

All routes are local. JSON fields use snake_case in the API and TypeScript.

| Method | Endpoint | Response |
|---|---|---|
| GET | /api/health | status, version, platform, desktop_capture, opencv |
| GET | /api/windows | windows: [{ id, pid, title, minimized, bounds }] |
| GET | /api/fixtures | fixtures: [{ id, name }] |
| GET | /api/fixtures/goblin?mode=source | image, width, height, mode, elapsed_ms |
| GET | /api/fixtures/goblin?mode=edges | same frame shape, Canny edge image |
| POST | /api/capture | image, width, height, bounds, elapsed_ms |

Capture request: `{"window_id":"12345","pid":123}`.
Bounds: `{"left":-500,"top":120,"width":1280,"height":720}`.
Image is a base64 data URL with MIME type. Window errors return 409;
Windows-only discovery returns 503 on other OSes.

The React preview uses serial requests up to the selected FPS ceiling, without
overlapping requests. On error, capture stops and retains the last preview.
Snapshot download saves that exact displayed image. No backend disk writes.
A fixture edge result is a diagnostic, not object recognition.

## Development scope

The API/GUI boundary is the initial seam for parallel development. Avoid
additional framework layers until new functionality requires them.
For future high-rate imaging, evaluate binary frames or WebSocket transport;
the bounded serial JSON preview is intentionally simple for the first milestone.
