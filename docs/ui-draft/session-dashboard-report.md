# OSRS Agent UI modernization — draft report

Branch: `draft/session-dashboard` (local only; not pushed/merged)  
Base: `main` @ `0cbce28`  
Scope: presentation modernization of `opencvbot/gui.py` using the existing
Tkinter application, observability contract, `RunTimer`, Target Lens feed and
Win32 client binding.

## Screenshots

| | |
|---|---|
| Before (main screen) | ![before main](before-main.png) |
| Before (bot page) | ![before bot](before-bot.png) |
| After — live idle (real telemetry, no session) | ![after live idle](after-live-idle.png) |
| After — labelled preview fixture, running | ![after preview combat](after-preview-combat.png) |
| After — diagnostics tab | ![after preview diagnostics](after-preview-diagnostics.png) |
| After — multiple skills fixture | ![after preview skills](after-preview-multiple-skills.png) |
| After — healthy heartbeat with stalled progress | ![after preview stalled](after-preview-stalled.png) |
| After — narrow layout (config stacks below) | ![after preview narrow](after-preview-narrow.png) |

Screenshots were captured from the running application with test/preview data
under a temporary `OPENCVBOT_DATA` directory. Preview screenshots are clearly
labelled `PREVIEW FIXTURE — simulated telemetry`; no live game actions were
started.

## How to run

```powershell
# Live dashboard (existing runtime; installs/configures Target Lens as before)
uv run --locked python -m opencvbot.gui

# Explicitly labelled preview fixtures (no RuneLite connection, controls locked)
uv run --locked python -m opencvbot.gui --preview combat-running
# Scenarios: combat-running, woodcutting-running, fishing-running,
# stalled-progress, disconnected, stale-telemetry, missing-xp,
# multiple-skills, idle
```

## What changed

- New pure presentation adapter `opencvbot/dashboard.py` (no Tkinter/gameplay
  imports): OSRS XP table/progress, timers, feed/client health inspection,
  optional skill observations, session-health classification, structured log
  buffer, diagnostic rows and redacted diagnostic bundle builder.
- `opencvbot/gui.py` now renders a single-session dashboard:
  - header (app name, activity selector, connection status, help);
  - **Total elapsed** first/dominant, Active/Inactive `HH:MM:SS` row and
    utilization strip;
  - session-state strip (lifecycle, phase, operation, time in state, health,
    reason);
  - activity/skill card with bundled original OSRS skill icons, accurate
    level/progress/XP remaining/session XP/XP/hr (elapsed-based), and compact
    extra skill rows when multiple observations exist;
  - bottom Activity log (structured table: time/severity/source/message with
    filters, search, copy, filtered export, view-only clear) and Diagnostics
    tabs (heartbeat/progress/client/feed/observation freshness, errors,
    unavailable performance metrics, diagnostic export);
  - collapsible right-column configuration groups preserving every existing
    bot option, antiban control, PlayerSense dialog, route recorder/refresh
    logic and RuneLite client/login controls; contextual keyboard-accessible
    `i` help buttons; responsive stacking below 1020 px;
  - persistent footer with only supported lifecycle controls (Start/Stop; no
    fabricated Pause button) and F12 hint.
- Activity selection is locked while a session (bot or login) is active.
- `--preview` fixture mode with a visible banner and locked live controls.
- Bundled 23 original OSRS Wiki skill PNGs in `opencvbot/assets/skills/` with
  `ATTRIBUTION.md` (source URLs, license notes, dimensions and hashes).
- Updated `opencvbot/README.md` control-panel section.

## Telemetry field mapping

| UI field | Authoritative source | Derivation / freshness / absence |
|---|---|---|
| Total elapsed | `RunTimer.times()` (live GUI); existing `metrics.elapsed_s` persisted | `HH:MM:SS`; starts on Start, frozen at final values after stop; absent → `00:00:00` only when no session exists |
| Active | `RunTimer.times()[1]`; `metrics.active_s` | `elapsed - antiban`; green when > 0 |
| Inactive | `RunTimer.times()[2]` (antiban time); `metrics.antiban_s` | scheduled long breaks + idle breaks + explicit sleeps; `active + inactive = elapsed` for live runs |
| Lifecycle | `status.state`, `status.details.outcome` from `Telemetry` (`starting`, `running`, `stopping`, `logging_in`, `idle` + outcome `stopped`/`completed`/`error`) | Mapped in `dashboard._lifecycle_from_status`; missing status → `Unavailable` |
| Phase | `status.phase` | Bot id (`combat`/`woodcutting`/`fishing`/`travel`) or `login`; mapped to display labels |
| Current operation | `status.details.current_operation`; fallback `last_progress_note` + `details.progress_fields` | GUI sets operation at start/stop/done and on `ctx.record_progress` callbacks (`kill`, `chop`, `cast`, `fish`, `route`, `login`) |
| Time in state | last `state_change` / `session_start` / `session_end` timestamp in the current session JSONL journal; fallback `status.updated_epoch` | GUI detects state/phase changes and resolves journal timestamp; updates every 250 ms |
| Runtime health | Derived in `build_session_view` from heartbeat freshness, optional process identity, client connectivity, Target Lens feed freshness and progress freshness | `healthy`, `stalled`, `disconnected`, `stale`, `unavailable`, plus neutral `idle`/`stopped`/`completed`/`error`; reason displayed when not healthy |
| Heartbeat age/status | `status.heartbeat_epoch` + `heartbeat_interval_s`; threshold `max(5 s, 3 × interval)` | `Fresh`/`Stale`/`Unavailable`; heartbeat is liveness only |
| Last verified progress / freshness | `status.last_progress_epoch`, `last_progress_note`, `progress_seq`, `completed_work` | Stall threshold `120 s` while `running`; no progress yet over threshold also `stalled`; heartbeat freshness is shown separately |
| Client connection | `win32.list_game_windows()` selection, `_selected_hwnd`, `get_client_rect`, `is_foreground`, `is_minimized` | `Connected` + PID/size/foreground/background, or `Disconnected` + reason; no client → disconnected |
| Target Lens feed / observation freshness | `TargetFeed.read()` + `inspect_feed()` on `~/.runelite/target-lens.json` (`ts`, `game_state`, `player`) | `active` if age ≤ 5 s; `stale` if older (last known game state retained and marked stale); `missing`/`invalid`/`other_client` → unavailable/other client |
| Game state | Feed snapshot `game_state` (`LOGGED_IN`, etc.) | `Unavailable` when no valid feed |
| Skill XP observations | Optional `status.metrics.skills` / `details.skills` / top-level `skills` mapping: `{skill: {xp, session_start_xp, observed_at_epoch}}` | Exact OSRS XP table; session XP = `xp - session_start_xp`; XP/hr = session XP ÷ total elapsed; active-only rate also derived internally but not shown as the main rate. Missing baseline/invalid/old observation → `No baseline`/stale/unavailable, never fabricated |
| Activity count | Progress callback fields (`kills`, `chops`, `fish`, `routes`) | Label varies by activity; `—` when not reported |
| Activity log | `_append_log` → in-memory `LogStore` (bounded 1000) and existing `Telemetry.log` → `logs/app.log` + session journal | Structured columns + severity/source filtering; clear only clears the in-memory view; exports sanitize credentials |
| Diagnostics | `diagnostic_rows()` over the session view + buffered event count | Explicit `Unavailable — not measured` for absent metrics; export redacts secrets/account names and reduces absolute paths to filenames |
| Recognition FPS / CPU / RSS | None currently measured by the runtime | Always shown as `Unavailable — not measured`; not treated as healthy |
| Session ID | `status.session_id` (existing `Telemetry` contract) | Shown in diagnostics/export |

## Validation

Commands run from repository root:

```powershell
uv run --locked ruff format opencvbot
uv run --locked ruff check opencvbot --no-cache --output-format concise
uv run --locked pytest -q opencvbot/tests
```

Results:

- Ruff format/check: **passed** (82 files formatted, all checks passed).
- Tests: **403 passed**.
- Application build: `opencvbot/build_exe.ps1` rebuilt
  `dist\OSRS OpenCV Bot.exe` with the dashboard and bundled skill icons.

Coverage added/updated:

- `opencvbot/tests/test_dashboard.py`: OSRS XP accuracy, formatting, bundled
  icon/attribution presence, Target Lens feed state distinctions, multiple
  skills/baseline/rate/stale handling, missing XP (never zero), health
  classification (healthy/stalled/disconnected/stale/unavailable/stopped/error),
  log bounds/filters/redaction, diagnostic bundle redaction, all preview
  fixtures.
- `opencvbot/tests/test_gui.py`: updated dashboard smoke test plus responsive
  layout, activity lock, structured log search/filter/export/view-only clear,
  diagnostics export, labelled preview mode and locked controls.
- Existing `test_gui_settings.py` restart/persistence tests remain green.

Scenario validation matrix (fixtures/tests, no live game actions):

| Scenario | Coverage |
|---|---|
| Idle | Live screenshot (`after-live-idle.png`); preview `idle`; adapter test |
| Running | Preview `combat-running`/`woodcutting-running`/`fishing-running`; GUI preview test |
| Paused | Not supported by runtime; no Pause control is offered |
| Stopped | Adapter lifecycle/health test (`outcome=stopped`) |
| Disconnected | Preview `disconnected`; adapter disconnected-client test |
| Stale telemetry | Preview `stale-telemetry`; adapter stale heartbeat/feed tests |
| Healthy heartbeat + stalled progress | Preview `stalled-progress`; adapter 241 s progress test |
| Missing XP | Preview `missing-xp`; live card shows unavailable; adapter test |
| Multiple skills | Preview `multiple-skills`; adapter multi-skill test |
| Narrow window | Preview screenshot (`after-preview-narrow.png`); responsive layout GUI test |
| Restart / persistence | Existing GUI settings restart tests + preview never writes settings |

## Known limitations / decisions

- **Live skill XP is not currently produced by Target Lens in this repo**
  (`TargetLensPlugin` exports player/NPC/object/inventory/menu/reach/canvas
  fields, not skill XP). The dashboard implements accurate XP math, icons and
  optional skill observation parsing, and shows live XP as unavailable until a
  read-only producer supplies it. Preview fixtures exercise the full XP card
  and are explicitly labelled simulated.
- **No FPS/CPU/RSS source exists** in the current runtime; those rows show
  `Unavailable — not measured` rather than inventing numbers.
- **No Pause/Resume runtime control** exists. Scheduled/idle breaks count as
  inactive time inside `RunTimer`; the footer only exposes Start/Stop.
- **No History tab** is shown; existing run snapshots/journals remain on disk
  and are untouched.
- Structured sources/severities for existing worker log strings are inferred
  in `LogStore.normalize_severity` when the caller does not pass them; new
  GUI/session/login/worker call sites pass explicit levels/sources where
  available.
- Health thresholds are presentation constants in `dashboard.py`
  (`PROGRESS_STALL_AFTER_S = 120 s`, heartbeat `max(5 s, 3 × interval)`,
  Target Lens feed `5 s`) and are covered by tests.
- Skill icon files were downloaded from the OSRS Wiki; see
  `opencvbot/assets/skills/ATTRIBUTION.md` for source URLs, license/interface
  notes and hashes. A few files were served as Cloudflare-compressed variants
  (same dimensions; hashes recorded).
- No new runtime dependencies, no Tkinter alternatives, no input/gameplay/
  agent-policy changes. The GUI uses the existing `Telemetry` API; it now
  records `current_operation`/`progress_fields` in the existing
  `status.details` map for presentation/diagnostics.

## Changed files

- `opencvbot/dashboard.py` (new)
- `opencvbot/gui.py`
- `opencvbot/assets/skills/*.png` + `opencvbot/assets/skills/ATTRIBUTION.md`
- `opencvbot/tests/test_dashboard.py` (new)
- `opencvbot/tests/test_gui.py`
- `opencvbot/README.md`
- `docs/ui-draft/session-dashboard-report.md` + screenshots

## Rollback

The draft is committed only to local branch `draft/session-dashboard` and was
not pushed or merged. Return to the clean base with:

```powershell
git switch main
# optional cleanup after review:
git branch -D draft/session-dashboard
```
