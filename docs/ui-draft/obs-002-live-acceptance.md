# OBS-002 - live skill telemetry acceptance report

Baseline commit: `333c714` (`feat(obs): add read-only skill telemetry to modern dashboard (OBS-001)`).
Branch: `draft/session-dashboard` (local only; not pushed or merged).

## Release readiness

**PASS - release-ready for OBS-001 skill telemetry.** Live acceptance found no
correctness defects requiring a code change. No automated gameplay action, bot
Start, input injection, or camera action was initiated during acceptance.
Evidence consists of read-only file/window/capture inspection, passive
observation of live manual gameplay by `MisoHapi`, and clearly labelled
temporary fixtures derived from live snapshots.

No runtime or UI code was changed for OBS-002. The only repository change is
acceptance documentation, screenshots and evidence under `docs/ui-draft/`.

## Environment and plugin load verification

- RuneLite window `MisoHapi` (PID `25188`) started **2026-12-31 09:33:55**
  after the updated plugin jar was installed; its client log records
  `targetlens.TargetLensPlugin - Target Lens starting` at **09:34:26**.
- Installed `%USERPROFILE%\.runelite\sideloaded-plugins\target-lens.jar`
  matches the bundled `opencvbot/assets/target-lens.jar` byte-for-byte:
  35,994 bytes, SHA-256
  `2c905693f6d0424fb7c9a7dafca9d0cc36ec24b335b31f66f330b8b2442c4f3b`.
- `%USERPROFILE%\.runelite\target-lens.json` was being updated continuously
  (separate read-only cadence measurement: 16.06 updates/s) and carried
  `"skills": {"ts": ..., "entries": {...}}` with **24 skills**, including
  `sailing`, and no `OVERALL` entry for player `MisoHapi` in `LOGGED_IN`.
- A second RuneLite window (`AzDestroyr`, PID `34952`, started 2026-12-30
  14:39 before the install) was on the login screen and was not used as the
  acceptance client.
- Evidence: [`obs-002/plugin-load-verification.json`](obs-002/plugin-load-verification.json).
  The launcher agent jar is unchanged in source; its installed copy has a
  different build timestamp hash only because it was rebuilt during packaging.

## Live manual gameplay observations

Passive polling of `target-lens.json` for **60.1 s** (298 samples at 0.2 s,
**0 read errors**) during live manual magic combat:

| Measure | Result |
| --- | --- |
| Player / state | `MisoHapi`, `LOGGED_IN` throughout (no player switch) |
| Samples / duration | 298 / 60.088 s |
| Feed age (`ts`) min / median / max | 0.006 / 0.0537 / 0.1414 s |
| Skill cache age min / median / max | 0.0152 / 0.5462 / 1.0873 s |
| Skill refresh points / interval | 59 / min 1.000 s, median 1.037 s, max 1.076 s |
| Initial total XP (24 skills, no OVERALL) | **4,746** |
| Final total XP | **4,795** |
| Total XP delta | **+49** |
| Magic XP | 1,230 -> 1,268 (**+38**); level 10 throughout |
| Hitpoints XP | 2,061 -> 2,072 (**+11**); level 13 throughout; boosted oscillated 11/12 |
| Magic XP/hour (total elapsed, wall) | **2,284.31** |
| Hitpoints XP/hour (total elapsed, wall) | **661.25** |
| Magic / Hitpoints XP/hour (feed timestamps) | 2,284.84 / 661.40 |
| Snapshot file size range | 15,107 - 18,878 bytes (scene object/NPC counts vary) |

- Multiple-skill progression was observed simultaneously: Magic (primary
  combat gain) and Hitpoints (secondary extra row) both advanced while all
  other 22 skills stayed constant.
- Per-skill deltas equal final XP minus initial XP; total delta equals the sum
  of the two skill deltas. No fabricated XP appeared for unchanged skills.
- Evidence: [`obs-002/live-samples-summary.json`](obs-002/live-samples-summary.json)
  (includes all 59 skill-refresh points and initial/final entries for all 24
  skills).

## RuneLite interface reconciliation

At **2026-12-31 09:38:20** local (epoch `1798731500.868`), a window capture and
feed read were taken within **19.7 ms** of each other; the feed snapshot was
identical before and after capture (`ts = 1798731500851`, `skills.ts =
1798731500563`, player `MisoHapi`).

| Skill | Feed XP | Feed `level` | RuneLite interface | Derived from feed XP (exact OSRS table) | Result |
| --- | ---: | ---: | --- | --- | --- |
| Hitpoints | 2,080 | 13 | Lvl 13 -> 14, XP Left **27**, **90.14%** | Lvl 13 -> 14, XP Left **27**, 90.15% | Exact level and XP-left; 0.01% display rounding |
| Magic | 1,291 | 10 | Lvl 10 -> 11, XP Left **67**, **67.15%**, current Magic XP overlay **1,291** | Lvl 10 -> 11, XP Left **67**, 67.16% | Exact level, XP-left and total Magic XP; 0.01% display rounding |

- Feed total XP across all 24 skill entries = **4,826**, equal to the sum of
  individual entries; `OVERALL` is correctly absent.
- RuneLite's XP tracker also showed its own `Gained: 3672 / Per hour: 881` and
  per-skill tracker gains (`Hitpoints 33 / 998`, `Magic 100 / 3025`). Those are
  RuneLite-owned session counters with their own start point and are not the
  OBS-001 session baseline; they were deliberately not mixed with OBS-001
  deltas.
- Evidence and screenshot:
  [`obs-002/live-interface-reconciliation.json`](obs-002/live-interface-reconciliation.json),
  [`obs-002/live-runelite-xp-tracker.png`](obs-002/live-runelite-xp-tracker.png),
  [`obs-002/live-runelite-xp-tracker-crop.png`](obs-002/live-runelite-xp-tracker-crop.png),
  [`obs-002/live-runelite-xp-tracker-feed.json`](obs-002/live-runelite-xp-tracker-feed.json).

## Baseline timing, per-skill deltas, XP/hour and review state

A read-only harness used the real live feed with a simulated telemetry
lifecycle only (no worker thread, no Start click, no input) to exercise the
actual `BotApp._feed_skill_observations()` and `build_session_view()` paths
while manual gameplay continued:

- **Pre-session:** 24 observations present, no `session_start_xp` keys
  (`has_baseline=false`); real XP/levels only.
- **Initial baseline:** session start wall `1798731572.187`; baseline
  observation timestamp `1798731571.961` (`skills.ts`), i.e. **0.226 s** old
  at start; call latency **2.512 ms**; baseline XP Hitpoints **2,080**, Magic
  **1,291**; baseline present for all 24 skills.
- **Final (20.192 s later):** Magic **1,334** (+43, level 10, 88.24% to 11,
  24 XP left), Hitpoints **2,090** (+10, level 13, 93.80% to 14, 17 XP left);
  primary skill selected **Magic** (larger combat gain), **Hitpoints** rendered
  as the changed extra skill; feed active with 0.079 s age and observation age
  0.859 s.
- **XP/hour:** Magic **7,666.28**, Hitpoints **1,782.86**, calculated over
  total elapsed 20.192 s (short test window; all figures are
  observed-during-session, not bot-causal proof).
- **Review/stopped state:** transition to `idle` + `outcome=stopped` kept the
  exact baseline (`Hitpoints 2,080`, `Magic 1,291`), selected Magic, retained
  Hitpoints as the changed extra skill, and put the view in `review`.
- Evidence: [`obs-002/live-session-evidence.json`](obs-002/live-session-evidence.json).

## Stale observation, reconnection and character identity isolation

Production GUI feed freshness is `max_age=5.0 s`. A temporary copy of a live
snapshot was used for deterministic fixture timing:

- **Stale:** after 5.5 s without updates, feed status `stale` at age 5.592 s
  (limit 5 s); last-known skill values stayed visible (Hitpoints 2,090, Magic
  1,334), all 24 observed skills were marked stale, primary reason was
  `Observation feed is stale - last known skill observation`, and diagnostics
  showed `24 observed · 0 changed this session · 24 stale`. View health
  became `stale` (reason `Last observation is 5.6s old (limit 5s)`).
- **Reconnection:** writing a fresh live snapshot for the same player restored
  `active` feed status and preserved the original baseline (`Hitpoints 2,090`,
  `Magic 1,334`), without resetting the session.
- **Character identity isolation:** changing only the snapshot player name to
  a simulated character (`Obs002OtherCharacter`) and increasing Magic XP by 7
  reset the baseline to the new character's value (**1,341**) and did not
  reuse `MisoHapi`'s baseline. The character edit is explicitly a fixture
  mutation on a copied live snapshot, not a live gameplay claim.
- Evidence: [`obs-002/fixture-validation.json`](obs-002/fixture-validation.json).

## Skill endpoint overhead

Measured two ways: a Java 11 microbenchmark against the built
`target-lens.jar` with proxy `Client`/`Player` fixtures, and read-only live
feed timing/size sampling.

| Measurement | Result |
| --- | ---: |
| Skills exported | 24 |
| Cold first cache refresh | 20.10 us |
| Forced refresh (24 skills, 72 API reads) average | **4.242 us** |
| Cached per-sample copy average (inside 1 s cache) | **0.652 us** |
| JSON serialization with vs without skills | 3.238 us vs 1.867 us (**+1.371 us**) |
| JSON byte delta with skills | **+1,160 bytes** (synthetic benchmark snapshot) |
| Live snapshot size / live skills block | 19,177 bytes / **1,064 bytes** (5.55%) |
| Live write cadence (4 s sample) | 16.06 updates/s (median gap 73.7 ms) |
| Estimated refresh CPU share at 1 Hz | ~0.00042% of one core |
| Estimated per-sample copy + JSON CPU share at 20 Hz | ~0.00405% of one core |
| Additional JSON write volume at observed rate | ~18.6 KB/s (benchmark delta), ~17.1 KB/s (live block) |

Even summed, the endpoint is below 0.005% of one CPU core and adds ~1 KB per
~19 KB snapshot. Live feed freshness remained at most 141 ms old and skill
cache refresh cadence remained ~1 Hz throughout manual gameplay; no freeze,
dropout, or write error was observed. Evidence:
[`obs-002/overhead-measurement.json`](obs-002/overhead-measurement.json),
[`obs-002/overhead-results.txt`](obs-002/overhead-results.txt),
[`obs-002/SkillOverheadBench.java`](obs-002/SkillOverheadBench.java).

## Legacy V1 / Modern V2 compatibility, preference persistence and packaged exe

- **Live Modern V2 screenshot** (`--preview` not used): connected to RuneLite
  PID 25188, Target Lens active, showing live Attack XP **256**, Level 3 -> 4,
  20 XP remaining, 80.4% and `No baseline` before any session started (no
  fabricated session XP).
- **Live Legacy V1 screenshot**: original layout with `Interface: Legacy V1`
  selector; no Modern dashboard, no skill card, no feed skill controls.
- **Packaged exe behavior** (`dist/OSRS OpenCV Bot.exe`, 71,579,510 bytes,
  isolated `OPENCVBOT_DATA`, no gameplay started):
  - Fresh no-argument launch -> Modern V2 (`OSRS Agent — OSRS OpenCV Bot`).
  - `--interface legacy` -> Legacy V1 (`OSRS OpenCV Bot`) as a temporary
    override; settings remained without an explicit interface key.
  - Persisted `gui_settings.json` `interface=legacy` -> restart opened Legacy
    V1 and preserved `interface=legacy`.
  - Persisted `interface=modern` -> restart opened Modern V2 and preserved
    `interface=modern`.
  - `--preview multiple-skills` -> Modern `OSRS Agent — Preview Fixture`;
    preview fixture remains modern-only.
  - All runs exited cleanly via window close; no bot worker started.
- Existing UX-003 tests cover both-direction selector switching, reload
  persistence, active-session switch blocking, closing old telemetry, preview
  locking and Legacy feature-freeze; targeted suite passed (58 tests across
  affected modules, including `test_ui_modes.py`).
- Evidence/screenshots:
  [`obs-002/live-modern-v2-idle.png`](obs-002/live-modern-v2-idle.png),
  [`obs-002/live-legacy-v1.png`](obs-002/live-legacy-v1.png),
  [`obs-002/packaged-exe-compatibility.json`](obs-002/packaged-exe-compatibility.json).

## Regression validation

Commands run from repository root:

```powershell
uv run --locked ruff format --check opencvbot --exclude opencvbot/tests/test_player_observer.py
uv run --locked ruff check opencvbot --exclude opencvbot/tests/test_player_observer.py --no-cache --output-format concise
uv run --locked pytest -q opencvbot/tests -rs
uv run --locked pytest -q opencvbot/tests --ignore=opencvbot/tests/test_player_observer.py
uv run --locked pytest -q opencvbot/tests/test_plugin_feed.py opencvbot/tests/test_dashboard.py opencvbot/tests/test_gui.py opencvbot/tests/test_ui_modes.py
```

Results:

- Format check: **86 files already formatted**.
- Ruff check (excluding the unrelated untracked concurrent file): **all checks
  passed**. A subsequent full `ruff check opencvbot` also passed; the exclusion
  is documented because `opencvbot/tests/test_player_observer.py` is
  pre-existing untracked work from another stream and is not part of this
  commit or baseline.
- Full `opencvbot/tests` (includes that untracked concurrent test file):
  **464 passed, 1 skipped** in 50.99 s.
- Project tree excluding the unrelated untracked test file:
  **422 passed, 1 skipped** in 43.22 s.
- Targeted affected suites (plugin feed, dashboard, GUI, UI modes):
  **58 passed** in 7.38 s.
- **Skipped test (documented):**
  `opencvbot/tests/test_gui.py::test_dashboard_responsive_layout_and_activity_lock`
  at line 318 skipped with `no display available: Can't find a usable init.tcl`
  during the full run. This is an environment-dependent Tk initialization
  issue (a Tcl path error under the uv Python install); the same test passed in
  the targeted rerun and no OBS-002 code was changed. The full-suite skip is
  not a failure of skill telemetry.

## Findings and corrections

- No correctness defects were found in OBS-001 skill export, parser, baseline
  handling, stale marking, reconnect behavior or character isolation.
- No runtime, plugin, test or UI code changes were required for OBS-002.
- Observation for operators: the plugin skill cache refreshes at ~1 Hz while
  the JSON snapshot writes at ~20 Hz; at a session start the first fresh
  active baseline can therefore be up to ~1 s old relative to the Start click
  (measured 0.226 s in this live run). This is consistent with the documented
  OBS-001 cache timing and does not require a correction.

## Residual release notes

- RuneLite must be restarted after installing the bundled Target Lens jar; the
  acceptance client was restarted and confirmed the new `skills` payload.
- Skill totals are observed-during-session values, not proof that the bot
  alone caused the XP; RuneLite XP tracker counters use a different start
  point.
- Legacy V1 remains feature-frozen and intentionally does not display skill
  telemetry.
- Loot/GP/hour, new UI features and runtime architecture changes remain out of
  scope.
