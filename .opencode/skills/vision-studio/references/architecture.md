# Architecture & ownership (verified from repository)

```
MSS capture (visible client-area pixels)
  → FastAPI /api/capture (optional recognize)
      → recognition.detect()        frozen v0.5 goblin detector
      → ocr.read_uptext()           limited UpText glyph-atlas prototype
      → cursor / bounds / timings
  → JSON payload (base64 JPEG + detections + metrics)
      → React LiveRecognition (hook + focused components)
          → SVG boxes / cursor / click-target highlight
          → match log (client state, de-dup tracks 46 px / 10 s, CSV export)
          → click loop controls (Start/Stop) → /api/input/*
```

## Backend ownership

| Module | Responsibility |
|---|---|
| `backend/app/main.py` | App creation, TrustedHost + local-origin middleware, lifespan (`app.state.services`), switches services off on shutdown, includes routers |
| `backend/app/config.py` | App version, allowed origins, goblin-loop defaults |
| `backend/app/services.py` | `AppServices` singleton: cached `WindowService`, function hooks (`grab_client_area`, `cursor_position`, `detect`, `read_uptext`, `detect_xp`), `InputManager`, `ClickLoopRunner`, `xp_state`, `GoblinClickService` |
| `backend/app/interaction.py` | App-specific goblin loop: capture → XP watch → detect → highest-confidence target → click; typed `GoblinLoopParams`; `resolve_target` |
| `backend/app/api/system.py` | `/api/health`, `/api/windows`, `/api/fixtures`, `/api/fixtures/goblin`, `/api/capture` |
| `backend/app/api/input_routes.py` | `/api/input/state`, `/api/input/config`, `/api/input/stop`, `/api/input/coordinates`, `/api/input/action`, `/api/input/goblin/{status,start,stop}` |
| `backend/app/input.py` | Generic input: `DesktopInput` (PyAutoGUI), `WindowInput` (PostMessage), `InputManager` (dry-run/arm/log safety), `LoopDecision`/`LoopStatus`, `ClickLoopRunner` (rate-limited loop) |
| `backend/app/coordinates.py` | `Bounds`, `Size`, `Point`, `Roi`, `Letterbox`, `fit_contain`, preview/image/roi/client/desktop transforms, `dpi_info` |
| `backend/app/windows.py` | `WindowService` enumerate/resolve, Win32 DPI awareness, client geometry; re-exports `Bounds` from coordinates |
| `backend/app/capture.py` | `grab_client_area` using MSS + screen-bounds check |
| `backend/app/recognition.py` | Frozen recognizer pipeline (see `recognition.md`) |
| `backend/app/ocr.py` | UpText glyph-atlas OCR prototype (limited glyphs W a l k h e r) |
| `backend/app/xp_watch.py` | Icon-agnostic panel/bar/digit watcher (synthetic-tested; live sidebar caveat) |
| `backend/app/experiment_log.py` | Append-only JSONL engineering experiment ledger (`logs/experiments.jsonl`) |
| `backend/app/runelite_auth.py` | Visual RuneLite auth screen detector + reusable `login()`/`logout()` handlers |
| `backend/app/runelite_bridge.py` | Read-only loopback client/provider for RuneLite plugin snapshots (`StateProvider`, freshness, fallback, summary, canvas→client mapping) |
| `backend/app/api/bridge_routes.py` | `/api/bridge/health`, `/api/bridge/state`, `/api/bridge/events` |
| `runelite-plugin/` | Local developer-mode RuneLite 1.13.10 read-only bridge plugin + build/launch scripts (see `docs/RUNELITE_BRIDGE_POC.md`) |
| `backend/app/assets.py` | Asset library capture/crop/mask/manifest endpoints |
| `backend/app/workbench.py` | Offline `/api/analyze` HSV/contour endpoint (UI screen removed; endpoint kept for tests) |
| `backend/app/vision.py` | Fixture image, edges, frame encoding |

`Backend API compatibility`: routes and response schemas are preserved as of checkpoint
`9d4e899`; tests in `backend/tests/` cover contracts. `input.perform` works in desktop or window
backend with dry-run/arming checked before any OS call.

## Frontend ownership

- `frontend/src/main.tsx`: top-level App with capture source, window selection, fixtures; top-bar
  buttons for **Live Recognition** and **Asset Library** (Workbench screen removed).
- `frontend/src/LiveRecognition.tsx`: composition only — sidebar controls, live preview/overlays,
  inspector panels.
- `frontend/src/live/useLiveRecognition.ts`: hook owning window discovery, input state polling
  (700 ms), live capture polling (~4 FPS with `setTimeout` cleanup/AbortController), match-log
  de-dup (`TRACK_RADIUS_PX=46`, `TRACK_TTL_MS=10000`, max 400), click start/stop calls, CSV export.
- `frontend/src/live/InspectorMetrics.tsx`: FPS/latency metrics + stage profile.
- `frontend/src/live/InteractionPanel.tsx`: Click loop/Target tables and Input events list.
- `frontend/src/live/MatchLogPanel.tsx`: match-log rows, Download CSV, Clear.
- `frontend/src/AssetLibrary.tsx`: asset workflow UI.
- `frontend/src/api.ts`: `request<T>` wrapper and shared `Bounds`/`DesktopWindow`/`Frame`/`Health`.

Preserve existing layout/classes (`live-workspace`, `live-preview`, `live-wrap`, `live-overlay`,
`metrics`, `match-log`, `uptext-panel`, etc.). See `docs/ARCHITECTURE.md`, `docs/WORKBENCH.md`,
`docs/ASSETS.md` for older component details.

## Lifecycle

`lifespan` in `main.py` attaches `app.state.services = app_services`; on shutdown it stops the
click loop and releases any held input buttons. `AppServices.windows()` caches a `WindowService`
lazily because Windows-only initialization fails in non-Windows contexts/tests. Tests swap
`app_main.services.<attr>` (e.g. `windows`, `grab_client_area`, `detect_xp`, `input`, `runner`,
`xp_state`).

## Verified rules vs proposals

Verified: tests cover coordinate transforms, input primitives (mocked), runner inactivity, XP
watcher, API contracts, recognition/asset behavior, and the read-only bridge client/provider/
routes. The bridge plugin itself was live-verified loading in developer mode, serving
`/health`/`/state`/`/events` at the login screen, and mapping canvas origin to client pixels;
in-game NPC/target/ground-item/XP fields are implemented but still need a live logged-in
developer-mode run. Proposals/limits: UpText general OCR, box regression, hard-negative
recognition retraining, multi-monitor/DPI edge cases, RuneLite window-message compatibility
(not assumed), migrating the goblin loop to the plugin provider, and multi-client scheduling.
