# QE-003 — Ernest the Chicken live experiment

## Result

Completed **Ernest the Chicken** on the local test client (`AzDestroy0r`, World
301) using Quest Lens/Target Lens, `experiments.live_client`, `BackgroundMouse`
smooth input, Quest Helper overlay/source guidance, and the OSRS wiki
walkthrough. Final handoff was completed by the user after the agent reached
Professor Oddenstein with all three required items.

Evidence and full report: local ignored bundle
`tutorial_island_data/quest_lens_ernest_chicken/` (archived report zip in
`outputs/`).

## Measured telemetry

- Wall time: 3695.5 s (61.6 min), baseline 12:39:53 → completion report 13:41:28.
- 357 assistant requests; 221,719,715 prompt tokens (221,483,008 cache reads,
  236,707 uncached input); 80,949 output tokens; 91,340 reasoning tokens.
- 359 tool calls; 109 full-frame image reads; 0 auto compactions.
- 5 human messages, including 2 manual gameplay assists (navigation
  positioning; final Professor handoff).
- Provider-reported inference cost unavailable; local DB cost 0.

Compared with Cook's Assistant (3450.1 s, 325 requests, 123.2M prompt tokens,
67.1k output, 0 human messages), Ernest took +7.1% wall time, +9.8% requests
and +80.0% prompt tokens, mostly in the 1510 s basement-puzzle phase
(84.5M prompt tokens, 125 requests, 44 image reads, 2 human messages).

## Reusable findings

- **Quest Lens generic objects work outdoors/surface interiors** (bookcase,
  lever, crates, ladder, wheat, etc.) and Quest Lens generic NPCs cover quest
  characters (`Veronica`, `Professor Oddenstein`, `Ernest` chicken).
- **Gap found:** basement levers and doors were not present in `quest_objects`
  (only crates/ladder were exported). Quest Helper's cyan arrow/outline and
  exact world points from its `ErnestTheChicken.java` source bridged this.
- **Door hover works:** moving smoothly over an indoor door shows
  `Open Door / 2 more options` in the top-left action tooltip, allowing
  discovery without blind clicking.
- **Right-click exact menu rows work** for item pickups on scenery tiles
  (`Take Spade`) and lever pulls (`Pull Lever A/B/D/E/F`) using the plugin
  menu export and smooth movement.
- **Inventory container may be null initially** in the feed; verify acquisitions
  with chat log, inventory panel and `inventory.used` transitions.
- **Moving NPCs require fresh hit points**; stale feed points miss or walk to
  adjacent tiles. Dialogue option rows can be located from the blue highlighted
  text pixels.
- **Architecture patterns reviewed:** WaspQuests uses linear world-coordinate
  steps and pixel object models; Quest Helper uses varbit conditions and
  conditional steps; WaspLib models ladders/doors in navigation graphs; SRL-T
  provides low-level interaction wrappers. The practical direction is explicit
  lever/door/inventory state plus verified interaction primitives and indoor
  local path planning.

## Prototype helpers

`experiments` bundle `tools/` contains experiment-local prototypes:
`smooth_action.py` (smooth right-click menu exact-row action),
`smooth_probe.py` (smooth door/menu inspection), and `menu_probe.py`
(feed/menu target probe). They are not yet integrated into core `opencvbot`.
