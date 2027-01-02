# OSRS Agent UI — continuous UX changelog

Branch: `draft/session-dashboard` (local only; never pushed/merged).
Baseline milestone: `7d090b6` — initial single-session dashboard draft.

## Iteration 1 — `9312e11` `refactor(ui): refine design tokens and compact dashboard layout`

- Centralised semantic colour tokens in `opencvbot/dashboard.py` (`THEME`):
  green success/healthy/XP, amber accent/waiting, red error/stalled/destructive,
  blue info/observations, purple objective (reserved), gray muted/unavailable,
  plus dedicated surfaces, hover/focus and disabled tokens.
- Removed scattered hex literals from `gui.py`; added shared font tokens
  (`UI_FONT`, `MONO_FONT`) and spacing tokens (`SPACING`).
- Replaced semantic misuses: stalled health is red, observation feed is blue,
  INFO logs are blue, DEBUG is muted gray, errors red, destructive Stop uses a
  red-tinted surface/text, Start uses the amber primary action token.
- Added non-colour state signals: distinct health glyphs (`●`, `▲`, `✕`, `◌`,
  `—`, `○`, `■`, `✓`) alongside text labels.
- Added prominent activity identity (name + tagline) in the timer card and a
  Configure/Monitor/Review flow badge; rarer config summaries in collapsible
  headers.
- Compacted timer/state/XP cards, hid empty reason/break rows, moved the
  workspace up, added canvas auto-height so the log/diagnostics workspace fills
  available viewport space, and verified narrow-window stacking.
- Tightened responsive layout and updated tests/screenshot review for compact
  running, idle, multi-skill, stopped, stalled, disconnected, missing-XP,
  stale and narrow states.

## Iteration 2 — `0d40dff` `feat(ui): add session review and observable diagnostics details`

- Added after-session **Session Review** band (shown for `stopped`,
  `completed`, `error`): final elapsed/active/inactive, activity count, verified
  outcomes, errors and last verified progress; configuration reopens for the
  next run while the existing status/journal stays untouched.
- Added `review_metrics()` and `stopped` preview fixture; added regression tests
  for final-session metrics.
- Reorganised Diagnostics into semantic groups (Session, Runtime health,
  Activity progress, Connectivity & observations, Performance, Errors & logs,
  Telemetry) with distinct verified-outcome, freshness and unavailable states.
- Added selected-log detail line (full ISO timestamp, severity, source,
  session ID, operation) while preserving concise `HH:MM:SS` rows and
  structured export.
- Improved log search to accept token queries in addition to substrings; kept
  view-only clear and redacted exports.
- Clarified lifecycle state age semantics in UI/help/diagnostics.
- Added telemetry discovery matrix under `docs/ui-draft/`.

## Iteration 3 — final polish/documentation batch

- Removed fabricated combat skill attribution: unobserved live combat shows a
  neutral `Combat skills` placeholder instead of a Strength icon/name; observed
  skill telemetry (fixtures or future producer) still renders real skills and
  icons. Travel remains unsupported/no skill.
- Added humanised `progress_description` for verified progress details and
  review text (e.g. `Kill confirmed`, `Chopping · Oak`).
- Auto-collapsed nonessential configuration groups during monitoring
  (summaries remain in headers) and reopened configuration after a session.
- Added design-token documentation, telemetry availability matrix, updated
  README, refreshed before/after screenshots, validation and build/locked-exe
  notes.
- Investigated and documented the older locked executable: old running
  `OSRS OpenCV Bot.exe` processes (PIDs 31936/37624) were access-denied to
  terminate, so their old image was moved out of `dist/` to a temp recovery
  path; `dist/OSRS OpenCV Bot.exe` is a fresh build from the validated tree.
  Details are in `session-dashboard-report.md`.

## Verified validation summary

- `uv run --locked ruff format opencvbot` — clean
- `uv run --locked ruff check opencvbot --no-cache --output-format concise` —
  all checks passed
- `uv run --locked pytest -q opencvbot/tests` — **408 passed** at Iteration 2;
  final count recorded in `session-dashboard-report.md`
- `opencvbot/build_exe.ps1` — rebuilt `dist/OSRS OpenCV Bot.exe` (final build
  verified after Iteration 3)
- No live gameplay actions were started; preview fixtures and unit/GUI tests
  provided validation evidence.


## Iteration 4 (OBS-001) - read-only skill telemetry in Modern V2

- Extended Target Lens read-only JSON with an optional `skills` block
  (`{"ts": <ms>, "entries": {skill: {"xp", "level", "boosted"}}}`) sampled and
  cached at ~1 Hz on client tick (`OVERALL` excluded, all other RuneLite
  skills included); no input, click, camera or game-state changes. Rebuilt and
  bundled `opencvbot/assets/target-lens.jar`.
- Extended `opencvbot/plugin_feed.py` with backward-compatible `FeedSkill`,
  `FeedSnapshot.skills`, `skills_timestamp` and `skills_supported`; malformed,
  negative and non-finite skill entries are skipped and older plugin feeds
  without the field parse as before.
- Wired live observations into Modern V2 only: per-session/per-character
  baseline from the first fresh active observation, session/final XP deltas,
  stale last-known retention when the feed is missing, reset on new session or
  character change, multiple observed skills as compact extra rows, combat
  skill chosen by largest observed session gain, exact OSRS XP table/XP-per-hour
  and a baseline-aware `Skill telemetry` diagnostics row. Legacy V1 remains
  feature-frozen (no skill card/feed observations).
- Added parser/dashboard/GUI regression tests for skills contract parsing,
  malformed/non-finite values, all-skill selection/zero/rates/pre-session/stale,
  baseline/final/stale/player-reset behavior and legacy feature freeze.
- Updated plugin, application, telemetry matrix and report documentation.

### OBS-001 validation

- `uv run --locked ruff format opencvbot` / format check - clean
- `uv run --locked ruff check opencvbot --exclude
  opencvbot/tests/test_player_observer.py --no-cache --output-format concise`
  - all checks passed (the excluded file is pre-existing unrelated untracked
  concurrent work and is not staged)
- `uv run --locked pytest -q opencvbot/tests` - **450 passed, 1 skipped**
- `runelite_plugin/build.ps1 -Install` (JDK 11, target-lens.jar 35.2 KB,
  installed to `~/.runelite/sideloaded-plugins`) - built/installed cleanly
- `opencvbot/build_exe.ps1` - rebuilt `dist/OSRS OpenCV Bot.exe` (71,579,510
  bytes, 2026-12-30 15:46); smoke-tested `--interface legacy` and
  `--preview multiple-skills` without live gameplay; Legacy V1 confirmed to
  lack OBS-001 skill attributes.


## Iteration 5 (OBS-002) - live skill telemetry acceptance

- Verified RuneLite PID 25188 (restarted 2026-12-31 09:33:55) loaded the
  rebuilt Target Lens jar and exported the read-only `skills` block for
  `MisoHapi` (`LOGGED_IN`, 24 skills including `sailing`, excluding `OVERALL`).
- Collected 298 passive live samples over 60.1 s with zero read errors:
  total XP 4746 -> 4795 (+49), Magic 1230 -> 1268 (+38), Hitpoints
  2061 -> 2072 (+11), skills refresh cadence median 1.037 s (1.000-1.076 s),
  feed age <= 0.141 s, skills age <= 1.087 s.
- Reconciled RuneLite XP tracker screenshot at 09:38:20: Hitpoints Lvl 13 /
  XP Left 27 / 90.14% and Magic Lvl 10 / XP Left 67 / 67.15% matched feed XP
  2080 / 1291 through the exact OSRS XP table (level, XP-left exact; progress
  within 0.01 rounding); feed total 4826 = sum of 24 entries.
- Live harness captured a baseline at 0.226 s observation age (2.5 ms call
  latency); in 20.2 s of manual gameplay Magic gained +43 and Hitpoints +10
  (Magic primary, Hitpoints extra row); review/stopped state retained the
  baseline. Scaled 20 s XP/hr examples: 7666.28 Magic, 1782.86 Hitpoints.
- Fixture validation at production 5 s feed age: stale feed retained last-known
  skill values, marked all 24 stale (`24 observed ? 0 changed this session ?
  24 stale`), reconnect preserved baseline, and simulated character change
  reset baseline to the new character's XP.
- Overhead benchmark: 24-skill refresh 4.242 us average (20.1 us cold),
  cached per-sample copy 0.652 us, JSON serialization +1.371 us / +1160 bytes;
  live skills block ~1064-1160 bytes (5.55% of 19,177-byte live snapshot),
  update rate 16.06/s, estimated <0.005% of one CPU core and ~17-19 KB/s
  additional JSON write.
- Packaged exe compatibility verified with isolated `OPENCVBOT_DATA`:
  fresh default Modern V2, temporary `--interface legacy` override, persisted
  legacy/modern restart restore, preview fixture modern-only; no gameplay
  started. Live screenshots captured for RuneLite XP tracker, Modern V2 idle
  and Legacy V1.
- Regression: format check clean; ruff check clean excluding unrelated
  untracked `opencvbot/tests/test_player_observer.py` (which now also passes);
  project suite excluding that file **422 passed, 1 skipped**; full suite
  including it **464 passed, 1 skipped**; targeted affected suites 58 passed.
  Skipped test: `test_gui.py:318` `test_dashboard_responsive_layout_and_activity_lock`
  (intermittent Tk `init.tcl` init error; passed in targeted rerun).
- No correctness corrections were required; report and evidence are in
  [`obs-002-live-acceptance.md`](obs-002-live-acceptance.md) and `obs-002/`.


## REL-001 - UI modernization release candidate

- Preserved OBS-002 acceptance milestone `02d2c0b`; reviewed the complete
  branch diff from `0cbce28` and excluded all unrelated working-tree files.
- Fixed missing 24th-skill coverage: added OSRS Wiki `sailing.png` asset
  (23x23, attributed) and `Sailing` mapping; icon test now verifies all 24
  observed skills and the rebuilt exe archive contains `sailing.png`.
- Fixed Modern V2 final review semantics: final skill observation is frozen
  per session on `idle` + `stopped`/`completed`/`error`, so later manual
  gameplay/feed changes cannot rewrite completed-session final XP; baseline is
  reset on new session/character. Tests cover freeze, later XP, missing feed
  and reset.
- Confirmed Legacy V1 feature freeze, method preservation from base GUI,
  dependency/config compatibility (no dependency/lock changes), and rebuilt
  packaged exe (`dist/OSRS OpenCV Bot.exe`, 71,580,598 bytes, 2026-12-31
  09:57:31) smoke-tested for Modern, Legacy override, preview and persisted
  legacy restart. No gameplay started.
- Documented intermittent Tk `init.tcl` environment skip and unrelated
  untracked `test_player_observer.py` lint/test exclusion; REL-001 runs passed
  **423 project tests** and **465 full tests**, with clean format/ruff checks.
- Release candidate package:
  [`rel-001-release-candidate.md`](rel-001-release-candidate.md) and
  [`rel-001/`](rel-001/).

## UX-005 / UX-006 — Rune Slate production release candidate

- Promoted Rune Slate into `opencvbot/gui.py`: fixed top command deck with
  `Total elapsed` first, Active/Antiban, lifecycle state, Start/Stop, activity
  selector and RuneLite connection control; compact vertical OSRS activity rail
  on the left of the workspace (Combat/Woodcutting/Fishing/Travel sprites and
  Questing text fallback); top-of-page Activity configuration and Antiban
  panels; RuneLite client window/PID dialog; preserved skill/XP, logs,
  diagnostics, review, semantic colors, preview fixtures and session controls.
- Retired Legacy V1: deleted `opencvbot/gui_legacy.py`, `opencvbot/ui_mode.py`
  and `opencvbot/tests/test_ui_modes.py`; removed interface switching and
  `--interface` (now exits with a retirement message); existing settings,
  options, client and legacy break ranges migrate into the sole interface.
- Added project-scoped design review skills (UI/UX Pro Max, Impeccable,
  Frontend Design), Rune Slate HTML review prototypes, and the reusable
  `.opencode/skills/rune-slate/SKILL.md` convention skill. Final targeted
  review produced only production rail/icon/label usability fixes.
- Verified bundled Target Lens JAR against a fresh compile of current Java
  source (15/15 class hashes identical); retained verified JAR and recorded
  hashes. No plugin source change was required.
- Rebuilt `dist/OSRS OpenCV Bot.exe` (71,703,537 bytes after the break-countdown
  change; SHA-256
  `F67A945B04287281BBB9DF53264C7B888FCCBA0BD92F9CB7CB7F2C278D50EE98`) from
  commit `859cd60`. Packaged acceptance captured idle, running, multiple-skill,
  stopped/review, client dialog, diagnostics, stale, disconnected, narrow
  (960×760), wide (1440×1000) and normal-production states; archive contains all
  24 OSRS skill PNGs and matching plugin JARs; normal mode showed no preview
  fixture data.
- Post-acceptance polish (`42e0a1c`): removed the `OA` brand tile from the
  activity rail and modestly enlarged the top command deck (16pt wordmark,
  24pt elapsed timer, 14pt Active/Antiban values, 11pt Start/Stop and larger
  padding) while retaining the 960px layout; rebuilt and re-captured the
  packaged exe.
- Break countdown (`859cd60`): replaced the active-time utilization strip with
  a 30px **Time until break** bar fed by the actual `LongBreakScheduler`
  timestamp via a thread-safe runtime callback; added `On break`, `Off`,
  `Not scheduled`, idle and scheduled/due states plus preview fixture countdown
  values and tests. Rebuilt and re-captured the packaged exe.
- Validation: Ruff format/lint clean; targeted GUI/dashboard/settings/
  telemetry/runtime suite 149 passed after the break-countdown change. Full
  suite 519 passed, 2 failed, 1 skipped: the pre-existing questing lookahead
  `MemoryError` baseline defect and one transient log-rotation concurrency test
  that passed on isolated rerun (`1 passed`). Details are in
  [`ux-006-release-acceptance.md`](ux-006-release-acceptance.md).
- Release record, screenshots, limitations, plugin hashes and rollback steps:
  [`ux-006-release-acceptance.md`](ux-006-release-acceptance.md) and
  [`ux-006/`](ux-006/). No push or merge performed.
