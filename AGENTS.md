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
  grid of tiles reachable from the player in the current scene), plus the
  inventory usage export (`inventory`: used/slots plus per-slot `items` with
  slot/id/qty/name; full triggers banking). Also parses the additive
  `quest_npcs`/`quest_objects` arrays exported for the Questing bot (generic
  talkable NPCs and interactable objects; `None` on older jars).
- `opencvbot/webwalk.py` + `banking.py` - WaspLib web-graph A* minimap walking
  (resizable minimap zoom 2 px/tile, canvas-anchored at any resized
  resolution, rotated by `camera_yaw`; picks the nearby start connection with
  the shortest total route, skips start nodes outside the plugin's reachable
  grid, bans nodes that turn out unreachable and replans, opens only closed
  gates/doors near the upcoming route segments) and auto bank-trip helpers
  (detect the open bank's brown interior rectangle in the captured frame and
  click Deposit inventory / close relative to it; humanlike bank reaction
  timing and polling).
- `opencvbot/assets/waspweb.graph` — bundled WaspLib/Simba world web graph used
  by `webwalk.py`.
- `opencvbot/bots/` - registry (`__init__.py`), shared `BotSpec`/`BotRunContext`
  (`base.py`), `WorldToolRunner` (`world_runner.py`: shared startup ~45°
  camera, occasional camera rotation, web-walk nearest-bank trips, click-only
  "Deposit inventory then withdraw the tool icon from the bank grid" banking
  with scrollbar sweeps), runners `combat.py`, `woodcutting.py`, `fishing.py`,
  `travel.py`, `questing.py`.
- `opencvbot/questing/` — clean-room WaspQuests-style sequential quest state
  machine: `engine.py` (`StepKind`, `QuestStep`, `QuestDefinition`,
  `QuestEngine` with independent completion predicates, bounded retries,
  optional steps, stop handling, `QuestResult`), `live.py`
  (`LiveQuestEnvironment`: Target Lens feed NPC/object/ground-item/inventory/
  menu access, mouse-clicked dialogue options/continue prompts, clicked
  inventory slots + inventory tab, web-walk/minimap movement, custom Tutorial
  Island Prayer/Wind Strike steps) and `definitions.py` (data-only clean-room
  scripts for Tutorial Island, Ernest the Chicken and Romeo & Juliet).
  `opencvbot/bots/questing.py` registers the Questing GUI bot with a `quest`
  choice dropdown (default `Romeo & Juliet`); no keybinds, no screen-CV
  fallback (logs the inactive warning and stops without the feed).
  Fishing uses Target Lens `category="fishing"` NPCs (all spot/action types,
  optional action filter; spots on water count as reachable via a reachable
  shore tile within 2 tiles), confirms casts via `player.targeting`/fishing
  animation, re-acquires moved spots, and reuses dynamic nearest-bank web-walk
  banking (click "Deposit inventory" once, then take back fishing
  gear/supplies - nets, rods, harpoons, pots, bait, feathers - by matching the
  gear's inventory icon template against visible bank grid cells and clicking
  the matched cell, sweeping the scrollbar arrows when the bank is taller than
  the visible rows; no typing/bank search; skips the deposit if per-slot
  inventory details or an icon template are unavailable); fishing re-casts use
  a short human grace pause after active fishing stops
  (longer while the same spot is still visible) instead of clicking every
  flicker, failed casts retry from another point inside the spot hull and after
  two misses ignore that spot briefly instead of clicking it forever, and
  startup uses the combat bot's ~45 deg player-view camera pitch (~2048 JAU14,
  +/-3 deg, toggle `rotate_camera_start`, default on) for a clearer view of the water; with the
  shared antiban/breaks/camera-rotation support.  Woodcutting shares
  `WorldToolRunner`: startup ~45° camera (`rotate_camera_start`), opt-in
  occasional camera rotation when no tree is visible, and inventory-tab clicks
  (`_maybe_select_inventory_tab`: mouse click on the measured fixed/resizable
  inventory tab at start, after banking and every ~45-90 s; never keybinds;
  shared by woodcutting and fishing), plus a `search_radius` UI
  option (tiles from the start position, default 30, 0 = no limit; Target Lens
  exports choppable trees up to 40 tiles regardless of the overlay checkbox),
  clicks Target Lens tree objects **directly at their fresh exported hit points**
  (filtered by `tree_word`: `tree` = plain "Tree" only, `oak` = "Oak tree",
  `any` = all choppable tree types/species (Oak, Willow, Maple, Yew, Magic,
  Redwood, Teak, Mahogany, Arctic pine, Blisterwood, Jungle); dropdown lists
  each specific type too (`tree` = plain Tree only); sticky target until
  depleted; no tooltip
  verification needed on the feed
  fast path, which also fixes background mode where posted moves do not show
  RuneLite hover tooltips; screen-CV fallback still hover-verifies), and
  automatic banking
  when the Target Lens inventory is full (`bank_when_full`, default on) -
  nearest-bank web-walk, "Deposit inventory" once, withdraw axes (protected by
  id and word-boundary `axe` name so pickaxes/battleaxes are not treated as
  axes) by clicking the matched bank icon, walk back to the chopping spot; if
  the character wanders beyond the start-anchored `search_radius` (+6 tiles) or
  no usable tree is in range while standing >3 tiles from the start spot, the
  runner web-walks back to the initial start spot (`_return_to_home`; logs
  `walking back to the chopping spot`); a failed bank booth open tries
  alternate booth hull points and keeps retrying the same bank (`_retry_bank`)
  instead of falling back to a far-away bank; no
  `chop_seconds`, no `bank_macro` option/recorder, and no recorded bank macros.
  Its Antiban tab uses the same shared controls/details as fishing.
  All Target Lens-based bots (combat, woodcutting, fishing, questing; plus
  GUI Start) log `target_lens_inactive_warning(...)` from `plugin_feed.py` when
  the live feed is missing/stale: fishing waits for it, combat/woodcutting warn
  and use their screen-CV fallback until it returns; travel still warns at
  start; questing warns and stops because it has no screen-CV fallback.
- **Questing** is a clean-room WaspQuests-style ordered step machine (no
  upstream WaspQuests/Quest Helper code or assets copied). Every step has an
  independent completion predicate where observable and a bounded attempt cap;
  before executing (and after a failed action) the engine looks ahead up to six
  steps for a positive observable state (`item:`, `pos:`, `reward`, current
  `widget_text:`) and skips intervening unverified steps as `ahead` (stops at
  the first unmet durable `item:`/`pos:`/`reward` barrier; stale transient
  widget hints do not block lookahead; `dialogue`/`not_dialogue`/`plane:`/
  `not_item:` never trigger lookahead).
  WALK steps verify their world position, conversations verify `not_dialogue`
  (or their reward item), and dialogue detection checks blue option/continue
  rows before normal-chat chrome because resizable RuneLite keeps a dark
  chat-tab strip below NPC dialogue. Blue rows are only accepted in the lower
  65% of the chat panel so top header/title text (e.g. the Tutorial Island
  "Moving on" hint) is not clicked as a fake continue option. Dialogue options are clicked by mouse
  from blue option rows (or exact exported dialogue widgets when available),
  never keybinds/Space/Enter. Target Lens also exports a read-only cached
  `widgets` list (visible widget text + canvas bounds at 5 Hz; dialogue groups
  231 NPC text, 217 player text, 219 options where index 0 is the prompt
  header, 193 sprite/continue text, 11 item/reward continue pages) so
  the Questing bot clicks real widget rows by text/bounds and can check
  `widget_text:<substring>`, `widget_group:<n>` and `no_widget_group:<n>`;
  the pixel blue-row detector remains only as a
  fallback for older jars. In the live environment
  a visible/reachable NPC or object (and reachable ground item) is clicked
  directly from the fresh feed before falling back to `_ensure_world`.
  Tutorial Island UI gates are handled from exported widgets: flashing hint
  text in groups 614/263 ("open your inventory", "open your skills menu",
  ...) clicks the matching side-panel tab (Target Lens exports `tabs` bounds
  from the RuneLite tab widgets, with a bottom-right fallback), and inventory
  item slots use the visible `INVENTORY` widget bounds (`inventory_bounds`)
  so item clicks land correctly at reduced resizable sizes. Questing also
  drives the current Tutorial Island gates: settings/quest-journal/equipment/
  combat/Account-Management/magic tabs, equipment-stats close button, smithing
  recipe rows, combat pen gates/ranged rat from outside, bank close and poll
  booth tutorial pages, Prayer, Wind Strike and Home Teleport; options whose
  prompt header is widget 219 index 0 consume scripted choices only on real
  option rows (continue pages do not consume them). Quest objects also include
  use-on scenery with no menu actions such as a lit `Fire` (for cooking) and
  the bank's `Poll booth`, still read-only and never drawn by the overlay.
  Local minimap walks pass `canvas_offset=(0,0), canvas_size=(cw,ch)` to
  `webwalk.minimap_click_point` so the resizable minimap center is anchored
  83 px from the canvas top/right (without it the old 110/110 fallback clicks
  ~27 px off the minimap). If minimap walking stalls, the walker clicks a
  reachable nearby closed door and waits for the character to reach/open it
  before sending another minimap click. Door
  Open steps are acknowledgement-based (do NOT verify a persistent Close
  object state: clicking a door can walk the player through and auto-close it,
  causing a door-bounce loop); the next WALK verifies arrival. Quest scripts live in
  `opencvbot/questing/definitions.py` (OSRS Wiki facts); add new quests there
  and register them in the GUI picker. Target Lens must export
  `quest_npcs`/`quest_objects` (rebuild/install the jar and restart RuneLite);
  ground-item steps need Show ground items on. The Questing bot has no
  screen-CV fallback and never claims verified quest completion without a
  reward predicate (`completed_unverified` when unobserved).
- `opencvbot/gui.py` — sole Rune slate Tkinter dashboard (fixed top timer/action
  deck, compact vertical OSRS activity rail, top setup band, client PID/window
  dialog, session/skill cards, logs, recording dialogs, saved settings);
  Legacy V1 (`gui_legacy.py`/`ui_mode.py`) is retired. Approved design
  conventions and acceptance criteria live in
  `.opencode/skills/rune-slate/SKILL.md`.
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
- `opencvbot/win32.py`, `layout.py`, `viewport.py`, `minimap.py`, `chat.py`,
  `candidates.py`, `vision.py`, `hover.py`, `probe.py` — capture/window/layout/
  logical-canvas mapping (Stretched Mode scaling + normalized frames)/vision
  primitives.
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
  defaults. Dead trees/stumps must never be exported or highlighted. Fishing
  spots and choppable trees are always exported for the bots even when their
  overlay checkbox is off (up to 40 tiles for trees; the checkboxes only hide
  their overlay boxes).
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
  without engaging, and track kills by NPC index. Target selection keeps a
  sticky lock on the chosen NPC index while it remains viable (following its
  fresh feed position through pre-click hover re-verification and only
  releasing after repeated failures/kill) so it does not hop between viable
  targets. The only allowed extra camera
  motion is the optional Antiban checkbox **Occasional camera rotation
  (left/right arrow keys, up to 180 deg)**: a low-frequency (~1-2.5 min random)
  left/right yaw turn of a random angle up to 180° using the LEFT/RIGHT arrow
  keys while not fighting, with no up/down pitch tilt; never during an active
  fight, and no other random camera/mouse sweeping.
- Startup camera (when enabled) sets a **~45° player-view** pitch (2048 JAU14,
  random ±3° offset, no horizontal turn) using Target Lens
  `canvas.camera_pitch` feedback when available and a smooth middle-button drag
  in both directions with human-like under-corrections, jittered grab points,
  random settle pauses and a stall cap; the no-telemetry fallback only drags in
  the raising direction. This is the classic angled third-person view looking at the
  player — not flat first-person and not top-down birdseye.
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
  `Open` action, always shown (no extra visible checkbox), and exports them
  within ~40 tiles even when off-screen (as world-coordinate navigation
  metadata without a click point until they become visible). When a wanted
  monster within kill radius is `reachable=false`, `_try_open_gate`
  hovers/clicks the nearest reachable visible closed gate/door (fresh-feed
  recheck + 8 s retry cooldown) and waits for reachability to update; it must
  never click while already in combat or ignore gate reachability. Rebuild/
  install the plugin jar after Java changes and restart RuneLite.
- Combat banking: the only combat bank option is `bank_after_kills` (default 25,
  0 = banking off); there is no combat bank macro dropdown and recorded bank
  macros are not replayed in combat. After that many confirmed kills **or when
  the plugin reports a full inventory (`inventory.used >= inventory.slots`,
  the standard 28-slot backpack; older truncated exports are normalized to 28)**
  the main loop banks
  only when not in combat/targeting, automatically picks the nearest supported
  ground-floor bank by walkable web-graph route distance (`banking.nearest_bank`
  over `banking.AUTO_BANKS`: Draynor, Falador West/East, Varrock West/East,
  Edgeville, Grand Exchange, Seers' Village, Catherby; Lumbridge Castle is
  upstairs and Al Kharid needs the toll gate, so both are excluded), including
  reachable gate/door detours when direct routes are cut off by a closed
  fence/pen gate, resets the counter on success and retries failed trips after
  a 30 s cooldown. While the inventory is full, loot pickup/waits are skipped
  instead of repeatedly clicking Take. It must never interrupt an active
  fight. Woodcutting and fishing have no bank macro dropdown or recorder: they
  bank automatically when the inventory is full via the shared web-walk trip
  (deposit everything in one click, then withdraw the axe/fishing gear by
  clicking its icon in the bank grid). Only Travel has a route recorder button.
- **Any layout/resolution including RuneLite Stretched Mode:** do not force a
  fixed game layout; Target Lens `canvas.resized` is informational and the bot
  works in resized layouts at any resolution. RuneLite's Stretched Mode (Fixed -
  Classic 765x503 logical canvas rendered into a larger actual SunAwtCanvas,
  e.g. 1092x718) reports logical feed/plugin coordinates while the rendered
  game, tooltips and HUD are scaled up: `opencvbot/viewport.py` wraps the
  capture/mouse in `GoblinBot` so mouse coordinates are mapped logical→actual
  screen, captured client frames are normalized back to the logical canvas at
  the canvas frame offset (HUD exclusions, minimap geometry, tooltip matching,
  lens boxes and chat regions all stay in logical canvas coordinates), and
  `ScaledMouse._pos` exposes a logical cursor position. The bot process is DPI
  aware while RuneLite may be DPI-unaware, so `CanvasTransform` also applies
  the DPI scale between physical Win32 rectangles and virtualized feed
  coordinates: `win32.WindowCapture` crops captured frames at the target
  window's virtualized raster scale (PrintWindow renders a DPI-unaware window
  at its logical size), capture frames are normalized to the logical client
  frame and `_refresh_offset` returns the logical client rect used by all
  vision, HUD, and `webwalk` math (never mix raw physical client rects with
  logical feed coordinates). DPI is queried per window monitor (multi-monitor
  mixed scaling): virtualized coordinates scale relative to the monitor origin
  (negative origins on left/top monitors), `plugin_feed` accepts negative
  `canvas_screen`, `BackgroundMouse` offsets posted lParam coords by
  `monitor_origin * (dpi_scale - 1)` for DPI-unaware targets on scaled
  non-primary monitors, and cursor-mode `input.move_absolute` uses the virtual
  desktop with VIRTUALDESK. Never assume feed `canvas.w/h` equals the actual
  AWT canvas size; query `win32.find_game_canvas(hwnd)`. If the RuneLite window is minimized, the bot
  logs a clear minimized message and pauses (`_focus_ok` checks
  `win32.is_minimized`): background mode still needs the game window restored
  to capture frames/tooltips.
- Auto bank trip (nearest bank): uses `webwalk.walk_to` (resizable
  minimap at 2 px/tile anchored to the canvas at any resized resolution, live
  player world position + `camera_yaw`, A* over
  `assets/waspweb.graph`; picks a nearby start connection with the shortest
  full route, skips start nodes marked unreachable by the plugin's reachability
  grid, uses the same grid to block A* edges through closed gates/fences
  (applied locally within ~30 tiles where navigation gates are exported within
  ~40 tiles, re-checked against every fresh snapshot so a stale/out-of-grid
  reading cannot keep clicking through a closed fence; when the goal lies outside the loaded reachability window, or it is marked unreachable but no entrance gate/door is in scan range yet, partial grid blockers are ignored and the walker follows the unfiltered guide route until the scene recenters or the gate is exported, then replans to the gate detour), measures clicks from
  the canvas-anchored minimap centre, walks to a reachable openable gate/door
  (including off-screen gates exported as navigation metadata; prefers fence/
  wall gates over nearby house doors, polls the fresh feed until the object is
  no longer openable before treating it as opened, and lets the reachability
  grid refresh after opening) and opens it before replanning when the goal is
  closed off, bans nodes that turn out
  unreachable (never banning graph nodes within ~8 tiles of the goal) and
  replans, skips a single
  blocked waypoint, and opens closed reachable gates/doors near the upcoming
  route only when the fresh reachability grid marks the goal unreachable
  (never when the goal is reachable on foot - no random town-door detours);
  clicks the minimap near the edge toward a far route waypoint (36-48 tile
  route lookahead, clipped to the minimap edge: ~67 px at 4 px/tile in Fixed -
  Classic ≈17 tiles, ~60 px at 2 px/tile resizable ≈30 tiles per click) with
  slight anti-pattern variation (±1 px click jitter, randomized 0.30-0.55 s
  click gaps and occasional alternative near-equal start connection) and waits
  while the character walks instead of
  re-clicking every tick. Minimap lookahead clicks are wall-safe: targets are
  snapped to walkable tile centres, the straight line from the player to the
  target must not cross blocked tiles according to the fresh reach grid (else
  an earlier route waypoint around the corner is used), the click pixel is
  decoded back to a tile and rejected if that tile is unreachable (OSRS would
  otherwise walk to the nearest reachable tile on the wrong side of a bank
  wall/fence), and ±1 px jitter is dropped if it would land on a blocked tile.
  `plan_route` only invokes closed-gate detours when the goal is blocked or
  outside the grid (`goal_raw is not True`), retrying a reachable goal's graph
  route without stale banned nodes instead of opening unrelated doors; then
  clicks a reachable
  bank booth from the feed (not a Deposit Box), waits out the bank opening
  animation/settle, clicks Deposit inventory twice (idempotent second click)
  and closes the bank using points derived from the detected bank interior box
  (works at any resized client resolution), with humanlike reaction pauses,
  booth-click settle and deposit confirmation polling before closing, then
  walks back to `_start_world`. Only ground-floor areas; otherwise logs and
  aborts. Do not force a fixed game layout; Target Lens `canvas.resized` is
  informational and the bot works in resized layouts at any resolution.
- Recorded macros (travel routes / legacy support): `MacroRecorder(feed=...)`
  records a click on a closed Target Lens gate/door as semantic `kind:"gate"`
  (name/obj_id/world/plane + raw `u,v` fallback); `play_macro`/
  `play_named_macro` accept `gate_opener` and `before_event`. Re-record old
  routes once and restart RuneLite after plugin updates. Legacy `bank` macro
  files may still be replayed by the macro module but no bot uses them.
- Combat loot wait/pickup: options `wait_for_loot` (default true) and
  `loot_wait_seconds` (default 5; 0 = check once). Target Lens items owned by
  another player (`owner == 2`) are skipped; only our/neutral drops are
  considered. Every pickup must be confirmed against a fresh feed snapshot
  (item gone or quantity decreased) before counting as looted. With wait
  enabled `_click_loot_at` right-clicks the tile (short quick press) and polls
  the plugin's open-menu export (`menu`) immediately, selecting the exact
  `Take <item>` display row (row height 15 px / 18 px header, top row = last
  array entry) with an immediate `click_fast` (single move + left click, no
  human trajectory), re-reading the menu right before clicking so moving
  cows/players cannot shift rows under the click. OSRS/RuneLite hides a
  context menu as soon as the real OS cursor is outside the menu box, which is
  always the case with posted background input (the real cursor never moves),
  so there must be no post-right-click human pause before the row click; if
  the menu vanishes or its rows change before the click, `_click_loot_at`
  re-opens it right away (bounded right-click retries) instead of returning
  and wasting the loot wait. An older jar without `menu` falls back to the
  first Take row (~23-31 px below the click). When the plugin exposes menus
  but the open menu has no matching Take row (e.g. a cow covers the drop) the
  bot cancels the menu instead of blind-clicking, and it never uses the old
  fixed-offset fallback with a current jar. Each remaining pickup re-reads its
  live Target Lens screen point before hovering (the camera follows the
  player, so taking one drop shifts the rest); pickup hover points and drop
  order are lightly jittered; pickup verification polls the feed for a
  distance-scaled 3-8 s (the character may walk to the drop before taking it),
  ignores other players' drops (`owner == 2`) on the same tile and accepts
  either the stack disappearing or its owned quantity shrinking; if the player
  has not moved for 2.6 s and the item is unchanged, verification fails fast
  so the wait loop can retry. It must finish loot/wait before acquiring the
  next monster and must not loop forever if a drop stays in the feed.
- Break UI wording/grouping: `Scheduled break: after [min] to [max] minutes,
  for [min] to [max] minutes (both 0 = off)`, both ranges persisted as
  `"min-max"` in `break_after`/`break_for` (legacy single values load as
  `value-30`..`value+30`, min 1). Each long break picks a random interval
  inside the after range and a random duration inside the for range. Scheduled
  long breaks log out before the pause and log back in afterwards across
  combat, woodcutting, fishing and travel; combat waits for the active fight
  and post-combat logout delay to clear first, a failed logout aborts the run
  (never idles online), and stopping during the break leaves the character
  logged out and aborts the run. `RunTimer` (`antiban.py`) tracks total
  elapsed, active time and **antiban time** (scheduled long breaks, short idle
  breaks, world hops and explicit human action pauses; ordinary bot sleep /
  fight / scan / loot / bank / reaction waits are active, not antiban); the GUI
  shows a live ticking `Active / Antiban time / Elapsed` readout and final
  `BotStats`/`Tally` summaries include all three.
  Idle breaks have `Idle break: after [min] minutes, for [sec] seconds (0 =
  off)` fields in the same Antiban tab (short breaks ±25% around them; both 0
  disables them; use the same fields on combat, woodcutting, fishing and
  travel).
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
  after/for, idle break after/for, occasional camera rotation checkbox, and the
  editable PlayerSense card/dialog). Keep shared antiban controls in the
  Antiban tab and bot options in the Bot tab; persist all of them.
- GUI Run Settings and per-bot options persist through
  `opencvbot_data/gui_settings.json` (`storage.load_gui_settings` /
  `save_gui_settings`); saved on Start, Back to bots, window close, and text
  option fields save on FocusOut/Return (monster and loot list text included).
- Keep humanisation and anti-pattern measures intact (PlayerSense profile
  incl. editable traits/re-roll, `mouse_speed_bias` input speed,
  WindMouse/`human_path`, randomised timing, occasional longer human action
  pauses (`AntibanPolicy.action_pause_delay`: ~12% of actions add
  `long_pause` 2.0-6.5 s before the next tree/cast/fight/travel click, logged
  as `human pause`, scaled by PlayerSense `long_pause_bias`; no pauses during
  an active fight or mid-chop), no random camera sweeping while
  idle under Target Lens feed except the opt-in occasional camera rotation
  (left/right arrow keys, random angle up to 180?, no pitch tilt), idle breaks,
  long breaks).
- `tutorialisland/` + `experiments/tutorial_island/` ? TI-001/TI-002/TI-003/TI-004/TI-005 standalone Tutorial
  Island Agent Lab (read-only live observation plus explicit user-initiated
  shared login support, QH-001/002-backed
  curriculum/benchmark, optional recorded reference guidance) and its
  manifest-hashed curriculum, authorized simulation, real SuperHehe
  capture/annotation and capture plan. See `tutorialisland/README.md` and
  `docs/research/ti-001-quest-helper-discovery.md` and
  `docs/research/ti-002-quest-helper-integration.md` and
  `docs/research/ti-003-shared-session.md` and
  `docs/research/ti-004-continuous-curriculum.md` and
  `docs/research/ti-005-real-session-evidence.md`.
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
  rebuild/install jar, restart RuneLite, rebuild exe. Questing NPCs/objects
  are exported in the additive `quest_npcs`/`quest_objects` arrays (generic
  `npc`/`object` categories, 22-tile radius, cached at the object refresh
  cadence, never drawn by the overlay).
- **New quest script**: add a `QuestDefinition` of `QuestStep`s in
  `opencvbot/questing/definitions.py` (independent `verify` predicates where
  possible, explicit `options` indices for dialogue choices, world coordinates
  for walks/interactions) and add it to `QUESTS`; add definition/engine tests
  in `opencvbot/tests/test_questing.py`; update docs and rebuild the exe.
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
