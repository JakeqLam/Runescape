# Goblin automation progress report — 2026-12-24

Status: uncommitted working tree on `main` (baseline commit `ad50759`, no commits/push made).
Full suite at time of writing: `uv run --locked pytest -q` → **131 passed** (includes
project-wide tests from concurrent/other work in the tree). Frozen recognition artifact hashes
were unchanged in prior verification: `benchmark_results.json` `03a5374a7f1334af`,
`recognition_model.npz` `df66e12941600c37`, `uptext_atlas.npz` `82ef4d15dc29dd91`,
`xp_template.png` `ddffb1e82ba647fd`.

## What is verified working

### Capture, recognition, and gated clicking
- RuneLite capture via `WindowService`/`grab_client_area` (client bounds ~`1038x503` at
  left=44, top=61 in current setup).
- Frozen v0.5 goblin detector with safe box-IoU duplicate guard (`DEDUPE_IOU_THRESHOLD=0.55`);
  baseline benchmark metrics retained.
- UpText gate for **Attack Goblin** via binary colour-mask templates
  (`uptext_attack_templates.npz`: `standard` 1038x503 and `large` 1557x754 pairs). Live-verified
  gate confidence 1.0; candidate cycling (default up to 3, configurable to 10) past scenery false
  positives; gate telemetry (`attempts`, `max_attempts`, `bbox`).
- Live armed gated clicking verified: character attacked goblins and gained XP; baseline test
  4/4 clicks passed `Attack Goblin` UpText at confidence 1.0.

### Authentication handler (`backend/app/runelite_auth.py`)
- Visual screen-state detection (`play_now`, `disconnected`, `connecting`, `lobby`, `in_game`,
  `logout_panel`, `unknown`) using canvas-relative colour regions; dark RuneLite sidebar excluded.
- `login(services, window_id, pid)` and `logout(services, window_id, pid, settle_ms=5000)`.
- Live-verified login/logout and disconnect recovery:
  - normal login ~8.1 s; logout ~6.1 s including 5 s settle;
  - disconnect dialog → Ok → Play Now → lobby → `in_game` in ~7.6–7.9 s.
- Requires real armed input (`dry_run=False`, `armed=True`); otherwise raises `InputError`.
  Brings RuneLite forward with a retry on transient foreground loss; returns structured
  `{ok, action, final_state, already_done, clicks, steps, elapsed_ms}`.

### Remote/window input + human-like mouse motion
- `WindowInput` uses `SendMessageTimeoutW` to the deepest covering child
  (`ChildWindowFromPointEx`; RuneLite nested `SunAwtCanvas`) instead of `PostMessageW`.
- **Measured RuneLite constraint:** RuneLite ignores `PostMessageW` and `WM_MOUSEMOVE` for
  UpText/hover, and hit-tests clicks using the **OS cursor position**. A synthetic click changes
  RuneLite UI only when the pointer is already at the target
  (verified: cursor on target diff 0.117 vs elsewhere diff 0.027). Therefore
  `GoblinClickService.click_fn` smoothly moves the pointer to the target via desktop input before
  sending a window-backed click.
- Smooth human-like motion (`backend/app/mouse_motion.py`): eased quadratic Bézier, slight random
  curve, damped jitter vanishing at endpoint, exact final point, distance-proportional 80–280 ms
  duration. Used by `DesktopInput.move/hover/drag` and `WindowInput.move` (smooth remote
  `WM_MOUSEMOVE` sequence). `smooth=False` retains legacy single-call behavior.
- Live demo: smooth move to Skills tab took **302 ms** with **9 intermediate cursor positions**
  and exact endpoint `(625,509)`; remote `WindowInput` click (`backend=window`, `sent=true`)
  opened Skills panel with before/after frame diff **0.1003**. Longer motion test showed 47
  intermediate positions with exact endpoint.

### XP/kill tracker + Vision Studio live feed
- `backend/app/xp_tracker.py` + `xp_digit_templates.npz` OCR the RuneLite sidebar
  `Gained: N` value using compact binary digit templates 0–9.
  Live-confirmed values: `3859`, `3870`, `3896`, `3907`, `3912`, `3917`, `3923`, `3938`, `3949`,
  `3970`, `4018`, `4071`, `4124` at confidence 1.0 (digits, commas handled).
- `GoblinSession` tracks attacks, gate attempts/rejected/matched, XP base/current/gained,
  estimated kills (`kill_xp` default 26, calibrated for a 5-HP goblin), breaks,
  `looted_bones`, `loot_misses`, and an event feed (`start`, `attack`, `xp_gain`, `kill`,
  `gate_reject`, `break_start`, `break_end`, `loot`, `loot_miss`, `xp_reset`, `stop`).
- Exposed as `session` on `/api/input/state` and `/api/input/goblin/status`.
- Frontend `frontend/src/live/LiveFeedPanel.tsx` displays kills/XP/attacks/gate rejects/bones
  looted/break state and live event rows (polls every 700 ms). Frontend build passes.
- Live feed observed `start → attack goblin_0015 → xp_gain +10/+11/+5`.

### Human-like random breaks
- Configurable `breaks_enabled` (default true), interval 45–120 s, duration 2–6 s; loop pauses
  captures/clicks during breaks and logs events; UI checkbox added; deterministic unit test.

### Combat pacing
- `combat_quiet_ms` (default 4000 ms) after the later of last attack click or XP change avoids
  interrupting a fight by clicking another target. Live baseline without hold: 2 attacks, +11 XP,
  0 kills in 45 s. With hold: up to 48 XP and 1 estimated kill in 60 s (and later 3 attacks,
  +53 XP, 2 estimated kills in 75 s).
- Opportunistic bone scan no longer blocks attacks on an estimated kill without visible bones.

## Partial / paused work

### Looting (paused per user)
- Implemented and unit-tested: `loot.py` white-mask bone sprite detector
  (`loot_templates.npz`), `ocr.detect_take_item` / `Take Bones` UpText template (live sample
  extracted), post-kill pending loot, opportunistic scan, session/feed loot counters.
- Live-verified components: bone sprite detection score 1.0 (0.88 with hover highlight);
  `Take Bones / 2 more options` UpText score 1.0.
- **Blocker discovered:** `kill` counter is an estimate from XP delta; live diagnostic frame
  showed `Goblin 1/5` still alive when `kill` fired because damage was split across targets.
  Loot misses were therefore expected and looting is paused. Next required fix: read top-center
  target HP text (`Goblin N/5`) to confirm real kills before queueing loot; add verified coin
  sprite/UpText template for coin looting.
- No full live kill→loot click chain has been observed in one clean run.

### XP watcher live pause / auto-resume
- `xp_watch.detect_xp` remains the synthetic-template panel detector; it returns `found=false` on
  the current live RuneLite sidebar layout. The live sidebar XP value is handled by the new
  `xp_tracker.read_xp_gained` OCR for the feed/session instead.
- Do not wire live sidebar `Gained: N` into pause-until-clears blindly: it is always visible and
  would pause forever. Needs a deliberate policy (e.g., transient XP drop detection or explicit
  pause window) if auto-resume is required.

### Multi-client / multi-tab scaling
- Multiple Vision Studio browser tabs can view the same polled live session feed.
- Independent parallel RuneLite clients are **not** automated: backend has one global loop and
  RuneLite input requires foreground + OS cursor at target. True multi-client needs per-window
  sessions and explicit focus scheduling; not implemented.

### Unverified / small-client detection
- Attempted frame upscaling for 1038x503 live recall; UpText-confirmed proposals were 1/6 at 1×,
  1/10 at 1.5×/2× — no gain per proposal; experiment rejected, frozen detector unchanged.
- Small-client recognition precision/recall remains baseline-limited; gate + candidate cycling
  mitigates false positives but does not fix recall.

## Experiment ledger / knowledge
- Persistent ledger: `logs/experiments.jsonl` (`python -m backend.app.experiment_log summary`);
  14 records, 12 accepted / 2 rejected, including:
  `ITER-01-experiment-ledger`, `ITER-02-runeLite-remote-input`, `ITER-03-client-scale-probe`,
  `ITER-04-gate-candidate-cycling`, `ITER-05-gate-telemetry`, `FEATURE-runeLite-auth-handler`,
  `FEATURE-goblin-session-feed-xp-tracker`, `FEATURE-human-like-breaks`,
  `FEATURE-bones-looting`, `FIX-runeLite-disconnect-recovery`,
  `PROBE-small-client-scale-recall`, `FEATURE-combat-hold-pacing`,
  `FEATURE-human-like-mouse-motion`, `FIX-runeLite-remote-click-targeting`.
- Durable docs updated: `docs/INPUT_LAYER.md`, `docs/ARCHITECTURE.md`, `README.md`,
  `.opencode/skills/vision-studio/references/input-and-history.md`,
  `.opencode/skills/vision-studio/references/architecture.md`.
- Other uncommitted tree content present (not produced in this report's pass):
  `docs/research/`, `experiments/harness/`, `experiments/knowledge/`,
  `experiments/color_distance_v1/`, `experiments/fixtures/`, `experiments/recognition_v0.6.0/`,
  `backend/tests/test_experiment_harness.py`.

## Runtime state at report time
- Backend latest code restarted on `127.0.0.1:8000` (health ok); input state
  `dry_run=true`, `armed=false`, `backend=desktop`, runner stopped.
- RuneLite was last observed in `disconnected` state; use `runelite_auth.login()` to recover.
- Vite dev server was running on port 5173 from earlier session.

## Recommended next steps
1. Resume looting only after adding target HP (`Goblin N/5`) OCR to confirm real kills; then
   verify live kill→loot in one clean run. Capture/verify coin sprite template for coin looting.
2. Decide live auto-resume policy for XP pause (avoid permanent pause on always-visible sidebar).
3. Improve small-client detection with hard negatives/retrained model milestone (do not tune
   against held-out data).
4. Multi-client scaling requires per-window session registry + focus scheduler; treat as separate
   architectural milestone.
