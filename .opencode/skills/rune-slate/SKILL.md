---
name: Rune Slate
description: Use for any UI or UX change to the OSRS Agent Tkinter dashboard (Rune Slate). Covers the approved visual hierarchy, activity rail, semantic colors, setup placement, telemetry presentation, accessibility, and acceptance criteria.
---

# Rune Slate — OSRS Agent dashboard UX

Rune Slate is the sole approved production UI direction for the Python/Tkinter
OSRS Agent dashboard. Preserve product truth, telemetry accuracy and native
Tkinter constraints. This is not a web app and has no runtime frontend
framework or new dependency.

## Architecture and invariants

- One single-session `BotApp` in `opencvbot/gui.py`; Legacy V1, interface
  switching and `--interface` are retired. Do not reintroduce a second UI.
- Keep `RuntimeControllerMixin` for session, client, recorder, login, timer and
  settings behavior. Presentation-only changes must not alter bot gameplay.
- Never claim causal XP attribution, fabricate loot/GP, add a Pause action,
  launch RuneLite automatically, or send input from preview mode.
- `Target Lens` remains read-only/informational. Preserve `gui_settings.json`
  run/options/client settings and legacy break-range migration.

## Layout hierarchy

1. **Fixed top command deck** (`_build_top_bar` in `opencvbot/gui.py`):
   - Row 1: `OSRS Agent` wordmark, **Total elapsed** as the primary timer,
     **Active**, **Antiban** (with `i` help), lifecycle state, **Start** and
     **Stop**. `elapsed = active + antiban`; F12 stops a running session.
   - Row 2: activity selector with 25px OSRS sprite fallback, phase badge
     (`CONFIGURE` / `MONITOR` / `REVIEW`), clickable client connection button
     (`● Connected · PID … · feed state ▾`) and F12 hint.
   - Below the rows is a full-width, 30px tall **Time until break** bar. It
     must not show an active-time ratio: the right side shows a live countdown
     to the bot's actual scheduled long break (reported from
     `LongBreakScheduler`), `On break` with remaining time during a break, or
     `Off`/`—`/`Not scheduled` when unavailable. Text stays readable over both
     green fill and dark track; bar fill drains with the countdown.
   - There is no footer action bar. Preview banner sits directly below the deck.
2. **Compact vertical OSRS activity rail** (`_build_activity_rail`):
   - Fixed left of the scrollable workspace under the top deck, ~68 px wide,
     with one uniform 54×52 labelled tile per production activity beneath a
     small top inset (no separate brand tile).
   - Uses bundled original OSRS skill sprites from `opencvbot/assets/skills`
     (Combat=`attack`, Woodcutting=`woodcutting`, Fishing=`fishing`,
     Travel=`agility`); Questing uses the transparent placeholder/text fallback.
   - Selected tile uses `accent_surface` + accent text/border; others use
     `surface_alt` + muted text. Labels stay visible; do not replace with
     icon-only unlabeled controls.
   - Clicking a tile updates the activity selector and reloads that activity's
     options/persistence. Rail and selector lock together during an active
     session or preview fixture.
3. **Top-level Session setup band** (`_build_setup_band`):
   - The first section in the scrollable page, above session state, skill
     evidence and the workspace.
   - `Activity configuration` (left) and `Antiban & timing` (right) are
     collapsible groups side-by-side at >=1080 px and stack below 1080 px.
   - Every existing bot option, route recorder, refresh choices, input mode,
     scheduled/idle breaks, world hopping, camera rotation and PlayerSense
     dialog must remain reachable.
   - The setup header includes the client dialog button. The client modal
     (`_build_client_dialog`) owns visible-window selection, **Refresh**,
     **Bind PID** (numeric validation, must match a visible RuneLite window),
     **Log in to game** and asset status.
4. **Session content**: Session state strip (lifecycle, phase, current
   operation, lifecycle state age, runtime health/reason), activity identity
   and skill card (original sprite, level/progress, XP bar, session XP, XP/hr,
   verified count, extra observed skills), conditional Review band, then the
   tabbed **Activity log** / **Diagnostics** workspace.
5. **Flow**: `Configure -> Monitor -> Review`. During monitoring collapse
   nonessential setup groups to compact summaries; reopen after stop and show
   final review evidence. Preserve independent completion/telemetry states.

## Semantic color and typography

Tokens live in `opencvbot/dashboard.py` (`THEME`, `SPACING`, `UI_FONT`,
`MONO_FONT`); do not introduce widget color literals.

| Token | Value | Use |
|---|---|---|
| window | `#15171a` | Application background |
| surface | `#202328` | Cards and top deck |
| surface_alt | `#1c1f23` | Rail, inset wells, inputs |
| raised | `#272a30` | Group headers, secondary buttons |
| border / border_strong | `#383c43` / `#484d55` | Dividers and control edges |
| text / muted / disabled | `#e2e4e7` / `#a1a6af` / `#7a8089` | Text hierarchy |
| accent / accent_hover | `#eda54d` / `#f3b76a` | Primary Start, activity identity, warning |
| accent_surface / warning_surface | `#33291b` | Selection and warning surfaces |
| success / success_surface | `#83ca91` / `#1f3327` | Healthy, verified, observed XP gain |
| error / error_surface | `#e58282` / `#3a2326` | Errors, stalled, destructive Stop |
| info / info_surface | `#7da9dc` / `#1f2d3d` | Observations, Configure, diagnostics groups |
| objective / objective_surface | `#b5a0df` / `#2b2440` | Reserved quest progression |

- Fonts: `Segoe UI` for labels/headings, `Consolas` for timers/telemetry;
  retain DPI-aware Tk points. Keep labels readable (>=8pt helper, >=9pt body,
  larger values); avoid walls of permanent help text—use `i` dialogs.
- Flat fills, 1px semantic borders, 4/8/12/16/24px rhythm. No decorative
  gradients or web-style blur.
- Color is never the only cue: pair state with words and glyphs (`● Healthy`,
  `▲ Stalled`, `✕ Disconnected`, `◌ Stale`, `— Unavailable`, etc.) and status
  text in logs.

## Telemetry truth and states

- Session XP = current XP minus same-session/same-character baseline; label as
  observed during the app session, not proven causation. Freeze final
  observations for Review; reset on session/character change.
- Missing/stale data shows `—`/`Stale`/`Unavailable` with reason; never coerce
  to zero. Zero gain with valid baseline is a real `0`.
- Runtime health, heartbeat freshness, feed freshness, progress freshness and
  client connection are independent. A fresh heartbeat never hides stalled
  progress or a stale/disconnected feed.
- Activity log preserves all columns, severity/source filters, search, copy,
  JSON export and view-only clear (never delete persisted logs/journals).
- Diagnostics keeps grouped rows, explicit `Unavailable — not measured` for
  FPS/CPU/RSS and secret/account-redacted export.
- Preview fixtures are labelled `PREVIEW FIXTURE`, use synthetic telemetry,
  lock Start/Stop/Login/activity/client binding and never send input.

## Accessibility and keyboard behavior

- Every control is keyboard focusable with visible accent focus; `Return` and
  `Space` activate `i` buttons and rail tiles; `Escape` closes dialogs.
- Dialogs keep close/cancel paths and return focus to the connection control.
- Rail and action buttons remain labelled; target tiles are at least ~52 px
  tall in the desktop layout.
- Keep text contrast on semantic surfaces at WCAG AA or better; do not remove
  focus outlines or rely on hover-only information.
- Narrow windows retain the fixed top deck and rail, stack setup groups and
  remain scrollable; verify no horizontal clipping.

## Acceptance checklist

- Top command deck holds timer first, Start/Stop and connection control; no
  footer remains.
- Production activity rail exists in `BotApp`, uses bundled sprites, switches
  activity and locks with the selector.
- Setup groups are at the top, side-by-side wide/stacked narrow, and preserve
  all options and persistence.
- Client dialog lists windows, refreshes, binds a validated PID, logs in and
  reports connection status; preview locks it.
- Tests cover migration, client binding, timer semantics, multi-skill
  stale/unavailable/final snapshot, logs, diagnostics, responsive layout and
  preview locks. Run `ruff format`, `ruff check`, targeted tests and full
  suite; document baseline failures honestly.
- Validate both source and packaged exe with `--preview` fixtures and capture
  idle, running, multiple-skills, stopped/review, client dialog, diagnostics,
  stale/disconnected, narrow and wide states. Confirm packaged OSRS sprites.
- Do not push or merge without approval.
