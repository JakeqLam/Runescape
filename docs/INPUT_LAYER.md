# Input & Interaction Layer

Experimental, opt-in mouse input primitives for Vision Studio. Capture and recognition stay
read-only; the input layer is disabled by default (dry-run + unarmed) and only sends input after
explicit activation.

## Architecture

```
frontend/src/InputDiagnostics.tsx   ← coordinate readout, crosshair, action buttons, log
        │ /api/input/*
backend/app/coordinates.py          ← preview / image / ROI / client / desktop transforms, DPI
backend/app/input.py                ← InputController implementations, manager, safety, log, loop
backend/app/main.py                 ← validated FastAPI endpoints (arming, coordinate, actions)
backend/app/recognition.py          ← frozen v0.5 recognizer used by the optional click loop
tools/input_test_window.py          ← controlled Win32 test window that logs received messages
experiments/input_layer/            ← compatibility matrix experiment + results
```

### Dependencies

Added with `uv add pyautogui pywin32` (recorded in `pyproject.toml` / `uv.lock`):

| Library | Responsibility |
|---|---|
| pyautogui | foreground desktop input (`DesktopInput`) |
| pywin32 | available for Windows helpers; current Win32 calls use `ctypes` |
| pynput | not installed — physical event monitoring was not needed |

## Controllers

- `DesktopInput` — PyAutoGUI foreground desktop input; `FAILSAFE=True`; tracks held buttons.
- `WindowInput` — experimental `PostMessageW` targeting:
  - `WM_MOUSEMOVE`, `WM_LBUTTON*`, `WM_RBUTTON*`, `WM_MBUTTON*` use **client** coordinates in
    `lParam`;
  - `WM_MOUSEWHEEL`, `WM_MOUSEHWHEEL` use **screen** coordinates in `lParam` and a signed
    wheel delta in the high word of `wParam`;
  - rejected for invalid/minimized windows if client origin/point cannot be resolved.

Both expose the same primitives (`position`, `move`, `move_relative`, `hover`, `click`,
`double_click`, `button_down`, `button_up`, `scroll`, `horizontal_scroll` via `scroll(...,
horizontal=True)`, `drag`, `release_all`). Methods take physical **desktop** coordinates;
`WindowInput` converts to client coordinates internally.

## Coordinate spaces

| Space | Definition |
|---|---|
| preview | pixel in the rendered preview element (letterboxed with `object-fit: contain`) |
| image | pixel in the original captured client-area frame |
| roi | pixel relative to a selected region of interest in image space |
| client | pixel relative to the target window's client area (physical px) |
| desktop | absolute Windows desktop physical pixels (can be negative on multi-monitor) |

Transformations are implemented in `backend/app/coordinates.py` with unit tests:
- `fit_contain(image, container)` → scale + letterbox offsets;
- `preview_to_image` / `image_to_preview` (letterboxing, bounds check, optional clamp);
- `image_to_roi` / `roi_to_image`;
- `image_to_client` / `client_to_image` (scaled capture support);
- `client_to_desktop` / `desktop_to_client` (negative desktop coordinates supported);
- `resolve_spaces` validates bounds and returns all applicable spaces in one deterministic call;
- `dpi_info` reports per-window/system DPI (process is DPI aware via `WindowService`).

For an uncropped client-area capture, image == client. Clicks in the preview are converted with
the measured preview container size, so displayed letterboxing does not shift coordinates.

## Typed loop contracts & lifecycle

`ClickLoopRunner` is generic: its `pick_fn` returns a typed `LoopDecision`
(`wait()`, `click(target)`, `inactive(reason)`) and `status()` returns a frozen `LoopStatus`
with `.as_dict()` for API serialization. `GoblinClickService` (`interaction.py`) supplies the
application-specific pick/click callbacks and XP watcher. `AppServices` (`services.py`) owns the
shared state; FastAPI `lifespan` in `main.py` attaches it to `app.state.services` and stops the
loop / releases buttons on shutdown. `move_relative` goes through the same `InputManager.perform`
safety/foreground path as other actions.

## API endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/input/state` | armed/dry-run/backend, log tail, runner status, cursor, foreground HWND, desktop size, DPI |
| `POST /api/input/config` | `{armed?, dry_run?, backend?: "desktop"\|"window"}`; arming requires dry-run off |
| `POST /api/input/stop` | stops click loop, disarms, releases all held buttons |
| `POST /api/input/coordinates` | resolve preview/image/roi/client/desktop point for a validated window |
| `POST /api/input/action` | `move`, `move_relative`, `hover`, `click`, `double_click`, `button_down`, `button_up`, `scroll`, `drag`, `release_all`, `position` (accepts image/preview/roi/client/desktop point) |
| `POST /api/input/goblin/start` | start the rate-limited click loop (`window_id`, `pid`, `min_confidence`, `min_similarity`, `cooldown_ms`, `max_clicks`, `poll_ms`, `start_delay_ms`) |
| `POST /api/input/goblin/stop` | stop the click loop and release buttons |
| `GET /api/input/goblin/status` | loop status (running, clicks, plans, attempts, last target/error) |

Safety gates: every action requires a valid window handle/PID; real input requires
`dry_run=false` and `armed=true`; desktop backend additionally requires the target to be the
foreground window unless `allow_unfocused=true`; errors release held buttons; events are logged.

## Goblin click loop

Mirrors the provided Simba logic (pick a goblin, hover/click, sleep between attempts):
capture client frame → run frozen v0.5 recognizer → pick highest `confidence` detection satisfying
`min_confidence` (optional `min_similarity`) → convert box centre image→client→desktop → click
left → sleep `cooldown_ms` (default 10000 ms, configurable) before the next attempt. Bounded by
`max_clicks` when set. Dry-run plans clicks without sending input. Desktop backend requires
RuneLite to be foreground; no UpText "Attack Goblin" gate is implemented yet because the OCR
prototype does not recognize that phrase.

A single armed real click was verified against the live RuneLite window during development:
the cursor moved to the resolved desktop point and the click event was sent; input was disarmed
immediately afterwards.

## XP tracker watcher

`backend/app/xp_watch.py` template-matches the RuneLite XP tracker panel
(`backend/app/xp_template.png`) each click-loop poll and checks its numeric area for white digits.
When XP numbers are visible, the loop returns an inactive signal and sleeps without clicking
(`runner.inactive = true`, `runner.inactive_reason = "XP visible in XP tracker ? script inactive"`).
Press Stop to reset. The XP state is reported in `/api/input/state` and `/api/input/goblin/status`.

## Foreground / background compatibility matrix (measured)

`experiments/input_layer/compat_matrix.py` / `compat_matrix.json` — `PostMessageW` against the
controlled Win32 test window (`tools/input_test_window.py`), no physical mouse movement:

| State | move + left/right click + wheel |
|---|---|
| foreground | received |
| unfocused | received |
| partially obscured | received |
| fully obscured | received |
| minimized | rejected (client origin/point unavailable) |

This documents only the controlled test window; compatibility with other applications (including
Java clients) is not assumed and must be tested separately.

## Limitations

- Desktop input is inherently foreground/global: another window on top could receive the click.
  The foreground check guards the target HWND but not hit-testing of overlapping windows.
- `WindowInput` is experimental and may be ignored by applications that do not process posted
  mouse messages (e.g., many games/Java AWT). Only tested against the controlled Win32 window.
- Only primary-monitor / physical-pixel coordinates were exercised in the unit tests; DPI
  awareness is process-wide and mixed-DPI multi-monitor setups need more validation.
- Recognition precision remains the v0.5 baseline limitation; highest-confidence clicks can
  occasionally target false positives (foliage/water/rocks).
- No UpText confirmation gate yet; the click loop relies on confidence + cooldown.

## Next milestone

1. Add UpText OCR coverage for "Attack Goblin" and require it before clicking.
2. Improve precision (hard negatives, box-IoU NMS) and add UI click-target preview/highlight.
3. Validate the click loop in a controlled local test window, then optionally RuneLite with
   strict bounds, cooldown and stop conditions.
