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
