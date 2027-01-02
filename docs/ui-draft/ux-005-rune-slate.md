# UX-005 — Rune slate production implementation

> **UX-006 final acceptance:** the compact vertical OSRS activity rail was added
> to the production Tkinter shell and the packaged exe was rebuilt. See
> [`ux-006-release-acceptance.md`](ux-006-release-acceptance.md) for the final
> validated release record and packaged screenshots.

Implemented the Rune slate direction in the real Tkinter dashboard. The HTML
review prototypes under [`ux-004/`](ux-004/README.md) remain historical
prototype references; they are not a second application.

## Requested changes

| Request | Implementation |
|---|---|
| Move the bottom action bar to the top | Removed the footer. **Start** / **Stop**, lifecycle state, F12 hint and timer now live in the fixed top command deck. |
| Move client and connection to the top bar; configure PID in a dropdown/modal | The top bar has a clickable connection status (`● Connected · PID … · Target Lens active/stale ▾`). It opens a **RuneLite client & connection** dialog with the visible window picker, **Refresh**, **Bind PID** (validated numeric PID), **Log in to game**, and asset status. |
| Put the timer at the very top | **Total elapsed** is the first metric after the wordmark in the top row; **Active** and **Antiban** sit beside it with the utilization strip below the deck. |
| Put all setups at the top | **Session setup** is the first section in the page body. **Activity configuration** and **Antiban & timing** sit side-by-side above session state, skill/progress evidence and the workspace, and stack below 1080 px. Client setup is accessible from both the top bar and the setup band's client button. |
| Use the actual UX | All production controls, validation, telemetry, logs, diagnostics, recording, PlayerSense, status locks and preview fixture behavior are preserved; only presentation and layout changed. |
| Retire/deprecate Legacy V1 | Deleted `opencvbot/gui_legacy.py`, `opencvbot/ui_mode.py`, the interface selector/switcher and V1 tests. Persisted `interface` keys are ignored and dropped on the next save; shared run/options/client settings still load. `--interface` exits with a retirement message. |

## What stayed intact

- Semantic graphite palette and status tokens from `dashboard.py` (`#eda54d`
  amber accent/warning, `#83ca91` success, `#e58282` error, `#7da9dc` info,
  `#b5a0df` objective) and text + glyph status cues.
- Original bundled OSRS skill sprites (24 icons) and the exact OSRS XP table.
- Observed-not-causal session XP attribution, stale/unavailable states, frozen
  review observations, and no fabricated loot/GP metrics.
- Configure -> Monitor -> Review flow, verified progress freshness, runtime
  health separations, structured logs, redacted diagnostics export, and
  no fabricated Pause action.
- Existing settings, legacy break range migration, client binding, route
  recorder, PlayerSense and all bot behavior.
- Single-instance behavior: no interface restart loop.

## Visual checks

Captured from the real Tkinter window with preview fixtures (synthetic data,
live controls locked):

- [Idle / Configure, 1280×900](ux-005/rune-slate-idle.png)
- [Combat monitoring, 1280×900](ux-005/rune-slate-monitoring.png)
- [Narrow idle, 960×760](ux-005/rune-slate-narrow-960.png)
- [RuneLite client dialog](ux-005/rune-slate-client-dialog.png)

At narrow widths the setup groups stack into one column while the top command
deck stays fixed.

## Cleanup and validation

- Removed retired Legacy V1 modules `opencvbot/gui_legacy.py` and
  `opencvbot/ui_mode.py`; no runtime dependency was removed because the only
  runtime libraries (`opencv-python`, `numpy`) are still used.
- Added `opencvbot/tests/test_gui_shell.py` covering legacy-settings migration,
  retired CLI flag, top-pinned timer/actions/setup, manual PID binding
  validation, client dialog preview lock and top-bar status updates.
- Updated `opencvbot/tests/test_gui.py` for the new shell.
- Formatting and lint: `uv run --locked ruff format opencvbot` and
  `uv run --locked ruff check opencvbot --no-cache --output-format concise`.
- GUI tests: `uv run --locked pytest -q opencvbot/tests/test_gui.py
  opencvbot/tests/test_gui_shell.py` (13 passed, 2 live-window tests skipped).
- Full suite: 519 passed, 1 unrelated pre-existing questing engine lookahead
  failure (`test_engine_lookahead_ignores_ephemeral_branch_inside_or_predicate`
  hit a `MemoryError` after repeatedly checking an unverifiable condition).
- CLI check: `uv run --locked python -m opencvbot.gui --interface legacy` exits
  with `--interface was retired: OSRS Agent now has one Rune slate UI.`
- Packaging attempt: `opencvbot/build_exe.ps1` reached the final PyInstaller
  EXE stage successfully, but the existing `dist/OSRS OpenCV Bot.exe` is locked
  by running processes 42332 and 37556, so it could not be replaced. The plugin
  rebuild also reported `javac not found` and kept the existing bundled jar.
  Close the running app instances and rerun the build script to replace the exe.
