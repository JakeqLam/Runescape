# Input, safety, XP watcher, testing & history

Source of truth: `docs/INPUT_LAYER.md` (API endpoints, coordinate notes, compatibility matrix,
limitations). Keep input arming/foreground validation and foreground checks intact.

## Generic input (`backend/app/input.py`)

- `DesktopInput`: PyAutoGUI foreground (`FAILSAFE=True`), tracks held buttons; `move` also emits a
  tiny `mouse_event` nudge so RuneLite hover/UpText updates reliably.
- `WindowInput(hwnd)`: synchronous Win32 messages via `SendMessageTimeoutW` (700 ms,
  `SMTO_ABORTIFHUNG`) routed to the deepest visible/enabled child covering the desktop point
  (`ChildWindowFromPointEx`); RuneLite's target is the nested `SunAwtCanvas` child. Client
  coordinates are computed per resolved target; wheel messages use desktop/screen coordinates.
  `PostMessageW` to the outer frame/canvases was ignored by RuneLite. `move` defaults to
  `smooth=True`, sending a human-like intermediate `WM_MOUSEMOVE` sequence to exact final target.
- **RuneLite live constraints (measured 2026-12-24, 1038x503 client):** remote `WM_MOUSEMOVE`
  does not update RuneLite UpText and does not move the OS cursor. RuneLite hit-tests with the
  **OS cursor position**: synthetic window clicks work only when RuneLite is foreground and the
  pointer is already at the target coordinate (on-target diff 0.117 vs elsewhere 0.027). The goblin
  loop therefore smoothly moves the pointer to the target via desktop input before sending a
  window-backed click (gate hover already does this; click_fn now enforces it for ungated mode).
- Primitives on controllers (desktop coordinates): `position`, `move`, `move_relative`, `hover`,
  `click`, `double_click`, `button_down/up`, `scroll(amount, horizontal)`, `drag`, `release_all`.
- `InputManager`: default `dry_run=True`, `armed=False`, `backend="desktop"`. `configure` rejects
  arming in dry-run and releases buttons on disarm. `perform` accepts internal
  `backend_override` (used for the UpText gate's desktop hover in remote mode), checks
  armed/foreground for desktop non-dry operations unless `allow_unfocused`, logs events
  (`InputEvent`, with the actual selected backend), calls `release_all` on errors.
  `LoopDecision`/`LoopStatus` are typed contracts; `position()` returns cursor/dry-run position.
- `ClickLoopRunner`: generic rate-limited loop; `pick_fn` returns `LoopDecision.wait/click/inactive`;
  optional `resume_fn` (called while inactive; true clears inactive) and `watch_fn` (called during
  cooldown; truthy reason sets inactive). Errors recorded in `last_error`; no clicks while inactive.
- All automated tests mock OS input; never move the real mouse in tests.

## Application goblin loop (`backend/app/interaction.py`)

- `GoblinClickService` + `GoblinLoopParams`: capture -> `detect_xp` -> `detect` (min
  confidence/similarity) -> highest-confidence box centre -> hover + `read_uptext` for
  `Attack Goblin` (`require_uptext`, default true; dry-run skips hover) -> image->client->desktop
  -> left click. Real gated mode tries up to `max_gate_attempts` (default 3) top candidates per
  poll and clicks the first passing `Attack Goblin` (`last_gate` includes `attempts`,
  `max_attempts`, `bbox`); dry-run/ungated use one candidate. If XP visible during cooldown,
  `watch_fn` sets inactive; with `auto_resume`
  (default true) `resume_fn` clears inactive after `resume_quiet_ms` of no digits.
  Optional anchor fallback clicks `anchor_client_x/y` after `anchor_timeout_ms` without detections.
  `resolve_target` validates window identity. Requires armed/not dry-run for real clicks.
- With input backend `window` and `require_uptext=true`, the gate hover uses desktop input
  (`backend_override="desktop"`) because RuneLite remote mouse moves do not update UpText; the
  actual click stays on the configured `window` backend. The desktop hover also puts RuneLite
  foreground/cursor-inside preconditions in place for the remote click.
- Default sleep between clicks: 10000 ms (`config.py`); start delay 3000 ms is sent by frontend.
- Live-verified (1038x503 client): 4/4 consecutive armed desktop clicks passed UpText gate
  (`Attack Goblin`, confidence 1.0) with 3 s cooldown; goblins attacked and XP gained
  (tracker 3774 -> 3790). Remote `WindowInput` click toggled the RuneLite tab in live testing
  with foreground + cursor inside, physical cursor unchanged.

## UpText gate (`backend/app/ocr.py`)

- `detect_attack_goblin(image)` template-matches binary colour masks: white `Attack` + yellow
  `Goblin` at a fixed relative offset (`uptext_attack_templates.npz`). Holds `standard` pair from
  the 1038x503 client and `large` pair captured live at 1557x754 (fonts rasterise ~1.45x larger).
- `read_uptext` reports `attack_goblin`, `attack_match`, `text="Attack Goblin"`; legacy glyph
  atlas still handles `Walk here` on reference-scale frames.

## XP watcher (`backend/app/xp_watch.py`)

- `detect_xp(image)`: icon-agnostic geometry/colour check. Finds candidate panels by background
  colour (`xp_template.png` reference), validates uniform fill + dark/gold progress bar below,
  and counts white digits in the right portion -> `xp_visible`. Synthetic tests cover fist/heart/
  none icons. **Live caveat:** current RuneLite sidebar tracker layout returned `found=false` on
  live frames; auto-resume has only synthetic coverage and needs live detection work.

## RuneLite authentication handler (`backend/app/runelite_auth.py`)

- `login(services, window_id, pid, ...)`: visual state detection (`play_now`, `connecting`,
  `lobby`, `in_game`, `logout_panel`, `unknown`) -> click Play Now -> wait lobby -> click
  Click Here To Play -> wait in game. Idempotent if already in game; closes logout panel if open.
- `logout(services, window_id, pid, settle_ms=5000, ...)`: waits `settle_ms` (default 5 s) in
  game -> click minimap X -> wait logout panel -> click Click here to logout -> Play Now.
- Click coordinates are canvas-relative fractions (`CLICK_RATIOS`) and canvas width is detected
  by excluding the dark RuneLite sidebar; live-verified at 1038x503 (login ~8.1 s, logout ~6.1 s
  including 5 s settle). `bring_window_to_front` activates RuneLite; a transient foreground steal
  is retried once per move/click.
- Requires real armed `services.input` (`dry_run=False`, `armed=True`); otherwise raises
  `InputError`. Returns `{ok, action, window_id, pid, final_state, already_done, clicks, steps,
  elapsed_ms}`. Tests: `backend/tests/test_runelite_auth.py`.

## Session feed, XP/kill tracker, breaks & looting

- `backend/app/xp_tracker.py` reads sidebar `Gained: N` with binary digit templates
  (`xp_digit_templates.npz`); live-verified values 3859, 3870, 3896, 3907-3923, 3938, 3896 etc.
- `GoblinSession` in `interaction.py` tracks attacks/gate counters/xp_gained/kills (kill_xp default
  26 calibrated live for 5-HP goblins), looted_bones, breaks, and a timestamped `feed`; exposed as
  `session` on `/api/input/state` and `/api/input/goblin/status`.
- `frontend/src/live/LiveFeedPanel.tsx` shows the live Goblin session feed in Vision Studio
  (multiple browser tabs share the same polled backend state).
- Human-like breaks: defaults 45-120s interval / 2-6s duration; pauses captures/clicks, emits
  break events, UI checkbox; injectable RNG for tests.
- Bones looting: after kill, scan white-mask bone template (`loot.py`), hover candidates, require
  `Take Bones`/generic `Take` UpText (`ocr.detect_take_item`), click, log `loot`; live bone sprite +
  `Take Bones` sample verified; coins sprite detector not yet implemented.
- `runelite_auth.py` handles `disconnected` dialog -> Ok -> Play Now -> lobby -> in game
  (live-verified). Remote input still requires foreground + cursor inside RuneLite.
- Limitation noted: multi-client parallel execution not implemented; RuneLite foreground/cursor
  constraint means multiple tabs can observe but not independently automate multiple clients yet.

## Experiment ledger (`backend/app/experiment_log.py`)

- Append-only JSONL under git-ignored `logs/experiments.jsonl` (schema v1, UTC timestamp,
  experiment id, git baseline commit, observation/problem/hypothesis/alternatives/decision/
  experiment/validation/before-after metrics/status/tags). Separate `logs/evaluations.jsonl`
  default path exists for offline evaluations. Inspect with
  `python -m backend.app.experiment_log summary` or `list --status accepted --limit 10`.
- Tests: `backend/tests/test_experiment_log.py`.

## Compatibility matrix (measured)

`experiments/input_layer/compat_matrix.py` against the controlled Win32 test window
(`tools/input_test_window.py`, `PostMessageW`, no cursor movement): foreground/unfocused/
partially obscured/fully obscured = all received (move, L/R click, wheel); minimized = rejected.
This is not a guarantee for RuneLite/Java AWT.

RuneLite live matrix (1038x503 client, `WindowInput`/SendMessageTimeoutW):

| Condition / message | Result |
|---|---|
| `PostMessageW` to frame or either `SunAwtCanvas` | ignored |
| `SendMessageTimeoutW` to frame or outer canvas | ignored |
| `SendMessageTimeoutW` to nested `SunAwtCanvas` (deepest child) | accepted |
| foreground RuneLite + physical cursor inside client | click changed UI |
| foreground RuneLite + physical cursor outside client | ignored |
| unfocused RuneLite + physical cursor inside client | ignored |
| `WM_MOUSEMOVE` via `SendMessageTimeoutW` | did not update UpText |

## UI, telemetry & match log

- Unified **Live Recognition** screen: target window picker, Start clicking goblins, Stop,
  Preview live only, min confidence/sleep/anchor inputs, remote-input checkbox, require-UpText
  checkbox, auto-resume checkbox, live boxes/IDs/similarity, cursor crosshair/hover highlight,
  UpText OCR panel, recognizer metrics/profile, click-loop/XP/target tables, detections list,
  match log + CSV (`time,asset_id,similarity,confidence,x,y`; first-new-track dedupe 46 px /
  10 s; max 400), input events tail. Font/classes: `.live-*`, `.match-*`, `.uptext-*`, `.det-*`.
- Frontend hook `useLiveRecognition` cleans timers/AbortController on unmount/stop.

## Testing & history

- `backend/tests/`: `test_app`, `test_assets`, `test_workbench`, `test_recognition`,
  `test_coordinates`, `test_input`, `test_interaction`, `test_xp_watch`, `test_experiment_log`.
  Check current count via `pytest -q` (120; after human-like motion + remote-click pointer sync).
- Experiment docs: `experiments/README.md`, `experiments/recognition_v0.5.0/`,
  `experiments/heldout_v0.5/`, `experiments/input_layer/`, `tools/input_test_window.py`;
  live experiment ledger is `logs/experiments.jsonl` (ignored by Git).
- Historical checkpoints: `7e6d3fc` Asset Library v0.4.1, `49452b5` live recognition baseline
  v0.5, `9d4e899` input layer + XP watch + unified Live Recognition, `7ff5aa4` refactor, `ad50759`
  merge of PR #1. Prior work remains uncommitted unless explicitly requested.
- Known debt/limits: recognizer precision low (scenery FPs, side-panel FPs when open), small
  live client (1038x503) recall/scale handling unverified (upscale probe increased proposals but
  was not confirmed with UpText ground truth on live goblins), overlapping goblins merged/missed,
  OCR limited (Attack Goblin templates + old `Walk here` glyph atlas), multi-monitor mixed DPI
  untested, live looting not implemented, XP watcher not live-verified on sidebar layout.
  Do not change frozen recognition math/model/atlas/xp_template/benchmark without an explicit
  benchmarked milestone.
