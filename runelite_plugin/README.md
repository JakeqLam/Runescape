# Target Lens — local RuneLite plugin

A small read-only RuneLite plugin used by the OpenCV OSRS bots. Every client
tick/render it snapshots the local player, nearby NPCs, interactable objects and
ground items from the RuneLite API and writes a JSON file (~20×/second) with
screen-space hulls and click points. The optional overlay draws boxes/labels.
It **never** clicks, moves the mouse, sends keys or modifies the game.

## Source layout

```text
src/main/java/targetlens/
  TargetLensPlugin.java    # capture NPCs/objects/items, JSON writer, feed logic
  TargetLensConfig.java    # six visible checkboxes + hidden advanced defaults
  TargetLensOverlay.java   # boxes, +/X crosshairs and labels
  ReachabilityMap.java     # collision-map flood fill (reachable flags)
src/agent/java/targetlens/
  LauncherAgent.java       # Jagex Launcher / normal launcher compatibility agent
build.ps1                  # compile Java 11, build jars, bundle/install
run_dev.ps1                # optional manual developer-mode launcher
```

## What it exports

Default file: `%USERPROFILE%\.runelite\target-lens.json` (configurable through
the hidden `outputPath` setting). Written atomically at ~20 Hz while the client
ticks, including when the window is covered.

```json
{
  "plugin": "target-lens",
  "version": 1,
  "ts": 1798097573693,
  "game_state": "LOGGED_IN",
  "world": 301,
  "world_candidates": [302, 303, 304],
  "world_ui": null,
  "canvas": {
    "w": 1243, "h": 781,
    "screen_x": 379, "screen_y": 166,
    "viewport_x": 0, "viewport_y": 0,
    "camera_yaw": 2786, "camera_pitch": 1024, "tick": 42
  },
  "reach": {
    "x": 3168, "y": 3136, "w": 104, "h": 104,
    "bits": "<base64 bitmask of reachable scene tiles>"
  },
  "inventory": {"used": 28, "slots": 28},
  "skills": {
    "ts": 1798097573688,
    "entries": {
      "attack": {"xp": 123456, "level": 75, "boosted": 77},
      "woodcutting": {"xp": 1584, "level": 12, "boosted": 12}
    }
  },
  "player": {
    "name": "Qwilogo", "world": [3222, 3219], "plane": 0,
    "hp": 250, "hps": 255, "dead": false,
    "targeting": -1, "anim": -1,
    "hull": [620, 360, 25, 55],
    "tile": [632, 430], "hit": [632, 388], "screen_hit": [1274, 612]
  },
  "npcs": [
    {
      "index": 7, "id": 100, "name": "Goblin", "category": "enemy",
      "level": 2, "world": [3220, 3216], "plane": 0, "dist": 4,
      "hp": 12, "hps": 255, "dead": false,
      "targeting_me": false, "attackable": true, "reachable": true,
      "anim": 618, "actions": ["Attack"],
      "hull": [690, 470, 22, 42],
      "tile": [700, 520], "hit": [700, 490],
      "screen_hit": [1342, 714], "minimap": [1160, 96]
    }
  ],
  "objects": [
    {
      "id": 1276, "kind": "game", "name": "Oak", "category": "tree",
      "world": [3221, 3218], "plane": 0, "dist": 2, "reachable": true,
      "actions": ["Chop down"],
      "hull": [640, 350, 40, 55], "tile": [660, 420], "hit": [660, 378],
      "screen_hit": [1302, 602]
    }
  ],
  "items": [
    {
      "id": 995, "name": "Coins", "qty": 12, "owner": 1,
      "world": [3221, 3217], "plane": 0, "dist": 1, "reachable": true,
      "tile": [670, 430], "hit": [670, 430], "screen_hit": [1312, 654]
    }
  ],
  "menu": {
    "x": 470, "y": 400, "width": 126, "height": 76,
    "entries": [
      {"option": "Cancel", "target": "", "id": 0},
      {"option": "Take", "target": "Raw beef", "id": 2132},
      {"option": "Take", "target": "Bones", "id": 526},
      {"option": "Take", "target": "Cowhide", "id": 1739}
    ]
  }
}
```

- `hull` is `[x, y, width, height]` in game-canvas pixels; `hit` is the hull
  centre (fallback: tile polygon centre); `screen_hit` is `hit` converted to
  desktop pixels through the canvas's `getLocationOnScreen()` (what the bot
  posts/clicks).
- `game_state` is the RuneLite `GameState` name; the bot only trusts
  `LOGGED_IN`. `ts` is wall-clock milliseconds. `world` is
  `client.getWorld()`; `world_candidates` lists normal free-to-play worlds
  (no `WorldType` flags at all - excludes members-only, Total Level/Skill
  Total, wilderness/PvP/High Risk/Bounty, seasonal/restricted and full worlds)
  from RuneLite's official world list, refreshed in the background every 30 s
  and ordered least-populated first; `world_ui` is read-only widget
  metadata while the logout panel/world switcher is open:
  `{"switcher": [x,y,w,h] | null, "viewport": [x,y,w,h] | null,
  "rows": [{"world": 301, "bounds": [x,y,w,h], "safe": true}, ...]}` in
  logical game-canvas coordinates (`69:10` list rows, `69:17` visible
  scrolling viewport). `player.dead` mirrors `Player.isDead()` (used by the
  death failsafe). Older feeds without these fields stay backward-compatible
  (`world_supported=false`).
- `canvas.resized` mirrors `client.isResized()` (`false` for fixed mode,
  `true` for resizable); informational layout metadata.
- `canvas.camera_*` are raw client camera values (14-bit angle: 16384 units
  = 360?; default third-person pitch is 1024 ? 22.5?); the bot reads
  `camera_pitch` to set the startup third-person view. `canvas.viewport_*` are
  the viewport offsets. `player.targeting` is the NPC index the player is currently
  interacting with (`-1` when idle) and `player.anim` is the player's current
  animation id. The bot uses `targeting` to confirm attack engagement.
- `quest_npcs` / `quest_objects` (max 96 / 128, nearest first): additive
  generic questing exports for the Questing bot. `quest_npcs` contains
  talkable generic NPCs (category `npc`, non-empty actions) within 22 tiles
  regardless of the NPC name filter or overlay checkboxes; `quest_objects`
  contains interactable generic objects (category `object` such as bookcases,
  levers, ladders, staircases, ranges, anvils, compost heaps, fountains and
  cadava bushes) within 22 tiles with visible hit points, regardless of the
  object name filter or overlay checkboxes. They are refreshed on the same
  ~250 ms cache as `objects`, never drawn by the overlay, and deduplicated by
  the Python reader. Enemy/fishing/bank NPCs and trees/banks/doors/gates stay
  in `npcs`/`objects`. The optional richer Quest Lens feed
  (`quest_lens_plugin/`, `~/.runelite/quest-lens/<pid>.json`) remains a
  separate diagnostic plugin.
- `npcs` (max 64, nearest first): categories enabled in the plugin
  settings are exported — `enemy` (has an `Attack` op), `fishing` (fishing spot
  NPCs, always exported for the fishing bot even when the overlay checkbox is
  off), `bank` (bankers). Other NPCs are filtered out. Enemy NPCs that another
  player is interacting with, or that are interacting with another player, are
  omitted entirely so the bot never attacks someone else's monster.
- `objects` (nearest first): interactable objects; exported categories are
  `tree` (`Chop down`, always exported up to 40 tiles for the woodcutting bot
  even when the overlay checkbox is off), `bank` (`Bank`), and **`gate`/`door`**
  objects carrying an `Open` action (always exported so the bot can open them
  to reach blocked monsters). Gates/doors are exported within ~40 tiles, even
  when off-screen, with `hull`/`hit`/`screen_hit` as `null`, so the walker can
  route to the correct entrance; the click point appears once the object is
  visible. Regular objects use the configured max distance (trees 40 tiles)
  and a 160-entry quota, while all in-range navigation gates/doors are always
  kept (never truncated by nearby trees/regular objects). Dead trees and
  stumps are always rejected, even if named in filters.
- `items` (max 128, nearest first): every ground item/drop on tiles around the
  player; `owner` is the RuneLite ownership value (`0` none, `1` self, `2`
  other player, `3` group). The bot skips `owner=2` drops.
- `widgets` (max 180, cached at 5 Hz): visible widget text and canvas bounds
  for read-only dialogue/tutorial observation (`id`, `group`, `child`,
  `index`, `text`, `bounds` `[x,y,w,h]`). Dialogue groups are 231 (NPC
  name/text), 217 (player text), 219 (option rows) and 193
  (sprite/scrolling text and "Click here to continue"); the Questing bot
  clicks option/Continue/option-text bounds directly and uses
  `widget_text:<substring>` predicates. Older jars omit the field and the
  bot falls back to its pixel blue-option detector. `tabs` exports the
  on-screen bounds of the side-panel tabs (`combat`, `skills`, `quests`,
  `inventory`, `equipment`, `prayer`, `magic`) and `inventory_bounds` the
  visible inventory widget rectangle (both read-only from `WidgetInfo`), used
  by the Questing bot to click tutorial flashing-tab hints and inventory
  slots at any resizable size. `quest_objects` also includes use-on scenery
  with no menu actions such as a lit `Fire` (for cooking) and the bank's
  `Poll booth` (its tutorial click still opens the poll explanation).
- `menu`: `null` unless a right-click/minimenu is currently open; while open it
  exports `x`/`y`/`width`/`height` in game-canvas pixels and `entries` in
  RuneLite array order (bottom-to-top: the last entry is the top displayed row)
  with cleaned `option`, `target` and `id` (item id for Take rows). The bot
  uses this to click the exact `Take <item>` row instead of guessing menu row
  offsets. Only sampled while open, so the client-thread cost stays negligible.
- `inventory`: `null` while logged out, otherwise the player inventory usage
  `{"used": n, "slots": 28}` (counts non-empty slots; `slots` comes from the
  backpack container size, never the trimmed item-array length, and Python
  normalizes older truncated values to 28). The combat bot uses
  `used >= slots` to trigger an automatic nearest-bank trip even before the
  configured kill threshold.
- `skills`: `null` while logged out, otherwise a read-only snapshot of every
  skill (`OVERALL` excluded) sampled/cached at ~1 Hz on client tick with
  `entries` keyed by lowercase RuneLite `Skill` names and exact client-reported
  `xp`, real `level` and `boosted` level. `ts` is wall-clock milliseconds when
  the cache was refreshed. The writer never reads or changes gameplay state,
  and an older feed without this field stays compatible (`plugin_feed.py` marks
  `skills_supported=false`). Rebuild/install the jar and restart RuneLite to
  load it. Only the Rune slate dashboard presents skill telemetry.
- `reach`: `null` when the collision map is unavailable, otherwise the full
  flood-fill grid for the local scene: `x`/`y` base world tile, `w`/`h` grid
  size (usually 104x104), and `bits` a base64 bitmask in row-major world tile
  order (`bit = (wy - y) * w + (wx - x)`; byte = bit >> 3, mask = 1 << (bit & 7)).
  The dynamic bank walker uses it to avoid choosing a web-graph start node
  across a fence, wall or closed gate.
- The NPC the local player is currently interacting with (`player.targeting`)
  is always included even if it is momentarily off-canvas or outside the normal
  export distance, so the bot can keep tracking that fight until the kill
  finishes rather than mistakenly treating it as despawned.
- **`reachable`** is exported on every NPC, object and item. It comes from a
  collision-map flood fill on the current plane starting at the player's scene
  tile (cardinal + diagonal moves using RuneLite movement flags, including
  orthogonal neighbour checks for diagonals — matching `WorldArea` movement
  rules). An NPC needs any reachable tile in its footprint, an object needs a
  reachable tile on or adjacent to its footprint, and an item needs its own
  tile reachable. **Fishing spots** sit on water (normally unreachable): they
  are marked reachable when any tile within 2 tiles (Chebyshev) around the spot
  is reachable, i.e. a shore/dock tile from which the player can fish. If the
  collision map is unavailable every entry defaults to `true`.
- **Overlay colors:**
  - reachable enemies: cyan box + `+`, orange when targeting you; fishing blue;
    banks gold; choppable trees green; ground items yellow; self-owned items
    brighter yellow.
  - **unreachable** entries: magenta box + `X` (never cyan/orange with `+`) and
    an `unreachable` label, so lens-box OCR ignores them while they stay visible
    for inspection.
  - NPC/object labels include distance (`Goblin 3t`); items include quantity
    (`Coins x12 2t`).

## Plugin settings (RuneLite → Configuration → Target Lens)

Only six checkboxes are visible; everything else stays hidden with defaults:

| Setting | Default | Meaning |
| --- | --- | --- |
| Show enemies (Attack) | on | Attackable NPCs — cyan boxes (orange when targeting you) |
| Show choppable trees | on | Only `Chop down` trees whose name is not Dead tree/stump — green boxes (export stays enabled up to 40 tiles for the woodcutting bot; checkbox hides overlay boxes) |
| Show fishing spots | on | Fishing spot NPCs (`Small net`/`Big net`/`Lure`/`Bait`/`Cage`/`Harpoon`) — blue boxes (export stays enabled for the fishing bot; checkbox hides overlay boxes) |
| Show bankers / banks | on | Banker NPCs and bank booths/chests (`Bank`) — gold boxes |
| Show ground items / drops | on | Drops/ground items — yellow boxes |
| Draw target boxes | on | Master overlay toggle (keep on for lens-box vision) |

Hidden defaults: `maxDistance=20` tiles, optional `names`/`objectNames` filters,
`outputPath`, `writeIntervalMs=50`.

The plugin is marked `developerPlugin = true`; it loads only in developer mode
from `%USERPROFILE%\.runelite\sideloaded-plugins\target-lens.jar`. Enable/disable
it in RuneLite's plugin list (search "Target Lens").

## Build, install and launch

Requirements: RuneLite run once (jars in `%USERPROFILE%\.runelite\repository2`)
and JDK 11+ (`TARGET_LENS_JDK`, `JAVA_HOME`,
`%LOCALAPPDATA%\TargetLensTools\jdk11`, or `PATH`).

```powershell
powershell -ExecutionPolicy Bypass -File runelite_plugin\build.ps1 -Install
```

Compiles all sources with `--release 11` against the RuneLite jars, builds
`build\target-lens.jar` + `build\target-lens-agent.jar`, copies the jars into
`opencvbot\assets\` (bundled into the exe), and with `-Install` copies
`target-lens.jar` into `%USERPROFILE%\.runelite\sideloaded-plugins\` and the
agent into `%USERPROFILE%\.runelite\target-lens-libs\`. No Gradle/network is
needed for the build.

**Opening the bot/exe does NOT launch RuneLite.** `opencvbot/runelite.py` only
installs the bundled jars and configures launcher settings; start RuneLite
yourself from the **Jagex Launcher** (or manually with `run_dev.ps1` for
development). **Restart RuneLite after installing a rebuilt jar so it loads.**

### Jagex Launcher / normal RuneLite compatibility

`opencvbot/runelite.py` also configures
`%LOCALAPPDATA%\RuneLite\settings.json`: it merges `--developer-mode` into
`clientArguments` and `-ea` + `-javaagent:<...>\target-lens-libs\target-lens-agent.jar`
into `jvmArguments`, preserving existing settings. It ensures the full
`runelite-api-<version>.jar` and `jagexauth-0.3.jar` are cached in
`%USERPROFILE%\.runelite\target-lens-libs\` (downloaded from
`repo.runelite.net` if missing).

`LauncherAgent` runs before `RuneLite.main`, clears the
`runelite.launcher.version` property that would disable developer mode, and
appends only the generated minimal `runelite-api-extra-<version>.jar` (classes
absent from the launcher's stripped runtime API jar, e.g. `gameval`) plus the
`jagexauth-*.jar` to the bootstrap class loader. Appending the full API jar
directly shadowed RuneLite classes and caused a white-screen
`NoClassDefFoundError: org/slf4j/LoggerFactory`; do not do that. With this setup
RuneLite started from the Jagex Launcher loads Target Lens and keeps normal
Jagex Account login.

After a RuneLite client update, run RuneLite once normally so `repository2`
updates, then rebuild with `build.ps1 -Install` if the plugin API changed.

Manual developer-mode launch (optional, never automatic):

```powershell
powershell -ExecutionPolicy Bypass -File runelite_plugin\run_dev.ps1
```

This uses RuneLite's bundled JRE, all jars in `repository2`, the full API jar
and `jagexauth-0.3.jar` from `target-lens-libs`, and the sideloaded plugin.

## Performance and RuneLite freezes

Target Lens is deliberately lightweight on the client thread:

- Sampling runs on `ClientTick` (20 ms) at a **20 Hz** cap and no longer in
  `BeforeRender`, so scene capture never runs inside the render callback.
- NPCs/player refresh every sample; interactable objects and ground items are
  rescanned every 250 ms and cached in between.
- Reachability is cached and rebuilt only when the player changes scene tile
  (or once per second); its flood fill uses a primitive int queue, its base64
  reachable bitmask is encoded once per rebuild and cached, and world?scene
  conversion happens once per entity.

If RuneLite itself becomes **frozen** while the GPU plugin is enabled, check
`%USERPROFILE%\.runelite\logs\client.log`. A stack trace like
`java.lang.AssertionError at net.runelite.client.plugins.gpu.ModelUploader.uploadSortedModel`
called from `GpuPlugin.drawTemp` is a RuneLite **GPU plugin** crash (render
thread dies; the window stops repainting and the feed goes stale), not a Target
Lens exception. Workaround: restart RuneLite and disable the GPU plugin (use
software rendering), or update RuneLite/GPU drivers and reduce GPU draw
distance/anti-aliasing. Target Lens works with the software renderer.

## Verification

- Python parser/bot tests cover JSON fields, defaults (`reachable=true`,
  `player.targeting` optional), freshness/staleness, filtering, attack
  confirmation/retry and fallback:
  `uv run --locked pytest -q opencvbot/tests`.
- `ReachabilityMap.canStep/flood` use the same movement masks as RuneLite's
  `WorldArea.canTravelInDirection`; verify with synthetic wall/diagonal/pocket
  grids if changing the flood fill.
- Live checks: with RuneLite logged in and the plugin enabled, the JSON should
  refresh continuously, NPCs/objects/items should appear with `reachable`
  flags, and unreachable entries should draw magenta `X` boxes. The combat bot
  logs `attack engaged on ...` when `player.targeting` confirms a click.
- If the bot logs `Target Lens plugin is outdated (feed has no player.targeting)`,
  the running RuneLite still has an older jar loaded — restart RuneLite from the
  Jagex Launcher.

## Risk note

The plugin itself is informational (like NPC Indicators / Monster HP overlays)
and is not an automation or input-injection tool. However, the Python bot
consumes its output to click monsters automatically, which is botting and
violates Jagex's rules; no targeting method makes that safe. The plugin is
side-loaded locally, is not reviewed by the RuneLite Plugin Hub (whose rules
disallow automation plugins), and developer mode enables developer tools. Use
only on your own account and keep sessions short/human-like.
