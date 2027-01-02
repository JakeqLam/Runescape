# UX-003 - Legacy V1 interface compatibility

> **Superseded by UX-005:** Legacy V1 is retired and its code/selector were
> removed. See [`ux-005-rune-slate.md`](ux-005-rune-slate.md). This page records
> the historical compatibility design only.

Branch: `draft/session-dashboard` (local only; not pushed/merged)
Preserved modern milestone: `d2f4b45`
Legacy source revision: `0cbce28` (parent of UI modernization commit `7d090b6`)

## Outcome

- **Modern V2** remains the active-development single-session dashboard and
  the default for new installations.
- **Legacy V1** restores the original bot-picker + Bot/Antiban tab pages from
  `0cbce28`, with its original layout, options, help text, validation, client
  binding, login, recorder and PlayerSense dialogs preserved.
- Both interfaces share one runtime/controller layer and one session
  controller at a time.

## Architecture

```text
opencvbot/ui_mode.py       interface constants, validation, gui_settings
                           persistence, CLI --interface parsing
opencvbot/gui_runtime.py   RuntimeControllerMixin: shared state/session,
                           start/stop/login/worker, client binding, settings,
                           timer, recorder polling/finish, telemetry,
                           interface switch/restart helper
opencvbot/gui.py           Modern V2 layout/dashboard/render/logs/diagnostics/
                           preview + entrypoint launch/restart loop
opencvbot/gui_legacy.py    Legacy V1 original layout/dialogs/style, inherits
                           RuntimeControllerMixin (no modern dashboard code)
```

No separate legacy backend exists:

- Both `BotApp` (Modern) and `LegacyBotApp` inherit the same
  `RuntimeControllerMixin`.
- Shared methods are resolved directly from the mixin (tested by identity):
  `_init_runtime_state`, `_on_start`, `_on_stop`, `_on_login`,
  `_on_login_done`, `_worker_main`, `_on_worker_done`, `_on_bot_progress`,
  `_save_settings`, client binding/selection, `_refresh_clients`, heartbeat
  timer/metrics, `_poll_queue`, recorder finish/cancel, `_on_close`, and
  interface switching.
- Each interface supplies only its layout, styling, `_append_log` view,
  timer tick rendering, PlayerSense/route dialogs and optional modern
  dashboard views.
- `create_interface_app(root, mode)` creates exactly one app/controller; the
  entrypoint destroys/closes the previous app (including `Telemetry.close`,
  stopping its heartbeat thread) before creating the next on switch.
- No duplicate runtime initialization, event subscriptions or background
  workers are created by switching.

## Modes, switching and persistence

- Preference key: `gui_settings.json["interface"]` = `"modern"` |
  `"legacy"` via existing `storage.load_gui_settings` / `save_gui_settings`.
- Missing/invalid value defaults to `modern` (Modern V2).
- Discoverable **Interface** selector appears:
  - Modern V2: top header.
  - Legacy V1: main screen header and each bot-page top row.
- Selecting the other interface:
  - blocked with a message while a bot or login session is active
    (`_session_active` covers worker and login thread);
  - otherwise saves all current settings + preference and performs a
    controlled in-process UI restart (`_on_close` then new Tk/app in
    `main()` loop);
  - switching both directions verified in tests.
- Temporary CLI override:
  - `python -m opencvbot.gui --interface legacy`
  - `python -m opencvbot.gui --interface modern`
  - `--interface=v1|v2|legacy|modern` accepted; does not overwrite persisted
    preference.
  - `--preview <scenario>` remains Modern V2 only; combines with explicit
    `--interface legacy` as a clear error.
- Existing settings (`run`, per-bot `options`, `client`, legacy single break
  ranges) load unchanged in both modes and are written back without dropping
  `interface` or client selection.

## Legacy V1 feature freeze

- Original `0cbce28` layout, widgets, palette, tab structure, option rows/help
  text, validation, recorder dialog and PlayerSense dialog restored.
- No modern dashboard features are present in Legacy V1: no all-skill XP card,
  loot/GP components, modern Diagnostics/Activity log workspace, Session
  Review band, flow badge, collapsible summary dashboard, preview fixtures or
  activity visualization components.
- Legacy receives shared runtime/config fixes through the mixin only.
- `tests/test_ui_modes.py` asserts legacy lacks modern dashboard attributes and
  shared controller methods come from `RuntimeControllerMixin`.

## Validation

- Both interfaces launch from source and packaged exe:
  - `--interface legacy` → original UI window `OSRS OpenCV Bot` with selector.
  - `--preview combat-running` → Modern V2 preview fixture.
- Switching both directions tested; preference persisted and reloaded; old
  telemetry heartbeat closed before new app creation; one app per loop.
- Active-session switch blocked in both modes (worker alive), selector resets,
  no restart/settings overwrite.
- Existing configuration compatibility tested in both directions (run/options/
  client/legacy break ranges preserved).
- Preview fixtures remain Modern V2 and lock interface switching.
- Automated validation:
  - `uv run --locked ruff format opencvbot` — clean
  - `uv run --locked ruff check opencvbot --no-cache --output-format concise`
    — all checks passed
  - `uv run --locked pytest -q opencvbot/tests` — **419 passed**
- Packaged build: `opencvbot/build_exe.ps1` rebuilt
  `dist/OSRS OpenCV Bot.exe` (71,572,423 bytes, 2026-12-30 15:35) and both
  `--interface legacy` and `--preview combat-running` launches were smoke-tested
  from the exe without gameplay actions.

## Files

- `opencvbot/ui_mode.py` (new)
- `opencvbot/gui_runtime.py` (new shared runtime mixin)
- `opencvbot/gui_legacy.py` (new Legacy V1 UI)
- `opencvbot/gui.py` (Modern V2 + dispatcher/restart loop)
- `opencvbot/tests/test_ui_modes.py` (new compatibility regression suite)
- `opencvbot/README.md`, `docs/ui-draft/legacy-v1-main.png`,
  `docs/ui-draft/legacy-compatibility-ux-003.md`

Next: OBS-001 read-only skill telemetry integration was implemented in a
separate commit, with presentation exclusively in Modern V2 (Legacy V1 remains
feature-frozen and has no skill card or feed skill observations).
