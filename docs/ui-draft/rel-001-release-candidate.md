# REL-001 - UI modernization release candidate

Branch: `draft/session-dashboard` (local only; **not pushed or merged**).
Base: `main` @ `0cbce28`.
Preserved OBS-002 acceptance milestone: `02d2c0b`.
REL-001 targeted correction commit: `db595fd`.
Status: **ready for developer review**. No open release-blocking regressions.

## What this is

A presentation-only modernization of the existing Tkinter control panel for the
OSRS OpenCV bots, with a feature-frozen legacy interface and read-only skill
telemetry in Modern V2 only. No new runtime dependency, bot behavior change,
input/gameplay automation, backend refactor, loot/GP feature or new activity
was introduced.

## Release-blocking findings and targeted corrections (`db595fd`)

Two genuine release blockers were found during the complete branch review and
fixed in one small commit; nothing else required a code change:

1. **Sailing icon coverage (24th live observed skill).** The installed RuneLite
   API and live Target Lens export expose 24 skills including `sailing`, but
   the UI had only 23 icons and no `sailing` display entry. Added
   `opencvbot/assets/skills/sailing.png` (OSRS Wiki interface icon, 23x23,
   618 bytes, SHA-1 `c7effe93c0db9f0e913eaa4a45b2433596ae2cda`),
   updated `ATTRIBUTION.md`, added `"sailing": "Sailing"` to
   `SKILL_DISPLAY_NAMES`, and extended the icon coverage test to assert all 24
   observed skills and the Sailing asset. Rebuilt exe archive verified to
   contain `sailing.png`.
2. **Final review XP drift after stop.** Modern V2 previously kept reading
   live feed values while displaying the completed session's Review state; if
   manual gameplay continued after Stop, the "final" session XP could keep
   changing. `BotApp._feed_skill_observations` now freezes the first final
   observation for a session entering `idle` + `stopped|completed|error`
   (including baseline, XP, levels and observation timestamp) and returns that
   frozen snapshot for the rest of the Review state, regardless of later feed
   updates or disappearance. It resets on a new session or character change;
   Legacy V1 is untouched. Regression tests cover freeze, post-stop live XP
   change, missing feed and new-session reset. The Session Review band keeps
   its existing six runtime/verified-work metrics; the Skill card directly
   above it shows the frozen final skill/XP, avoiding duplicate UI.

## Complete branch diff audit

Commits from `main` to this candidate:

- `7d090b6` feat(ui): add single-session OSRS Agent dashboard draft
- `9312e11` refactor(ui): refine design tokens and compact dashboard layout
- `0d40dff` feat(ui): add session review and observable diagnostics details
- `d2f4b45` feat(ui): polish scope-aware dashboard, docs, and validation evidence
- `a797b3d` feat(ui): add legacy V1 and modern V2 interface modes (UX-003)
- `333c714` feat(obs): add read-only skill telemetry to modern dashboard (OBS-001)
- `02d2c0b` docs(obs): add OBS-002 live skill telemetry acceptance evidence
- `db595fd` fix(ui): cover Sailing icon and freeze final review skill observation
- plus this REL-001 documentation/evidence commit

Audit performed:

- `git diff --name-status main...draft/session-dashboard` changes are confined
  to `opencvbot/`, `runelite_plugin/` and `docs/ui-draft/`.
- All 57 method names from base `opencvbot/gui.py` are still present across
  `gui.py`, `gui_runtime.py` and `gui_legacy.py` (no accidental dropped
  runtime/dialog capability).
- Unrelated working-tree changes were reviewed and **excluded** from every
  branch commit and from this candidate: `.gitignore`,
  `docs/research/obs-001*.md`, `experiments/player_observer/`,
  `experiments/tutorial_island/curriculum/tutorial_island_stages_v1.json`,
  `opencvbot/tests/test_player_observer.py`, and `playerobserver/`.
  `dist/PlayerObserver.exe` from concurrent work was preserved across the
  packaged-exe rebuild.
- `git diff --check` clean after normalizing one evidence text file's CRLF
  line endings (no content change).
- `opencvbot/tests/test_player_observer.py` remains untracked concurrent work
  and is excluded from project validation counts; the full suite and current
  full `ruff check` also pass with it present.

## Architecture summary

| Area | Modules / responsibility |
| --- | --- |
| Presentation adapter | `opencvbot/dashboard.py` - pure, Tk-free view model and semantic `THEME` tokens; exact OSRS XP table, feed freshness, session health, diagnostics rows, log store, review metrics and explicitly simulated preview fixtures. |
| Shared runtime | `opencvbot/gui_runtime.py` - `RuntimeControllerMixin` inherited by both UIs: session start/stop/login, worker lifecycle, settings persistence, client binding, recording, telemetry, timer and interface-switch/restart handling. One runtime, no separate legacy backend. |
| Modern V2 | `opencvbot/gui.py` - compact dashboard/Configure-Monitor-Review UI, Activity log, Diagnostics, skill card, preview fixtures, interface selector and `main()` launch/restart loop. |
| Legacy V1 | `opencvbot/gui_legacy.py` - original `0cbce28` palette/layout/bot-picker/tabbed pages and dialogs, feature-frozen. |
| Interface mode | `opencvbot/ui_mode.py` - `legacy`/`modern` normalization, `gui_settings.json["interface"]` persistence, temporary `--interface` CLI parsing (new installs default Modern V2). |
| Target Lens feed | `opencvbot/plugin_feed.py` - optional backward-compatible `FeedSkill`/`skills` parsing with malformed/non-finite filtering alongside existing NPC/object/item/menu/inventory/reach data. |
| Plugin | `runelite_plugin/src/main/java/targetlens/TargetLensPlugin.java` - read-only ~1 Hz cached 24-skill XP/real/boosted export (`OVERALL` excluded) inside the existing snapshot; no input/state changes. Bundled jar updated. |
| Tests | `opencvbot/tests/test_dashboard.py`, `test_gui.py`, `test_plugin_feed.py`, `test_ui_modes.py` plus existing bot/runtime suites. |

Data flow: bot/runtime and observability status -> `dashboard.build_session_view`
<- Target Lens feed (`inspect_target_feed`, live skill observations) and
`RunTimer` -> Tk render in `gui.py` or frozen original render in
`gui_legacy.py`. Preview fixtures only substitute simulated telemetry in
Modern V2 and lock live controls.

## Legacy V1 feature freeze confirmation

- `LegacyBotApp` retains the original palette (`#1f2125`/`#6fcf8a`/`#e0a13a`/
  `#c94b48`/`#9aa0a6`), main bot picker, tabbed bot pages, log text and dialogs
  from `0cbce28`; only the Interface selector and shared `RuntimeControllerMixin`
  wiring were added.
- No Modern dashboard features are present: no `dashboard` import/usage, no
  `log_store`, collapsible `options_section`, structured `log_tree`, review
  card, flow badge, skill card, or `BotApp` skill baseline/feed helpers.
- Verified by `test_shared_runtime_and_legacy_feature_freeze` in
  `opencvbot/tests/test_ui_modes.py`, including explicit absence of
  `_feed_skill_observations`/`_skill_baseline_xp` and modern widgets, plus live
  Legacy screenshot [`obs-002/live-legacy-v1.png`](obs-002/live-legacy-v1.png).

## Skill icon coverage confirmation

- All 24 live-observed RuneLite skills (`agility`, `attack`, `construction`,
  `cooking`, `crafting`, `defence`, `farming`, `firemaking`, `fishing`,
  `fletching`, `herblore`, `hitpoints`, `hunter`, `magic`, `mining`, `prayer`,
  `ranged`, `runecraft`, `sailing`, `slayer`, `smithing`, `strength`,
  `thieving`, `woodcutting`) map to `opencvbot/assets/skills/<key>.png`.
- `test_bundled_skill_icons_present_and_pixel_preserving_metadata` asserts 24
  PNGs, all 24 mappings and Sailing; `ATTRIBUTION.md` has 24 rows including
  Sailing's source/size/hash. Unknown future skills still safely fall back to
  initials/text.
- `sailing.png` verified present in the rebuilt PyInstaller archive.

## Final XP observation and session review semantics confirmation

- **Live session:** first fresh active observation captures per-session,
  per-character baseline; subsequent fresh observations update total XP,
  level/progress, observed session delta and elapsed-based XP/hour. Stale feed
  retains last-known values marked STALE; player/session changes reset context.
- **Session end:** transition to `idle` + `stopped`/`completed`/`error` freezes
  the current observation for that session. Review displays that final skill
  snapshot in the Skill card directly above the Session Review band; later
  manual play or feed disappearance cannot rewrite the completed session's
  final XP. The review band itself shows Final elapsed, Active, Inactive,
  activity count, Verified outcomes and Errors from existing telemetry;
  configuration reopens and journals/status remain untouched.
- Verified by updated `test_modern_skill_feed_observations_baseline_final_stale_and_player_reset`,
  `test_review_metrics_reuse_final_session_telemetry` (final Strength
  `session_xp == 3240` in stopped preview) and OBS-002 live evidence
  [`obs-002/live-session-evidence.json`](obs-002/live-session-evidence.json).

## Dependency, configuration and packaged executable compatibility

- **Dependencies:** no new runtime packages. `pyproject.toml` and `uv.lock`
  are unchanged; runtime remains `opencv-python` + `numpy` + Tkinter
  stdlib, dev tools `pytest`/`ruff`, Python `3.12.16`.
- **Configuration:** existing `opencvbot_data/gui_settings.json` keys (`run`,
  per-bot `options`, legacy break ranges, `client`) load/save in both modes;
  interface preference is `interface: modern|legacy` with Modern V2 default
  and temporary `--interface` override; `--preview` is Modern-only; frozen exe
  user data stays in `%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data`.
- **Packaged exe:** rebuilt after fixes with `opencvbot/build_exe.ps1`:
  `dist/OSRS OpenCV Bot.exe`, **71,580,598 bytes**, `2026-12-31 09:57:31`.
  Smoke checks (isolated `OPENCVBOT_DATA`, no gameplay started, no Start click)
  confirmed fresh launch -> Modern V2, `--interface legacy` -> Legacy V1
  temporary override, `--preview multiple-skills` -> Modern preview, persisted
  legacy setting -> Legacy on restart, and `sailing.png` bundled. Evidence:
  [`rel-001/packaged-exe-smoke.json`](rel-001/packaged-exe-smoke.json).
- **Target Lens plugin:** source and `opencvbot/assets/target-lens.jar` match
  the OBS-001/002 accepted build; `runelite_plugin/build.ps1 -Install` was run
  during build and installs the same code to
  `%USERPROFILE%\.runelite\sideloaded-plugins\target-lens.jar`. **RuneLite
  must be restarted after the update** so it loads the newly built jar.

## Validation evidence

From repository root after `db595fd`:

```powershell
uv run --locked ruff format --check opencvbot --exclude opencvbot/tests/test_player_observer.py
uv run --locked ruff check opencvbot --exclude opencvbot/tests/test_player_observer.py --no-cache --output-format concise
uv run --locked ruff check opencvbot --no-cache --output-format concise
uv run --locked pytest -q opencvbot/tests --ignore=opencvbot/tests/test_player_observer.py
uv run --locked pytest -q opencvbot/tests
uv run --locked pytest -q opencvbot/tests/test_plugin_feed.py opencvbot/tests/test_dashboard.py opencvbot/tests/test_gui.py opencvbot/tests/test_ui_modes.py opencvbot/tests/test_gui_settings.py
```

Results:

- Format check: **86 files already formatted**.
- Ruff check (project and full): **all checks passed**.
- Project suite excluding untracked concurrent `test_player_observer.py`:
  **423 passed** in 43.66 s.
- Full `opencvbot/tests` including concurrent untracked tests: **465 passed**
  in 47.39 s.
- Targeted affected suites: **61 passed** on immediate rerun.
- OBS-001/002 live acceptance evidence remains preserved at
  [`obs-002-live-acceptance.md`](obs-002-live-acceptance.md) and
  `docs/ui-draft/obs-002/`: RuneLite restart/plugin load verified; 24 skills
  exported; levels/XP/progress reconciled against live RuneLite interface;
  manual gameplay deltas, multi-skill progression, baseline/final timing,
  stale/reconnect/character isolation and plugin overhead measured (~4.2 us
  refresh, ~0.65 us cached copy, +1.37 us JSON, below 0.005% of one CPU core).
- Machine-readable REL-001 summary:
  [`rel-001/validation-summary.json`](rel-001/validation-summary.json).

### Intermittent Tk environment test issue (documented)

The environment can occasionally fail to initialize Tcl for a newly created
`tk.Tk()` under the uv-managed Python 3.12.16, producing:

```text
no display available: Can't find a usable init.tcl ...
tcl8.6/init.tcl: couldn't read file ...
```

This intermittently skipped
`opencvbot/tests/test_gui.py::test_dashboard_responsive_layout_and_activity_lock`
(observed line 318) during OBS-002 and once during an affected-suite run.
It is a Tk/Tcl environment initialization issue, not a UI regression: immediate
reruns pass, and REL-001 full project/full suite runs pass completely (423 and
465 passed, 0 skipped). No test or production code was changed for it.

### Lint/test exclusion note

`opencvbot/tests/test_player_observer.py` is pre-existing untracked concurrent
work from another stream. It is not part of this branch and is never staged;
project test/lint counts exclude it. The full suite and full `ruff check` also
pass currently with the file present.

## MisoHapi live read-only UI verification (post-REL-001)

Tested the release candidate read-only against the live `MisoHapi` client
(RuneLite PID `25188`) using an isolated copy of the existing saved settings;
no Start/Stop/Login was clicked, no worker started and no OS/game input was
sent.

- **Modern V2:** bound to PID `25188` (`Connected`, Target Lens feed active),
  loaded existing config (`Combat`, monster `Cow`, radius `8`, loot items
  `Cowhide`, bank kills `50000`, background mode, breaks `60-120` / `30-90`),
  showed all 24 live skill observations matching the feed exactly
  (`Attack` 256 XP = 80.39% to level 4, 20 XP remaining; Sailing present with
  bundled icon; diagnostic `Skill telemetry: 24 observed ? baseline
  unavailable` before any session).
- **Legacy V1:** bound to PID `25188` with original layout, original settings
  and no Modern skill/review widgets.
- **Multi-client note observed during test:** a second, older RuneLite client
  (`AzDestroyr`, PID `34952`, pre-OBS plugin without skills) is still running
  and interleaves writes to the shared `~/.runelite/target-lens.json`
  (182 read-only samples over 4 s: 107 `MisoHapi` with 24 skills, 75
  `AzDestroyr` with no skills). `MisoHapi`'s window title is plain `RuneLite`,
  so title-based character filtering is `None`; the app retained its
  last-known MisoHapi skills during the capture, but other clients cause feed
  interleaving. Close/restart old RuneLite clients after updating the plugin
  for stable single-client live use.
- Evidence/screenshots:
  [`rel-001/misohapi-live-ui-test.json`](rel-001/misohapi-live-ui-test.json),
  [`rel-001/misohapi-modern-main.png`](rel-001/misohapi-modern-main.png),
  [`rel-001/misohapi-modern-diagnostics.png`](rel-001/misohapi-modern-diagnostics.png),
  [`rel-001/misohapi-legacy-main.png`](rel-001/misohapi-legacy-main.png).

## PR description (ready to paste)

**Title:** `feat(ui): modernize session dashboard, preserve Legacy V1 and add read-only skill telemetry`

**Body:**

- Introduces a compact Modern V2 dashboard (semantic tokens, Configure ->
  Monitor -> Review flow, session review band, structured searchable activity
  log, grouped diagnostics and safe preview fixtures) on the existing Tkinter
  control panel.
- Extracts shared runtime/controller code into `RuntimeControllerMixin` and
  restores the original `0cbce28` UI as feature-frozen Legacy V1; discoverable
  interface selector in both UIs with persisted preference (Modern V2 default)
  and active-session switch blocking.
- Adds read-only Target Lens skill export (~1 Hz cached, 24 skills) and Modern
  V2-only exact OSRS XP/level/XP-per-hour presentation with per-session/player
  baseline, stale/reconnect handling and frozen final Review observation. All
  24 skill icons, including Sailing, are bundled with attribution.
- No new runtime dependencies, no bot/input/behavior changes, no loot/GP.
- Validation: 423 project tests passed, 465 full tests passed, ruff format/check
  clean, live RuneLite/OBS-002 reconciliation accepted, rebuilt packaged exe
  smoke-tested. See `docs/ui-draft/rel-001-release-candidate.md`.
- Upgrade note: restart RuneLite after updating Target Lens jar.

## Screenshots and evidence index

- Before: [`before-main.png`](before-main.png), [`before-bot.png`](before-bot.png)
- Modern V2 previews: [`after-preview-combat.png`](after-preview-combat.png),
  [`after-preview-multiple-skills.png`](after-preview-multiple-skills.png),
  [`after-preview-stalled.png`](after-preview-stalled.png),
  [`after-preview-disconnected.png`](after-preview-disconnected.png),
  [`after-preview-stale.png`](after-preview-stale.png),
  [`after-preview-missing-xp.png`](after-preview-missing-xp.png),
  [`after-preview-stopped.png`](after-preview-stopped.png),
  [`after-preview-diagnostics.png`](after-preview-diagnostics.png),
  [`after-preview-narrow.png`](after-preview-narrow.png),
  [`after-live-idle.png`](after-live-idle.png)
- Legacy V1: [`legacy-v1-main.png`](legacy-v1-main.png),
  [`obs-002/live-legacy-v1.png`](obs-002/live-legacy-v1.png)
- Live acceptance: [`obs-002/live-runelite-xp-tracker.png`](obs-002/live-runelite-xp-tracker.png),
  [`obs-002/live-modern-v2-idle.png`](obs-002/live-modern-v2-idle.png),
  live evidence JSON/report in [`obs-002/`](obs-002/) and
  [`obs-002-live-acceptance.md`](obs-002-live-acceptance.md)
- Reports: [`session-dashboard-report.md`](session-dashboard-report.md),
  [`design-tokens.md`](design-tokens.md),
  [`telemetry-availability-matrix.md`](telemetry-availability-matrix.md),
  [`legacy-compatibility-ux-003.md`](legacy-compatibility-ux-003.md),
  [`changelog.md`](changelog.md)
- REL-001: [`rel-001/packaged-exe-smoke.json`](rel-001/packaged-exe-smoke.json),
  [`rel-001/validation-summary.json`](rel-001/validation-summary.json)

## Upgrade instructions

1. **Close any running OSRS OpenCV Bot.exe and all RuneLite windows** before
   replacing the plugin jar/exe.
2. From the repo on `draft/session-dashboard` (after merging/review), rebuild
   and install the updated Target Lens jar:
   `powershell -ExecutionPolicy Bypass -File runelite_plugin\build.ps1 -Install`
   (or run the rebuilt panel/exe once, which syncs bundled assets).
3. **Restart RuneLite from the Jagex Launcher after the plugin jar update.**
   Sideloaded plugins load only at startup; without restarting, the feed lacks
   the `skills` block and Modern V2 shows skill telemetry unavailable. Verify
   by checking `%USERPROFILE%\.runelite\target-lens.json` has a `"skills"` block
   with 24 entries (or Modern V2 shows live levels/XP).
4. Replace/run the application:
   - packaged: `dist\OSRS OpenCV Bot.exe` (rebuilt after REL-001 fixes), or
   - source: `uv run --locked python -m opencvbot.gui`.
   Existing `gui_settings.json` (options, client, break ranges, interface) and
   user data under `%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data` are
   preserved. New installs open Modern V2; use the Interface selector or
   temporary `--interface legacy` / `--interface modern` as needed. Preview
   fixtures (`--preview ...`) remain Modern V2 only.
5. Optional reviewer checks: run the validation commands above; launch Modern
   V2, switch to Legacy V1 and back (blocked during active session); confirm
   skill card values and review state after stop.

## Out of scope / residual notes

- Loot tracking, GP/hour/pricing, new activity capabilities, backend/runtime
  architecture changes and further subjective UI polish are intentionally not
  included.
- Preview fixtures are static simulated states with live controls locked. Live
  XP is observed-during-session, not proof the bot alone caused it.
- Existing general limitations remain documented in
  [`session-dashboard-report.md`](session-dashboard-report.md) (no Pause/Resume,
  no History tab, Tk radius token documented flat, FPS/CPU/RSS not measured).
