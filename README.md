# RuneScape Computer Vision

Python/OpenCV Old School RuneScape automation suite plus the local **Target Lens**
RuneLite plugin. The suite contains a Tkinter control panel, four selectable bots
(combat, woodcutting, fishing, travel), humanised mouse/keyboard input, and a JSON feed from
Target Lens for reliable screen-space target detection.

> **Archived folder:** `POC/` (the old "Vision Studio" FastAPI/React lab) is no
> longer used or maintained. Do not run, extend, or rely on anything under `POC/`.
> The active application is `opencvbot/` (with the Target Lens plugin in
> `runelite_plugin/`).

## Requirements

- Windows (live window capture, input and RuneLite integration are Windows-only).
- Python `3.12.16`, managed with [uv](https://docs.astral.sh/uv/).
- For the Java plugin: JDK 11+ (`TARGET_LENS_JDK`, `JAVA_HOME`,
  `%LOCALAPPDATA%\TargetLensTools\jdk11`, or `PATH`).
- RuneLite installed and started at least once so `%USERPROFILE%\.runelite\repository2`
  and `%LOCALAPPDATA%\RuneLite\settings.json` exist.

## Quick start

```powershell
# First-time setup (installs Python 3.12.16 via uv, syncs locked deps)
powershell -ExecutionPolicy Bypass -File .\setup.ps1

# Control panel from source
uv run --locked python -m opencvbot.gui

# Prebuilt one-file Windows GUI (no Python needed)
dist\OSRS OpenCV Bot.exe

# Combat from the CLI (F12 / Ctrl+C stops)
uv run --locked python -m opencvbot.tools.run_bot --monster goblin
uv run --locked python -m opencvbot.tools.run_bot --background --monster goblin

# Tests, lint and formatting
uv run --locked pytest -q opencvbot/tests
uv run --locked ruff check opencvbot --no-cache
uv run --locked ruff format opencvbot

# Rebuild the bundled Target Lens plugin
powershell -ExecutionPolicy Bypass -File runelite_plugin\build.ps1 -Install

# Rebuild the one-file exe (close the running exe first)
powershell -ExecutionPolicy Bypass -File opencvbot\build_exe.ps1
```

Opening the control panel/exe installs the bundled Target Lens plugin and its
launcher agent and configures RuneLite's launcher settings, but **never starts
RuneLite itself**. Start RuneLite from the Jagex Launcher after opening the panel.
When a plugin jar changes, restart RuneLite once so the new jar loads.

## Repository map

```text
.
├── AGENTS.md                  # Instructions and invariants for coding agents
├── setup.ps1                  # uv + Python 3.12.16 + locked dependency setup
├── pyproject.toml / uv.lock   # Runtime deps: opencv-python, numpy; dev: pytest, ruff
├── opencvbot/                 # Python package: GUI, bots, vision, input, storage
│   ├── bots/                  # BotSpec registry + combat/woodcutting/fishing/travel runners
│   ├── tools/                 # Capture, preview, CLI and GUI entry points
│   ├── assets/                # Hover words, templates, loot DB, web graph, icon, bundled jars
│   └── tests/                 # Pytest unit/integration tests + live fixtures
└── runelite_plugin/           # Target Lens (Java 11) + Jagex Launcher agent
    ├── src/main/java/targetlens/
    ├── src/agent/java/targetlens/
    ├── build.ps1              # Compile + bundle + optional sideload install
    └── run_dev.ps1            # Optional manual developer-mode launcher
```

Detailed documentation:

- [`opencvbot/README.md`](opencvbot/README.md) — architecture, bots, vision,
  humanisation, settings, assets/tools and limitations.
- [`runelite_plugin/README.md`](runelite_plugin/README.md) — Target Lens JSON
  schema, reachability, overlay, Jagex Launcher setup and build/install.
- [`experiments/README.md`](experiments/README.md) — offline QH quest reasoning
  harness, Cook's Assistant semantic benchmark and knowledge registry.
- [`tutorialisland/README.md`](tutorialisland/README.md) — TI-001 standalone Tutorial Island Agent Lab, isolated data paths, benchmark and build instructions.
- [`docs/research/ti-001-quest-helper-discovery.md`](docs/research/ti-001-quest-helper-discovery.md)
  — TI-001 Quest Helper/RuneLite integration discovery and capability gaps.
- [`docs/research/qh-001-waspquests-architecture.md`](docs/research/qh-001-waspquests-architecture.md)
  — QH-001 WaspQuests architectural study.
- [`docs/research/qh-002-grounding-audit.md`](docs/research/qh-002-grounding-audit.md)
  — QH-002 semantic grounding audit, real-screenshot measurements and capture gap.
- [`AGENTS.md`](AGENTS.md) — concise working agreement and extension guide for
  coding agents.

Generated folders (`outputs/`, `build/`, `dist/`, `opencvbot_data/`, `tutorial_island_data/` and caches)
are not source; user settings/macros/player profiles live in
`%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data` for the frozen exe (stable
across rebuilds; legacy `dist\opencvbot_data` is migrated) and repo-root
`opencvbot_data/` when running from source, and should not be committed.

## Adding new content

The project is deliberately split so most additions are local and testable.

1. **New bot type**
   - Create `opencvbot/bots/<name>.py` with a `BotSpec` (`id`, `name`, `tagline`,
     `description`, `options=(OptionField(...),...)`, `runner=run`).
   - `run(options, ctx: BotRunContext)` gets the window, input mode, RNG, tuned
     `AntibanPolicy`, break timings, probe limits and logging callback.
   - Register `SPEC` in `opencvbot/bots/__init__.py`; the GUI builds its page
     from the spec automatically and persists option values.
   - Add tests under `opencvbot/tests/` and update the bot/docs tables.
2. **New monster hover word, tree word or template**
   - Capture hover words with `python -m opencvbot.tools.capture_hover`;
     files live in `opencvbot/assets/hover/` as `<label>.png` (+ optional mask,
     `@variant` allowed).
   - Add sprite templates as `<label>_<variant>.png` in
     `opencvbot/assets/templates/`; the label is the prefix before `_`.
   - Rebuild the exe so bundled assets are updated.
3. **New Target Lens field / routing feature**
   - Update Java under `runelite_plugin/src/main/java/targetlens/` (and agent
     only if launcher/classloading changes).
   - Parse/validate the JSON field in `opencvbot/plugin_feed.py`, consume it in
     the relevant bot/helper, and add parser/bot tests.
   - Run `runelite_plugin\build.ps1 -Install`, restart RuneLite, and rebuild
     the exe so `opencvbot/assets/target-lens.jar` is bundled.
4. **New loot table**
   - Run `python -m opencvbot.tools.update_loot_db --monster "<Wiki page>"`
     or edit `opencvbot/assets/loot_tables.json` in the existing schema.
5. **New recorded route / bank macro**
   - Record in the GUI (real mouse) and replay from the Travel or Woodcutting
     pages; saved in `opencvbot_data/macros.json`.

### Validation checklist

Before finishing a change run:

```powershell
uv run --locked ruff format opencvbot
uv run --locked ruff check opencvbot --no-cache
uv run --locked pytest -q opencvbot/tests
powershell -ExecutionPolicy Bypass -File runelite_plugin\build.ps1 -Install  # only if plugin changed
powershell -ExecutionPolicy Bypass -File opencvbot\build_exe.ps1           # after Python/assets/plugin changes
```

Live-window tests skip when RuneLite is closed or minimised; run them with the
client open when touching window capture, clicks or hover detection.

- [`docs/research/ti-003-shared-session.md`](docs/research/ti-003-shared-session.md)
- [`docs/research/ti-004-continuous-curriculum.md`](docs/research/ti-004-continuous-curriculum.md)
- [`docs/research/ti-005-real-session-evidence.md`](docs/research/ti-005-real-session-evidence.md)
