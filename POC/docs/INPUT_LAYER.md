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
| `POST /api/input/goblin/start` | start the rate-limited click loop (`window_id`, `pid`, `min_confidence`, `min_similarity`, `cooldown_ms`, `max_clicks`, `poll_ms`, `start_delay_ms`, `require_uptext`, `hover_settle_ms`, `auto_resume`, `resume_quiet_ms`, optional anchor) |
| `POST /api/input/goblin/stop` | stop the click loop and release buttons |
| `GET /api/input/goblin/status` | loop status (running, clicks, plans, attempts, last target/error) |

Safety gates: every action requires a valid window handle/PID; real input requires
`dry_run=false` and `armed=true`; desktop backend additionally requires the target to be the
foreground window unless `allow_unfocused=true`; errors release held buttons; events are logged.

## Goblin click loop

Mirrors the provided Simba logic (pick a goblin, hover/click, sleep between attempts):
capture client frame → watch XP tracker → run frozen v0.5 recognizer → pick highest
`confidence` detection satisfying `min_confidence` (optional `min_similarity`) → optionally
hover and require the `Attack Goblin` UpText → convert box centre image→client→desktop →
click left → sleep `cooldown_ms` (default 10000 ms, configurable) before the next attempt.
Bounded by `max_clicks` when set. Dry-run plans clicks without sending input. Desktop backend
requires RuneLite to be foreground.

Live verification (1038×503 client): 4/4 consecutive armed clicks passed the UpText gate
(`Attack Goblin`, confidence 1.0) with 3 s cooldown; the character attacked goblins and gained
XP (tracker `Gained` 3774 → 3790; target health bars and combat animations visible).
Input was stopped, disarmed, and returned to dry-run afterwards.

The large-client UpText template was added after live capture at 1557×754; RuneLite rasterises
the UpText font larger in that client size, so both `standard` and `large` binary mask pairs are
matched.

## XP tracker watcher

`backend/app/xp_watch.py` detects the RuneLite XP tracker panel from its background colour,
progress bar and white numeric digits each click-loop poll (icon-agnostic; `backend/app/xp_template.png`
provides the reference panel colour).
When XP numbers are visible, the loop returns an inactive signal and sleeps without clicking
(`runner.inactive = true`, `runner.inactive_reason = "XP visible in XP tracker ? script inactive"`).
Press Stop to reset. The XP state is reported in `/api/input/state` and `/api/input/goblin/status`.

## UpText gate, auto-resume, anchor fallback & remote input

- **UpText gate**: `ocr.detect_attack_goblin` template-matches the binary colour masks for white
  "Attack" + yellow "Goblin" (`uptext_attack_templates.npz`, `standard` 1038×503 and `large`
  1557×754 template pairs), robust to background and menu colour changes. In real mode the click
  loop hovers the chosen goblin, waits `hover_settle_ms` (220 ms; runs a tiny mouse nudge so
  hover updates), captures a frame and only clicks if `Attack Goblin` is recognized. Dry-run
  checks the captured frame without hovering. Gate result is exposed as `uptext_gate` in
  `/api/input/state` and `/api/input/goblin/status`. With the `window` input backend, the
  read-only gate hover still uses desktop input (window-targeted mouse moves do not update
  RuneLite UpText); the actual click is sent through `WindowInput`. In real gated mode up to
  `max_gate_attempts` (default 3) top candidates are tried per poll; `uptext_gate` reports
  `attempts`, `max_attempts` and the candidate `bbox`.
- **Auto-resume**: when XP numbers are visible the loop becomes inactive; if `auto_resume` is true
  (default) it polls (throttled) and resumes after the XP tracker has shown no digits for
  `resume_quiet_ms` (default 3000 ms). Set `auto_resume: false` to stay inactive until Stop.
- **Anchor fallback**: optional `anchor_client_x/y` (client pixels). If no goblin detection passes
  for `anchor_timeout_ms` (default 8000 ms), the loop clicks the anchor to walk back, then resumes
  scanning. Last anchor action is reported in `/api/input/state`.
- **Remote input**: set the input backend to `window` (`POST /api/input/config {"backend":"window"}`
  or the Live Recognition checkbox "Remote input (window messages for clicks)") to send clicks
  via `WindowInput` instead of PyAutoGUI. `WindowInput` resolves the deepest visible/enabled child
  under the point (`ChildWindowFromPointEx`; for RuneLite this is the nested `SunAwtCanvas`) and
  sends synchronous `SendMessageTimeoutW` messages with a 700 ms timeout, falling back to the
  top-level window when no child covers the point. Clicks, double-clicks, buttons, drags, wheel
  and scroll route through that resolved child; `move`/`hover` do not update RuneLite UpText.
  RuneLite live findings (1038x503 client, 2026-12-24): `PostMessageW` to the frame/canvases was
  ignored; `SendMessageTimeoutW` to the frame or first canvas was ignored; synchronous messages
  to the nested `SunAwtCanvas` trigger AWT button events. RuneLite hit-tests using the **OS cursor
  position**: a synthetic click changes UI only when the pointer is already at the target
  (verified: cursor on target diff 0.117, cursor elsewhere diff 0.027); `WM_MOUSEMOVE` does not
  move the OS cursor or update UpText. Therefore `GoblinClickService.click_fn` smoothly moves the
  pointer to the target through desktop input before sending a window-backed click, and the
  UpText gate hover places the pointer there as well. Use desktop backend for direct arbitrary
  coordinate clicks; raw `WindowInput` smooth moves are for generic child-window targets.

## Human-like mouse motion

`backend/app/mouse_motion.py` generates deterministic-if-seeded eased motion paths: a slightly
curved quadratic Bezier with smoothstep easing, damped jitter that vanishes at the endpoint,
distance-proportional duration (80-280 ms, ~0.6 ms/px with random variation), and an exact final
coordinate. Both input controllers use it by default:

- `DesktopInput.move/hover/drag`: moves the OS pointer through intermediate points with
  human-like pacing; `hover` still sleeps for its settle duration afterward. `smooth=False` keeps
  the old single-call behaviour for tests/controlled uses.
- `WindowInput.move`: resolves each intermediate desktop point to the deepest child window and
  sends a smooth `WM_MOUSEMOVE` sequence, always finishing on the exact target coordinate. Remote
  click dispatch therefore begins with a smooth move sequence.
- RuneLite caveat unchanged: RuneLite ignores window `WM_MOUSEMOVE` for hover/UpText, so the
  gated loop uses smooth desktop hover for the gate while remote clicks remain window-targeted.
- Live validation: moving from client (260,200) to (560,380) produced 16 distinct sampled cursor
  positions ending exactly at desktop (604,441). Tests: `backend/tests/test_mouse_motion.py`,
  smooth cases in `test_input.py`.

## Combat hold / pacing

After a successful attack click, `GoblinClickService` holds off clicking another target while
combat is active: `combat_quiet_ms` (default 4000 ms) after the later of the last attack click or
last observed XP change. Kill detection queues loot, and opportunistic loot scanning can run
without blocking attacks on an estimated kill with no visible bones. Live baseline at 3 s
cooldown without hold produced 2 attacks, +11 XP and 0 kills in 45 s; with hold it produced
+48 XP and 1 estimated kill in 60 s (later 3 attacks, +53 XP, 2 estimated kills in 75 s).
Estimated kills come from XP delta // 26 and can over-report when damage is split across
targets; the target HP bar OCR replacement is the recommended follow-up.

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

### RuneLite (Java AWT/Swing) measured matrix

`WindowInput` on the live RuneLite window (`RuneLite - AzDestroy0r`, 1038x503 client) with no
cursor movement per click; UI changes detected on the side-panel tab:

| Condition / message | Result |
|---|---|
| `PostMessageW` to frame or either `SunAwtCanvas` | ignored |
| `SendMessageTimeoutW` to frame or outer canvas | ignored |
| `SendMessageTimeoutW` to nested `SunAwtCanvas` (deepest child) | accepted |
| foreground RuneLite + OS cursor at target coordinate | click changed UI |
| foreground RuneLite + OS cursor inside but away from target | click ignored / not targeted |
| foreground RuneLite + OS cursor outside client | click ignored |
| unfocused RuneLite + OS cursor at target | click ignored |
| `WM_MOUSEMOVE` via `SendMessageTimeoutW` | did not update UpText hover |

The click loop keeps public arming/foreground checks; `window` backend clicks do not require the
target to be foreground at the input layer for generic apps, but RuneLite currently requires it.

## Limitations

- Desktop input is inherently foreground/global: another window on top could receive the click.
  The foreground check guards the target HWND but not hit-testing of overlapping windows.
- `WindowInput` is experimental and application-dependent. It now works on RuneLite for clicks
  when RuneLite is foreground and the OS cursor is inside the client; it does not provide true
  background control of RuneLite and window mouse-move messages do not update RuneLite UpText.
  The controlled test window still uses the older `PostMessageW` compatibility matrix.
- Only primary-monitor / physical-pixel coordinates were exercised in the unit tests; DPI
  awareness is process-wide and mixed-DPI multi-monitor setups need more validation.
- Recognition precision remains the v0.5 baseline limitation; highest-confidence clicks can
  occasionally target false positives (foliage/water/rocks/side-panel UI).
- `xp_watch.detect_xp` was not verified on the current live sidebar layout (`found=false` on Live
  RuneLite frames), so XP pause/auto-resume remains covered by synthetic tests only.

## RuneLite authentication handler

`backend/app/runelite_auth.py` provides reusable `login(services, window_id, pid, ...)` and
`logout(services, window_id, pid, settle_ms=5000, ...)` functions plus visual screen-state
diagnostics (`detect_auth_state`, `screen_features`, `detect_canvas_width`, `auth_click_point`).

- States classified from the captured frame using canvas-relative colour regions: `play_now`,
  `connecting`, `lobby`, `in_game`, `logout_panel`, `unknown`. Canvas width excludes the dark
  RuneLite sidebar and adapts to the captured frame.
- `login()`: Play Now -> wait for lobby -> Click Here To Play -> wait for in-game. Idempotent
  when already in game; closes an open logout panel if present. Live-verified end-to-end.
- `logout(settle_ms=5000)`: waits `settle_ms` in game (default 5000 ms matching the requested
  flow), clicks minimap X -> waits for logout panel -> Click here to logout -> Play Now.
  Live-verified end-to-end.
- Requires real armed input (`services.input.dry_run=False`, `armed=True`); otherwise raises
  `InputError`. Brings RuneLite foreground before each move/click, retries once on transient
  foreground loss, moves the OS pointer to the control with desktop input, then sends the click
  through the configured backend. Returns a structured dict:
  `{ok, action, window_id, pid, final_state, already_done, clicks, steps, elapsed_ms}`.
- Coordinates are canvas fractions (`play_now` 0.500/0.523, `lobby_play` 0.500/0.688,
  `minimap_x` 0.969/0.032, `logout` 0.854/0.773), click points available through
  `auth_click_point(key, canvas_width, canvas_height)`.

## Live goblin session feed & XP/kill tracker

`backend/app/xp_tracker.py` reads the RuneLite XP tracker sidebar ``Gained: N`` value using compact
binary pixel-font digit templates (``backend/app/xp_digit_templates.npz``, digits 0-9) and reports
``{found, value, text, confidence, bbox, elapsed_ms}``. The click loop samples this value each poll
and during cooldown, storing session stats in a thread-safe ``GoblinSession`` exposed as
``session`` on ``GET /api/input/state`` and ``GET /api/input/goblin/status``:

- counters: ``attacks``, ``plans``, ``gate_attempts``, ``gate_rejected``, ``gate_matched``,
  ``xp_base``, ``xp_current``, ``xp_gained``, ``kills``, ``kill_xp`` (default **26** total XP per
  5-HP goblin, calibrated live), ``looted_bones``, ``loot_misses``, ``breaks_taken``,
  ``break_active``, ``break_until``;
- live ``feed`` entries (max 160): ``start``, ``attack``, ``gate_reject``, ``xp_gain``,
  ``kill``, ``break_start``, ``break_end``, ``loot``, ``loot_miss``, ``xp_reset``, ``stop``.

Vision Studio polls ``/api/input/state`` every 700 ms and renders the new **Goblin session feed**
panel (`frontend/src/live/LiveFeedPanel.tsx`) with kills (estimated), XP gained, attacks sent,
gate rejects, bones looted, break countdown and timestamped event rows. Multiple Vision Studio
browser tabs can view the same live feed; each polls the same backend session state.

## Human-like random breaks

The goblin loop supports ``breaks_enabled`` (default true), randomized ``break_min_interval_ms`` /
``break_max_interval_ms`` (defaults **45000-120000 ms**) and ``break_min_duration_ms`` /
``break_max_duration_ms`` (defaults **2000-6000 ms**). During a break no captures/clicks happen;
``session.break_active`` and ``break_until`` update and ``break_start``/``break_end`` feed events
are emitted. RNG is injectable for deterministic tests; Live Recognition has a checkbox.

## Bones looting

After the XP tracker indicates a kill (using ``goblin_kill_xp``, default 26), the loop queues a
loot pass. `backend/app/loot.py` detects white bones sprites in the game canvas using a compact
binary template (``backend/app/loot_templates.npz``); candidates are hovered and verified with
``ocr.detect_take_item`` before clicking. ``read_uptext`` now exposes ``take_item``, ``take_bones``,
``loot_item`` and ``loot_match``; the template matches white ``Take`` + orange ``Bones`` and a
generic orange/yellow item word after ``Take`` (ready for other drops once a sprite detector is
added). Controls: ``loot_bones`` (default true), ``loot_timeout_ms`` (4000), ``loot_max_candidates``
(3). Looted items are counted in ``session.looted_bones`` and the live feed (``loot``).
Captured live samples: bone sprite (white mask score 1.0, highlighted 0.88) and
``Take Bones / 2 more options`` UpText fixture. Coin sprite detection has not been captured yet.

## Disconnection handling

`runelite_auth.detect_auth_state` recognises the RuneLite **?You were disconnected from the
server.?** dialog as ``disconnected``; `login()` clicks **Ok**, waits for **Play Now**, then runs
the normal Play Now -> lobby -> Click Here To Play flow (live-verified; ~7.9 s). The auth handler
still requires real armed input.

## Experiment ledger

`backend/app/experiment_log.py` appends structured JSONL records (UTC timestamp, experiment id,
baseline commit, observation/problem/hypothesis/alternatives/decision/experiment, validation,
before/after metrics, status, tags) to `logs/experiments.jsonl` (Git-ignored). Inspect with:

```powershell
uv run --locked python -m backend.app.experiment_log summary
uv run --locked python -m backend.app.experiment_log list --status accepted --limit 10
```

## Next milestone

1. Validate the remote-input goblin loop end-to-end when goblins are visible, then add live
   looting (validation of `Take Bones` / `Take Coins` UpText samples).
2. Improve live small-client recall (client-scale proposal check was inconclusive; preserve the
   frozen 2560 benchmark artifacts and record any tuning result in the ledger).
3. Fix or replace XP watcher live detection before relying on auto-resume.
