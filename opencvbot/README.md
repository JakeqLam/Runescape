# opencvbot — OpenCV OSRS bot suite

Tkinter control panel + five selectable bots built on live Target Lens telemetry,
humanised mouse input and optional hover-tooltip verification from RuneLite.

| Bot | What it does |
| --- | --- |
| **Combat Fighter** | Picks monsters from the Target Lens feed/lens boxes (or screen CV fallback), hover-verifies the tooltip, confirms the attack, tracks the kill by NPC index, and loots drops from the OSRS Wiki loot database via the Target Lens item lens. |
| **Woodcutting** | Uses Target Lens tree objects when available and clicks each tree's exported hit point directly (sticky target until depleted, fresh feed re-check before every click), or falls back to foliage colour detection + `Chop down Oak tree` / `Chop down Tree` tooltip verification. When the inventory is full it banks at the nearest walkable bank like the fishing bot (deposits everything, finds and clicks the axe icon in the bank grid to withdraw it, walks back). Startup ~45° camera like combat/fishing. |
| **Fishing** | Fishes any reachable visible Target Lens fishing spot (all spot/action types, optional action filter), confirms casts, follows moved spots, and banks at the nearest walkable bank when the inventory fills — including gate/door pathing, deposit and the return walk. |
| **Travel** | Replays a recorded **route** between cities: minimap clicks stored relative to the minimap centre + screen clicks for doors/obstacles, with humanised timing. |
| **Questing** | Clean-room WaspQuests-style sequential quest state machine for **Tutorial Island**, **Ernest the Chicken** and **Romeo & Juliet**: typed steps (walk, talk, clicked dialogue options, NPC/object interaction, loot, combine/use items) with independent completion predicates and bounded retries. Uses Target Lens player/inventory/quest NPC/object/ground-item/menu telemetry and humanised mouse clicks only (no keybinds). |

> **Use at your own risk.** Automation violates Jagex's rules and can get your
> account banned. Breaks, PlayerSense and humanised movement only reduce obvious
> patterns; they do not make botting safe.

## Quick start

```powershell
# Control panel from source (or double-click dist\OSRS OpenCV Bot.exe)
uv run --locked python -m opencvbot.gui

# Combat CLI (F12 / Ctrl+C stops; --pid binds to one RuneLite client)
uv run --locked python -m opencvbot.tools.run_bot --monster goblin
uv run --locked python -m opencvbot.tools.run_bot --background --monster goblin
uv run --locked python -m opencvbot.tools.run_bot --pid 20888 --monster goblin

# Capture a monster hover word (adds it to the combat picker after Refresh)
uv run --locked python -m opencvbot.tools.capture_hover --at 886,392 --name chicken

# Checks and rebuilds (close a running exe before rebuilding)
uv run --locked pytest -q opencvbot/tests
uv run --locked ruff check opencvbot --no-cache
powershell -ExecutionPolicy Bypass -File runelite_plugin\build.ps1 -Install
powershell -ExecutionPolicy Bypass -File opencvbot\build_exe.ps1
```

The game must be logged in and RuneLite visible (not minimised). The rebuilt
one-file exe is `dist\OSRS OpenCV Bot.exe` (~68.2 MB, windowed, no console).

## Target Lens plugin integration

`opencvbot/runelite.py` installs the bundled plugin and launcher agent and
configures RuneLite's launcher settings, but **never launches RuneLite itself**:

- copies `opencvbot/assets/target-lens.jar` →
  `%USERPROFILE%\.runelite\sideloaded-plugins\target-lens.jar`;
- installs `target-lens-agent.jar` and downloads/caches the full
  `runelite-api-<version>.jar` + `jagexauth-0.3.jar` in
  `%USERPROFILE%\.runelite\target-lens-libs` when missing;
- merges `--developer-mode` into `clientArguments` and `-ea` +
  `-javaagent:...\target-lens-agent.jar` into `jvmArguments` in
  `%LOCALAPPDATA%\RuneLite\settings.json` (existing entries preserved).

Start RuneLite from the **Jagex Launcher** (Play → RuneLite) or, for optional
development, `runelite_plugin\run_dev.ps1`. After changing the Java plugin,
run `runelite_plugin\build.ps1 -Install` and **restart RuneLite** so the new jar
loads. See [`../runelite_plugin/README.md`](../runelite_plugin/README.md) for the
JSON schema, overlay colors, reachability and launcher details.

When the plugin feed is fresh, the bot uses it as the primary source; if the
file is missing, stale or malformed it falls back to the screen-only
minimap/motion/colour detector (the Questing bot has no screen-CV fallback and
stops with the standard Target Lens inactive warning). The feed also carries
the open right-click `menu` export, the `inventory` item/slot export and the
collision reachability bit grid (`reach`) used by the dynamic bank walker.
For the Questing bot the updated Target Lens jar additionally exports
`quest_npcs` (generic talkable NPCs) and `quest_objects` (interactable
objects such as bookcases, levers, ladders, stairs, ranges, anvils and
bushes) regardless of the overlay checkboxes; the overlay never draws them.
The plugin's overlay draws enemy boxes cyan
(orange when targeting you) with a `+` crosshair; **Draw target boxes** must stay
on for lens-box vision. Unreachable entries are shown in magenta with an X and
are ignored by the bot.

## Questing (`questing/` + `bots/questing.py`)

- **Sequential step engine:** `opencvbot/questing/engine.py` implements a
  clean-room WaspQuests-style state machine: an ordered tuple of typed
  `QuestStep`s (`TALK`, `CONVERSATION`, `INTERACT_NPC`, `INTERACT_OBJECT`,
  `WALK`, `WAIT`, `CUTSCENE`, `CLICK_ITEM`, `COMBINE`, `USE_ON_OBJECT`,
  `USE_ON_NPC`, `LOOT`, `CUSTOM`). Each step has an optional independent
  completion predicate (`item:`, `not_item:`, `pos:`, `plane:`, `dialogue`,
  `not_dialogue`, `reward`, or Python callable), a timeout, `max_attempts`
  (`> 5` attempts abort unless the step is `optional`) and per-step retries.
  A predicate that is already true skips the action, so partially completed
  quests can be resumed. WaspScripts-style **ahead detection** looks up to six
  steps forward for a positive observable state (`item:`, `pos:`, `reward`)
  and skips intervening unverified conversations/doors/waits as `ahead`,
  stopping at the first unmet observable step; ephemeral dialogue/plane/
  `not_item:` predicates are excluded so they cannot skip steps prematurely.
  WALK steps carry automatic `pos:` predicates and conversations verify
  `not_dialogue` (or their reward item). A final `reward` predicate abstains
  (reported as `completed_unverified`) when no reward notice is verified.
- **Live environment:** `opencvbot/questing/live.py` drives the engine over
  the Target Lens feed and the humanised mouse backend (wrapped by
  `viewport.wrap_for_canvas`, so Stretched Mode/DPI/resizable coordinates are
  logical-canvas based). NPC/object clicks use fresh `screen_hit`/`hit` points
  with reachability and plane checks and right-click menu rows for non-primary
  actions; already-open doors (Close action) are left open, and visible
  targets/items are clicked directly instead of walking to a possibly stale
  script coordinate first. Door `Open` steps count as done once the click is
  sent (clicking a door may walk the character through and auto-close it; the
  following WALK verifies arrival), rather than waiting for a Close state that
  would make the bot bounce back and forth through the door. Ground items
  use the exported `Take <item>` menu row. Inventory items are clicked on the
  measured backpack slots after a mouse click on the inventory tab (never a
  keybind). Long walks reuse `webwalk.walk_to` (doors/gates handled) and short
  moves/repositioning use canvas-anchored minimap clicks (the resizable
  minimap center is 83 px from the canvas top/right; passing the canvas bounds
  avoids the old ~27 px offset that clicked the wrong minimap area). A stalled
  minimap walk clicks a nearby closed door and waits for the character to
  reach/open it before sending another click. Dialogue options and
  Continue prompts are located from the blue option rows in the captured
  chatbox and clicked with the mouse (no Space/Enter keybinds). The updated
  Target Lens jar also exports visible widget text/bounds (`widgets`, cached
  at 5 Hz): dialogue groups 231 (NPC text), 217 (player text), 219 (option
  rows; index 0 prompt headers are ignored) and 193 (sprite/continue text) and
  11 (item/reward message pages) are preferred, so options/Continue are
  clicked at exact widget bounds and `widget_text:<substring>` /
  `widget_group:<n>` / `no_widget_group:<n>` can verify tutorial/dialogue
  state. Tutorial flashing-tab hints (settings spanner, inventory, skills,
  quest journal, equipment, combat, prayer, Account Management, magic, ...)
  are followed by clicking the exported `tabs` bounds (fallback bottom-right
  grid), inventory slots use `inventory_bounds` at any resizable size, and a
  lit `Fire` plus the bank's no-action `Poll booth` are exported in
  `quest_objects`; the blue-pixel detector is only the fallback for older jars
  (lower 65% of the panel so top blue title text such as the Tutorial Island
  "Moving on" hint is not treated as a clickable option).
- **Bundled quest scripts:** `opencvbot/questing/definitions.py` encodes
  clean-room OSRS Wiki walkthroughs for **Tutorial Island** (Gielinor Guide/settings
  -> Survival Expert fishing/cooking -> Master Chef -> Quest Guide + quest
  journal -> mining/smithing -> combat equipment interface/melee/ranged ->
  bank + poll booth + Account Management -> Prayer -> Magic Instructor/Wind
  Strike/Home Teleport), **Ernest the Chicken**
  (Veronica, Draynor Manor items, full B/A/D/B/A/E/F/C/E basement lever/door
  sequence, oil can, spade/compost key, fountain pressure gauge, rubber tube,
  Professor Oddenstein) and **Romeo & Juliet** (Varrock Square Romeo, Leptoc
  mansion stairs/Juliet, Father Lawrence, cadava bushes, Apothecary, potion
  handoff and final Romeo dialogue). The Questing Bot tab exposes a `Quest`
  dropdown (default `Romeo & Juliet`); the Antiban tab keeps the shared
  PlayerSense/short-pause/break controls.
- **Requirements/limitations:** needs the rebuilt Target Lens jar (with
  `quest_npcs`/`quest_objects` and `inventory.items`) and RuneLite restarted
  after `build.ps1 -Install`; ground-item pickup requires **Show ground items**
  (default on). Dialogue choices are selected by their 1-based option row, as
  in WaspQuests, so quests whose option order changes with prior quest history
  (for example the Apothecary) may need the script's `options` adjusted. Live
  target availability always comes from the game feed; quest coordinate/name
  drift after an OSRS update is logged by the failing step id as a retry/abort
  rather than silently skipped. As with every bot here, automation violates
  Jagex's rules and no setup makes botting safe.

## Combat Fighter (`bot.py` + `bots/combat.py`)

- **Lens-box targeting:** detects cyan/orange Target Lens boxes with `+` in a
  fresh viewport capture, matches each to the live feed NPC, filters by layout
  exclusions, the **kill radius**, `reachable`, cached unreachable/rejected spots
  and per-look tried indexes. Targets are chosen randomly with proximity
  weighting toward the cursor **and** the player, preferring stationary NPCs,
  with at most 2 box attempts per look.
- **Kill radius anchored at start:** `Kill radius (tiles from start)` (default
  **8**, 0 = no limit) measures every candidate NPC/item against the player's
  world tile when the bot started (via Target Lens world coordinates), not the
  player's current position. The bot therefore stops chasing monsters as it
  drifts and stays near respawning spots; items outside the radius are not
  looted. The screen-only fallback approximates the radius around the current
  viewport centre (~40 px/tile). The old `max_target_distance` option is gone.
- **Human-like aim and verification:** picks a small random point inside the
  monster hull (capped at ±5 px), smoothly hovers, confirms the tooltip, and
  falls back to the exact `+` crosshair point if the jittered hover misses.
  Target selection keeps a **sticky lock** on the chosen NPC index while it
  stays reachable and alive, follows a moving monster's fresh feed point and
  re-verifies its tooltip through short retries before clicking, and releases
  the lock only after repeated failures or a kill so it does not hop between
  viable targets. A fresh-feed check right before clicking skips targets that
  died, became engaged by another player or became unreachable.
- **Attack confirmation and navigation:** Target Lens exports
  `player.targeting` (current NPC index) and `player.anim`. The bot confirms an
  attack engaged when `player.targeting_index == npc_index`; if the player only
  walked to a spot (or the monster moved while approaching), it waits while
  moving and, once stationary/adjacent, re-hovers the monster at its fresh feed
  position, verifies the tooltip again and re-clicks (up to 5 retries). After
  the reaction pause, a target that shifted >3.5 px is followed to its fresh
  position and clicked there instead of being discarded. Aborted attempts rescan
  immediately (no `between_kills` pause); only real attack clicks get that pause.
- **Kill tracking / one kill at a time:** polls the feed for the NPC index
  disappearing/marked dead (fast polling 0.22-0.34 s, then 0.18-0.30 s once
  engaged). It **never times out and moves on while the tracked NPC is still
  alive/aggroed**: if the NPC is temporarily missing from the feed while
  `player.targeting` still points at it, or if the target becomes temporarily
  unreachable, it keeps waiting/retrying; if the feed vanishes mid-fight,
  tooltip polling around the hit spot runs until the target is gone. If the
  click actually engaged a different live monster (overlapping NPCs at the
  click point) or auto-retaliate switched targets, the bot **adopts the NPC in
  `player.targeting` and finishes it** instead of re-clicking another monster;
  the main loop also refuses to acquire a new target while `player.targeting`
  points at any live/approaching NPC. Target Lens keeps the interacting NPC in
  the feed even if it is momentarily off-canvas so kill checks remain reliable.
  Only after the kill is confirmed does it loot and consider another monster.
  The old `"I can't reach that!"` chat check remains as a safety net and
  blacklists the spot for 60 s.
- **Loot pickup:** Combat's Bot tab has **Loot items (comma-separated)** (`loot_items`, e.g.
  `Coins, Bones, Iron dagger`). When filled it overrides the default loot
  database selection and works even with `any attackable monster`; blank uses
  the monster's default DB drops (coins & valuables; the old Loot to pick up
  dropdown was removed). After a kill the bot uses Target Lens `items` near the
  kill point filtered by the custom names or DB entries, ignoring **`owner=2`
  (another player's private drops)** and unreachable items, and hover/clicks
  at `item.screen_hit` (`[lensitem]` or `[lensitem, lootlist]` log). Every
  pickup is confirmed against a fresh feed snapshot (the stack disappears or
  its quantity shrinks) before it counts. **Wait for loot before next fight**
  (default on) polls for matching drops up to **Loot wait timeout (seconds)**
  (default 5, 0 = check once), right-clicks each loot item (short quick press)
  and clicks the exact **Take <item>** row from the context menu exported by
  the plugin (`menu.entries`, top-to-bottom geometry), re-reading the menu just
  before clicking so moving cows/players cannot shift menu rows under the
  click. OSRS/RuneLite hides a context menu as soon as the real cursor leaves
  it, which is always the case for posted background input, so the row is
  clicked immediately once the menu export is seen (the pacing stays in the
  hover path/settle and right-click press) and a vanished/changed menu is
  re-opened with a quick right-click retry. Looting and its wait finish before
  the next monster is acquired. If the plugin exports menus but the open menu
  has no matching Take
  row (e.g. a cow stands on the drop) the bot cancels the menu instead of
  blind-clicking; with the current jar it never falls back to the old
  fixed-offset click. Each pickup refreshes its live screen point from the
  feed because walking to one drop shifts the remaining drop positions; hover
  points inside the drop tile and drop order are lightly randomized; pickup
  confirmation waits a distance-scaled 3-8 s because clicking Take can walk
  the character to the drop first, ignores other players' drops on the same
  tile and accepts the stack disappearing or the owned quantity shrinking. An
  older jar without menu export falls back to the first Take row below
  `Choose Option` (~23-31 px) and still verifies the pickup. Old
  hover-word/minimap-grid loot probing remains as screen-CV fallback when the
  feed is unavailable and needs a captured hover word per listed item
  (`tools/capture_hover.py --name <word>`). Without a custom list, loot pickup
  is skipped for `any attackable monster` because the loot DB is per monster.
- **Banking:** Combat's Bot tab has only **Bank after kills** (default 25;
  0 = banking off). After that many confirmed kills **or as soon as the
  units, a full inventory is the standard 28-slot backpack) and once not in combat, the bot automatically walks to the nearest
  supported ground-floor bank, deposits, returns to its farming spot, resets
  the counter and resumes combat. Banking never interrupts an active fight.
  Woodcutting and fishing have no bank macro selector or recorder; they bank
  automatically when the inventory is full using the shared nearest-bank
  web-walk trip (deposit everything in one click, then find and click the
  tool/axe icon in the bank grid to withdraw it again).
  - **Automatic nearest-bank trip:** measures the bundled WaspLib web graph
    (`assets/waspweb.graph`, A* over 10,810 world nodes) route length from the
    current position to each supported ground-floor bank — Draynor, Falador
    West/East, Varrock West/East, Edgeville, Grand Exchange, Seers' Village,
    Catherby — and picks the shortest **walkable** one, using reachable
    gate/door detours when the player is inside a fenced pen with a closed gate
    so straight-line proximity cannot pick a bank behind a fence (Lumbridge
    Castle bank is upstairs and Al Kharid needs the toll gate, so they are
    excluded). Gate-detour routes are validated so edges crossing a blocked
    fence are ignored, and a gate whose detour cannot be walked is skipped on
    the next replan instead of looping. While the inventory is full, loot
    pickup/waits are skipped instead of clicking Take on full-inventory drops.
    It
    clicks the resizable minimap (2 px/tile zoom, canvas-anchored at any
    resized window resolution, rotated by `camera_yaw`) toward a far route
    waypoint up to ~26 tiles ahead and waits while the
    character walks instead of re-clicking every second; adds slight
    anti-pattern variation (randomized 20-26.5 tile lookahead, ±1 px minimap
    click jitter, randomized 0.30-0.55 s click gaps, and occasionally an
    alternative near-equal start connection). Minimap clicks are wall-safe:
    targets snap to walkable tile centres, a far target is skipped in favour of
    an earlier route waypoint when the straight line to it crosses blocked
    tiles (so the walker rounds bank walls/corners instead of clicking the bank
    goal across the wall), the click pixel is decoded back to a world tile and
    rejected if that tile is unreachable (OSRS would otherwise walk to the
    nearest reachable tile on the wrong side), and jitter is dropped when it
    would land on a blocked tile. It skips start nodes the
    plugin's collision reachability grid (`reach`) marks unreachable, uses the
    same grid locally to block A* edges through closed gates/fences, re-checks
    upcoming waypoints on fresh snapshots so stale reach data cannot keep
    clicking through a closed fence, walks to a reachable openable gate/door
    (including off-screen gates exported as world-coordinate metadata; prefers
    fence/wall gates over nearby house doors) and opens it before replanning
    when the goal is closed off, polling the fresh feed until the object is no
    longer openable and waiting for the reachability grid to refresh before
    continuing, bans nodes that prove unreachable (never nodes near the goal)
    and replans, and opens closed reachable gates/doors only when the fresh
    grid marks the goal unreachable (a reachable goal retries its normal route
    without stale banned nodes and never triggers random town-door detours). At
    the bank it waits for the interface to
    finish opening, clicks a
    reachable bank booth in the feed, clicks **Deposit inventory** twice (the
    second click is an idempotent retry in case the first landed while the bank
    was still loading), closes the bank with its X button and walks back to
    where the bot started. The bank window is detected dynamically from its
    brown interior rectangle in each captured frame (controls are clicked
    relative to that box), so banking works at any resized resolution with
    humanlike reaction delays and deposit confirmation polling. Disabled on
    upper floors (logs why and retries after a 30 s cooldown). Failed trips
    retry after 30 s.
- **Gates / doors:** Target Lens exports closed gate/door objects with an `Open`
  action; within ~40 tiles they are exported even off-screen as
  world-coordinate navigation metadata (the screen click point is included only
  once visible). When a wanted monster is alive within the kill
  radius but `reachable=false` (blocked behind a gate/door), the bot opens the
  nearest reachable gate/door within range: hover, re-read the fresh feed to
  confirm the object still has `Open`, click it, then wait for the collision
  reachability update before acquiring the now-reachable monster. Gate/door
  clicks have an 8 s per-object retry cooldown and log
  `opened gate/door '<name>' ... to reach monsters`. Requires the Target Lens
  plugin/feed (restart RuneLite after plugin jar updates).
- **Monster picker:** **Monster to kill** is now a free-text input (default
  `goblin`). Typed names are matched case-insensitively against Target Lens NPC
  names (e.g. `cow`, `giant rat`); the dedicated captured hover word is used
  when present, otherwise the generic `Attack` tooltip word verifies the
  tooltip while the name filter keeps the typed target. Type `any` for any
  attackable monster. Add dedicated hover words with `tools/capture_hover.py
  --at X,Y --name <monster> --auto`.
- **Startup 45° player-view camera:** by default the bot sets the camera pitch
  to **2048 units (~45° above horizontal looking at the player)** with a random
  **±3°** offset each start (OSRS 14-bit angle where 16384 units = 360°; 1024
  ≈ 22.5° is flat first-person level, 4096 = top-down). It reads
  `canvas.camera_pitch` from the Target Lens feed and drags the middle mouse
  button (real drag in cursor mode, posted drag in background mode) in a closed
  loop both up/down until the pitch is within tolerance. Adjustments are
  humanised: a short reach pause, imperfect proportional drags with jittered
  grab points, natural settle pauses, and a stall guard instead of repeating
  identical drags. Without feed telemetry it only drags in the raising
  direction (never clamps to the flat end). No
  horizontal turn is made. Controlled by **45° camera at startup** (persisted).
- **Occasional camera rotation:** the Antiban tab checkbox
  **Occasional camera rotation (left/right arrow keys, up to 180 deg)**
  (on by default) periodically looks around roughly every 1-2.5 minutes while
  not fighting: it picks a random left or right turn of a random angle up to
  **180 deg** and rotates the camera using the **LEFT/RIGHT arrow keys**
  (closed-loop with Target Lens `canvas.camera_yaw` feedback when available),
  with **no up/down pitch tilt**. Uncheck to keep the camera fixed. No other
  random mouse/camera movement happens while waiting under an active Target
  Lens feed.
- **Idle behaviour:** when the feed is active and nothing is visible, the bot
  waits quietly (`_feed_idle_wait`; no drift/patrol/camera wandering), with
  configured short idle breaks only. The screen fallback uses minimap NPC/red
  item dots, camera steering/patrol (`pathing.py`, `minimap.py`) and escalating
  hover probes.
- **Humanisation:** `antiban.py` provides `human_path` (Fitts timing, cubic
  Bezier curves, minimum-jerk velocity, tremor, overshoot/correction),
  WindMouse compatibility, `HumanMouse` cursor mode, `BackgroundMouse` posted
  input, `AntibanPolicy`, short `BreakScheduler` and `LongBreakScheduler`;
  PlayerSense's `mouse_speed_bias` scales the input speed. Loot pickup uses
  slower hover movement (`loot_hover_speed`), longer post-hover settle/dwell
  and post-pickup pauses with occasional longer pauses between drops so
  chain-looting is not robotic. All bots also occasionally add a longer
  human pause before the next action (next tree/chop, fishing cast, fight
  target or recorded travel click): by default ~12% chance of
  `long_pause` = 2.0-6.5 s (scaled by PlayerSense `long_pause_bias`), logged
  as `human pause: waiting Xs before the next ...` and counted as antiban time.
- **Idle breaks:** the Antiban tab exposes `Idle break: after [min] minutes,
  for [sec] seconds (0 = off)` (defaults 4 min / 15 s). Short idle breaks are
  randomly **?25%** around those values and honoured by combat, woodcutting
  and travel; setting both to 0 disables them.
- **Scheduled breaks:** GUI row `Scheduled break: after [min] to [max]
  minutes, for [min] to [max] minutes (both 0 = off)`. Each break waits a
  random time inside the after range and lasts a random time inside the for
  range (minimum 1 minute); ranges are persisted as `min-max`. Legacy single
  values load as `value-30`..`value+30`. Combat, woodcutting, fishing and
  travel log out for each scheduled long break, wait with the character
  offline, log back in when the break finishes, and then resume. In combat the
  break waits for the active fight and logout delay to clear first; a failed
  logout aborts instead of idling online. Short idle breaks stay in game.
- **World hopping:** the Antiban tab has **Hop to a new world after each
  scheduled break** plus a fixed **Hop timer: every [min] min (0 = off)**.
  Both use the in-game logout-panel World Switcher via read-only widget bounds
  exported by the updated Target Lens feed. The plugin reads RuneLite's
  official world list in the background and only marks normal free-to-play
  worlds as safe (excluding members-only, Total Level/Skill Total, wilderness,
  PvP/High Risk/Bounty, Deadman/seasonal/restricted and full worlds); the bot
  picks a different safe world, waits for combat/logout delay, and resumes
  after the new world's game feed is live. If no safe world is on the current
  page it scrolls the world-switcher list with the mouse wheel, ignoring
  clipped rows, and clicks the in-game `Switch world` confirmation when it
  appears. A failed hop is logged and the session continues.
- **Death failsafe:** every bot checks the Target Lens feed for the local
  player being dead (`player.dead`, zero health where the plugin provides it,
  or zero boosted Hitpoints). On death it logs a `DEATH:` line, logs out with
  a short retry loop (never leaving the character online), and stops the
  session even if the user Stop/F12 races the logout.
- **Mouse feedback:** small/drift bot mouse moves are annotated in the log as
  `[antiban] moving mouse a little.` and a click-through red dot follows the
  bot's virtual mouse position over the game canvas (especially useful in
  background mode, where the real OS cursor does not move).
- **Run timer:** the GUI shows a live ticking `Active / Antiban time / Elapsed`
  readout, plus a live `Break MM:SS left` countdown while a scheduled long
  break is active. `RunTimer` (`antiban.py`) counts scheduled long breaks,
  short idle breaks, world hops and the occasional explicit human action
  pauses as **antiban time**; ordinary bot waits (fight/tracking waits, scans,
  loot/bank/reaction delays, startup camera settling) remain **active** time,
  so `active = elapsed - antiban`. Final `BotStats`/`Tally` summaries include
  `elapsed`, `active` and `antiban` seconds.
- **Observability:** `observability.py` publishes per-run atomic
  `runs/<session_id>.json` snapshots plus a single-owner legacy
  `runtime_status.json` mirror (OS lock with owner takeover), bounded
  `logs/app.log` (cross-process lock), and per-session structured
  `logs/sessions/*.jsonl` journals. Heartbeats describe liveness only;
  `last_activity_at` tracks logs/diagnostics; explicit `progress()` advances
  `progress_seq` / `completed_work` / `last_progress_at`. Reads verify process
  start time (`process_identity_ok`) to detect PID reuse. GUI, worker, and CLI
  share the infrastructure; secrets are redacted and telemetry failures never
  crash the app. See [`docs/observability.md`](../docs/observability.md) for
  the supervisor-ready contract, assessment, validation and limits.
- **PlayerSense:** `playersense.py` persists a per-account profile in
  `opencvbot_data/player_sense.json`; deterministic traits tune `AntibanPolicy`
  timing/mouse speed, and the GUI logs a `PlayerSense ...` summary at start.
  The Antiban tab **Edit PlayerSense...** dialog lets you adjust every trait
  multiplier (clamped to its range), save edits, or re-roll a fresh random
  profile like RuneMate's PlayerSense.

## Login / logout handler (`login.py`)

`opencvbot/login.py` drives the normal RuneLite login screen using the same
humanised mouse backends as the bots: `Play Now` -> lobby -> `Click Here To Play`
-> in game, with recovery from the disconnected dialog (`OK` -> `Play Now`), and
an optional logout flow (`minimap X` -> `Click here to logout`). It reads the
fresh Target Lens `game_state` as a hint but still classifies the captured frame
so it knows which control to click; a direct visual state always wins over a
transient feed value. `LoginHandler.is_logged_in()` (and the module-level
`is_logged_in(hwnd, ...)` helper) returns a boolean logged-in check;
`logout_login_break(...)` / `LoginHandler.take_break(...)` provide the reusable
logout → interruptible break → login cycle used by scheduled long breaks. If
the break is stopped, the bot stays logged out and does not resume.
`world_hop_window(...)` / `LoginHandler.world_hop(...)` open the logout panel
and click the read-only widget coordinates exported by Target Lens to switch to
a different safe world. `logout_after_death(...)` is the retrying logout used
by the death failsafe.

The control panel's main status card has a **Log in to game** button. The module
is also available from the CLI:

```powershell
uv run --locked python -m opencvbot.tools.login
uv run --locked python -m opencvbot.tools.login --logout --settle-ms 5000
uv run --locked python -m opencvbot.tools.login --background
```

It never launches RuneLite and never handles Jagex account credentials —
authenticate manually in the Jagex Launcher/panel first. F12 stops a run.

## Control panel (`gui.py`)

- **Single Rune slate interface (UX-005):** Legacy V1 is retired. The obsolete
  `LegacyBotApp` UI, interface selector, persisted `interface` preference and
  `--interface` override were removed; `--interface` exits with a clear retired
  message. Existing `gui_settings.json` run settings, bot options, client
  binding and legacy break ranges still load in the sole Tkinter interface, and
  the old `interface` key is dropped on the next save. Every session, client,
  recorder and timer method comes from `RuntimeControllerMixin`.
- **Top command deck:** a fixed top bar holds **Total elapsed** first, then
  **Active** and **Antiban** time (`HH:MM:SS`), lifecycle state,
  **Start**/**Stop**, the activity selector, phase badge and the
  connected-client button. Beneath those rows is a 30px **Time until break**
  bar showing the live countdown to the next scheduled long break, the
  remaining time during a break (`On break`), or `Off`/`—` when disabled or
  idle; the scheduler reports its actual random next-break timestamp to the
  GUI, so the countdown matches the bot rather than a fixed guess. F12 still
  stops a running session; there is no footer action bar and no fabricated
  Pause action. Opening the client button (or the setup band's **RuneLite
  client…** button) opens a dialog with visible window selection, **Refresh**,
  **Bind PID** with numeric validation, **Log in to game** and asset status.
- **Compact vertical OSRS activity rail:** a fixed rail sits to the left of the
  scrollable workspace under the top deck, with an `OA` mark and labelled tiles
  for Combat, Wood, Fish, Travel and Quest using bundled OSRS sprites (Travel
  uses the Agility sprite; Questing uses a text fallback). It stays in sync
  with the top activity selector, reloads that activity's options, and locks
  together with the selector during an active session or preview fixture.
- **Setup band at the top:** activity configuration and antiban/timing are
  collapsible groups side-by-side at the top of the page, above session state,
  the skill card and the workspace. Below 1080 px the groups stack. Activity
  configuration preserves every existing bot option (combat
  monster/loot/bank/kill radius/camera, woodcutting tree/radius/bank/camera,
  fishing action/bank/camera, travel route/repeat plus route recorder/refresh
  choices); antiban preserves input mode, scheduled break ranges, idle breaks,
  world hopping, camera rotation and the PlayerSense dialog. Contextual `i`
  buttons open keyboard-dismissible help instead of permanent help walls.
  Rune Slate conventions are captured in
  `.opencode/skills/rune-slate/SKILL.md`.
- **Runtime health (read-only presentation):** `opencvbot/dashboard.py` is a
  pure adapter over the existing observability status/journal, `RunTimer`,
  Target Lens feed and Win32 client binding. It separates heartbeat freshness,
  verified-progress freshness, client connectivity, observation freshness and
  unavailable telemetry; a fresh heartbeat never marks stalled progress or a
  stale feed healthy. Missing values stay `Unavailable`/`—` (never fabricated
  zeroes). No gameplay, input, agent-policy or recovery behavior is added.
- **XP / skill card:** bundled original OSRS Wiki skill
  icons (24 PNGs under `opencvbot/assets/skills/` with `ATTRIBUTION.md`, including Sailing),
  exact OSRS XP-to-level table, level/progress-to-next/XP remaining, session XP
  and XP/hr over total elapsed. Live observations come from the read-only
  `skills` block in the Target Lens feed (OBS-001: cached ~1 Hz; rebuild/install
  the bundled plugin jar and restart RuneLite to load it). The GUI
  captures a per-session, per-character baseline from the first fresh
  observation once a session starts, derives observed session XP against that
  baseline, keeps last-known values marked **STALE** if the feed disappears,
  freezes the final skill observation for the completed session's Review view
  (later manual play cannot rewrite final XP), and resets the baseline for a
  new session or different character. Multiple
  observed skills render as compact extra rows (skills with observed session
  gains); combat selects the combat skill with the largest observed session
  gain instead of hard-coding Strength. Pre-session views may show real
  levels/XP with no fabricated session gain; travel has no skill tracking.
  Values are **observed during the session**, not proof the bot alone caused
  them (manual play/other clients can contribute). The adapter still accepts
  optional `metrics.skills` / `details.skills` observations
  (`{skill: {xp, session_start_xp, observed_at_epoch, level?, boosted?}}`), and
  an older plugin jar or missing field shows unavailable instead of inventing
  XP.
- **Session state & review:** the state strip shows lifecycle, phase, current
  operation, **Lifecycle state age** (time since the last Telemetry
  `state_change` / `session_start` journal timestamp; fallback
  `status.updated_epoch`, distinct from verified progress age) and runtime
  health/reason.
- **Flow & review:** the dashboard follows `Configure -> Monitor -> Review`.
  During monitoring, nonessential configuration groups collapse to compact
  summaries; after Stop/Complete/Error a session review band presents final
  elapsed/active/inactive, activity count, verified outcomes and errors from
  existing telemetry, while configuration reopens for another session. Design
  tokens, discovery notes and changelog live under `docs/ui-draft/`.
- **Structured workspace:** **Activity log** is a searchable structured table
  (timestamp, severity, source, message; severity/source filters, copy,
  filtered JSON export, view-only clear — never deletes `app.log`/journals).
  **Diagnostics** shows heartbeat age, last verified progress age, client
  connection, Target Lens feed/observation freshness, errors and buffered
  event count independently; FPS and CPU/RSS show `Unavailable — not measured`;
  **Export diagnostics** writes a secret/account-redacted JSON bundle.
- **Preview fixture mode:** `uv run --locked python -m opencvbot.gui --preview
  combat-running` (or `woodcutting-running`, `fishing-running`,
  `stalled-progress`, `disconnected`, `stale-telemetry`, `missing-xp`,
  `multiple-skills`, `idle`, `stopped`) shows explicitly labelled simulated telemetry
  with live binding, Start/Stop and Login locked; it is for visual review/tests
  only and never connects to RuneLite or performs game actions.
- **RuneLite client binding:** the top-bar client dialog lists every game
  window as `PID <pid> · <title> · <size>`, or binds a manually entered PID
  after validating it against the currently visible windows. The selected
  client (remembered in `gui_settings.json`, or preselected with
  `OPENCVBOT_CLIENT_PID=<pid>` / `app.select_client(pid=...)`) is used for
  status, Start, Log in to game and recording. The shared Target Lens feed is
  filtered to that window's character name with a short cache so interleaved
  writes from another client do not flip the bot onto the wrong feed.
- **Recorder dialog:** Travel **Record new route** opens a small topmost dialog;
  record real mouse clicks in RuneLite, press F9 or Stop & save. Clicks carry
  their delays; manual clicks use WindMouse timing with jittered delays. Combat,
  woodcutting and fishing banking are fully automatic and have no recorder.
- **Persistent settings:** Antiban options (input mode, scheduled break
  after/for, idle break after/for, world-hop after-break/timer, occasional
  camera rotation) and every bot
  page's option values are saved in `gui_settings.json` on Start, Stop,
  activity change, window close, and when a run-setting field loses
  focus/Enter. When frozen the folder is the stable per-user
  `%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data` (so exe rebuilds no longer
  wipe break settings; legacy `dist\opencvbot_data` is migrated); running from
  source uses repo-root `opencvbot_data/`. `%OPENCVBOT_DATA%` overrides the
  folder. Missing/corrupt files fall back to defaults.
- **Storage:** `storage.py` reads/writes `gui_settings.json` and
  `macros.json` in the same user data folder.
- **Input modes:** cursor `SendInput` (game must be foreground; own panel
  pauses instead of stealing focus) or background posted messages (game can be
  unfocused; real cursor must stay off the RuneLite window or background mode
  pauses). Background mode is **not** a lower-risk input method.

## Woodcutting (`bots/woodcutting.py`)

- **Target Lens trees:** Target Lens always exports choppable trees up to 40
  tiles (even when the **Show choppable trees** overlay checkbox is off — the
  checkbox only hides green boxes). Reachable exported tree objects with a
  `Chop down` action inside the **Tree radius (tiles from start)** option
  (default 30; 0 = no limit) and matching the **Tree type (any = all
  trees)** option (`any` = every species; dropdown also lists specific types:
  `tree` = plain "Tree" only, `oak`, `willow`, `maple`, `yew`, `magic`,
  `redwood`, `teak`, `mahogany`, `arctic pine`, `blisterwood`, `jungle`) are
  clicked **directly at their exported hit point** via the Target Lens fast
  path — no tooltip check is needed (background
  posted messages do not reliably trigger RuneLite hover tooltips). The chosen
  tree stays selected until it is depleted/unreachable; the feed is re-read
  right before every click with slight jitter, and the bot polls while chopping
  or walking instead of spamming clicks. No usable tree → quiet wait (plus
  opt-in occasional camera rotation), with a log explaining whether the feed
  has no choppable trees (old jar / nothing in view) or trees were filtered by
  reachability/radius.
- **Fallback detection:** when the Target Lens feed is missing/stale, canopy
  foliage HSV mask/connected components are ranked by size and proximity and
  hover verification confirms tree tooltips using the captured `oak` / `tree`
  templates, plus the generic **`chop`** template (`chop.png` is the shared
  "Chop down" prefix of every species tooltip) so **any** and every specific
  species choice (even without its own captured tooltip, e.g. willow/maple)
  can verify any tree species (Oak, Willow, Maple, Yew, Magic, ...) on the
  fallback; the **Tree type (any = all trees)** option also filters Target
  Lens tree object names by the selected type (`tree` = plain "Tree" only,
  `oak`, `willow`, `maple`, `yew`, `magic`, `redwood`, `teak`, `mahogany`,
  `arctic pine`, `blisterwood`, `jungle`, or `any`/`all` = every choppable
  tree type).
- **Chopping and banking:** reaction pause → direct click on the Target Lens
  tree hit point → poll while walking/chopping → next tree when the chosen tree
  is depleted (the feed stops listing a `Chop down` tree once it is a stump).
  If the character wanders beyond the start-anchored search radius (or no
  usable tree is in range while standing away from the start), it web-walks
  back to the start spot (`woodcutting: walking back to the chopping spot`).
  A failed bank booth click retries alternate booth hull points and keeps the
  same bank for the next retry (so a transient booth/open failure does not
  send the bot to a far-away fallback bank). When the Target Lens
  feed reports a full inventory the bot takes the same dynamic nearest-bank trip
  as fishing: web-walk to the nearest supported ground-floor bank (opening
  gates/doors), click a reachable bank booth, click **Deposit inventory** once,
  find the axe icon in the visible bank grid by template matching and click it
  to withdraw it again (sweeping the bank scrollbar when needed; no typing or
  bank search), close the bank and web-walk back to the chopping spot. If the
  inventory is full and banking is disabled the bot stops; an axe equipped or
  in the inventory works, and a failed withdrawal after depositing stops with a
  clear error instead of chopping without the axe. There are no `chop_seconds`
  or `bank_macro` options and no bank macro recorder.
- **Camera and antiban:** startup sets the same ~45° player-view pitch as combat
  and fishing (pitch ~2048, random ±3°; toggle **45° camera at startup**); the
  Antiban tab has the same shared controls (input mode, scheduled break ranges,
  idle breaks, opt-in occasional left/right camera rotation when no tree is
  visible, PlayerSense). While skilling, the bot also selects the **inventory
  tab with a mouse click** (start, after banking and periodically ~45-90 s,
  using the measured fixed/resizable tab coordinates — never a keybind).

## Fishing (`bots/fishing.py`)

- **All fishing spots:** uses the Target Lens feed's `fishing` category NPCs
  (with fallback action detection: Small net, Big net, Bait, Lure, Cage,
  Harpoon, Use-rod). The optional **Fishing action filter** can restrict to one
  action; `Net` and `Small net` are aliases; default `any` fishes every
  reachable visible spot. Fishing spots on water count as reachable when a shore
  or dock tile within 2 tiles is reachable (the plugin and bot both apply this). The current spot stays
  sticky while valid; if it moves/disappears the nearest visible reachable spot
  (with small anti-pattern variation) is chosen.
- **Casting:** re-reads the feed before each click (small ±2 px jitter, human
  reaction pause/path), confirms the cast via `player.targeting` matching the
  spot (fallback: fishing animation), waits while fishing, and re-acquires when
  the spot relocates. A short human grace pause follows active fishing stopping
  (longer while the same spot is still visible) instead of insta-clicking every
  flicker. Failed casts retry from a different point inside the spot's projected
  hull; after two consecutive misses the spot is ignored briefly and another is
  chosen, so an occluded/glitched spot cannot cause endless click spam. Counts
  casts and approximate fish caught from inventory growth.
- **Camera:** startup sets the same ~45° player-view pitch as the combat bot
  (pitch ~2048, random ±3° offset, toggle **45° camera at startup**, default on)
  via Target Lens `camera_pitch` feedback; uses real middle-drag in cursor mode
  and posted middle-drag in background mode.
- **Inventory tab:** while fishing, the bot clicks the inventory tab with the
  mouse (measured fixed/resizable coordinates, never a keybind) at start, after
  banking and periodically (~45-90 s) so the backpack stays visible.
- **Banking when full:** with **Bank at nearest bank when inventory is full**
  enabled (default), uses the same dynamic banking path as combat: nearest
  walkable bank via the web graph (closed gates/doors opened, smooth arrow-key
  camera turn toward off-screen gates), clicks a reachable bank booth, clicks
  "Deposit inventory" once to bank everything, then takes the fishing
  tool/supplies (nets, rods, harpoons, pots, bait, feathers) back out by
  template-matching each tool's inventory icon against the visible bank grid
  cells and clicking the matched cell (no typing or bank search; stack
  supplies use the "All" withdraw mode, restored to "1" afterwards). If the
  gear is below the visible rows the bot sweeps the bank scrollbar arrows (up
  to the top, then down to the bottom), matching every view. If the plugin
  feed has no per-slot inventory details or an inventory icon template cannot
  be recorded it skips the deposit so the net is not banked without being
  restored. A failed withdraw after the deposit stops the run with a clear
  error instead of fishing without a tool. A failed bank trip retries after
  30 s; a failed walk back retries only the return walk.
- **Antiban/breaks:** humanised mouse paths, PlayerSense traits, random reaction
  pauses/jitter, short idle breaks, scheduled long breaks (logout before, login
  after), and opt-in occasional left/right camera rotation up to 180° (no pitch
  tilt) when no spot is visible.

## Travel (`bots/travel.py`)

- Replays recorded routes repeatedly: clicks inside the minimap circle are stored
  as `(u, v)` offsets from the minimap centre (normalised by minimap radius), so
  they stay valid across window sizes; other clicks are stored as client
  width/height fractions (doors, obstacles, UI buttons). Delays are jittered
  ±12% and movement uses the selected input backend.

## Project layout

```text
opencvbot/
  gui.py               # Rune slate dashboard: top timer/actions/setup, client modal, logs
  login.py             # RuneLite login/logout screen handler (Play Now/lobby/disconnect/logout)
observability.py     # reusable atomic status/heartbeat/log/session-journal telemetry
  bots/
    __init__.py        # registry: list_specs() -> [combat, woodcutting, fishing, travel]
    base.py            # BotSpec, OptionField, BotRunContext, Tally, hover-word helpers
    combat.py          # Combat runner: options + GoblinBot wiring
    fishing.py         # fishing spots/casts + shared camera/bank config
    woodcutting.py     # tree candidates + chopping + axe-safe auto banking
    world_runner.py    # shared startup camera, web-walk bank trips, icon withdraw
    travel.py          # recorded route playback
  bot.py               # GoblinBot combat loop, lens boxes, attack tracking, loot, breaks
  banking.py           # auto bank options, dynamic bank-window detection + responsive controls
  webwalk.py           # WaspLib web-graph A* + live-feedback minimap walking
  lens.py              # target-lens cyan/orange box + crosshair detector
  plugin_feed.py       # typed reader/validator for ~/.runelite/target-lens.json
  playersense.py       # persistent per-account behavioural profile
  runelite.py          # plugin/agent install + RuneLite/Jagex Launcher configuration
  antiban.py           # human_path, WindMouse, HumanMouse/guard/policy, break schedulers
  background.py        # posted-message (PostMessage) mouse backend + posted camera drags
  input.py             # SendInput mouse/keyboard primitives
  win32.py             # window discovery/focus/capture, AWT canvas lookup, key state
  layout.py            # HUD exclusion zones and minimap geometry
  viewport.py          # Stretched Mode logical-canvas mapping + normalized frames
  minimap.py           # minimap NPC/item dots, projection/steering/patrol math
  candidates.py        # zoom-agnostic motion + multi-scale colour candidates
  vision.py            # template matcher, NMS, gold-blob detector, annotation
  hover.py             # hover word templates (+@variants), masks, masked NCC
  probe.py             # HoverScanner + VerifiedTarget
  chat.py              # chatbox "I can't reach that!" detection
  loot.py              # loot DB loader + select_loot by mode
  macro.py             # MacroRecorder/play_macro (minimap + screen clicks)
  storage.py           # user data dir, gui_settings.json, macros.json
  pathing.py           # SearchPath camera/pause search behaviour
  tools/               # run_ui, run_bot, capture_hover, capture_template,
                       # detect_preview, update_loot_db
  assets/              # hover words, templates, chat template, loot_tables.json,
                       # waspweb.graph, icon.ico, bundled target-lens*.jar
  tests/               # pytest suite + live/reference fixtures
opencvbot_gui.spec, build_exe.ps1   # PyInstaller one-file GUI build
runelite_plugin/       # Target Lens Java plugin + launcher agent + build/run scripts
```

### Adding content

See [`../README.md`](../README.md) and [`../AGENTS.md`](../AGENTS.md) for what a
new bot/asset/plugin field needs. In short: add a `BotSpec` under `bots/` and
register it; add hover/template assets with the capture tools; parse new plugin
JSON in `plugin_feed.py` with backward-compatible defaults; add focused tests
using `object.__new__(GoblinBot)` with mocked capture/mouse/feed where possible.

## Assets and capture tools

- **Hover words** (`assets/hover/`): `attack.png`, `goblin.png` (+
  `goblin@live.png` variant), `oak.png`, `tree.png` and their derived masks.
  `HoverVerifier` loads `<label>.png` / `<label>@variant.png` and uses
  `<stem>_mask.png` if present; missing masks are derived from glyph pixels.
  Search band is pixel-anchored (`x 0–840, y 22–68`); templates are tried at
  horizontal scales `0.98 / 1.0 / 1.04` with masked zero-mean NCC.
- **Capture tools:** `tools/capture_hover.py` hovers a point, saves the tooltip
  strip and slices a word (or `--auto` slices the monster name after `Attack`);
  `tools/capture_template.py` saves sprite templates; `tools/detect_preview.py`
  runs offline/live detection previews; `tools/update_loot_db.py` refreshes
  `assets/loot_tables.json` from the OSRS Wiki API.
- **Templates** (`assets/templates/`): `goblin_*.png` sprite templates used by
  `TemplateMatcher`/`GoblinVision`; the label is the prefix before `_`.
- **Loot DB** (`assets/loot_tables.json`): goblin, chicken, cow, giant rat,
  giant spider, duck; modes are `Coins only`, `Coins & valuables (skip bones)`
  (default), `All drops (including bones)`.
- **Chat template** (`assets/chat/reach_fail.png`): `"I can't reach that!"`.

## Tests and builds

- Test suite: `opencvbot/tests` (151 tests at the latest run). Live-window
  tests skip when RuneLite is closed or minimised.
- `runelite_plugin/build.ps1 [-Install]` compiles Java 11 sources against the
  installed RuneLite jars, builds `target-lens.jar` + `target-lens-agent.jar`,
  copies them into `opencvbot/assets/`, and with `-Install` sideloads the plugin
  and agent into `%USERPROFILE%\.runelite/`.
- `opencvbot/build_exe.ps1` runs the plugin build, clears `build/` and `dist/`,
  and builds `dist\OSRS OpenCV Bot.exe` with PyInstaller using
  `opencvbot_gui.spec`.

## Known limitations

- **Recorded navigation:** recorded travel routes are still recorded clicks,
  not world-map pathfinding; if the camera rotated or the route obstacles
  change, re-record them. Combat, woodcutting and fishing nearest-bank trips use
  live world-coordinate walking from `assets/waspweb.graph` on ground-floor
  areas at any resized window resolution (no stairs/upper-floor banks), deposit
  the inventory in one click and withdraw fishing gear/axe by clicking its icon
  in the bank grid.
- **Loot pickup:** needs a named monster for the loot DB; old fallback pickup
  requires per-item hover words. Target Lens item lens needs no item words.
- **Resolution/scaling:** HUD masks, hover band, minimap geometry and chat
  template are pixel-anchored for tested RuneLite sizes; changing interface
  scaling/DPI requires recapturing hover words and re-measuring constants.
  RuneLite's Stretched Mode (Fixed - Classic logical 765x503 canvas drawn
  scaled up into the actual AWT canvas, e.g. 1092x718) is supported for combat
  (`GoblinBot`) via `opencvbot/viewport.py`: mouse coordinates are mapped from
  logical feed pixels to the stretched canvas and captured frames are
  normalised back to the logical canvas before vision/tooltip matching.
  Recorded travel routes are still fixed recorded clicks and may need
  re-recording under Stretched Mode; combat, fishing and woodcutting use the
  wrapped logical-canvas capture/mouse path. The RuneLite window must still be
  visible (not minimised) for captures; when minimised the bot pauses and logs
  a clear message.
- **Target Lens required for vision bots:** combat, woodcutting and fishing
  use Target Lens telemetry (woodcutting/fishing wait for/use exported trees,
  fishing spots and inventory/bank data). When the plugin feed is missing or
  stale they log a clear `WARNING: Target Lens plugin is not active - enable
  the Target Lens plugin in RuneLite ...` at startup and periodically while it
  stays off (the GUI Start also logs the warning and the status line shows
  `Target Lens plugin NOT active`). Fishing waits for the feed; combat and
  woodcutting warn and fall back to screen CV until it becomes active.
- **Plugin feed / jar freshness:** after rebuilding the Java plugin, RuneLite
  must be restarted. If the live feed lacks `player.targeting`, the bot logs an
  outdated-plugin warning and runs without attack confirmation/retry. If the
  feed lacks `menu`/`reach` (older jar), loot falls back to the first Take row
  with feed verification and the dynamic walker uses route-length/blocked-node
  heuristics instead of the reachability grid. Reachability
  is a collision-map flood fill on the current plane; it ignores teleports and
  scripted shortcuts, so the `"I can't reach that!"` chat blacklist remains as a
  fallback.
- **Exe bundles assets:** new hover words/templates or plugin jars require a
  rebuild (or running from source). Saved user data lives in
  `%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data` for the frozen exe (or
  repo-root `opencvbot_data/` from source): `gui_settings.json`, `macros.json`,
  `player_sense.json`. `%OPENCVBOT_DATA%` overrides the folder.
- **Background mode:** leaves the real cursor free but is not lower ban risk;
  background input pauses while the real cursor is over the RuneLite window.
- **Auto-banking layout:** dynamic web-walk banking requires the RuneLite
  resizable layout; in fixed layout the bot logs once and disables banking instead
  of retrying every 30 s. If the game window is moved or resized mid-run, background
  input refreshes its canvas geometry and the bot clears frame-coordinate target
  caches; keep the window stationary for best results.
- **RuneLite must be running, logged in and visible** for live capture/input.
- **Target Lens plugin must be enabled** with **Draw target boxes** on for
  lens-box vision; otherwise the bot can still use the JSON feed hit points (if
  the feed is active) or the screen CV fallback.
