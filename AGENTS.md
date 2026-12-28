# Agent guide — RuneScape OpenCV Bot + Target Lens

This file is the short working agreement for coding agents. Product/feature
documentation lives in [`README.md`](README.md),
[`opencvbot/README.md`](opencvbot/README.md) and
[`runelite_plugin/README.md`](runelite_plugin/README.md).

## Environment and commands

- Platform: Windows; PowerShell; repo root is the working directory.
- Python: `3.12.16`, managed with `uv` (`%USERPROFILE%\.local\bin\uv.exe` or `uv`).
- Runtime dependencies are only `opencv-python` and `numpy` plus the Python
  standard library (Tkinter GUI). Do not add runtime dependencies unless the user
  asks; dev tools live in the `dev` dependency group (`pytest`, `ruff`).
- Standard validation:

```powershell
uv run --locked ruff format opencvbot
uv run --locked ruff check opencvbot --no-cache --output-format concise
uv run --locked pytest -q opencvbot/tests
```

- Plugin build/install (needs JDK 11+ and RuneLite jars in
  `%USERPROFILE%\.runelite\repository2`):

```powershell
powershell -ExecutionPolicy Bypass -File runelite_plugin\build.ps1 -Install
```

- One-file Windows GUI build (close running `OSRS OpenCV Bot.exe` first):

```powershell
powershell -ExecutionPolicy Bypass -File opencvbot\build_exe.ps1
```

`build_exe.ps1` runs the plugin build/install, wipes `build/` and `dist/`, and
rebuilds `dist\OSRS OpenCV Bot.exe`. It also bundles
`opencvbot/assets/target-lens.jar` and `target-lens-agent.jar`.

## Architecture map

- `opencvbot/bot.py` — `GoblinBot` combat loop: Target Lens feed fast path,
  lens-box vision, hover verification, attack confirmation/retry, kill
  tracking, loot pickup, breaks, camera helpers and screen-only fallback.
- `opencvbot/lens.py` — detects Target Lens cyan/orange enemy boxes with `+`
  in captured frames. Unreachable boxes are magenta with `X` and ignored.
- `opencvbot/plugin_feed.py` — typed reader/validator for
  `%USERPROFILE%\.runelite\target-lens.json`. Missing or stale feed falls back
  to screen CV. Also parses the open right-click `menu` export and the
  plugin's collision reachability grid (`reach`: base world tile + base64 bit
  grid of tiles reachable from the player in the current scene).
- `opencvbot/webwalk.py` + `banking.py` — WaspLib web-graph A* minimap walking
  (resizable minimap zoom 2 px/tile, rotated by `camera_yaw`; picks the nearby
  start connection with the shortest total route, skips start nodes outside
  the plugin's reachable grid, bans nodes that turn out unreachable and
  replans, opens only closed gates/doors near the upcoming route segments) and
  auto bank-trip helpers (bank UI detection + fixed canvas-relative bank button
  points).
- `opencvbot/assets/waspweb.graph` — bundled WaspLib/Simba world web graph used
  by `webwalk.py`.
- `opencvbot/bots/` — registry (`__init__.py`), shared `BotSpec`/`BotRunContext`
  (`base.py`), runners `combat.py`, `woodcutting.py`, `travel.py`.
- `opencvbot/gui.py` — Tkinter control panel, recording dialogs, saved
  settings, persistent `PlayerSense` profile wiring.
- `opencvbot/antiban.py`, `playersense.py`, `pathing.py` — human-like mouse
  paths, timing policy, short/long breaks, per-account persistent traits.
- `opencvbot/background.py` / `antiban.HumanMouse` / `input.py` — background
  posted-message input vs cursor `SendInput`.
- **RuneLite client binding:** the GUI lists every visible game window in a
  main-screen dropdown (`PID · title · size`), persists the chosen client in
  `gui_settings.json["client"]`, honors `OPENCVBOT_CLIENT_PID` at startup and
  exposes `BotApp.select_client(pid=...|hwnd=...)` / `bound_client()`.
  Status, Start, Log in and recording all use the bound window/PID. CLI tools
  accept `--pid`. Since Target Lens still writes one shared
  `~/.runelite/target-lens.json`, `TargetFeed(player_name=...)` filters
  snapshots by the bound window title's character name and briefly caches that
  client's last snapshot across other clients' interleaved writes.
- `opencvbot/observability.py` — reusable, app-independent observability:
  per-run status snapshots (`runs/<session_id>.json`), single-writer legacy
  `runtime_status.json` ownership lock, cross-process log rotation lock,
  per-session JSONL journals, explicit progress (`progress_seq` /
  `completed_work`, separate from liveness/activity), structured errors,
  process start-time identity checks and secret redaction;
  `docs/observability.md` documents the contract, Milestone 1.1 assessment,
  validation and supervisor-next-step. Telemetry must never crash the app,
  persist secrets, or alter gameplay behaviour.
- `opencvbot/win32.py`, `layout.py`, `minimap.py`, `chat.py`, `candidates.py`,
  `vision.py`, `hover.py`, `probe.py` — capture/window/layout/vision primitives.
- `opencvbot/login.py` — RuneLite login/logout screen handler (Play Now, lobby,
  disconnect recovery, logout) using the existing humanised mouse backends,
  `is_logged_in()` boolean check, and reusable `logout_login_break()` /
  `take_break()` long-break cycle; optional `opencvbot/tools/login.py` CLI and
  main-panel **Log in to game** button.
- `opencvbot/tools/` — `run_ui.py`, `run_bot.py`, `capture_hover.py`,
  `capture_template.py`, `detect_preview.py`, `update_loot_db.py`.
- `opencvbot/assets/` — bundled hover words/masks, templates, loot DB, icon and
  the two Target Lens jars (committed so source runs/exe builds are turnkey).
- `runelite_plugin/src/main/java/targetlens/` — `TargetLensPlugin`,
  `TargetLensConfig`, `TargetLensOverlay`, `ReachabilityMap`.
- `runelite_plugin/src/agent/java/targetlens/LauncherAgent.java` — Jagex
  Launcher-compatible agent adding API-extra + jagexauth jars without shadowing
  RuneLite classes.
- `experiments/quest_harness/` + `experiments/cooks_assistant_quest_v1/` — QH-001
  offline quest reasoning/evaluation harness and Cook's Assistant semantic
  benchmark (stdlib only; no live capture/input/network imports).
  `experiments/quest_grounding/` — QH-002 read-only pixel grounding observers,
  QH-001 adapter, real-screenshot annotations/benchmark and the Cook's Assistant
  capture plan (quest progression blocked until real annotated frames exist; never
  substitute synthetic semantic observations for visual evidence).
  `experiments/knowledge/` holds the reconciled QH knowledge registry (+
  validation/report CLI), `docs/research/qh-001-waspquests-architecture.md` and
  `docs/research/qh-002-grounding-audit.md` are the studies, tests are in
  `opencvbot/tests/test_quest_harness.py` /
  `opencvbot/tests/test_quest_grounding.py`, and QH ledger records live in
  git-ignored `logs/experiments.jsonl`.

## Invariants / constraints to preserve

- **Target Lens plugin is informational only**: it reads the RuneLite client API
  and writes JSON / draws overlay boxes. It must never click, move the mouse,
  send keys or modify game state.
- Never launch RuneLite automatically from the GUI/exe. Opening the panel only
  installs the bundled plugin/agent and configures
  `%LOCALAPPDATA%\RuneLite\settings.json`; the user starts RuneLite from the
  Jagex Launcher. The manual `runelite_plugin/run_dev.ps1` stays optional.
- Plugin UI stays clean: only the six category/overlay checkboxes in
  `TargetLensConfig` (enemies, choppable trees, fishing spots, bankers/banks,
  ground items/drops, draw target boxes); advanced fields stay hidden with
  defaults. Dead trees/stumps must never be exported or highlighted.
- Plugin runtime compiles against the stripped RuneLite runtime API jar, which
  omits `net.runelite.api.CollisionDataFlag`; collision bit constants live in
  `ReachabilityMap` as literals. Keep it Java 11 compatible.
- Keep Target Lens light on the client thread: sample at ≤20 Hz on
  `ClientTick` (not `BeforeRender`), cache object/item scans (~250 ms) and the
  reachability map (rebuild on player tile change / ~1 s; its base64 reachable
  bit grid is cached per rebuild), and avoid per-entity allocations in flood
  fill. A RuneLite freeze with
  `GpuPlugin.ModelUploader.uploadSortedModel` in `client.log` is the GPU plugin
  crashing, not Target Lens; the workaround is disabling the GPU plugin.
- After changing Java: `build.ps1 -Install` updates
  `opencvbot/assets/target-lens.jar` and
  `%USERPROFILE%\.runelite\sideloaded-plugins\target-lens.jar`. RuneLite must be
  restarted to load it; the bot warns at startup if the live feed lacks
  `player.targeting` (outdated jar).
- Combat with a fresh Target Lens feed must use the fast path and **never sweep
  the mouse/camera randomly while waiting**: hover-verify the target, click the
  Target Lens box/`+` point with small human jitter (exact `+` fallback if a
  jittered hover misses), confirm `player.targeting_index == npc_index`, retry
  by following a moved monster or re-clicking if the player became stationary
  without engaging, and track kills by NPC index. The only allowed extra camera
  motion is the optional Antiban checkbox **Occasional camera pitch rotation
  (+/-10 deg, up/down only)**: a low-frequency (~1-2.5 min random) pitch tilt
  within ±10° of the startup mid-angle pitch while not fighting; never yaw or
  side-to-side rotation, never during an active fight.
- Startup camera (when enabled) sets a **mid-angle** pitch halfway between
  third-person (1024 ? 22.5?) and top-down (4160 ? 91.4?) = 2592 (~57?) with a
  random ?5? offset (no horizontal turn), using Target Lens
  `canvas.camera_pitch` feedback when available and a smooth middle-button
  drag; do not turn it back into pure third-person or pure top-down.
- Never attack monsters engaged by other players: the plugin filters enemy NPCs
  that another player is interacting with or that are retaliating against
  another player, and the bot re-checks the fresh feed before clicking.
- Respect plugin reachability (`reachable: false`): skip unreachable NPCs,
  objects, loot and woodcutting trees in bot selection and before clicking.
- Custom loot list: GUI text option `loot_items` (`Loot items (comma-separated)`)
  is parsed by `loot.parse_loot_items` and, when non-empty, overrides the default
  loot DB selection (matching Target Lens item names case-insensitively, even
  for `any attackable monster`); blank uses the default DB drops (coins &
  valuables). The screen-CV fallback still needs captured hover words per listed
  item. The old `loot_mode` dropdown option is removed from the GUI/spec.
- Monster target is a free-text GUI field `monster` (not a dropdown), default
  `goblin`. Typed names filter Target Lens NPCs by name (`target_label`) and use
  a dedicated hover word if captured, else the generic `Attack` hover word
  (`hover_label`) for tooltip verification; `any` matches any attackable NPC.
- Gates/doors: Target Lens exports `gate`/`door` objects only when they carry an
  `Open` action, always shown (no extra visible checkbox). When a wanted monster
  within kill radius is `reachable=false`, `_try_open_gate` hovers/clicks the
  nearest reachable closed gate/door (fresh-feed recheck + 8 s retry cooldown)
  and waits for reachability to update; it must never click while already in
  combat or ignore gate reachability. Rebuild/install the plugin jar after Java
  changes and restart RuneLite.
- Combat banking: the only combat bank option is `bank_after_kills` (default 25,
  0 = off); there is no combat bank macro dropdown and recorded bank macros are
  not replayed in combat. After that many confirmed kills the main loop banks
  only when not in combat/targeting, automatically picks the nearest supported
  ground-floor bank by web-graph route distance (`banking.nearest_bank` over
  `banking.AUTO_BANKS`: Draynor, Falador West/East, Varrock West/East,
  Edgeville, Grand Exchange, Seers' Village, Catherby; Lumbridge Castle is
  upstairs and Al Kharid needs the toll gate, so both are excluded), resets the
  counter on success and retries failed trips after a 30 s cooldown. It must
  never interrupt an active fight. Woodcutting keeps its recorded `bank_macro`
  dropdown and the **Record bank macro** button; the combat page has no
  recorder button.
- Auto bank trip (nearest bank): uses `webwalk.walk_to` (resizable
  minimap at 2 px/tile, live player world position + `camera_yaw`, A* over
  `assets/waspweb.graph`; picks a nearby start connection with the shortest
  full route, skips start nodes marked unreachable by the plugin's reachability
  grid, bans nodes that turn out unreachable and replans, skips a single
  blocked waypoint, and opens closed reachable gates/doors near the upcoming
  route when stuck; clicks the minimap toward a far route waypoint up to ~26
  tiles ahead and waits while the character walks instead of re-clicking every
  tick), clicks a reachable
  bank booth from the feed (not a Deposit Box), clicks Deposit inventory and
  closes the bank at the measured canvas-relative points, then walks back to
  `_start_world`. Only ground-floor/resizable; otherwise logs and aborts.
- Recorded bank macros (woodcutting): `MacroRecorder(feed=...)` records a click
  on a closed Target Lens gate/door as semantic `kind:"gate"` (name/obj_id/
  world/plane + raw `u,v` fallback); `play_macro`/`play_named_macro` accept
  `gate_opener` and `before_event`. Re-record old macros once and restart
  RuneLite after plugin updates.
- Combat loot wait/pickup: options `wait_for_loot` (default true) and
  `loot_wait_seconds` (default 5; 0 = check once). Target Lens items owned by
  another player (`owner == 2`) are skipped; only our/neutral drops are
  considered. Every pickup must be confirmed against a fresh feed snapshot
  (item gone or quantity decreased) before counting as looted. With wait
  enabled `_click_loot_at` right-clicks the tile and selects the exact
  `Take <item>` display row from the plugin's open-menu export (`menu`, using
  row height 15 px / 18 px header, top row = last array entry); an older jar
  without `menu` falls back to the first Take row (~23-31 px below the click).
  It must finish loot/wait before acquiring the next monster and must not loop
  forever if a drop stays in the feed.
- Break UI wording/grouping: `Scheduled break: after [min] minutes, for a
  duration of [min] minutes (0 = off)`, both fields persisted. Each long break
  randomises ±1–30 minutes around configured after/duration. Scheduled long
  breaks log out before the pause and log back in afterwards across combat,
  woodcutting and travel; combat waits for the active fight and post-combat
  logout delay to clear first, a failed logout aborts the run (never idles
  online), and stopping during the break leaves the character logged out and
  aborts the run. `RunTimer` (`antiban.py`) tracks total elapsed, active time
  and **antiban time** (breaks, idle breaks and explicit sleep/pause waits);
  the GUI shows a live ticking `Active / Antiban time / Elapsed` readout and
  final `BotStats`/`Tally` summaries include all three. Idle breaks have
  `Idle break: after [min] minutes, for [sec] seconds (0 = off)` fields in the
  same Antiban tab (short breaks ±25% around them; both 0 disables them; use
  the same fields on combat, woodcutting and travel).
- **One kill at a time:** `_fight_and_loot` must not time out / move on while
  the tracked NPC is alive or aggroed; if `player.targeting` points at another
  live enemy (overlapping click / auto-retaliate) adopt that NPC and finish it
  rather than clicking a different one, and the main loop must refuse to acquire
  a new target while `player.targeting` is a live NPC. Target Lens exports the
  player's interacting NPC even off-canvas for kill tracking. Only start
  another monster after the target is confirmed dead/gone. Combat radius is
  `kill_radius` (tiles anchored at the world position where the bot started;
  0 = unlimited); do not restore the old player-relative `max_target_distance`.
- GUI Run Settings exposes only input mode + break after/for; do not re-add
  Duration, Max attacks/actions or Max probes per scan fields.
- GUI bot pages use two tabs: **Bot** (actual bot options) and **Antiban**
  (per-bot `BotSpec.antiban_details` plus input mode, scheduled break
  after/for, idle break after/for, occasional camera pitch checkbox, and the
  editable PlayerSense card/dialog). Keep shared antiban controls in the
  Antiban tab and bot options in the Bot tab; persist all of them.
- GUI Run Settings and per-bot options persist through
  `opencvbot_data/gui_settings.json` (`storage.load_gui_settings` /
  `save_gui_settings`); saved on Start, Back to bots, window close, and text
  option fields save on FocusOut/Return (monster and loot list text included).
- Keep humanisation and anti-pattern measures intact (PlayerSense profile
  incl. editable traits/re-roll, `mouse_speed_bias` input speed,
  WindMouse/`human_path`, randomised timing, no random camera sweeping while
  idle under Target Lens feed except the opt-in occasional ±10° pitch tilt,
  idle breaks, long breaks).
- `opencvbot/` is the active application (GUI, bots, vision, input, storage) and
  `runelite_plugin/` is its Target Lens plugin. **`POC/` is archived and unused**:
  do not run, modify, document or add features under `POC/`.
- Runtime/user data: don't commit files under `opencvbot_data/`,
  `outputs/`, `build/` or `dist/` (all ignored). The frozen exe stores user
  data in `%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data` (stable across exe
  rebuilds; `%OPENCVBOT_DATA%` overrides); source runs use repo-root
  `opencvbot_data/`. `build_exe.ps1` migrates legacy `dist\opencvbot_data`
  before wiping `dist`.

## How to add content safely

- **New bot**: create `opencvbot/bots/<id>.py` exporting `SPEC` and `run`;
  register in `opencvbot/bots/__init__.py`; use `BotRunContext` and shared input
  helpers (`make_input`); add tests and docs. GUI pages are generated from
  `OptionField`s automatically (kinds: text/int/float/bool/choice).
- **New plugin feed field**: update Java JSON builder + struct, parse in
  `plugin_feed.py` with a backward-compatible default, add parser/bot tests,
  rebuild/install jar, restart RuneLite, rebuild exe.
- **New hover word**: capture with `opencvbot.tools.capture_hover`; files in
  `assets/hover/<word>.png` (+ `_mask.png`, optional `@variant`); combat picker
  is built from these labels minus non-monsters/loot words. Rebuild exe.
- **New template / loot entry / tool**: follow existing patterns in
  `assets/templates`, `assets/loot_tables.json`, `opencvbot/tools/`; add tests.

## Testing notes

- Live-window tests skip automatically when RuneLite is closed/minimised or no
  AWT canvas is available; run with RuneLite visible to exercise them.
- Use `object.__new__(GoblinBot)` + mocked capture/mouse/feed for fast bot unit
  tests, as in `test_lens.py` and `test_plugin_feed.py`.
- Rebuild the exe after Python/asset/plugin changes unless the user explicitly
  says not to; close the running exe first. Don't delete `opencvbot_data/`
  unless testing persistence cleanly in `tmp_path` / `OPENCVBOT_DATA`.
- Honest ban caveat stays in user-facing docs: no automation setup makes
  botting safe; never claim otherwise.
