# TI-003 - Shared Session Infrastructure and Continued Evaluation

**Date:** 2026-12-28  
**Baseline:** TI-002 commit `e38c89d`  
**Branch:** `feature/quest-helper`

## 1. Audit of existing session/login infrastructure

Static review of the existing OpenCVBot implementation:

- `opencvbot/login.py`
  - Pure screen classification: `detect_auth_state`, `screen_features`,
    `detect_canvas_width`, state constants, click ratios and regions.
  - Interaction layer: `LoginHandler` drives Play Now -> lobby -> in-game,
    disconnected recovery and logout using the existing humanised mouse
    backends (`HumanMouse` / `BackgroundMouse`) or injected fake backends in
    tests; wrappers `login_window`, `logout_window`, `is_logged_in`,
    `logout_login_break`.
  - `_canvas_geometry` / `_canvas_view` already resolve the real AWT canvas
    child (`win32.find_game_canvas`) over frame-width heuristics and crop the
    client frame to the 765x503-style canvas for UI-region classification.
  - `_effective_state` combines a direct visual state with optional fresh
    `TargetFeed` hints (`LOGGED_IN` / `CONNECTION_LOST` / connecting states).
  - Application-specific dependencies were limited to RuneLite window/canvas
    queries and humanised input backends; it never launches RuneLite, handles
    Jagex credentials or touches OpenCVBot settings/data files.
- `opencvbot/win32.py`
  - Reusable window enumeration and binding helpers:
    `list_game_windows`, `find_game_window`, `game_window_character`,
    `get_client_rect`, `find_game_canvas`, `capture_window`, `focus_window`,
    `is_foreground`, `is_minimized`.
- `opencvbot/gui.py`
  - Client binding persists `{"pid", "title"}` in
    `opencvbot_data/gui_settings.json["client"]`, filters `TargetFeed` by the
    bound window's character label, and exposes `select_client(...)`,
    `bound_client()`, `_resolve_game_hwnd()`.
  - Main-panel **Log in to game** starts `LoginHandler.login()` in a worker
    thread after explicit user click; telemetry records state/click counts, not
    credentials.
- `opencvbot/tools/login.py`
  - Explicit CLI wrapper around the same login handler, with `--pid`
    binding and optional background input; no credential handling.
- Tutorial Island pre-TI-003 had its own ad-hoc client dropdown/capture logic
  and its `WorldObserver` imported only `detect_auth_state` from the login
  module while duplicating logged-in/out state sets and confidence mapping.

## 2. Shared session architecture (single source of truth)

Added `opencvbot/session.py` as the shared, app-independent session layer:

- Moved/centralized the pure auth screen primitives there:
  `detect_canvas_width`, `screen_features`, `detect_auth_state`, `REGIONS`,
  `AUTH_STATES`, click ratios and `auth_click_point` (`opencvbot.login`
  re-exports them for backward compatibility; all existing login tests pass).
- Added canonical `SessionState` and functions:
  - `resolve_effective_state(visual, snapshot)` (visual state precedence +
    optional feed hints);
  - `classify_session_state(...)` and `detect_session_state(...)` with shared
    `LOGGED_IN_STATES` / `LOGGED_OUT_STATES`, confidence and abstention;
  - `authentication_guidance(...)` for operator-facing next steps;
  - `analyze_window_frame(...)`, `canvas_geometry(...)`, `canvas_view(...)`
    and `probe_window_session(...)` reusing existing window/canvas logic;
  - `GameClient`, `list_game_clients()`, `select_game_client(...)` and
    `target_feed_for_client(...)` wrapping existing window management;
  - `SessionRedactionResult` and `redact_login_identity(...)` for the known
    Play Now character-name strip on login captures.
- `opencvbot/login.py` `LoginHandler._observe`, `_canvas_geometry` and
  `_canvas_view` now delegate to the shared session layer; behavior and click
  coordinates preserved.
- `experiments/quest_grounding/world.py` `WorldObserver` now delegates to the
  shared `detect_session_state`, removing duplicate state sets/mapping and
  accepting an optional snapshot while remaining pixel-only by default.
- `tutorialisland/capture.py` now uses shared client selection, canvas
  geometry/cropping and login-identity redaction; returns shared
  `session_state` and redaction metadata.
- `tutorialisland/gui.py`:
  - Client combo uses shared `GameClient` labels and persists independent
    `client_pid` / `client_title` in TI's own
    `TUTORIAL_ISLAND_DATA/settings.json` (not OpenCVBot data).
  - New session row: **Check session** (read-only probe using
    `probe_window_session` + optional `TargetFeed`), **Log in to game...**
    button, and **Background input** checkbox persisted in TI settings.
  - **Log in to game...** is disabled/ignored while a login is already running
    and always requires an explicit confirmation dialog stating that it only
    sends Play Now/lobby clicks, never enters credentials and requires manual
    Jagex authentication. Worker runs `LoginHandler` off the UI thread and
    reports only status/result/summary; stop event is set on window close.
  - Captures update the session status from the shared state; login-screen
    captures redact the character-name strip by default.
- `tutorialisland/app_entry.py`: added read-only `--session-state` CLI and
  `--run-ti003`; capture CLI result includes shared session state and
  redaction metadata; smoke test now verifies TI-003 shared-session
  simulation/redaction/panel metrics.

## 3. Continued perception evaluation and improvement

- **Runtime capture geometry check:** verified `WorldObserver` and
  `DialogueObserver` classify both full client frames and canvas-cropped
  frames (the path the GUI uses) correctly for SuperHehe login/in-game frames.
- **Dialogue panel geometry failure found:** `detect_dialogue_panel_rect`
  previously searched the lower-left 75% of the frame and on real resizable
  frames matched parchment-coloured world terrain, yielding implausibly huge
  boxes (e.g. `[8,361,1440,1012]` on `woodcutting_scene`). Constrained the
  search to the layout's chatbox region plus a small margin.
  - Real SuperHehe 001 panel rect now matches the independent manual bbox
    `[2,331,508,461]` exactly: IoU improved **0.992366 -> 1.0**.
  - Real resizable frames now resolve plausible chatbox interiors
    (`[16,882,504,1012]` on woodcutting/zoom frames) instead of huge world
    regions; login frames still correctly return no panel.
- Fixed-classic Tutorial Island dialogue serif OCR remains out of distribution
  and safely abstains; no false transcript claim is made.

## 4. Measured results (TI-003 evaluation)

Reproduce with:

```powershell
uv run --locked python -m tutorialisland.ti003
```

- Shared session logged-in accuracy (2 bundled real SuperHehe frames):
  **1.0**; shared `opencvbot.session` vs `WorldObserver` agreement: **1.0**.
- Authorized offline simulated session transitions using reused
  `LoginHandler`: **5/5** passed (play_now->lobby->in_game,
  disconnected->play_now->lobby->in_game, logout_panel close,
  in-game logout->play_now, login_choice rejection/no credential automation).
- Feed override checks: **passed** (visual precedence + Connecting/LOGGED_IN/
  CONNECTION_LOST handling).
- Shared client selection checks: **4/4**.
- Login identity redaction simulation: **verified** (only known redaction
  region changed; session classification preserved); bundled login frame
  annotation remains redacted.
- Dialogue panel bbox IoU on real SuperHehe frame: **1.0** (exact manual
  match; prior TI-002 baseline 0.992366), login panel absence verified.
- Real Gielinor Guide stage perception remains **unmeasured**; guide capture
  plan remains blocked because SuperHehe is at the login screen and no
  automated login/gameplay was performed.

## 5. Privacy / credentials boundaries

- No credential fields are accepted, stored, logged or transmitted by
  OpenCVBot login, shared session or Tutorial Island code; Jagex account
  authentication remains manual.
- Login-screen captures via TI CLI/GUI redact the known Play Now character
  name strip; recorded annotations mark redacted frames and never include
  credentials.
- TI settings and data remain in `TUTORIAL_ISLAND_DATA` /
  `%LOCALAPPDATA%\Tutorial Island Agent Lab\data`; OpenCVBot settings/data are
  untouched.

## 6. Validation and compatibility

- Source tests cover shared state mapping/feed overrides, client selection,
  TI-003 evaluation, GUI session/login widgets, existing login flows and
  QH/TI contracts.
- Frozen `dist\TutorialIsland.exe` rebuilt (69.1 MB) and verified:
  - fresh-workspace smoke `ok=true`, TI-001 regression `passed`, TI-003
    experiment/regression `passed`, simulated transitions `5/5`, exact panel
    bbox match `true`;
  - `--session-state --title SuperHehe` returned `play_now`, `logged_in=false`
    in the frozen bundle;
  - `--capture-window --title SuperHehe --full-client` recorded a real frame
    into the isolated workspace with `redacted=true`
    (`play_now_character_strip`) and shared session state;
  - GUI launched with session row/Check session/Log in to game/Background
    input controls, persisted independent TI settings (`client_pid`,
    `client_title`, `login_background`), and exited cleanly;
  - source full suite: **284 passed, 1 skipped**; ruff clean.
- Remaining limitation: live Gielinor Guide dialogue capture still requires a
  manually operated session; fixed-classic dialogue OCR requires a dedicated
  validated font/label dataset.
