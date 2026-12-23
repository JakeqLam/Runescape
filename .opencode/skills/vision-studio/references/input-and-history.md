# Input, safety, XP watcher, testing & history

Source of truth: `docs/INPUT_LAYER.md` (API endpoints, coordinate notes, compatibility matrix,
limitations). Do not modify input safety without explicit request.

## Generic input (`backend/app/input.py`)

- `DesktopInput`: PyAutoGUI foreground (`FAILSAFE=True`), tracks held buttons.
- `WindowInput(hwnd)`: experimental `PostMessageW`; client coords for mouse/button messages,
  screen coords for `WM_MOUSEWHEEL`/`WM_MOUSEHWHEEL`; validates handle/point.
- Primitives on controllers (desktop coordinates): `position`, `move`, `move_relative`, `hover`,
  `click`, `double_click`, `button_down/up`, `scroll(amount, horizontal)`, `drag`, `release_all`.
- `InputManager`: default `dry_run=True`, `armed=False`, `backend="desktop"`. `configure` rejects
  arming in dry-run and releases buttons on disarm. `perform` checks armed/foreground (desktop
  non-dry requires foreground unless `allow_unfocused`), logs events (`InputEvent`), calls
  `release_all` on errors. `LoopDecision`/`LoopStatus` are typed contracts for loops; `position()`
  returns cursor/dry-run position.
- `ClickLoopRunner`: generic rate-limited loop; `pick_fn` returns `LoopDecision.wait/click/inactive`;
  `inactive` sleeps without clicking until stopped; `start_delay_ms` supports countdown-to-switch;
  status via `LoopStatus.as_dict()`. Errors recorded in `last_error`; no clicks while inactive.
- All automated tests mock OS input; never move the real mouse in tests.

## Application goblin loop (`backend/app/interaction.py`)

- `GoblinClickService` + `GoblinLoopParams`: capture → `detect_xp` (XP watch) → `detect`
  (min confidence/similarity) → highest-confidence box centre → image→client→desktop → left click.
  If XP visible, returns `LoopDecision.inactive("XP visible in XP tracker — script inactive")`.
  `resolve_target` validates window identity. Requires armed/not dry-run for real clicks.
- Default sleep between clicks: 10000 ms (`config.py`); start delay 3000 ms is sent by frontend.

## XP watcher (`backend/app/xp_watch.py`)

- `detect_xp(image)` template-matches `xp_template.png` (fist/panel) on full frame; at match,
  inspects digit region right of template for white digits (V>190,S<75, count≥40) → `xp_visible`.
- Limitation: template is the fist melee skill icon from the user's reference screenshot; other
  skill icons (e.g., heart) may not match; idle panels are absent so "not found" is normal.

## Compatibility matrix (measured with `experiments/input_layer/compat_matrix.py`)

Controlled Win32 test window (`tools/input_test_window.py`, PostMessage only, no cursor movement):
foreground/unfocused/partially obscured/fully obscured = all received (move, L/R click, wheel);
minimized = rejected (client origin unavailable). This is not a guarantee for RuneLite/Java AWT.
Desktop backend needs RuneLite foreground when click fires.

## UI, telemetry & match log

- Unified **Live Recognition** screen: target window picker, Start clicking goblins (arms, 3 s delay,
  default 10 s sleep, red `CLICK` highlight on chosen target), Stop, Preview live only, min confidence/
  sleep inputs, live boxes/IDs/similarity, cursor crosshair/hover highlight, UpText OCR panel,
  recognizer metrics/profile, click-loop/XP/target tables, detections list, match log + CSV
  (`time,asset_id,similarity,confidence,x,y`; first-new-track dedupe 46 px / 10 s; max 400),
  input events tail. Font/classes: `.live-*`, `.match-*`, `.uptext-*`, `.det-*`.
- Frontend hook `useLiveRecognition` cleans timers/AbortController on unmount/stop.

## Testing & history

- `backend/tests/`: `test_app` (window/capture contracts, request restrictions), `test_assets`,
  `test_workbench`, `test_recognition` (synthetic pasted goblins, OCR blank, capture recognize),
  `test_coordinates`, `test_input` (primitives/manager/loop/API safety), `test_xp_watch` (panel/
  digits/runner inactive/API). Check counts at `pytest -q` (73 at checkpoint `9d4e899`).
- Experiment log: `experiments/README.md`, `experiments/recognition_v0.5.0/`,
  `experiments/heldout_v0.5/`, `experiments/input_layer/`, `tools/input_test_window.py`.
- Historical checkpoints (local): `7e6d3fc` Asset Library v0.4.1 · `49452b5` live recognition
  baseline v0.5 · `9d4e899` input layer + XP watch + unified Live Recognition (pre-refactor
  checkpoint). Consolidated structural refactor left uncommitted for review.
- Known debt/limits: recognizer precision low (scenery FPs), overlapping goblins merged/missed,
  OCR limited glyphs, multi-monitor mixed DPI untested, window-message compatibility application-
  dependent, XP template single skill icon, no full UpText attack gate.
