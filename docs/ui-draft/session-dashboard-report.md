# OSRS Agent UI modernization — final draft report

Branch: `draft/session-dashboard` (local only; not pushed or merged)
Base: `main` @ `0cbce28`
Commits:

- `7d090b6` — initial single-session dashboard draft
- `9312e11` — design tokens + compact dashboard layout
- `0d40dff` — session review + observable diagnostics details
- final polish/docs batch — see `git log --oneline -5 draft/session-dashboard`

Scope: presentation-only UI modernization of the existing Tkinter
application. No new dependencies, no runtime/input/agent-policy/navigation
rewrite, no database/service/scheduler.

## Deliverables

- Updated application build: `dist/OSRS OpenCV Bot.exe` (rebuilt from the
  validated tree after the final UI changes; see Build/locked-exe note below).
- Before/after screenshots: `docs/ui-draft/` (table below).
- Design token documentation: [`design-tokens.md`](design-tokens.md).
- Telemetry discovery and availability matrix:
  [`telemetry-availability-matrix.md`](telemetry-availability-matrix.md).
- Improvement changelog: [`changelog.md`](changelog.md).
- Release candidate package: [`rel-001-release-candidate.md`](rel-001-release-candidate.md) (REL-001).
- Validation: launcher-only/preview fixtures plus unit/GUI tests; no live
  gameplay actions were initiated.

## Screenshots

| State | Screenshot |
|---|---|
| Before — main screen | ![before main](before-main.png) |
| Before — bot page | ![before bot](before-bot.png) |
| After — live idle (real telemetry, no active session) | ![after live idle](after-live-idle.png) |
| After — preview fixture, running (config collapsed in Monitor) | ![after preview combat](after-preview-combat.png) |
| After — multiple observed skills | ![after multiple skills](after-preview-multiple-skills.png) |
| After — healthy heartbeat with stalled progress | ![after stalled](after-preview-stalled.png) |
| After — disconnected client | ![after disconnected](after-preview-disconnected.png) |
| After — stale heartbeat/skill observation | ![after stale](after-preview-stale.png) |
| After — unavailable XP telemetry | ![after missing xp](after-preview-missing-xp.png) |
| After — stopped session Review band | ![after stopped](after-preview-stopped.png) |
| After — grouped Diagnostics tab | ![after diagnostics](after-preview-diagnostics.png) |
| After — narrow window (config stacks below main) | ![after narrow](after-preview-narrow.png) |

Preview screenshots are clearly labelled `PREVIEW FIXTURE` and use simulated
telemetry with live controls locked. Live idle uses only read-only telemetry
from existing Win32/Target Lens/observability sources.

## What changed

### Session dashboard

- No left navigation sidebar; header carries app name, activity selector,
  connection status and contextual help.
- **Total elapsed** remains the first and visually dominant metric; Active and
  Inactive show `HH:MM:SS` with a utilization strip. `RunTimer` is exhaustive:
  `elapsed = active + inactive`; breaks/sleeps/pauses count in elapsed and
  inactive.
- Selected activity is prominent: header selector plus activity identity
  (full name + tagline) in the timer card and Configure/Monitor/Review badge.
- Compact session-state strip shows lifecycle, phase, current operation,
  **Lifecycle state age**, runtime health and reason. Health uses distinct
  glyphs + text + semantic colour; healthy/stalled/disconnected/stale/
  unavailable are independent.
- Skill card (Modern V2 only) preserves original bundled OSRS icons, exact
  OSRS XP table, level/progress-to-next, XP remaining, session XP and
  elapsed-based XP/hr. Live observations come from Target Lens read-only
  `skills` (OBS-001); the GUI captures a per-session/per-character baseline,
  keeps last-known values marked stale if the feed drops, and resets context
  on a new session or character. Multiple observed skills render as compact
  extra rows; missing/unverified data is never coerced to zero. Combat selects
  the observed combat skill with the largest session gain; without observed
  telemetry it shows a neutral `Combat skills` placeholder. Travel has no skill
  tracking. Legacy V1 is feature-frozen and has no skill card.
- Right-column collapsible configuration groups preserve every existing bot
  option, antiban input/break/camera/PlayerSense control, route recorder,
  RuneLite client picker/login and assets status. Contextual keyboard-accessible
  `i` buttons replace permanent help walls. Group headers show compact current
  summaries even when collapsed. During monitoring, nonessential groups
  collapse; after a session, configuration reopens.
- Persistent footer exposes only supported lifecycle controls Start/Stop (F12
  hint); no fabricated Pause button.
- Narrow layout stacks configuration below main content at <1020 px.
  Canvas auto-height fills the viewport for desktop layouts and scrolls when
  stacked/expanded configuration exceeds it.

### Configure → Monitor → Review

- **Configure:** activity selector + relevant configuration open; advanced
  antiban controls progressively disclosed; existing validation and persistence
  unchanged.
- **Monitor:** current state, timers, observed/verified progress and logs fill
  the main workspace; configuration collapses to summaries while remaining
  accessible; diagnostics stay one tab away.
- **Review:** after `stopped`/`completed`/`error`, a Session Review band shows
  final elapsed/active/inactive, activity count, verified outcomes, errors and
  last verified progress from existing telemetry. Existing session status and
  journal remain on disk and in Diagnostics; configuration reopens for another
  session.

### Observability and logs

- Adapter `opencvbot/dashboard.py` separates runtime heartbeat, client
  connectivity, Target Lens observation freshness, activity progress
  freshness, current operation and verified outcomes.
- **Lifecycle state age** is explicitly the time since the latest Telemetry
  `state_change`/`session_start` journal timestamp (fallback
  `status.updated_epoch`), not activity progress age.
- A fresh heartbeat never implies healthy progress: stalled >120 s progress
  with a fresh heartbeat reports `Stalled` (red) with reason; stale feed/
  heartbeat reports `Stale`; missing data reports `Unavailable`.
- Diagnostics are grouped: Session, Runtime health, Activity progress,
  Connectivity & observations, Performance, Errors & logs, Telemetry. FPS and
  CPU/RSS remain `Unavailable — not measured` (not measured by the runtime).
- Structured Activity log has time/severity/source/message columns, semantic
  severity colours (INFO blue, WARN amber, ERROR red, DEBUG gray) plus text,
  severity/source filters, substring + token search, selected-event detail
  (full ISO timestamp/session/operation), copy, filtered JSON export and
  view-only Clear (persisted `app.log`/journals untouched).
- Diagnostic export writes a secret/account-redacted bundle; clear view never
  deletes persisted evidence.

## Telemetry field mapping

| UI field | Source / derivation | Freshness / absence |
|---|---|---|
| Total elapsed / Active / Inactive | `RunTimer.times()`; persisted metrics `elapsed_s`/`active_s`/`antiban_s` | `HH:MM:SS`; final values frozen after stop; absent → `00:00:00` only before any session |
| Lifecycle / Phase | `status.state`, `status.phase`, `status.details.outcome` | `idle` + outcome `stopped`/`completed`/`error` maps to Review; missing status → `Unavailable` |
| Current operation | `details.current_operation`; fallback `last_progress_note` + `progress_fields` | Set by GUI start/stop/done and `ctx.record_progress`; humanised (`Kill confirmed`, `Chopping · Tree`, etc.) |
| Lifecycle state age | Last `state_change`/`session_start`/`session_end` timestamp in current JSONL journal; fallback `updated_epoch` | Measures Telemetry lifecycle state, not progress age; help text explains |
| Runtime health / reason | `build_session_view` classification over heartbeat, client, feed and progress | `healthy`, `stalled`, `disconnected`, `stale`, `unavailable`, plus neutral `idle`/`stopped`/`completed`/`error`; glyph + label + color |
| Runtime heartbeat | `status.heartbeat_epoch` + interval; threshold `max(5 s, 3 × interval)` | `Fresh`/`Stale`/`Unavailable`; liveness only |
| Last verified progress / freshness | `status.last_progress_epoch`, `last_progress_note`, `progress_seq`, `completed_work`; `details.progress_fields` | Stall threshold 120 s while running; no progress over threshold also stalled; `progress_description` humanises note |
| Verified outcomes | Explicit progress callbacks (`kill`, `chop`, `cast`, `fish`, `route`, `login`) only | `completed_work` / `progress_seq`; no verified outcomes → explicit text, not fabricated |
| Client connection | `win32.list_game_windows()` selection, `_selected_hwnd`, `get_client_rect`, `is_foreground`, `is_minimized` | Connected PID/size/state or Disconnected reason |
| Target Lens feed / observation freshness | `TargetFeed.read()` + `inspect_feed()` on `~/.runelite/target-lens.json` (`ts`, `game_state`, `player`) | Active if age ≤5 s (info blue); stale retains last known game state marked stale; missing/invalid/other-client unavailable |
| Skill XP observations | Live Target Lens `skills` block (`ts`, `entries: {skill: {xp, level, boosted}}`, ~1 Hz read-only cache) read by Modern V2 `_feed_skill_observations`, keyed by session/character baseline; final observation frozen per completed session for Review; optional `status.metrics.skills` / `details.skills` observations remain supported | Exact OSRS XP table; 24 bundled skill icons including Sailing; session XP = xp - baseline for matching session/player; XP/hr uses total elapsed; last-known values stay visible as `STALE` while monitoring if feed/observation ages out; missing baseline/invalid/negative -> `No baseline`/unavailable; no fabricated attribution; Legacy V1 omits skill presentation |
| Activity log | `_append_log` → bounded `LogStore` (1000) + existing `Telemetry.log` → `logs/app.log` + session journal | Structured view only; clear leaves persisted files intact; exports sanitized/redacted |
| Diagnostics / export | `diagnostic_rows()` + `build_diagnostic_bundle()` | Grouped; explicit `Unavailable — not measured`; account names/secrets redacted; paths reduced to filenames |
| Recognition FPS / CPU / RSS | None currently measured | Explicit `Unavailable — not measured`; never treated as healthy |
| Session ID | `status.session_id` | Shown in Diagnostics and export |

## Telemetry discovery summary

Full matrix and evidence: [`telemetry-availability-matrix.md`](telemetry-availability-matrix.md).

- **Available now:** Target Lens player/NPC/object/ground-item/menu/inventory
  usage/reach/canvas/camera/tick; item IDs, names, quantities and ownership on
  nearby ground items; inventory slot/id/qty/name; observability status/journal/
  heartbeat/progress/errors; Win32 client connection.
- **Requires a small read-only observation extension:** all-skill XP and levels
  (`Skill`, `Client.getSkillExperience`, `getRealSkillLevel`,
  `getBoostedSkillLevel` exist in RuneLite API but Target Lens does not export
  them); per-skill change and session attribution derived from successive
  snapshots; public loot event subscription (`LootReceived`, `ServerNpcLoot`,
  `PlayerLootReceived`) — Loot Tracker records themselves are package-private.
- **Cannot be reliably attributed without a contract:** collected value/GP per
  hour (needs generated vs collected classification, item prices with source/
  timestamp/unknown handling, and elapsed denominator); collection from ground
  snapshots alone; XP exclusively caused by the app (manual play/other clients
  can be attributed only as “observed during this session”, not proven causal).
- No speculative loot/price/skill backend integration was added.

## Validation

Commands run from repository root:

```powershell
uv run --locked ruff format opencvbot
uv run --locked ruff check opencvbot --no-cache --output-format concise
uv run --locked pytest -q opencvbot/tests
```

Results after final code/docs changes (including UX-003 and OBS-001):

- Ruff format: **clean** (check mode after final formatting)
- Ruff check: **all checks passed** for tracked/project Python files. A
  pre-existing untracked `opencvbot/tests/test_player_observer.py` (unrelated
  concurrent work) reports 10 fixable unused-import/dict-access lint items;
  it was not staged or included in this branch's commits.
- Tests: **450 passed, 1 skipped** (`uv run --locked pytest -q opencvbot/tests`;
  includes dashboard token/XP/feed/health/log/diagnostics/review/preview tests,
  OBS-001 parser/baseline/stale/multi-skill/legacy-freeze tests, GUI tests and
  the UX-003 legacy/modern compatibility suite). The single skip is the
  pre-existing environment-dependent live test.
- Note: during Iteration 1 a full-suite run hit the pre-existing unseeded random
  `test_webwalk_sparse_long_route_clicks_far_without_stalling` click-count
  assertion once; it passed immediately on isolated rerun and in subsequent
  full runs. No webwalk code was changed by this UI work.
- Safe preview fixtures were launched and captured for idle, running,
  multiple-skill, stalled, disconnected, stale, missing-XP, stopped/review,
  diagnostics and narrow states; no live gameplay actions were started.
- Target Lens plugin rebuilt and installed (`runelite_plugin/build.ps1
  -Install`) with the read-only `skills` export; bundled
  `opencvbot/assets/target-lens.jar` updated. RuneLite must be restarted to
  load the new jar.

### Build / older locked executable issue

- The earlier build was verified, but old `OSRS OpenCV Bot.exe` processes
  (PIDs `31936` and `37624`, started from the previous binary) were
  access-denied to terminate via `Stop-Process`/`taskkill`. Their file was
  renamed out of the way once, then moved to a temp recovery path:
  `C:\Users\jlam2\AppData\Local\Temp\opencode\osrs-old-locked.exe`.
- `dist/` contains the fresh build `dist/OSRS OpenCV Bot.exe` (71,579,510
  bytes, built 2026-12-30 15:46) rebuilt from this validated tree after the
  final OBS-001 changes. Smoke-tested from the packaged exe with
  `--interface legacy` and `--preview multiple-skills`: both stayed alive as
  GUI windows without starting gameplay, then were closed. (An unrelated
  `dist/PlayerObserver.exe` artifact from concurrent work was preserved before
  the build wipe and restored afterward.) The two old inaccessible processes
  remain documented as an environment artifact, not part of the
  repository/build output.

## Known limitations / remaining gaps

- Live all-skill XP/levels are exported read-only by the updated Target Lens
  plugin jar and presented only in Modern V2; Legacy V1 intentionally shows no
  skill telemetry/features. Older plugin jars stay compatible and show the
  unavailable card/`Combat skills` placeholder rather than fabricated numbers.
  RuneLite must be restarted after installing the rebuilt jar.
- Loot Tracker/value/GP components are intentionally hidden until loot and
  price contracts exist; no fabricated loot or values are shown.
- FPS, CPU and RSS are not measured by the current runtime; diagnostics say so.
- No Pause/Resume runtime capability exists; only Start/Stop (and scheduled/idle
  breaks inside RunTimer) are exposed.
- No History tab is exposed; existing run snapshots/journals remain on disk and
  are referenced by Diagnostics/export.
- Preview fixtures are static simulated states for review/tests only; live
  controls are locked in preview mode.
- Widget radius is documented as a token (`RADIUS_PX = 5`) while Tk frames use
  flat 1 px borders rather than native rounded corners.
- Telemetry frequency/timing thresholds are presentation constants documented
  and covered by tests.

## Recommended next milestone

**Read-only Target Lens skill snapshot contract (v1):** add throttled all-skill
XP/real-level observation export with timestamp/character gating, parse it in
`plugin_feed.py`, capture session baseline/final snapshots in the existing GUI,
and add fixture/replay tests. Keep attribution explicitly “observed during
session”, preserve unavailable/stale states, and defer loot/GP pricing until a
separate generated-vs-collected + price-provenance contract is approved.

## Changed files / rollback

- `opencvbot/dashboard.py`, `opencvbot/gui.py`, `opencvbot/plugin_feed.py`
- `runelite_plugin/src/main/java/targetlens/TargetLensPlugin.java` +
  `opencvbot/assets/target-lens.jar`
- `opencvbot/tests/test_dashboard.py`, `opencvbot/tests/test_gui.py`,
  `opencvbot/tests/test_plugin_feed.py`, `opencvbot/tests/test_ui_modes.py`
- `opencvbot/assets/skills/*.png` + `ATTRIBUTION.md`
- `opencvbot/README.md`, `runelite_plugin/README.md`
- `docs/ui-draft/`: reports, token docs, telemetry matrix, changelog,
  legacy compatibility note, before/after screenshots

Return to base with `git switch main`; remove the local draft with
`git branch -D draft/session-dashboard` after review. Branch was never pushed
or merged.
