# UX-006 — Rune Slate final acceptance and release candidate

**Status:** Release candidate packaged and ready for developer review. No
release gate remains open; one pre-existing, unrelated questing test defect is
documented below. Nothing was pushed or merged.

## Final architecture and design decisions

- **Single interface:** `opencvbot/gui.py` (`BotApp`) is the only production
  Tkinter UI. It inherits `RuntimeControllerMixin` for session lifecycle,
  client binding, settings, recorder, login and timers. Legacy V1
  (`gui_legacy.py`, `ui_mode.py`, interface switching and `--interface`) is
  retired. `--interface` exits with a retirement message.
- **Fixed top command deck:** `Total elapsed` is the primary timer at the top,
  with `Active`, `Antiban` and a 30px **Time until break** bar below the rows.
  The bar shows the actual countdown to the bot's scheduled long break
  (reported from `LongBreakScheduler`), switches to `On break` with remaining
  time during a break, and shows `—`/`Off`/`Not scheduled` when unavailable.
  Lifecycle state, **Start** / **Stop**, activity selector, phase badge and the
  RuneLite connection control are in the same top deck. There is no footer
  action bar.
- **Production activity rail:** a compact vertical rail (`activity_rail`) sits
  left of the scrollable workspace below the top deck. It contains one uniform
  54×52 labelled tile for each of the five activities, using bundled OSRS
  sprites: Combat (`attack.png`), Woodcutting (`woodcutting.png`), Fishing
  (`fishing.png`), Travel (`agility.png`); Questing uses a uniform transparent
  placeholder with a `Quest` label. All sprites are padded to a uniform 25×25
  canvas. Selecting a tile updates the top selector and activity form; rail
  and selector lock together during active sessions and preview fixtures.
- **Post-acceptance polish (`42e0a1c`):** the rail's `OA` brand tile was
  removed, and the top command deck was enlarged modestly (16pt wordmark,
  24pt elapsed timer, 14pt Active/Antiban values, 11pt Start/Stop and larger
  padding) while still fitting the 960 px layout.
- **Break countdown (`859cd60`):** replaced the active-time utilization strip
  with the taller **Time until break** bar and wired the bot's actual random
  `LongBreakScheduler` timestamp/interval through a thread-safe runtime
  callback. Added preview-fixture countdown values and regression tests for
  scheduled, due, active-break, disabled and idle states.
- **Top setup band:** `Activity configuration` and `Antiban & timing` are
  collapsible groups side-by-side at the top of the body (stacked below
  1080 px), above session state, activity evidence and the workspace. All
  existing bot options, route recorder/refresh, antiban settings and
  PlayerSense remain intact.
- **RuneLite client dialog:** launched from the top connection button or the
  setup-band client button. Provides visible-window selection, Refresh,
  validated manual PID binding, Login and asset status; preview fixtures lock
  live controls. Connection/PID is persisted in `gui_settings.json`.
- **Telemetry and workspace:** session state (lifecycle, phase, operation,
  lifecycle state age, runtime health/reason), original OSRS skill sprites,
  multi-skill XP progress, stale/unavailable/disconnected states, conditional
  Review band, Activity log and Diagnostics are preserved from the existing
  adapter. No fabricated Pause, loot/GP, prices or performance metrics were
  added.
- **Design review:** UI/UX Pro Max, Impeccable and Frontend Design were applied
  for the final targeted review. Meaningful fixes were limited to usability:
  adding the production activity rail missing from source, padding variable
  sprite sizes to uniform 25×25 tiles, equalizing all rail tile heights, and
  raising rail labels from 7pt to 8pt. No further redesign was performed.
- **Reusable design knowledge:** approved conventions are recorded in
  [`.opencode/skills/rune-slate/SKILL.md`](../../.opencode/skills/rune-slate/SKILL.md).

## Release artifacts

- Executable: `dist/OSRS OpenCV Bot.exe`
- Size: **71,703,537 bytes (68.4 MiB)**
- SHA-256: `F67A945B04287281BBB9DF53264C7B888FCCBA0BD92F9CB7CB7F2C278D50EE98`
- Source revision used for packaging:
  `859cd606d6053579a42c1af7fff8283199af22fd` (`feat(ui): show scheduled break
  countdown in top bar`; includes production commit `8b474b1`, post-polish
  `42e0a1c` and earlier release/skill commits)
- Built with the established `opencvbot/build_exe.ps1` workflow and PyInstaller
  6.22.3 after the break-countdown change. No tracked source file changed after
  packaging; only this release documentation was added afterwards.

### Target Lens / plugin compatibility

- Source and bundled JAR last changed together at commit `c01d31d`
  (`initial questing changes`); no Java source or bundled JAR is modified in
  this working tree.
- Bundled `opencvbot/assets/target-lens.jar`: **45,097 bytes**, SHA-256
  `997B92852840D7DB8AF128A1ABE851841683A55219449A8A1361A59227E48836`.
- Bundled `opencvbot/assets/target-lens-agent.jar`: **1,590 bytes**, SHA-256
  `59BA552E5EFDDD3383B63A27A553F3D8EF2EFA4A99A7CC34679FE8094C55C232`.
- Both hashes inside the packaged exe archive match the repository assets.
- JDK investigation: `javac` is not on PATH or in the build script's standard
  lookup paths, so the build script prints its existing warning and retains the
  bundled JAR. A compatible **Eclipse Temurin 11.0.33.1** JDK was found at
  `%LOCALAPPDATA%\Temp\opencode\jdk11\jdk-11.0.33.1+1`; compiling the current
  `runelite_plugin/src/main/java` with that JDK produced **15/15 identical
  class hashes** versus `target-lens.jar`. The JAR manifest also records
  `Created-By: 11.0.33.1 (Eclipse Adoptium)`, and class inspection confirms
  `skills`, `tabs`, `inventory_bounds`, `quest_npcs`, `quest_objects` and
  `widgets` exports. No Target Lens rebuild was required and no toolchain
  dependency was added. If Java source changes later, set
  `TARGET_LENS_JDK` to that JDK home before running `runelite_plugin/build.ps1`.

## Packaged application acceptance

The freshly built executable was launched for every state below and captured
with `WindowCapture` (DPI-aware, packaged process verified by its window title
and process identity). Preview fixtures are explicitly synthetic; no live
gameplay actions were initiated.

| Required state | Capture |
|---|---|
| Idle / Configure | [packaged-idle.png](ux-006/packaged-idle.png) |
| Running preview fixture | [packaged-running.png](ux-006/packaged-running.png) |
| Multiple-skill progression | [packaged-multiple-skills.png](ux-006/packaged-multiple-skills.png) |
| Stopped / Review (full review band) | [packaged-stopped.png](ux-006/packaged-stopped.png) |
| Client configuration dialog | [packaged-client-dialog.png](ux-006/packaged-client-dialog.png) |
| Diagnostics | [packaged-diagnostics.png](ux-006/packaged-diagnostics.png) |
| Stale telemetry | [packaged-stale.png](ux-006/packaged-stale.png) |
| Disconnected | [packaged-disconnected.png](ux-006/packaged-disconnected.png) |
| Narrow layout (960×760 client) | [packaged-narrow-960.png](ux-006/packaged-narrow-960.png) |
| Wide layout (1440×1000 client) | [packaged-wide-1440.png](ux-006/packaged-wide-1440.png) |
| Normal production launch (no preview) | [packaged-production-idle.png](ux-006/packaged-production-idle.png) |

Acceptance observations:

- All captures show the Rune Slate top deck, production activity rail and the
  30px **Time until break** bar. Running preview captures show the synthetic
  00:18:47 countdown; idle/production captures show `Time until break —`.
- Normal production launch showed title `OSRS Agent — OSRS OpenCV Bot`, no
  `PREVIEW FIXTURE` banner, and real read-only RuneLite connection
  (`PID 19356 · 796×503 · feed stale`). The amber preview-banner pixel fraction
  was `0.024` (text only) versus `0.842` in the preview screenshot; no synthetic
  preview telemetry appeared in normal mode.
- The packaged client dialog was captured from normal production mode with the
  real visible RuneLite window (`PID 19356`) and an editable/current PID field.
- Packaged exe archive inspection confirmed **all 24 OSRS skill PNGs plus
  `ATTRIBUTION.md`**, both Target Lens JARs and the expected assets; skill
  entries were 25 total (24 PNG + attribution).
- The window resize/rail/top-deck layout was checked at 960×760 and 1440×1000.
- Source exe smoke input was limited to opening the client dialog and
  switching the Diagnostics tab; no gameplay input was sent.

## Validation results

Commands run from the repository root:

```powershell
uv run --locked ruff format --check opencvbot
uv run --locked ruff check opencvbot --no-cache --output-format concise
git diff --check
uv run --locked pytest -q opencvbot/tests/test_gui.py opencvbot/tests/test_gui_shell.py opencvbot/tests/test_gui_settings.py opencvbot/tests/test_dashboard.py opencvbot/tests/test_plugin_feed.py opencvbot/tests/test_observability.py opencvbot/tests/test_antiban.py
uv run --locked pytest -q opencvbot/tests
```

Results:

- Ruff format check: **94 files already formatted**.
- Ruff lint: **all checks passed**.
- `git diff --check`: clean.
- Targeted GUI/dashboard/settings/telemetry/timer/runtime suite: **149 passed**
  after the break-countdown change (GUI, settings, dashboard, plugin feed,
  observability, antiban, bots, lens, fishing, woodcutting). The earlier
  post-polish broad run was **82 passed, 2 skipped** (intermittent Tk/Tcl
  startup skips in `test_gui.py`).
- Full suite after the break-countdown change: **519 passed, 2 failed, 1
  skipped** in 81.79s.
  - `test_engine_lookahead_ignores_ephemeral_branch_inside_or_predicate` is the
    pre-existing baseline quest failure documented below.
  - `test_multiple_worker_processes_single_legacy_owner_and_safe_log_rotation`
    failed transiently because the redacted log shard rotated during the
    concurrent-inspection window; its isolated rerun passed (`1 passed in
    0.68s`). It is an existing concurrency/log-rotation test flake unrelated to
    the UI change.
- **Baseline quest failure (not this release):**
  `test_engine_lookahead_ignores_ephemeral_branch_inside_or_predicate` fails
  with `MemoryError` at `FakeEnv.check` after `QuestEngine._await_completion`
  repeatedly checks composite verify `item:x|not_dialogue` returning `None`.
  `FakeEnv.sleep` never advances the real-time deadline, so the test appends
  checks for the 15s timeout until memory is exhausted. Last commits for the
  test and `opencvbot/questing/engine.py` are `c01d31d` (2027-01-01) and
  `git diff aeaab48..HEAD -- opencvbot/questing opencvbot/tests/test_questing.py`
  is empty; no quest code was modified for this release.

## Legacy migration and dependency cleanup

- Persisted settings with `"interface": "legacy"` load in the sole Rune Slate
  app; `run`, `options`, `client` and other keys are preserved. The obsolete
  `interface` key is omitted on the next save.
- Legacy single-value break settings continue to expand to their existing
  min/max ranges.
- Removed only confirmed obsolete components: `opencvbot/gui_legacy.py`,
  `opencvbot/ui_mode.py`, `opencvbot/tests/test_ui_modes.py`, interface
  selector/restart logic and stale packaging references (no references remained
  in the spec). Added `opencvbot/tests/test_gui_shell.py` for the new shell,
  migration, PID binding and rail lock behavior.
- Runtime dependencies remain exactly `opencv-python` and `numpy`; both remain
  required. Dev dependencies remain `pytest` and `ruff`. No unused library
  removal was applicable beyond the retired Python modules; no lockfile or
  environment changes were made.
- No gameplay runtime, bot, Target Lens source, activity definitions or quest
  behavior was changed.

## Known limitations and baseline notes

- Product limitations remain intentional: no economy/loot/GP telemetry, no
  FPS/CPU/RSS measurement, no Pause action, no standalone History tab,
  synthetic preview fixtures locked to read-only, and Questing's rail tile uses
  a text fallback because no bundled OSRS quest sprite exists (Travel uses the
  bundled Agility sprite). Questing does not run a `LongBreakScheduler`, so its
  bar shows `Not scheduled` when long breaks are configured; preview fixture
  countdowns are explicitly synthetic/static.
- `javac` is not configured on PATH/standard build-script paths; the verified
  bundled JAR is retained. Set `TARGET_LENS_JDK` if Java source changes.
- The unrelated quest lookahead test defect above remains in the baseline.
- Intermittent Tk/Tcl startup skips in GUI tests are environmental; rerun those
  tests or use the packaged smoke acceptance as supplemental evidence.
- No remote push or merge was performed.

## Rollback instructions

The source changes are local commits:

1. `8b474b1` — `feat(ui): implement Rune Slate dashboard and retire Legacy V1`
2. `0b187cd` — `docs(ux): add Rune Slate design skills, prototypes and conventions`
3. `0c36372` — `docs(release): record UX-006 Rune Slate release acceptance`
4. `42e0a1c` — `feat(ui): remove rail brand mark and enlarge command deck`
5. `da52c80` — `docs(release): refresh UX-006 acceptance after top bar polish`
6. `859cd60` — `feat(ui): show scheduled break countdown in top bar`
7. The final documentation-refresh commit containing this updated file (see
   `git log -1`).

To roll back source, revert in reverse order, for example:

```powershell
git revert --no-edit <final-docs-refresh-commit>
git revert --no-edit 859cd60
git revert --no-edit da52c80
git revert --no-edit 42e0a1c
git revert --no-edit 0c36372
git revert --no-edit 0b187cd
git revert --no-edit 8b474b1
```

Then rebuild `dist/OSRS OpenCV Bot.exe` from the restored source with
`powershell -ExecutionPolicy Bypass -File opencvbot\build_exe.ps1`. The exe is
a build artifact and is not tracked; no previous binary backup was retained.
No user data, logs, `opencvbot_data/`, or unrelated working-tree files were
modified or deleted by this release pass.
