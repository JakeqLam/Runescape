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
