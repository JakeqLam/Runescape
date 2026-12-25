# RuneLite Read-Only Bridge POC — Discovery & Verification (2026-12-25)

Status: **POC working locally, uncommitted**. It is an experimental local harness, not a
RuneLite Plugin Hub plugin and not a Jagex/ToS-approved integration. Account/rules risk remains
accepted explicitly for this harness. The plugin is strictly read-only and loopback-only; it does
not call menu actions, mutate client state, send input, or evade detection.

## What was built

| Component | Path | Purpose |
|---|---|---|
| RuneLite plugin | `runelite-plugin/src/main/java/dev/visionstudio/bridge/VisionStudioBridgePlugin.java` | Reads RuneLite API state/events on the client thread, serves cached JSON on `127.0.0.1:8765` |
| Build script | `runelite-plugin/build.ps1` | Compiles with JDK 11+ against cached RuneLite 1.13.10 jars; optionally installs jar to `%USERPROFILE%\.runelite\sideloaded-plugins` |
| Dev client launcher | `runelite-plugin/run_dev_client.ps1` | Launches RuneLite client directly with bundled JRE + `--developer-mode` + `-ea` |
| Python client/provider | `backend/app/runelite_bridge.py` | Loopback HTTP client, schema/freshness checks, `StateProvider` protocol, plugin provider + fallback wrapper, normalized summary, canvas→client mapping |
| Vision Studio routes | `backend/app/api/bridge_routes.py` | `GET /api/bridge/health`, `GET /api/bridge/state`, `GET /api/bridge/events?since=N` |
| Tests | `backend/tests/test_runelite_bridge.py` | 8 tests: loopback/config validation, HTTP endpoints/errors, freshness/stale/offline, fallback provider, summary extraction, canvas mapping, API routes |

The existing OpenCV goblin loop is unchanged and remains the default. The bridge is exposed
alongside it so migration can be incremental and parity-checked.

## Local environment discovery

- Installed RuneLite launcher: **2.7.5** at `%LOCALAPPDATA%\RuneLite\RuneLite.exe`.
- Installed client: **1.13.10**; cached jars in `%USERPROFILE%\.runelite\repository2`
  (`client-1.13.10.jar`, `runelite-api-1.13.10-runtime.jar`, `injected-client-1.13.10.jar`,
  `http-api-1.2.28.jar`, `gson-2.8.5.jar`, `guice-4.1.0-no_aop.jar`, etc.).
- Bundled runtime: Temurin JRE **11.0.27** at `%LOCALAPPDATA%\RuneLite\jre` (has
  `jdk.httpserver`; no `javac`). No system Java/Gradle/Maven was on `PATH`.
- POC build used a temporary Temurin JDK 11.0.33.1 downloaded to the approved temp dir
  (`...\Temp\opencode\jdk11\...`) solely for `javac`/`jar`; nothing was installed system-wide or
  committed. `build.ps1` accepts `-JdkHome` or `JAVA_HOME`.
- Sideload path: `%USERPROFILE%\.runelite\sideloaded-plugins\*.jar` (created for the POC).

### Developer-mode finding (important)

RuneLite's installed client disables developer mode when launched by the official launcher:

- `PluginManager.loadSideLoadPlugins()` scans `%USERPROFILE%\.runelite\sideloaded-plugins`
  **only when `developerMode` is true**.
- In `net.runelite.client.RuneLite.main`, `developerMode` is true only when
  `--developer-mode` is present **and** `RuneLiteProperties.getLauncherVersion()` is `null`.
- The official launcher sets `-Drunelite.launcher.version=...`, so passing
  `--developer-mode` through the launcher still left developer mode false (verified: no
  side-load log and no bridge port).
- Direct client launch also requires assertions enabled (`-ea`). Without `-ea`, RuneLite shows
  the developer assertion message and returns before startup.
- `run_dev_client.ps1` therefore starts `net.runelite.client.RuneLite` directly with the bundled
  JRE, cached jars, `-ea`, and `--developer-mode`, deliberately omitting
  `-Drunelite.launcher.version`. This is a local development/test path, not a stealth or
  anti-cheat-bypass mechanism.
- Jagex Account auth compatibility: the cached client exposes `JagexAuthPlugin`/`JagexAuthPanel`,
  but the cached official-launcher jars omit the separate `net.runelite:jagexauth:0.3` helper
  artifact, causing `jagexauth not found` on **Add Jagex Account**. `run_dev_client.ps1` now
  supplies the official jar from `repo.runelite.net` (SHA-256 verified, cached under Git-ignored
  `outputs/runelite-dev-deps/`). The human operator completes authentication manually. See
  `docs/RUNELITE_AUTH_DEV_MODE.md`.

## Verified live POC

Commands used (from repo root):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File runelite-plugin\build.ps1 `
  -JdkHome "<path-to-jdk11>" -Install
powershell -NoProfile -ExecutionPolicy Bypass -File runelite-plugin\run_dev_client.ps1 -Port 8765
```

Observed on 2026-12-25:

- Client log: `Side-loading plugin ...\sideloaded-plugins\vision-studio-bridge.jar` then
  `Vision Studio Bridge 0.1.0 started (port 8765, developer-mode read-only bridge)`.
- `GET http://127.0.0.1:8765/health` returned `ok=true`, `snapshot_ready=true`,
  `sequence` incrementing, `snapshot_age_ms` ~100 ms, `last_error=null`.
- `GET /state` returned schema 1 at `game_state=LOGIN_SCREEN`, `logged_in=false`, `world=476`,
  `revision=243`, `game_tick=0`, canvas `765x503`, canvas screen origin `(917, 323)`,
  `component_width=765`, `component_height=503`, skills zeroed, empty NPC/ground-item lists.
- `GET /events` returned `{ok:true, sequence:0, events:[]}` at the login screen.
- Python `PluginBridgeClient` read the live endpoints; `summarize_snapshot()` produced the
  compact summary (`game_state`, canvas, player/target/goblins/ground items/XP fields).
- `WindowService.resolve()` returned client bounds `(913, 296, 804, 534)` for the dev client;
  canvas→client mapping for canvas `(0, 0)` was therefore `(4, 27)`, confirming the plugin's
  canvas screen origin maps game-canvas coordinates to captured client-area pixels exactly.
- Backend restarted on `127.0.0.1:8000`; `/api/bridge/health` and `/api/bridge/state` returned
  `reachable=true`, `fresh=true`, summary at `LOGIN_SCREEN`; `/api/bridge/events` returned the
  bridge events envelope. Input remained `dry_run=true`, `armed=false`, runner stopped.

**Live in-game validation (after manual operator Jagex authentication, 2026-12-25):**
- `game_state=LOGGED_IN`, `logged_in=true`, `game_tick=29`, `world=308`, `revision=243`,
  `top_level_interface_id=164`, player present with world/local coordinates, combat level and
  pose animation.
- Live NPC list: **39–60 NPCs** including goblins with `index`, `id`, `name`, `combat_level`,
  world/local locations, animations and `is_dead`; live player list (8 nearby players); live
  ground items (`Hammer`, `Iron dagger` with canvas positions); 11 inventory items and 5
  equipment items with names; live skill XP/levels (`attack` 512/6, `strength` 1724/12,
  `defence` 332/4, `hitpoints` 1984/13, `woodcutting` 25/1).
- Live events endpoint returned a 250-event ring buffer with real types:
  `interacting_changed` (38), `npc_despawned` (53), `npc_spawned` (51),
  `animation_changed` (74), `menu_option_clicked` (2), `PUBLICCHAT` (3), `hitsplat` (19),
  `stat_changed` (10); sequence advanced 5 snapshots over 1 s.
- Known live limitations observed: actor `canvas` projections were `null` for all player/NPC
  entries in this frame (ground-item canvas projections worked), and `health_ratio` was mostly
  `-1` except for 2 NPCs with active health bars. Treat these fields as provisional until the
  projection/health-bar behavior is diagnosed.
- Backend on `127.0.0.1:8000` was not running at this validation time; the plugin endpoint on
  `127.0.0.1:8765` was verified directly. Input remained untouched/read-only for this check.

## POC HTTP contract

The plugin binds **`127.0.0.1` only**; all endpoints accept `GET` only and return
`Cache-Control: no-store`.

### `GET /health`

```json
{
  "ok": true,
  "plugin": "vision-studio-bridge",
  "version": "0.1.0",
  "port": 8765,
  "sequence": 27,
  "event_sequence": 0,
  "snapshot_timestamp_ms": 1798219389854,
  "snapshot_age_ms": 102,
  "snapshot_ready": true,
  "last_error": null
}
```

### `GET /state`

Cached snapshot updated on the RuneLite client thread (throttled to 250 ms; also on game tick
and game-state change). Top-level fields:

- `schema` (1), `plugin`, `plugin_version`, `sequence`, `timestamp_ms`
- `game_state`, `logged_in`, `game_tick`, `game_cycle`, `world`, `revision`, `fps`,
  `top_level_interface_id`
- `canvas`: game canvas width/height, viewport dimensions/offsets, scale, AWT component size,
  `screen_x`/`screen_y` of the canvas origin on the desktop
- `camera`: x/y/z, pitch/yaw, floating camera focal point
- `mouse`: `canvas_x/y`, menu open/x/y/width/height
- `player`: name, combat level, world/local/canvas position, animation/pose, interacting actor
  ref, health ratio/scale, dead flag, overhead text (or `null` at login)
- `npcs`: list of `index`, `id`, `name`, `combat_level`, world/local/canvas positions, animation,
  pose animation, interacting actor ref, `health_ratio`, `health_scale`, `is_dead`, overhead text
- `players`: nearby other players (limited to 64)
- `ground_items`: tile-item `id`, `quantity`, `name`, `ownership`, `visible_time`,
  `despawn_time`, world/local/canvas position (limited to 200)
- `skills`: per-skill `{xp, level, boosted}` (excludes `OVERALL`)
- `inventory` and `equipment`: slot, item id, quantity, name
- `menu`: open state/geometry + up to 64 entries with option, target, action, identifier,
  param0/1, item id/op, item-op flag, world-view id, deprioritized, force-left-click
- `event_sequence`: latest event ring-buffer sequence

### `GET /events?since=N`

Returns `{ok, sequence, since, events}` with events whose `seq > since` from an in-memory ring
buffer (max 250). Event types emitted:

`game_state_changed`, `npc_spawned`, `npc_despawned`, `hitsplat` (actor, type, amount,
is_mine/is_others), `interacting_changed` (source/target actor refs), `animation_changed`,
`stat_changed` (skill, xp, level, boosted), `item_container_changed` (container id, count,
first 50 items), `menu_option_clicked` (passive observation: option/target/action/ids/params),
`chat_message` (type/name/sender/message).

## Python provider contract

`backend/app/runelite_bridge.py` provides:

- `PluginBridgeClient`: validates loopback config, reads `/health`, `/state` (schema 1 check),
  `/events?since=N`; bounded response size; raises `BridgeError` on HTTP/transport/schema errors.
- `StateProvider` protocol: `name`, `poll() -> ProviderResult`, `status()`.
- `PluginStateProvider`: polls the plugin, checks `timestamp_ms` against a stale threshold
  (default 1500 ms), returns `ProviderResult(source, snapshot|None, fresh, age_ms, error)`.
- `FallbackStateProvider(primary, fallback)`: returns primary while fresh, otherwise delegates
  to fallback and records `fallback_from`. This is the seam for keeping the existing OpenCV
  provider as fallback/parity without coupling the live loop to either source yet.
- `summarize_snapshot()`: compact normalized view with `player`, `target` (current NPC target or
  player-engaged NPC), `engaged_npcs`, `goblins`, `ground_items`, `ground_bones`,
  `ground_coins`, `attack_xp`, `hitpoints_xp`, inventory/equipment/menu.
- `canvas_to_client_point()`: maps plugin canvas coordinates to captured client-area pixels
  using `canvas.screen_x/y` and client bounds `left/top`.

Vision Studio routes:

- `GET /api/bridge/health` → reachability + plugin health
- `GET /api/bridge/state` → provider result + raw snapshot when fresh + compact `summary`
- `GET /api/bridge/events?since=N` → bridge events envelope

## RuneLite API surface discovered

Available in cached `runelite-api-1.13.10-runtime.jar` (all read via getters/events in the POC):

- **Client**: game state/tick/cycle/world/revision, canvas/viewport geometry and scale, camera,
  local player, `getNpcs()` / `getPlayers()`, `getItemContainer(InventoryID...)`, skill XP/levels
  (`getSkillExperience`, `getRealSkillLevel`, `getBoostedSkillLevel`), menu state/entries,
  `getTopLevelWorldView()`/`getScene()`, top-level interface id, varps/varbits, widgets,
  world map/minimap, hint arrow, projectiles/graphics objects, mouse state.
- **NPC / Actor**: id/index/name/combat level, world + local location, animation/pose,
  interacting target, `healthRatio`/`healthScale`, `isDead()`, overhead text, canvas tile poly,
  logical height, world area, convex hull.
- **Player**: all Actor fields + team/friend/clan/skull/overhead icon/player composition.
- **Tile / TileItem / Scene**: ground items with id/quantity/ownership/visible/despawn times,
  world/local location; scene tiles indexed by plane/x/y; item layers; objects/walls/decor.
- **Perspective**: `localToCanvas`, `getCanvasTilePoly`, `localToMinimap`, clickbox helpers.
- **Events**: `ClientTick`, `GameTick`, `BeforeRender`, `PostClientTick`, `GameStateChanged`,
  `NpcSpawned/Despawned`, `HitsplatApplied`, `InteractingChanged`, `AnimationChanged`,
  `StatChanged`, `ItemContainerChanged`, `MenuOptionClicked`, `MenuEntryAdded`, `ChatMessage`,
  `ItemSpawned/Despawned/QuantityChanged`, `ActorDeath`, `ProjectileMoved`, `VarbitChanged`,
  `WidgetLoaded/Closed`, `WorldChanged`, etc.
- **Menu entries**: option/target/action/id/param0/param1/item id/op/widget/NPC/player/actor.

### Constraints and cautions discovered

- **Client-thread requirement:** snapshot getters throw `AssertionError: must be called on
  client thread` when called from plugin `startUp()` (EDT) or HTTP threads. The POC builds
  snapshots only in client-thread event handlers (`BeforeRender`/`ClientTick`/`GameTick`) and
  caches JSON; HTTP threads only read the cached string. `BeforeRender` was needed to publish
  snapshots at the login screen where `GameTick`/`ClientTick` did not fire in the observed run.
- **Developer mode is launcher-blocked:** as above, official launcher sets launcher version and
  disables developer mode; direct JVM launch with `-ea` is required for local sideloading.
- **`healthRatio`/`healthScale` is a bar fraction, not always exact HP.** The POC exposes raw
  values and Python computes `health_fraction`; confirm deaths with NPC despawn/`is_dead` and
  hitsplat/actor-death events rather than guessing HP from a fraction. This directly addresses
  the earlier XP-threshold false-kill problem.
- **One bridge port per client:** default `8765`; set `-Dvisionstudio.bridge.port=8766` (or
  `VISIONSTUDIO_BRIDGE_PORT`) for a second client. The POC does not yet implement a multi-client
  registry/scheduler.
- **Loopback HTTP has no authentication in the POC.** Keep it local and firewalled; do not
  expose the port. GET-only endpoints; no write/input endpoints exist.
- **No input API:** RuneLite's API is read/event/plugin oriented. It does not provide a
  sanctioned external click/input endpoint; the existing Python input layer remains responsible
  for input and safety gates. Calling menu actions or mutating widgets from the plugin would
  leave the read-only boundary and is intentionally not implemented.
- **Item/NPC names and menu/widget IDs can change** across game updates/cache revisions; keep
  schema versioning and parity checks.
- **Detection is not guaranteed either way.** A sideloaded plugin is a client modification and
  may be visible to client/plugin policy, local inspection, server behavior checks, or account
  rules. The POC is not designed for stealth or anti-cheat evasion.

## What else becomes possible (ranked)

1. **Reliable target/death tracking** — exact NPC index/name/world location, interacting actor,
   health fraction, hitsplats, `NpcDespawned`/`ActorDeath`; removes XP-threshold false kills and
   enables reliable post-kill looting.
2. **Structured looting** — ground item IDs/names/quantities/canvas positions/despawn timers
   (bones, coins, etc.) plus menu entries; eliminates sprite/template matching for live loot
   decisions.
3. **Direct XP/skill tracking** — exact per-skill XP deltas via `StatChanged`/skill getters;
   replaces sidebar digit OCR for session stats and enables real XP-drop event policies.
4. **Menu/UpText parity** — menu entries + target identity can replace or cross-check UpText OCR
   gating and candidate cycling; useful for diagnostics and fallback detection.
5. **Inventory/equipment/loot accounting** — item container snapshots/events for bones/coins
   looted, food/prayer/runes, and looting verification.
6. **Canvas-accurate targeting** — `Perspective.localToCanvas` + canvas screen origin + client
   bounds gives exact client-area click coordinates; useful for smooth-motion input without CV
   bounding-box noise.
7. **Multi-client readiness** — per-client port + per-client `StateProvider` + focus scheduler
   (still requires foreground/OS-cursor input for RuneLite; bridge alone does not solve input
   multiplexing).
8. **Parity harness** — run plugin provider and OpenCV provider side-by-side; log agreement,
   stale/fallback transitions, and CV-only misses. Frozen v0.5 artifacts stay untouched.
9. **Offline/diagnostic recording** — local snapshots/events can feed regression fixtures without
   capturing private full-screen pixels (still keep captures local and git-ignored).

### Not implemented / intentionally out of scope

- Any plugin-side input, menu-action invocation, widget mutation, or automation action.
- Any stealth/detection-evasion behavior or anti-cheat bypass.
- Plugin Hub packaging/distribution; this is a local developer-mode POC.
- Automatic migration of the goblin loop to the plugin provider (provider seam is ready; next
  step is parity instrumentation then switching target/death/loot/XP inputs).

## Reproduction checks

```powershell
uv run --locked pytest -q backend/tests/test_runelite_bridge.py
uv run --locked ruff check backend/app/runelite_bridge.py backend/app/api/bridge_routes.py backend/tests/test_runelite_bridge.py
# With the dev client running:
@'
from backend.app.runelite_bridge import PluginBridgeClient, summarize_snapshot
c = PluginBridgeClient()
print(c.health())
print(summarize_snapshot(c.state())["game_state"])
'@ | uv run --locked python -
```

Build details and install/launch commands are in `runelite-plugin/README.md`.
