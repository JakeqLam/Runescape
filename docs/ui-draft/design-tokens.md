# OSRS Agent — design tokens

Canonical values live in `opencvbot/dashboard.py` (`THEME`, `SPACING`,
`UI_FONT`, `MONO_FONT`, `RADIUS_PX`). `opencvbot/gui.py` maps friendly aliases
(`BG`, `PANEL`, `ACCENT`, …) to those tokens; widget code should not introduce
new colour literals.

## Colour — dark graphite semantic system

| Token | Value | Semantic use |
|---|---|---|
| `window` | `#15171a` | Application background |
| `surface` | `#202328` | Cards, header/footer, side configuration surfaces |
| `surface_alt` | `#1c1f23` | Log/diagnostics well, inset surfaces |
| `raised` | `#272a30` | Collapsible headers, footer controls, raised strips |
| `input` | `#30343a` | Entry/combobox/input fields |
| `input_hover` | `#3a3f47` | Hover/active field and row selection |
| `selection` | `#3a2f1c` | Amber-tinted selection surface support |
| `border` | `#383c43` | Subtle 1 px separators and card edges |
| `border_strong` | `#484d55` | Focus/control borders, info button outline |
| `text` | `#e2e4e7` | Primary text |
| `muted` | `#a1a6af` | Secondary information, timestamps, labels |
| `disabled` | `#7a8089` | Disabled button/control text |
| `accent` | `#eda54d` | Primary accent, selected tabs, activity identity, waiting/recoverable warnings, Start action |
| `accent_hover` | `#f3b76a` | Primary accent hover |
| `accent_surface` | `#33291b` | Monitor/selection/preview banner surface |
| `success` | `#83ca91` | Healthy state, verified progress, successful outcomes, XP gained, progress bars |
| `success_surface` | `#1f3327` | Review/completed badge surface |
| `warning` | `#eda54d` | Stale telemetry, recoverable warnings, waiting |
| `warning_surface` | `#33291b` | Warning/preview banner support |
| `error` | `#e58282` | Errors, failed actions, stalled execution, disconnected client, destructive Stop text |
| `error_hover` | `#f09a9a` | Destructive hover |
| `error_surface` | `#3a2326` | Stop/destructive surface |
| `info` | `#7da9dc` | Informational events (log INFO), observations, diagnostics group headers, Configure badge |
| `info_surface` | `#1f2d3d` | Informational badge surface |
| `objective` | `#b5a0df` | Quest/objective progression (reserved shared token; not shown in the universal activity dashboard until objective telemetry exists) |
| `objective_surface` | `#2b2440` | Objective component support |
| `debug` | `#a1a6af` | DEBUG log rows (secondary/muted) |
| `inactive` | `#a1a6af` | Inactive time/secondary state text |
| `inactive_surface` | `#292c31` | Utilization/XP bar track for inactive/unfilled space |
| `unavailable` | `#a1a6af` | Unavailable/unmeasured data |
| `start` / `start_hover` | `#eda54d` / `#f3b76a` | Primary Start action fill (dark window text) |
| `stop` / `stop_hover` | `#3a2326` / `#4a2c30` | Destructive Stop surface with red text |

### Tone → colour mapping

`TONE_COLORS` maps semantic tones centrally in `gui.py`:
`success → success`, `warning → warning`, `error → error`, `info → info`,
`objective → objective`, `accent → accent`, `muted → muted`, `normal → text`.

### Non-colour state indicators

Colour is never the only signal:

- Health labels always include a state word and glyph (`● Healthy`, `▲ Stalled`,
  `✕ Disconnected`, `◌ Stale`, `— Unavailable`, `○ Idle`, `■ Stopped`,
  `✓ Completed`).
- Log severity is a text column (`INFO`, `DEBUG`, `WARN`, `ERROR`) as well as
  colour.
- Lifecycle, feedback, verification status and reason strings are plain text.
- A fresh heartbeat is never labelled healthy when progress is stalled or the
  client/feed is stale/disconnected/unavailable.

## Typography

| Token | Value | Use |
|---|---|---|
| `UI_FONT` | `Segoe UI` | Labels, headings, controls, help text |
| `MONO_FONT` | `Consolas` | Timers and tabular digits |

Type scale (Tk points, approximating the brief's px scale at 96 DPI):

- Total elapsed: `Consolas 20 bold`
- Active / inactive: `Consolas 15 bold`
- Section/card title: `Segoe UI 11–12 bold`
- Activity identity: `Segoe UI 11 bold` + `8` tagline
- State field labels: `Segoe UI 8 bold`; values `Segoe UI 10 bold`
- Skill name: `Segoe UI 12 bold`; level/progress helper `8`
- Stat values: `Segoe UI 12–13 bold`; titles `8`
- Log/diagnostics body: `Segoe UI 9`; log table `8–9`
- Preview/help metadata: `8–9`

## Spacing, radius, borders

- `SPACING`: `xs=4`, `sm=8`, `md=12`, `lg=16`, `xl=24` px.
- `RADIUS_PX = 5` documented target; Tk uses flat 1 px `highlightthickness`
  frames instead of native rounded corners.
- Cards use one subtle border (`border`); avoid nested decorative borders.
- Primary padding: cards 8–16 px; compact card headers 8–10 px; workspace
  expands to show as many log rows as available.
- No decorative gradients; flat fills only.

## Interaction tokens

- Focus: accent `#eda54d` (`highlightcolor` on entries/buttons/info controls).
- Hover: `input_hover`, `accent_hover`, `error_hover`; info buttons change
  foreground to accent.
- Contextual `i` buttons: keyboard focusable (`Tab`), activate with `Return`
  or `Space`, dismiss help with `Escape`; help opens a transient dialog.
- Activity selector: amber label/selection, collapsed/disabled during a live
  session; collapsed configuration summaries preserve current values.
- Motion: only timing values/state updates; no decorative animations or
  gradients.

## Scaling and narrow layouts

- Fonts use Tk points and the application calls `enable_dpi_awareness()` for
  per-monitor DPI.
- Below 1020 px canvas width the configuration column reflows below the main
  column (`grid` row 1, column 0) instead of shrinking the log/timer workspace.
- Canvas auto-height (`_sync_canvas_height`) fills the viewport when content is
  shorter and scrolls when configuration or content exceeds it.
