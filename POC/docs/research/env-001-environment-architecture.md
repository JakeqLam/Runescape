# ENV-001 — Environment Understanding Architecture (Discovery Report)

**Date:** 2026-12-25  
**Status:** Discovery/architecture report only. No production code, frozen baseline artifact, lockfile, or
live-input behavior was modified. No automated live-game control was implemented.  
**Scope:** Read-only architectural investigation of the local workbench, its frozen recognition
baselines, the supplied Simba/SRL-T/WaspLib/legacy WaspScripts sources, the cached RuneLite 1.13.10
public API and plugin architecture, and the open-source Quest Helper repository, followed by a
provider-independent environment-understanding architecture, benchmark design, walkthrough-ingestion
design, and prioritized roadmap.

## Evidence legend

- **[D] Documented:** stated by an upstream README, license, changelog, annotation, or comment.
- **[V] Statically verified:** confirmed in this pass by reading the cited file/lines or by local
  deterministic checks (hash/listing/inventory). Not runtime validation of upstream behavior.
- **[L] Locally observed:** previously recorded local POC/benchmark observation, or a read-only
  loopback health/state check of the existing dev-mode bridge. Does not imply general runtime parity.
- **[I] Interpretation/proposal:** our design conclusion, benchmark proposal, or roadmap priority.

No upstream script, Simba compiler, RuneLite plugin (other than reading our existing source and
querying its already-running read-only loopback endpoint), game client input, or Quest Helper test
was executed in this pass. Upstream findings are static/documentary.

---

## 1. Executive summary

1. **The workbench already has strong acquisition, CV, safety, provenance, and knowledge primitives,
   but no provider-independent semantic environment layer.** Capture, coordinates, frozen v0.5
   recognition, OCR prototypes, input safety, the offline experiment harness, the knowledge registry,
   and a read-only RuneLite plugin bridge all exist as separate, well-scoped pieces. Nothing yet
   normalizes their outputs into one environment model that reasoning or benchmarks can consume
   independently of the provider.
2. **The upstream projects solve complementary parts of the problem, not all of it.**
   - **Simba** provides low-level image/pixel/finder/OCR kernels and target abstractions, not a game
     environment model.
   - **SRL-T** and **WaspLib v1/v2** provide CV-driven interface layouts, slot/inventory access,
     object/NPC catalogs, coordinate transforms, minimap/world projection, walkers/graphs, and
     cache-derived definitions. WaspLib v2 goes furthest by deriving object/NPC definitions and
     collision graphs from the game cache, but remains a screen-and-input automation library.
   - **RuneLite's public API** exposes direct read-only world, entity, widget, container, var/quest,
     and event state, but only inside a client plugin and under client-thread/versioning constraints;
     our existing loopback bridge is the safe seam for that state.
   - **Quest Helper** has the most mature declarative quest knowledge/step model: requirement
     predicates over vars/items/zones/dialogue/widgets, event-driven conditions, and a conditional step
     graph. Its 284-entry quest enum and ~186k-line Java tree are tightly coupled to RuneLite
     `gameval`/`latest.release` APIs and are not an offline-testable environment abstraction.
3. **The right architecture separates five concerns plus one explicit boundary:**
   `Observation` → `Semantic State` → `Knowledge` → `Reasoning/Planning` → `Verification`, with
   **actuation intentionally outside ENV-001**. Every semantic fact must retain provenance,
   freshness, confidence/uncertainty, and coordinate space. Verification is fail-closed and produces
   evidence for re-observation; it never silently fills gaps.
4. **The five requested benchmark families are feasible offline and reuse existing infrastructure.**
   The current harness (`experiments/harness/`) already verifies SHA-256 fixture manifests, computes
   mask/box/AP/timing metrics, compares baselines, renders diagnostics, and validates the knowledge
   registry. It needs a versioned *episode* extension (sequences, text, relations, trajectory/state
   transitions) for temporal/multi-modal benchmarks; existing v1 fixture behavior should remain
   untouched.
5. **Walkthrough ingestion belongs in the knowledge pipeline, not in execution.** Transcripts,
   keyframes, and structured guides can be ingested into versioned `WalkthroughStepRecord` packs with
   evidence references (time ranges, frame hashes, transcript spans), declarative preconditions,
   expected observations, alternatives, and review status. These are guidance/reasoning inputs and
   must never be executed directly.
6. **Licensing must be handled before code or assets are copied.** RuneLite and Quest Helper are
   BSD-2-Clause; Simba, SRL-T, and WaspLib v1/v2 are GPLv3 (with additional Apache-2.0 notices in some
   Simba matching/FFT units); the supplied legacy WaspScripts snapshot has no license file. The local
   repository currently has no root `LICENSE`/`NOTICE`; clean-room ideas and attribution are the safe
   default until an explicit licensing/attribution decision is made.
7. **Recommended immediate sequence:** approve this report, freeze the provider-independent contracts
   and episode schema under an isolated experiment/package boundary, implement the synthetic spatial
   graph/coordinate benchmark first, then inventory/dialogue/landmark synthetic benchmarks, then a
   hybrid recorded-observation validation layer using the existing read-only bridge. Live input remains
   outside this roadmap.

---

## 2. Existing repository baseline

### 2.1 Current modules and ownership

| Layer | Existing module(s) | What exists | ENV-001 gap |
|---|---|---|---|
| Capture/windows/geometry | `backend/app/windows.py`, `capture.py`, `coordinates.py`, `services.py` | Window identity re-resolution, client-area bounds, MSS capture, physical-pixel coordinate spaces (`preview/image/roi/client/desktop`), DPI-aware transforms | No normalized observation envelope or environment state; coordinate spaces are not linked to world/plane/instance spaces |
| Frozen recognition | `backend/app/recognition.py` + `recognition_model.npz`, `uptext_atlas.npz`, `xp_template.png`; `experiments/recognition_v0.5.0/benchmark_results.json` | Frozen v0.5 goblin detector: HSV colour-LUT density proposals, 2357-dim patch logistic classifier, HUD mask, ZNCC asset similarity; deterministic frozen baseline | Goblins only; no inventory/NPC/landmark/quest semantics; must remain untouched |
| OCR/UI templates | `backend/app/ocr.py`, `uptext_attack_templates.npz`, `loot_templates.npz`, `xp_digit_templates.npz`, `xp_tracker.py` | Limited UpText recognition, Attack Goblin/Take Bones templates, XP digit OCR, template presence/gates | No general dialogue/interface OCR; no transcript/semantic extraction; limited glyph coverage documented in `docs/recognition_v0.5.md` |
| Live bridge | `runelite-plugin/.../VisionStudioBridgePlugin.java`, `backend/app/runelite_bridge.py`, `api/bridge_routes.py` | Read-only dev-mode plugin serving cached JSON at `127.0.0.1:8765`; Python client, freshness/stale handling, `StateProvider` protocol, normalized summary, canvas→client mapping, `FallbackStateProvider` | Plugin exposes snapshot/event subset; no normalized semantic environment model, no recorded episode format, no minimap geometry/compass/varp/collision/quest-var fields in snapshot; provider fallback seam is ready but not coupled to reasoning |
| Input/security boundary | `backend/app/input.py`, `interaction.py`, `mouse_motion.py`, `runelite_auth.py`, `api/input_routes.py`, `docs/INPUT_LAYER.md` | Explicit dry-run default, arming required, target/foreground validation, button release, smooth motion, window/desktop backends, stop controls | ENV-001 must not import or drive this layer; any future actuation stays separate and opt-in |
| Offline research harness | `experiments/harness/*`, `experiments/fixtures/v1/*`, `experiments/color_distance_v1/*`, `experiments/recognition_v0.6.0/*` | Versioned fixture manifests + SHA-256 verification, deterministic synthetic generators, JSON experiment configs/results, mask/box/pixel-AP/timing metrics, diagnostics, baseline regression, CLI | Per-image fixtures and algorithms; no sequence/episode/text/relation/state-transition benchmark type; no environment state contract |
| Persistent knowledge | `experiments/knowledge/knowledge.json` (+ generated `REPORT.md`), `harness/knowledge.py` | 48 entries across all 8 types, observation/interpretation separation, validated-finding experiment links, failed approaches and limitations | Research knowledge registry is separate from world catalogs, quest guides, graph packs, and walkthrough records; new types/packs need versioning and linking |
| Experiment ledger | `backend/app/experiment_log.py` (`logs/experiments.jsonl`, ignored) | Append-only JSONL decisions, validation, before/after metrics, status; git-ignored under `logs/` | Not yet used for observation/episode provenance; can be reused for ENV experiment decisions |

### 2.2 Frozen artifacts preserved

Chosen local SHA-256 prefixes (full values documented/reproducible in `docs/recognition_v0.5.md` and
the knowledge registry):

| Artifact | SHA-256 prefix | Status |
|---|---|---|
| `backend/app/recognition_model.npz` | `df66e12941600c37…` | unchanged |
| `backend/app/uptext_atlas.npz` | `82ef4d15dc29dd91…` | unchanged |
| `backend/app/xp_template.png` | `ddffb1e82ba647fd…` | unchanged |
| `experiments/recognition_v0.5.0/benchmark_results.json` | `03a5374a7f1334af…` | unchanged |

`docs/recognition_v0.5.md` records the baseline's exact scope and limitations: validation
P/R/F1 = 0.474/0.738/0.577 and held-out `heldout_01.png` P/R/F1 = 0.419/0.650/0.510, with known
false positives (foliage/water/scenery/UI/players) and misses (overlap/occlusion). Any new perception
model must be a new versioned experiment/baseline, not a modification of v0.5.

### 2.3 Offline harness and knowledge registry (reusable foundation)

- `experiments/harness/fixtures.py` loads schema-v1 manifests with per-fixture image SHA-256,
  dimensions, and annotations of kind `mask`, `boxes`, `points`, or `polygon`; verification is strict.
- `experiments/harness/config.py` validates experiment schema, fixture-set id/version, algorithm
  registry, timing, output paths, and optional baseline regression settings.
- `experiments/harness/runner.py` records git commit, Python/OpenCV/NumPy environment, fixture hashes,
  algorithm parameters, per-fixture metrics, aggregate metrics, timing, baseline comparison, and
  diagnostics.
- `experiments/harness/metrics.py` provides mask IoU/Dice/precision/recall/F1/accuracy, pixel average
  precision, greedy box matching, and timing stats.
- `experiments/harness/knowledge.py` validates entry types/statuses/evidence kinds, requires
  `validated_finding` to link a discovered experiment result, preserves `failed_approach`, and renders
  the report.
- `experiments/fixtures/v1/` (`synthetic_color_v1@1.0.0`) demonstrates deterministic synthetic
  generation with hashes and no private captures. `experiments/color_distance_v1/` demonstrates
  calibration-on-one-fixture / evaluation-on-others with a persisted baseline and diagnostics.
- `experiments/knowledge/knowledge.json` has 48 entries across all eight required categories and is
  validated by `backend/tests/test_experiment_harness.py`.

**Harness capability gap for ENV-001 [V]:** the current fixture model and runner assume one image per
fixture and algorithm results of `mask`, `score`, or `boxes`. There is no first-class support for
timestamped multi-frame episodes, text/transcript annotations, entity relations, state predicates,
trajectory transitions, or confidence calibration. This is an extension point, not a reason to
replace the harness.

### 2.4 Existing read-only RuneLite bridge POC

`docs/RUNELITE_BRIDGE_POC.md` and `runelite-plugin/` document a verified local read-only bridge seam:

- Plugin source `runelite-plugin/src/main/java/dev/visionstudio/bridge/VisionStudioBridgePlugin.java`
  (`VisionStudioBridgePlugin`, plugin version `0.1.0`, `PLUGIN_ID = "vision-studio-bridge"`).
- It binds `127.0.0.1` only, serves GET-only `/health`, `/state`, `/events`, sets `Cache-Control:
  no-store`, and has no write/input endpoints.
- Snapshots are built on the RuneLite client thread from `BeforeRender`, `ClientTick`, and `GameTick`
  handlers and cached as JSON; HTTP threads only return the cached string. This follows the verified
  constraint that client getters assert they are called on the client thread (see
  `docs/RUNELITE_BRIDGE_POC.md`, "Constraints and cautions discovered").
- Snapshot fields [V: Java `buildSnapshot()`]: `schema`, `plugin`, `plugin_version`, `sequence`,
  `timestamp_ms`, `game_state`, `logged_in`, `game_tick`, `game_cycle`, `world`, `revision`, `fps`,
  `top_level_interface_id`, `canvas` (width/height/viewport offsets/scale/component size/screen
  origin), `camera` (x/y/z/pitch/yaw/fp), `mouse` (canvas/menu state), `player` (name/combat
  level/world/local/canvas position/animation/pose/interacting/health/dead/overhead), `npcs`,
  `players`, `ground_items`, `skills`, `inventory`, `equipment`, `menu`, `event_sequence`.
- Event ring buffer exposes: `game_state_changed`, `npc_spawned`, `npc_despawned`, `hitsplat`,
  `interacting_changed`, `animation_changed`, `stat_changed`, `item_container_changed`,
  `menu_option_clicked` (passive observation), `chat_message`.
- Python `backend/app/runelite_bridge.py` provides `PluginBridgeClient` (loopback validation + schema
  check + bounded response), `StateProvider` protocol, `PluginStateProvider` (freshness threshold
  default 1500 ms), `FallbackStateProvider`, `summarize_snapshot()` (target/engaged NPCs/goblins/
  ground bones/coins/XP/inventory/equipment/menu), and `canvas_to_client_point()`.
- `backend/app/services.py` constructs the client/provider and exposes `/api/bridge/*`; the existing
  OpenCV goblin loop remains the default.

**Current limitations [V/D]:** plugin snapshot has no minimap draw-area/compass/zoom/player-minimap
projection fields, no varps/varbits, no collision/scene graph export, no widget-tree/text dump beyond
top-level interface id/menu entries, no quest state, and no multi-client registry. The plugin is a
local developer-mode sideload (not Plugin Hub packaging); official launcher blocks developer mode, and
the POC documents the direct-JVM `-ea --developer-mode` launch path. This is a diagnostic harness, not
an approved/undetectable integration.

A read-only check of the already-running dev client in this pass observed the bridge reachable at
`127.0.0.1:8765` in `LOGIN_SCREEN` state (health `ok=true`, snapshots incrementing). This confirms only
transport health at the login screen; in-game fields were not re-verified in this pass.

### 2.5 Safety and provenance boundaries already established

- Read-only default: capture/recognition never modify the client; input is dry-run + armed with
  target/foreground validation and release-on-error (`docs/INPUT_LAYER.md`, `AGENTS.md`).
- Frozen v0.5 baseline artifacts must not change without an explicit tuning milestone; held-out data
  must not be tuned on (`docs/recognition_v0.5.md`, `experiments/README.md`).
- Offline experiment modules are import-isolated from capture/input/network/client integrations
  (`experiments/harness/README.md`).
- Knowledge registry separates observation vs interpretation and requires experiment links for
  validated findings/failed approaches (`experiments/knowledge/README.md`).
- Local-only default: loopback binding; private captures are not committed; `logs/` and outputs are
  ignored.

---

## 3. Upstream investigation

### 3.1 Sources examined

| Source | Revision / provenance | License | Evidence notes |
|---|---|---|---|
| Local workbench | working tree on top of `ad50759` | no root license file observed | Read-only inspection; frozen hashes checked |
| Simba | Simba 2000 archive | GPLv3; some matching/FFT units Apache-2.0 headers | Existing `docs/research/upstream-architecture-study.md` plus static source checks |
| SRL-T | v0.1.3, archive SHA-256 documented in existing study | GPLv3 | Static source inspection; no scripts compiled/run |
| WaspLib v1 | `WaspLib-master` archive, v0.1.1 | GPLv3 | Static source inspection |
| WaspLib v2 | `WaspLib-main` archive, `2026.10.20-7ad045c` | GPLv3 | Static source inspection; `utils/cache-reader` submodule and docs site unavailable |
| Legacy WaspScripts | local `legacy/waspscripts/` snapshot | no license file in snapshot (treat as all-rights-reserved) | Static inspection only; contains inline account/profile fields (values not reproduced) |
| RuneLite | cached 1.13.10 client/runtime jars + existing bridge POC | BSD-2-Clause (upstream LICENSE fetched/read) | Static class/API inspection (`javap`/jar listing) and existing POC docs |
| Quest Helper | `Zoinkwiz/quest-helper` commit `b7cd9948b4c8ecadaa6856e5b9df5c089f75bc33`, version 4.19.0, 2026-12-13 | BSD-2-Clause | Cloned shallow read-only into temp; static source/test inspection; not built/run |

### 3.2 Representation matrix

| Domain | Simba / SRL-T | WaspLib v1 / v2 | Legacy WaspScripts | RuneLite public API (1.13.10) | Quest Helper 4.19.0 | Local workbench today |
|---|---|---|---|---|---|---|
| **Inventory slots** | SRL-T `TInventory` record with 4×7 `Grid` slot boxes, `HIGH_SLOT=27`, drop/random patterns, shift state; `TItemInterface` maps point→slot and finds items (`main/interfaces/gametabs/inventory.simba:28,59,72`; `core/iteminterface.simba:12-61`) | v2 `TSlotInterface` (name, `Slots: TBoxArray`, optional dynamic `SlotsFunction`, precondition) + `TItemInterface` (slots pointer, recognize offset, precondition; image-find + recognize methods) (`main/interfaces/slotinterface.simba:50`; `iteminterface.simba:51`; `gametabs/inventory.simba:16`); v1 has item finder/container handlers | Scripts call `Inventory.Items.Setup`, `Inventory.Slots.Click`, `Inventory.Items.Count`, random slot patterns; behavior inline in scripts (e.g. `auto/BankStanding.simba`, `Herblore/HerbCleaner.simba`) | `Client.getItemContainer(InventoryID.INVENTORY/EQUIPMENT/BANK)` → `ItemContainer.getItems()` with item id/quantity; passive `ItemContainerChanged` event; `InventoryID` constants | `ItemRequirement` tracks required item id/alternative ids/quantity/equip flags/charged item status/known per-container states (`requirements/item/ItemRequirement.java:63,184,999`); `TrackedContainers` enum (equipped/inventory/bank/potion storage/group storage/rune pouch/key ring) (`TrackedContainers.java:27`) | No inventory model; only goblin/OCR/loot/XP templates; image/PNG assets for goblin reference crops |
| **Interface regions** | SRL-T `TInterfaceAlignment`/`TInterface` with `Bounds/Center/Width/Height`, button colour/dim matching, `TInterfaceArea` mode-dependent bounds and `IsOpen` colour checks (`core/interface.simba:7-25`; `mainscreen/interfacearea.simba:9+`); chat as `TChat(TInterface)` with fixed line boxes (`interfaces/chat/chat.simba:41+`) | v2 mode-dependent setup: `TInterface` core bounds/quad; `TInterfaceArea` bounds chosen by client mode (fixed/resizable/modern compact/wide) (`main/interfaces/interface.simba:14`; `interfacearea.simba:24+`); interfaces set up in dependency order in `main/interfaces/setup.simba`; `TItemInterface`/`TSlotInterface` compositions | Hard-coded coordinates/modes often assumed fixed; `MainScreen.IsUpText`, `Bank.Open`, `Chat.*` calls inline | Widgets: `Client.getWidget(int/group,child)` → `Widget.getBounds()/getText()/isHidden()/getSpriteId()/...`; `topLevelInterfaceId`; `WidgetLoaded/Closed` events; menu entries with widget ids | `WidgetTextRequirement` (widget text/children/ranges), `WidgetPresenceRequirement`, `WidgetSpriteRequirement`, `WidgetChoiceStep(s)` / widget highlights; depends on `net.runelite.api.gameval.InterfaceID` | No interface region model; OCR uses fixed top-left fractions; `read_uptext` only limited glyph atlas; bridge exposes `top_level_interface_id` and menu but not generic widget geometry/text |
| **NPCs / entities** | SRL-T `TNPCV2` (extends `TMapObject`: id/name/category/uptext/actions/size/coordinates/finder/filter/dot type) and map object/NPC arrays (`main/map/objects.simba:14,610`) | v2 `TMapNPCData`/`TMapNPCs` cache-derived NPC definitions/spawns (id, level, category, actions, minimap-dot flag, spawn global coordinates, model size/height/colours) (`main/position/map/mapnpcs.simba:40,62`); `TEntity` runtime record with colors/finder/minimap dots/uptext/coordinates/model/walker (`entities.simba:33`) | Scripts create `TRSObject`/look up objects or rely on UpText/colour; mob slayer/combat scripts loop attack patterns with fixed sleeps (`Combat/MobSlayer.simba`, `Combat/gemstoneDebug.simba`) | `Client.getNpcs()`, `getPlayers()`, `getLocalPlayer()`; `NPC` id/index/name/combat level/world+local location/animation/pose/interacting/health ratio+scale/isDead/overhead; `NpcSpawned/Despawned/Changed`, `HitsplatApplied`, `InteractingChanged`, `AnimationChanged`, `ActorDeath` events; `Perspective.localToCanvas/localToMinimap` | `NpcCondition` (npc id, zone, animation, spawn/despawn/change handlers) (`requirements/conditional/NpcCondition.java:36,81`); `NpcStep`, `NpcRequirement`, `NoFollowerRequirement`, `NpcInteractingRequirement`; uses client NPC lists/events and chat messages | Frozen goblin detector produces boxes/confidence/similarity; no stable NPC identity/tracking/health/quest-role model; bridge snapshot has NPC/player list with world/local/canvas/animation/interacting/health |
| **Objects / landmarks** | SRL-T `TMapObject` with id/name/category/actions/size/global coordinates/finder/walker/filter flags; map dictionary from JSON/cache; `MapToMM/MapToMS`; `TObjectFinder` colour clusters; `world.graph` and `map.graph` bundled (`main/map/objects.simba`; `main/walker/*.graph`) | v2 `TMapObjectData`/`TMapObjects`: id, name, category, actions in menu order, type/shape, global coordinates + rotations, footprint size, height, model colours; derived from game cache (`main/position/map/mapobjects.simba:40,60`); `TObject` runtime wrapper with finder/walker/UpText; collision graph generator (`utils/webgraphgen.simba:30`), `TWebGraph` (`webgraph.simba:30`) | Hard-coded `TRSObject.Create(@Map.Walker, [1,1,7], [[x,y]], ['Bank'])` objects and `Map.Walker.WebWalk`/`WalkClick`; object interactions inline | `WorldView/Scene/Tile` exposes tiles, objects (`GameObject`, `WallObject`, `GroundObject`, `DecorativeObject`), ground items, tile settings/shapes, collision maps, map regions; `ObjectComposition` via `getObjectDefinition`; menu entries identify object/action | `ObjectStep` scans `Scene.getTiles()`/object events, resolves `DefinedPoint` world/local/instance points and clickboxes (`steps/ObjectStep.java:54,204`); `Zone`/`ZoneRequirement` spatial predicates (`requirements/zone/ZoneRequirement.java:45,120`); `ObjectCondition`; `WorldMapPointManager` overlays | No object/landmark catalog or graph; OCR/template gates only; bridge lacks scene objects/collision/map regions |
| **Spatial information** | SRL-T `main/mm2ms.simba` + `mm2ms_projector.simba` maintain perspective matrices, fixed/resizable constants, zoom/eye tables and inverse transforms; `main/map/map.simba` coarse-to-fine map localization from minimap sample; `main/walker/walker.simba` + `world.graph`; `main/map/maploader.simba` local/global indices | v2 `main/projection/mm2ms.simba` + `camera.simba` (fixed-point game camera view + matrix projector, zoom quads, inverse rays) and `projection.simba` (minimap↔mainscreen points/vectors/quads); `main/position/map/map.simba` coarse-to-fine map localization; `maploader.simba` explicit local/global coordinate transforms; `webgraph.simba` nodes/paths/walkable clusters/blocking/KD-tree; graph generated from collision image | Global coordinates passed as `TPoint` literals (e.g. `[8652,36686]`) and map chunk booleans; rotation via `Minimap.CompassDegrees`; `Map.Position()` used as state; no explicit observation/uncertainty model | `WorldPoint`/`LocalPoint` + `WorldPoint.fromLocalInstance`/`toLocalInstance`; `Perspective.localToCanvas/localToMinimap`; `WorldView` base/size/plane/map regions/collision maps; camera x/y/z/pitch/yaw/fp; `Canvas`/viewport offsets/scale; `MinimapZoom`; `Scene.getTiles` + tile shapes/settings/objects | `QuestPerspective.getWorldPointConsideringWorldView` handles normal and instanced/boat WorldViews; map world-point→graphics-point and minimap-point helpers (`steps/tools/QuestPerspective.java:49,65,218`); zone rectangles and cardinal travel steps; shortest-path integration is optional/configurable (assumes other plugin) | `coordinates.py` handles preview/image/roi/client/desktop only; `runelite_bridge.canvas_to_client_point` maps canvas→client using canvas screen origin; no world/local/plane/instance/minimap transform module; no graph |
| **Dialogue** | SRL-T `TChat` with line boxes, colour filters, OCR helpers, `ClickContinue`/`Chat.Continue`; login dialog handling (`main/interfaces/chat/chat.simba`; `login.simba:417+`) | v2 `TChat`/`TChatOption` OCR of visible chat options with boxes and number/space keys (`chatoptions.simba:21,50`); `TChatListener` polls/compares chat lines (`main/listeners/chat_listener.simba:26,77`); `TChat.GetMessage/GetTransparentMessage` | Scripts call `Chat.Continue`, `Chat.ContainsMessage` and fixed sleeps; parse `Combat/MobSlayer` or `Mining/MotherloadMiner` flows by chat text checks | `ChatMessage` event has type (dialog, game message, mesbox, etc.), name/sender/message, timestamp; chatbox/interface widgets with text; `WidgetClosed` events | `DialogRequirement` matches `ChatMessageType.DIALOG`/`MESBOX` sanitized text/talker and optionally requires `CHATMODAL` widget active (`requirements/npc/DialogRequirement.java:39,81,98`); `ChatMessageRequirement`/`MultiChatMessageRequirement`; `DialogChoiceStep(s)`/`WidgetChoiceStep(s)` select expected dialogue/choice; `ChatMessage` subscription in plugin/manager | `ocr.read_uptext` only limited glyph atlas (`W a l k h e r`) + Attack Goblin/Take Bones templates; no dialogue/options/text extraction; bridge captures `chat_message` events only |
| **Quest stages / objectives** | Simba: none (runtime/image library); SRL-T/WaspLib v1: script-specific procedural state, no first-class quest model found | WaspLib v2: no generic quest-stage model found; scripts implement objectives/state themselves; read-only/test capability flags | Procedural `init` loops with hard-coded item counts/coordinates, fixed waits, no declarative preconditions; scripts are single-purpose and duplicate state/reporting | `QuestState` (`NOT_STARTED`/`IN_PROGRESS`/`FINISHED`) and `Quest` helpers; `getVarbitValue`/`getVarpValue`/`getVarps`; `VarbitChanged` event; top-level interface id; no single universal objective/stage API | `QuestHelperQuest` enum ~284 quest entries with varbit/varp/quest/skill/player-quest metadata; `getState` uses quest script/var/skill/heuristic (`questinfo/QuestHelperQuest.java:307,863,884,898,936`); `QuestHelper` holds `currentStep`, manages state transitions (`questhelpers/QuestHelper.java:90,187,266,314`); `ConditionalStep` maps `Requirement→QuestStep` and picks active step each tick (`steps/ConditionalStep.java:58,79,379`); ~284 entries drive huge requirement/step trees | No objective/quest model; XP/session counters are heuristics (`xp_tracker`, `GoblinSession`); bridge exposes skills/inventory/events but no varps/quest vars |
| **World state / events** | SRL-T global records (`SRL`, `Map`, `Walker`, `Minimap`, etc.) and mutable global tolerance; no event bus | v2 global service records + polling listeners; explicit `WL_READ_ONLY`/`WL_TEST` directives disable fake input and setup changes (`main.simba`; `interfaces/setup.simba`); periodic listeners and recorder | Global variables per script, timers, `Sleep`, fixed checks; no schema/versioning; credentials inline in some scripts | Rich event bus (`GameTick`, `BeforeRender`, `ClientTick`, `GameStateChanged`, `Npc*`, `HitsplatApplied`, `InteractingChanged`, `AnimationChanged`, `StatChanged`, `ItemContainerChanged`, `MenuOptionClicked`, `ChatMessage`, `VarbitChanged`, `WidgetLoaded/Closed`, `WorldChanged`, etc.) plus snapshot getters; client-thread requirement | `QuestHelperPlugin` subscribes to ticks/state/var/item/chat/NPC/widget events and routes to managers (`QuestHelperPlugin.java:89,201,251,276,284,375,588,603`); `QuestManager` updates selected quest/step; `PlayerStateManager` tracks account type/keyring/loot events; `QuestContainerManager` tracks containers | Bridge snapshot+event ring exists; no unified event/state reconciliation; no world/quest state |

### 3.3 Findings

#### ENV-F01 — Slot and interface representations are layout-plus-precondition abstractions, not coordinates baked into logic

- **Evidence [V]:** SRL-T `TInventory` builds a 4×7 `Grid` of slot boxes around `GameTab` bounds
  and exposes `PointToSlot`; `TItemInterface` drives slot lookup through a `SlotBoxesFunction`
  (`SRL-T main/interfaces/gametabs/inventory.simba:28-120`; `main/interfaces/core/iteminterface.simba:12-61`).
  WaspLib v2 generalizes this into `TSlotInterface` (name, static boxes, optional dynamic
  `SlotsFunction`, precondition) and composes it with `TItemInterface` (pointer to slots, recognition
  offset, precondition), so inventory/equipment/bank/deposit/collect interfaces share the abstraction.
  WaspLib v2 interface bounds are selected by client mode (`FIXED`, `RESIZABLE`, `MODERN_COMPACT`,
  `MODERN_WIDE`) in `TInterfaceArea.SetupInterface`; setup is ordered by dependencies in
  `main/interfaces/setup.simba`.
- **Principle:** A UI region is a named, precondition-guarded geometry provider. Slots are an
  ordered index over boxes resolved for the current layout; "what is in slot i" is a separate
  observation/recognition problem from "where is slot i".
- **Workbench implication [I]:** Adopt `InterfaceLayoutProfile` + per-capture `InterfaceRegion` /
  `SlotLayout` semantic objects with mode/layout/scale/source provenance. Never hard-code fixed
  4×7 coordinates in reasoning; snapshot/plugin widget bounds and CV geometry must be cross-checked.
- **Limits:** Both upstream implementations still assume specific client modes/fonts/UI layouts;
  hidden/covered interfaces, tooltips, scroll, dynamic tabs, and game updates can invalidate geometry.
  Quest Helper's widget/text requirements are more direct for RuneLite but depend on versioned
  `InterfaceID` constants.

#### ENV-F02 — Inventory state separates container membership, quantity/charge semantics, and pixel appearance

- **Evidence [V]:** SRL-T/WaspLib v2 item interfaces use image matching/recognition against slot
  boxes and OCR stack numbers; WaspLib v2 has `TItem`/`TBankItem`/stack-box helpers and item data.
  Quest Helper `ItemRequirement` tracks required item ID, alternate IDs, quantity, must-be-equipped,
  partial equipment quantity, charged-item semantics, aggregate quantities, and per-container known
  states (`QuestHelper ItemRequirement.java:63,184,999`); `TrackedContainers` distinguishes
  `EQUIPPED`, `INVENTORY`, `BANK`, `POTION_STORAGE`, `GROUP_STORAGE`, `RUNE_POUCH`, `KEY_RING`
  (`TrackedContainers.java:27`). RuneLite exposes exact `ItemContainer.getItems()` and passive
  change events; Quest Helper subscribes in `QuestHelperPlugin.onItemContainerChanged` and tracks
  bank/group storage/loot/keyring state.
- **Principle:** Inventory semantics live in a normalized container model (`slot → item id/name/
  quantity/charge/faded/noted/selected`), not in raw pixels. Visual classification is one provider of
  that model; direct plugin state is another; they need verification, not conflation.
- **Workbench implication [I]:** `InventoryState` should carry slot count/layout id, per-slot
  occupancy + item identity + quantity + flags, active container/tab, provenance, and confidence.
  Quantities/charges need explicit integer/range semantics; stackable/noted/placeholder/fade states
  are first-class. Benchmarks should test CV-only and provider-backed paths separately.
- **Limits:** Item IDs/names and images change across game updates; item definitions are
  cache/client-versioned; screen CV must distinguish stack text, hover highlight, and DnD ghosting.

#### ENV-F03 — WaspLib v2 separates cache-derived knowledge (objects/NPCs) from runtime visual observation

- **Evidence [V]:** `TMapNPCData` stores ID/level/category/name/actions/minimap-dot flag/spawn global
  coordinates/model size/height/colours, and `TMapNPCs` indexes spawns by chunk
  (`main/position/map/mapnpcs.simba:40,62`). `TMapObjectData` stores ID/name/category/actions/type/
  rotations/global coordinates/footprint/height/colours, with cache-derived definitions and
  chunk loading (`main/position/map/mapobjects.simba:40,60`). WaspLib v2 also has `TEntity` and
  `TObject` runtime records (finder, minimap dots, UpText, model size, coordinates, walker)
  (`entities.simba:33`, `objects.simba:23`). SRL-T's `TMapObject` similarly stores JSON/cache-derived
  metadata (id/name/category/actions/size/coordinates) plus runtime finder/filter/walker state
  (`SRL-T main/map/objects.simba:14`). RuneLite API offers the equivalent runtime tiles/objects and
  definitions directly.
- **Principle:** Static/slow-changing catalogs (what exists, actions, size, appearance, spawn
  locations) are versioned *knowledge*; runtime instances (what is currently visible/hoverable/
  interactable, at what canvas/world point, with what animation/health) are *observations*.
- **Workbench implication [I]:** Keep a versioned, hash-addressed `WorldCatalog` (entities, objects,
  items, landmarks, zones) separate from `EntityObservation`/`ObjectObservation`. Never let an
  observation mutate the catalog or let an ID alone assert identity without confidence/evidence.
- **Limits:** WaspLib v2 cache-reader/assets submodules are unavailable in the supplied archive;
  cache-derived data is game-data provenance, not automatically licensed by the library's GPLv3
  license. RuneLite `gameval` constants are absent from the cached runtime jar in this environment
  (see ENV-F07), and IDs/actions can change with game revisions.

#### ENV-F04 — Spatial understanding is explicit coordinate transforms + graph topology + blocking, not a single "position" value

- **Evidence [V]:** WaspLib v2 `utils/webgraph.simba` defines `TWebGraph` with `Nodes`, `Paths`,
  `WalkableSpace`, `WalkableClusters`, `ObjectClusters`, `Blocking`, and a `KDTree`; `BlockArea`
  blocks/unblocks regions; `NearestPathable`/`FindPath`/`PathBetween` operate over clusters/nodes with
  optional random edge weighting (`webgraph.simba:30,159,265,427,473`). `webgraphgen.simba:30+` builds
  a graph from a collision image. `main/position/map/maploader.simba` maps local/global indices;
  `mm2ms.simba`/`camera.simba` implement projection and camera math; `minimap.simba` overlays
  minimap dots/orbs/compass. SRL-T has `mm2ms.simba`/`mm2ms_projector.simba`, map localization
  (`main/map/map.simba`), and bundled `world.graph` (81,598 bytes) and `map.graph` (156,328 bytes).
  RuneLite exposes `WorldView`/`Scene`/`Tile`/`CollisionData`, `WorldPoint`/`LocalPoint` including
  instance transforms, `Perspective.localToCanvas/localToMinimap`, camera and viewport geometry.
  Quest Helper's `QuestPerspective` explicitly handles instanced/boat WorldViews and map/minimap
  coordinate conversion (`steps/tools/QuestPerspective.java:49,65,218`).
- **Principle:** Represent each space explicitly (world tile/plane, local scene/instance,
  minimap, mainscreen canvas, client-area pixel, desktop pixel), each transform as a testable function
  with round-trip/diagnostic contracts, and spatial reasoning as graph operations over a versioned
  graph. Walkable clusters/blocked regions/plane/instance identity are part of graph validity.
- **Workbench implication [I]:** Add `CoordinateFrame` + `TransformEvidence` to environment state; add
  `GraphPack` (nodes, edges, clusters, blocked regions, door/obstacle edge types, provenance/hash) to
  knowledge; planning consumes a `StateView` and returns paths with validity/precondition checks.
  Keep projection/minimap validation independent from input.
- **Limits:** Upstream graph files/assets may be GPL/game-data encumbered; caching/compression formats
  are game-version-sensitive; map localization via template matching is ambiguous on repeated textures
  and occlusion; camera math differs between fixed/resizable/GPU modes and needs synthetic parity tests.

#### ENV-F05 — Dialogue and interface text are temporal observations, not a single OCR string

- **Evidence [V]:** WaspLib v2 `TChatOptions` OCRs visible chat option lines into `TChatOption`
  records (`Text`, `Bounds`, `Key`), maps line order to number keys, recognizes "Click here to
  continue" as space, and provides `IndexOf`/`Get`/`Contains`/`Select` helpers
  (`main/interfaces/chat/chatoptions.simba:21-210`). `TChat` models bounds/tabs/message lines/input/
  scroll and colour filters; `TChatListener` compares chat-message arrays over time
  (`main/listeners/chat_listener.simba:26-77`). SRL-T `TChat(TInterface)` has fixed line boxes and
  OCR/continue helpers (`interfaces/chat/chat.simba:41+`). RuneLite emits `ChatMessage` events with
  type/sender/name/message and exposes chat widgets; Quest Helper's `DialogRequirement` validates
  formatted dialog/mesbox text and active `CHATMODAL` widget state (`DialogRequirement.java:98`),
  while step classes hold dialog/widget choices (`QuestStep.java:146`, `steps/choice/*`).
- **Principle:** Dialogue state should be a sequence of events/turns with `(source/time, box/region,
  raw text or OCR candidate, parsed options, selected/expected action, active modal, confidence)`.
  Transcript text extraction and semantic interpretation/choice prediction are separate stages.
- **Workbench implication [I]:** Add `DialogueObservation`/`DialogueState` and "dialogue comprehension"
  benchmarks with separate transcription and semantic metrics; keep option selection/clicking out of
  the observer/parser. Use plugin `chat_message` events and widget text only as read-only evidence or
  offline labels; never synthesize selection.
- **Limits:** OCR on game sprites/anti-aliasing/wrapping is noisy; Quest Helper's `WidgetTextRequirement`
  and `DialogRequirement` assume specific widget/chat structures and can be fragile across updates;
  sanitized matching can miss paraphrases or hidden text; chat can contain private player data and must
  be redacted/avoided in persisted fixtures.

#### ENV-F06 — Quest/objective reasoning is declarative predicates + conditional step graphs over versioned game state

- **Evidence [V]:** Quest Helper's `Requirement` interface supplies `check(Client)`, display text,
  wiki URL, tooltip/color/hiding behavior; implementations cover item/quantities/containers, skills,
  quests, varp/varbit comparisons/bits, zones/rectangles, NPC conditions (id/zone/animation/events),
  object conditions, widget text/sprites/presence, chat/dialog history, and composite logic
  (`requirements/Requirement.java:45-52`; `requirements/var/VarbitRequirement.java:49,157`;
  `requirements/npc/DialogRequirement.java:39-98`; `requirements/zone/ZoneRequirement.java:45,120`;
  `requirements/conditional/Conditions.java:41,144`; `requirements/item/ItemRequirement.java:63,184`).
  `ConditionalStep` stores an ordered `Requirement → QuestStep` map, updates state each game tick and
  handles chat/NPC/widget events (`steps/ConditionalStep.java:58,79,379`). `QuestHelperQuest` spans
  ~284 enum entries with quest/varp/varbit/skill metadata and `getState` heuristics
  (`questinfo/QuestHelperQuest.java:307,863,884,898,936`). `QuestHelperPlugin`/`QuestManager` manage
  selected quest lifecycle and event subscriptions (`QuestHelperPlugin.java:89+`,
  `managers/QuestManager.java:64,136,186,283`).
- **Principle:** Objectives are not a single enum; they are declarative predicates over a normalized
  state plus a branch/step graph. Predicates should be versioned data/functions with evidence,
  preconditions, and expected observations. State transitions can be driven by explicit events or
  re-evaluated snapshots; unknown/stale state must block decisions rather than default to false/success.
- **Workbench implication [I]:** Introduce `ObjectivePredicate`/`ObjectiveState` and non-executable
  `StepSpec`/`Plan` records; keep static quest-guide knowledge in versioned knowledge packs separate
  from live observation state. Do not port Quest Helper's direct client calls or its `Client`/gameval
  coupling; clean-room predicates should operate on our `StateView`.
- **Limits:** Quest Helper uses RuneLite internal/script IDs (`Client.runScript(QUEST_STATUS_GET)` in
  places), `latest.release` API and `gameval` constants; it is a live plugin, not an offline spec.
  Many checks rely on timing/history (chat seen, NPC saw animation) and can be brittle. Var/quest IDs
  change across game versions and are not all exposed by the current bridge.

#### ENV-F07 — RuneLite API gives direct state but is constrained; the current bridge is the right read-only seam

- **Evidence [V/D]:** The cached `runelite-api-1.13.10-runtime.jar` exposes `Client` getters for local
  player, NPCs/players, widgets, menu entries, varps/varbits, skill levels/XP, item containers, game
  tick/state, camera/viewport, `getTopLevelWorldView`/`Scene`/`Tile`/`CollisionData`, and
  `Perspective` projection; events cover ticks/render/state/entities/items/stats/menu/chat/var
  changes. Existing bridge POC found:
  - client getters must run on the client thread (assertion errors from plugin `startUp()`/HTTP
    threads), so snapshots must be built in client-thread callbacks and cached;
  - official launcher sets launcher version and disables developer mode; local sideloading requires
    direct JVM launch with `-ea --developer-mode` (a local dev/test path, not stealth);
  - the runtime jar has `net/runelite/api/gameval/` only as an empty directory entry, so Quest
    Helper's `net.runelite.api.gameval.*` constants are not available in this cached runtime jar;
  - the bridge is read-only, GET-only, loopback-only, one port per client, has no authentication,
    and does not expose input APIs;
  - current plugin snapshot lacks minimap draw area/compass/zoom/player-minimap point, collision/scene
    detail, widget tree/text, varps/varbits, quest state, and events ring limits (250).
- **Principle:** Use the supported public API only inside a small read-only companion plugin, publish
  a minimal sanitized snapshot/event contract over loopback, and treat provider state as one evidence
  source subject to freshness, versioning, and cross-checks. Do not use Java reflection/JNI/injection
  or plugin-side input synthesis.
- **Workbench implication [I]:** Extend the existing `StateProvider` seam rather than inventing a
  second bridge. Add capability descriptors, field-level provenance/freshness, and optional read-only
  fields later (minimap geometry, compass, widget text/geometry, varps) only after contract tests.
  Keep the bridge optional and fallback-capable: CV-only must still function offline.
- **Limits:** Live state is unavailable offline; plugin/API/game updates can break fields; local
  developer-mode hook is not equivalent to Plugin Hub distribution or Jagex approval; account/rules
  risk remains an explicit user decision. Read-only state does not itself grant permission for
  automated gameplay.

#### ENV-F08 — Testing/diagnostic patterns worth reusing; gaps in upstream coverage

- **Evidence [V]:** Simba 2000 has numeric regression tests (color counts, tolerance, masked
  template/cache parity) and a test runner (`Tests/RunTests/tester.simba`; existing study F14).
  WaspLib v2 has compile/run test workflows, a `WL_TEST` compile smoke test, listeners/diagnostics,
  map debugger, recorder, and `SaveAnonymousScreenshot` redaction (`tests/000.simba`;
  `main/interfaces/setup.simba:106-126`; existing study F14). Quest Helper has JUnit 5/Mockito tests
  (16 test files) including bulk instantiation/requirement checks over the quest enum
  (`src/test/java/com/questhelper/questhelpers/QuestHelperTest.java`), condition logic tests
  (`requirements/conditional/ConditionsTest.java`), puzzle solvers, and mocked client fixtures.
  The local harness already provides deterministic fixture hashing, JSON configs/results, baseline
  regression, diagnostics, and knowledge validation.
- **Principle:** Prefer small deterministic parity/regression assertions, bulk schema/instantiation
  checks over large knowledge packs, evidence-linked knowledge, and redacted visual diagnostics.
  Coverage is uneven upstream: Quest Helper tests are mostly structural/logic tests and do not
  validate live quest execution; Simba/WaspLib wrappers are compile-heavy.
- **Workbench implication [I]:** Extend the harness with episode-level benchmark runners and schema
  validators; keep deterministic metrics strict and latency checks optional; add "every annotated
  record is referenced/valid" checks for walkthrough packs; preserve failed approaches in the
  knowledge registry.

#### ENV-F09 — Licensing and dependency boundaries

- **Evidence [D/V]:**
  - **RuneLite:** BSD-2-Clause (copyright 2016-2017 Adam; LICENSE fetched/read).
  - **Quest Helper 4.19.0:** BSD-2-Clause (`LICENSE`, copyright 2020 Zoinkwiz); depends at compile/test
    time on `net.runelite:client:latest.release`, Lombok 1.18.30, Guice 4.1.0, Gson 2.8.5,
    JUnit Jupiter 5.5.2, Mockito 5.17.0; production tree 727 Java files / ~186,644 lines with 2,958
    `net.runelite.api` import lines; `runelite-plugin.properties` version 4.19.0.
  - **Simba:** GPLv3; some matching/FFT units additionally carry Apache-2.0 headers.
  - **SRL-T 0.1.3 and WaspLib v1/v2:** GPLv3 (`LICENSE`/`LICENCE`).
  - **Legacy WaspScripts snapshot:** no license file found in `legacy/waspscripts/`; treat as
    all-rights-reserved unless provenance clarifies.
  - **Local repo:** no root `LICENSE`/`NOTICE` found in `git`/working tree listing.
  - **Quest Helper assets/guide data:** its code license does not automatically settle rights to
    game cache data or third-party wiki assets; treat data provenance separately.
- **Principle:** BSD-2 code can be reused with notice retention; GPLv3 code triggers strong
  copyleft/combined-work obligations on distribution; game-data assets are a separate question. Until
  a repository license/attribution policy is decided, use clean-room implementations of mathematical/
  architectural ideas and cite sources. Do not copy Quest Helper's client calls, WaspLib assets/
  cache-reader data, or legacy scripts (which also contain account fields).
- **Workbench implication [I]:** Any later reuse of code/assets must add a `NOTICE`/license decision,
  preserve copyright/license headers, mark modifications, and record upstream commit/hash in metadata.

#### ENV-F10 — Cross-project capability gaps

No examined project provides all of:

1. a provider-independent `EnvironmentState` with field-level provenance, confidence, freshness,
   coordinate frame, and observation-vs-inference separation;
2. offline, versioned recorded-observation episodes spanning frame + plugin snapshot/events with
   deterministic splits and no live-client dependency;
3. calibrated uncertainty and abstention for CV-derived semantic facts;
4. a generic verification layer that cross-checks multiple providers and detects stale/contradictory
   state (e.g., plugin tile vs minimap patch vs detection/OCR);
5. a unified versioned knowledge layer for catalogs, graph packs, quest guides, and walkthrough
   records with hash/provenance/license metadata;
6. safe, read-only benchmark fixtures for inventory, NPC, dialogue, landmark, and spatial reasoning
   with held-out discipline;
7. walkthrough ingestion from transcript/keyframes into reviewed structured records that remain
   non-executable guidance.

These gaps define ENV-001's contribution.

---

## 4. Provider-independent environment abstraction

### 4.1 Design principles

1. **Observation ≠ semantic state ≠ knowledge.** Raw frames/events/snapshots are immutable evidence;
   semantic state is a normalized, provenance-tagged interpretation; knowledge is versioned reference
   data; reasoning consumes read-only views; verification evaluates consistency and readiness.
2. **Every fact is evidence-bearing:** source provider/id, capture/receive time, sequence/tick,
   freshness/validity window, confidence/uncertainty, coordinate space, assumptions, and links to raw
   observation IDs.
3. **No provider imports in reasoning.** Providers adapt into contracts; reasoning/verification import
   only contracts and pure data structures. Offline modules remain isolated from capture/input/network.
4. **Fail-closed uncertainty.** Missing, stale, occluded, low-confidence, or contradictory state is
   `uncertain`/`unknown` and triggers re-observation or abstention—not a guess and never a click.
5. **Read-only by construction.** No layer below the existing explicit input boundary can synthesize
   input; plugin API access stays public/getter/event-only, loopback-only, sanitized.
6. **Offline-first and reproducible.** Every benchmark/dataset/knowledge pack has schema version,
   content hashes, provenance/license, deterministic generator/seed (when synthetic), splits, and
   baseline regression results.
7. **Actuation is out of scope.** ENV-001 ends at verified diagnostic/planning state. Future actuation
   must be a separate, explicitly authorized integration through existing dry-run/arming/foreground
   validation + release controls; no live control is designed/implemented here.

### 4.2 Layered architecture

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ Presentation / Diagnostics (later milestone; read-only overlays/JSON)       │
└───────────────────────────────▲─────────────────────────────────────────────┘
                                │ verified state/plan evidence
┌───────────────────────────────┴─────────────────────────────────────────────┐
│ Verification layer: schema/freshness, cross-provider & temporal checks,      │
│ precondition/postcondition checks, conflict detection → verified|uncertain  │
└───────────────────────────────▲─────────────────────────────────────────────┘
                                │
┌───────────────────────────────┴─────────────────────────────────────────────┐
│ Reasoning/Planning (pure): inventory/entity resolution, dialogue parsing,   │
│ landmark localization, spatial routing, objective step selection            │
│ consumes StateView + KnowledgeView → Decision/Plan (non-executable)         │
└───────────────▲───────────────────────────────────────▲─────────────────────┘
                │                                       │
┌───────────────┴─────────────────────┐   ┌─────────────┴─────────────────────┐
│ Semantic State                      │   │ Knowledge (versioned, hashed)      │
│ EnvironmentState: WorldState,       │   │ WorldCatalog (items/NPCs/objects/  │
│ PlayerState, InventoryState,        │   │ landmarks), InterfaceLayouts,      │
│ EntityCollection, InterfaceState,   │   │ GraphPacks, QuestGuides,           │
│ DialogueState, SpatialState,        │   │ WalkthroughPacks, ResearchKnowledge│
│ ObjectiveState                      │   │ (existing experiments/knowledge)   │
└───────────────▲─────────────────────┘   └────────────────────────────────────┘
                │ normalized observations with provenance
┌───────────────┴─────────────────────────────────────────────────────────────┐
│ Observation adapters/providers:                                              │
│ offline_fixture | cv_frame (capture+recognition/OCR) | runelite_plugin      │
│ (existing read-only loopback bridge) | recorded_episode replay              │
│ → ObservationEnvelope(snapshot/event/frame/transcript) + capabilities       │
└─────────────────────────────────────────────────────────────────────────────┘
   [Existing capture/input APIs remain separate; reasoning never imports input]
```

### 4.3 Contracts (proposed names; no production code changed yet)

#### Observation envelope

```text
ObservationEnvelope
  schema_version: int
  observation_id: str                 # content-addressed/unique
  source_kind: "offline_fixture" | "cv_frame" | "runelite_plugin" | "recorded_episode"
  source_id: str                      # fixture id / plugin instance / recording id
  provider_version: str
  captured_at_ms: int
  received_at_ms: int
  sequence: int | None                # provider sequence/event seq
  game_tick: int | None
  freshness_ttl_ms: int | None
  frame_ref: str | None               # SHA-256 + dimensions + coordinate metadata
  payload_kind: "frame" | "snapshot" | "event" | "transcript"
  payload: mapping                    # provider-native, schema-versioned, sanitized
  integrity_sha256: str
  redaction: list[str]                # e.g. names/chat/account fields removed
```

#### Semantic facts and state

Every semantic value is wrapped with evidence rather than stored as a bare scalar:

```text
SemanticFact[T]
  value: T
  provenance: "observed" | "derived" | "inferred"
  sources: [observation_id, ...]
  confidence: float | None            # calibrated only when calibration exists
  observed_at_ms: int
  valid_until_ms: int | None
  coordinate_space: str | None        # world/local/minimap/canvas/client/desktop
  assumptions: [str, ...]
  conflicts: [fact_evidence, ...]     # unresolved contradictions, if any
```

Proposed `EnvironmentState` categories (all fields may be `unknown`/stale):

| State block | Core fields | Primary providers |
|---|---|---|
| `WorldState` | game state/logged-in, world, revision/client version, plane, instance id, map region/regions, base coordinates, tick/sequence/time | RuneLite bridge; fixture metadata |
| `PlayerState` | world/local/canvas position, animation/pose, interacting actor, health fraction, account type (sanitized), camera/viewport/zoom/scale | RuneLite bridge; CV projection |
| `InventoryState` | active container id, layout profile, slot count, per-slot occupancy/item id/name/quantity/flags (faded/noted/selected), equipment, bank summary | Plugin containers; CV slot classifier |
| `EntityCollection` | NPCs/players/ground items: stable observation-local id, optional game index/id, class/name/level, world/local/canvas/minimap positions, bbox/mask, health fraction, animation, interaction, visibility/occlusion, TTL | Plugin snapshot; frozen/new CV detectors; OCR/UpText |
| `InterfaceState` | active top-level interface, open menus/dialogue/modal, tab, region bounds for known interfaces/slots, widget text/options, focus/occlusion | Plugin widgets/menu; CV layout resolver |
| `DialogueState` | active dialogue/modal, turns/messages with speaker/text/options, selected/expected option if observed, transcript refs, confidence | Plugin chat events/widgets; OCR/dialogue parser |
| `SpatialState` | resolved CoordinateFrames/transforms, minimap geometry/compass/zoom, current map patch, graph location/cluster, obstacles/doors observed, navigation status | Plugin camera/position + world map; CV minimap/compass; GraphPack |
| `ObjectiveState` | active objective/quest id/stage (or unknown), predicate evaluations + evidence, current step candidates, goal/target constraints | Knowledge guides + verified state; plugin varps/quest state later |

#### Knowledge plane

- **`WorldCatalog`:** versioned, hash-addressed catalogs for items/NPCs/objects/landmarks/zones with
  definitions, actions, appearance/size, aliases, provenance, license/attribution, game-version
  compatibility. Never mutate from observations.
- **`InterfaceLayouts`:** per-client-mode/resolution layout profiles (fixed/resizable/modern) with
  named regions/slots/anchors, source/version, confidence; verified by synthetic frames + provider
  geometry.
- **`GraphPack`:** nodes/edges/clusters/walkable/blocked regions/plane/instance, obstacle/door/shortcut
  edge types, cost model, provenance/hash; graph generator/version recorded.
- **`QuestGuide`/`ObjectiveSpec`:** declarative, game-versioned requirement/step data: preconditions,
  expected observations/postconditions, alternatives, evidence links; not direct client scripts.
- **`WalkthroughPack`:** reviewed structured records extracted from transcripts/keyframes/guides.
- **`ResearchKnowledge`:** existing `experiments/knowledge/knowledge.json`, with findings/hypotheses/
  failed approaches/limitations and experiment links. World/knowledge packs link back to research
  claims via evidence IDs where appropriate.

#### Reasoning contract

Pure functions consume immutable `StateView` + `KnowledgeView` and emit diagnostics/plans:

```text
ReasoningRequest(goal, state_view, knowledge_view, params) -> Decision | Plan | Abstain
Decision/Plan
  plan_id, goal, created_at_ms
  facts_used: [fact_id, ...]
  assumptions: [...]
  preconditions: [Predicate]
  steps: [NonExecutableStepSpec]       # guidance/proposed targets only
  expected_observations: [Predicate]   # what verification should see after an external action
  alternatives: [...]
  confidence/uncertainty
  explanation
```

Reasoners include: inventory classifier/quantity parser, entity resolver/classifier/tracker, dialogue
transcriber/parser/intent-option matcher, landmark detector/localizer, spatial graph builder/planner/
coordinate transformer, objective predicate evaluator/step selector. None may import input/capture/
plugin client libraries or execute network/OS actions.

#### Verification contract

```text
VerificationResult
  status: "verified" | "uncertain" | "contradicted"
  checks: [{name, passed, severity, evidence_refs, detail}]
  required_reobservation: [reason/region/provider]
  state_confidence: map[block, float|None]
```

Required check families:
- **Schema/version/integrity:** schema compatibility, SHA-256 match, manifest/hash validation.
- **Freshness/liveness:** `now - observed_at <= valid_until`, sequence monotonicity, expected ticks.
- **Provider self-consistency:** logged-in/game-state coherence, world/local/plane validity, canvas
  bounds, no menu/dialogue conflict unless expected.
- **Cross-provider checks:** plugin world/local tile ↔ minimap/map patch/compass; plugin canvas
  position ↔ CV box/landmark; plugin container item id ↔ inventory CV classification; plugin chat
  event ↔ dialogue OCR; plugin screen origin ↔ captured frame bounds.
- **Temporal checks:** motion bounded by tick/time; teleport/instance/map-load discontinuity flagged;
  no silent state replacement on stale/contradictory observation.
- **Plan checks:** preconditions satisfied by verified state; expected observations defined; path
  validity includes blocked/cluster/plane/instance and unmodeled doors/shortcuts; no plan on unknown.
- **Fail-closed policy:** any required check `contradicted` → stop/re-observe; any critical `unknown` →
  abstain; never "assume success" or auto-fill from stale data.

### 4.4 Provider capability model and reuse of existing bridge seam

Extend/reuse the existing `StateProvider` shape (`name`, `poll()`, `status()`) with a read-only
capability descriptor and observation/event adapter; keep `PluginStateProvider` and
`FallbackStateProvider` behavior compatible.

| Provider | Typical use | Capabilities | Freshness/requirements | Main risks/limits |
|---|---|---|---|---|
| `offline_fixture` | Deterministic benchmarks, regression | frame/mask/box/points/polygon + future episode text/relations/state | static/hash | synthetic domain gap; no real-world occlusion/lighting |
| `cv_frame` (current/experimental CV) | Read-only capture, offline recorded frames | pixel observations: detections/UpText/OCR/color/masks | per capture; capture may fail/occlude | detector limitations; uncalibrated confidence; no direct world/inventory/event truth |
| `runelite_plugin` (existing bridge) | Live read-only state and recorded episode labeling | world/local/canvas player/NPCs/players/items, containers, skills, menu, events, camera/canvas | client-thread cached snapshot; stale threshold ~1500 ms; dev-mode plugin required | local sideload only; versioned APIs/gameval; incomplete semantic coverage (no minimap/quest/collision/widgets currently) |
| `recorded_episode_replay` | Offline benchmarks/replay | timestamped frames + snapshots/events/transcripts with provenance | immutable files/hashes | privacy/redaction, storage, no live liveness; annotations/review cost |
| `hybrid` (future verification-only) | Cross-source validation | combines provider facts with explicit provenance/conflict reporting | requires freshness/alignment | clock/sequence skew, disagreement policy, cannot invent missing facts |

A capability descriptor should enumerate at least: `world_position`, `plane_instance`, `camera`,
`canvas_geometry`, `minimap_geometry`, `inventory`, `equipment`, `bank`, `entities_npc`, `entities_player`,
`ground_items`, `scene_objects`, `collision_maps`, `interface_widgets`, `dialogue_events`,
`quest_vars`, `skills`, `menu`, `events`, `offline`, `read_only: true`, `max_freshness_ms`,
`api_version`. Reasoning asks the state view for facts, not the provider.

### 4.5 Conflict, retention, and privacy rules

- **No silent merge:** conflicting provider facts remain both listed with provenance; state value is
  `uncertain` until verification resolves by evidence/freshness/confidence or re-observation.
- **Memory-first:** live observations are ephemeral; recording is explicit opt-in, local-only, and
  redacted (names/private chat/account fields) before persistence. Never auto-persist private captures.
- **Version pinning:** each observation/state record records provider version, game/client revision,
  schema version, sequence/tick, and hashes; unknown provider version marks facts lower confidence.
- **Offline isolation:** environment contracts/pure reasoning/algorithms live under experiments/
  isolated modules initially; no import of `input.py`, OS input, network clients, or credential code.

---

## 5. Benchmark design

### 5.1 Shared evaluation architecture (reuse + extension)

Reuse:
- `experiments/harness/fixtures.py` manifest/hash verification pattern and fixture-set versioning.
- `runner.py` experiment config/results/baseline/regression/diagnostic conventions.
- `metrics.py` mask/box/AP/timing functions and existing `AlgorithmResult` model where applicable.
- `knowledge.py` evidence separation, experiment links, failed approaches, limitations.
- `experiments/fixtures/v1` deterministic synthetic generator pattern; never overwrite a fixture
  version in place.
- `backend/app/experiment_log.py` JSONL decision ledger (git-ignored `logs/`) for iteration history.

Required extension (design only; do not implement in discovery):
- **`ObservationEpisodeSet` schema v1** (separate from existing image fixture manifest v1 to preserve
  compatibility): manifest hashes for episode files; each episode contains ordered records with
  timestamps, source kind/provider version, frame references/hashes, snapshot/event/transcript refs,
  annotations, split metadata (`synthetic_dev`, `recorded_dev`, `recorded_heldout`), redaction status,
  provenance/license.
- **Algorithm interface for episodes:** run over an episode/record stream and emit per-record/per-episode
  outputs (structured facts, masks/boxes, text, state transitions, plans) plus confidence/abstention.
- **Metrics for structured/temporal outputs:** transcription (CER/WER), extraction F1, top-k accuracy,
  localization error, calibration ECE/Brier (when confidence supplied), trajectory/path validity,
  state transition accuracy, coverage/abstention curves.
- **Strict split/leakage enforcement:** manifest-level split; generation seed/parameters; no tuning on
  held-out; separate captures by session/region/time where possible; record source-day/region to avoid
  random-crop leakage. Keep frozen v0.5 evaluation artifacts untouched; new models are new experiment
  IDs/versions with their own baselines.
- **Diagnostics:** deterministic overlays/masks/plots and structured JSON; no private capture commits.

### 5.2 Common benchmark matrix

| Benchmark | Primary task | Controlled/synthetic fixtures | Recorded/authorized fixtures | Metrics | Baseline(s) | Guardrails |
|---|---|---|---|---|---|---|
| **ENV-B1 Inventory classification** | Layout/slot resolution; occupancy; item class; quantity; flags; active container/tab | Deterministic synthetic slot grids, item sprites from authorized local assets, layout profiles, stack numbers, fades/selection, DnD/hover/tooltip, transforms, compression/noise | Redacted slot crops/episodes with manual labels; optional plugin container snapshot only as separate provider/label (not CV input) | Slot occupancy F1, item top-1/top-5 accuracy, quantity exact/MAE, mask IoU, box AP, per-layout breakdown, ECE, latency | Color/template matching; hash/CRC candidate + masked ZNCC (clean-room ideas); provider snapshot upper bound | No held-out tuning; preserve v0.5; license assets; separate CV-only vs provider-backed results |
| **ENV-B2 NPC recognition** | Detect NPCs/players, identify class/name/id, health/interaction/animation, track over time | Existing goblin fixture assets + deterministic compositing: occlusion/overlap/lighting/scale/blur/noise/crop; synthetic motion/occlusion sequences | Existing validation/held-out frames (unchanged) + new curated redacted episodes; plugin snapshots/events as offline oracle/labels where available | Box AP/IoU, NPC ID top-1, health-fraction MAE, track ID switches/F1, state-transition accuracy, cross-source agreement, ECE | Frozen v0.5 goblin detector (reference), limited UpText/Attack Goblin gate, new experimental detector/classifier, bridge-vs-CV comparison | Never tune on `heldout_v0.5`; preserve v0.5 artifacts; report synthetic vs real separately; no private captures committed |
| **ENV-B3 Dialogue comprehension** | Detect dialogue state; transcribe text/options; extract speaker/intent/stage cues; predict option/state change | Synthetic fixed-font/colour/background text panels, wrapping/scroll/occlusion/blur/scale/compression/noise; controlled vocab/grammar and paraphrases | Redacted dialogue/chat episodes from local recordings/transcripts; plugin `chat_message`/widget text as offline label/oracle | CER, WER, option-set F1, exact option match/top-k, intent/field F1, dialogue state-transition accuracy, confidence ECE, abstention rate | Current `read_uptext` limited atlas/templates; clean-room colour-mask/glyph matching; general/offline OCR candidate; rule/grammar parser; provider-event label baseline | No click/select actions; redact player names/chat; separate transcription from semantic inference; split unseen vocabulary/quests |
| **ENV-B4 Landmark recognition/localization** | Detect/identify landmarks; localize world tile/region/plane; estimate compass/zoom/minimap alignment | Synthetic top-down maps/minimap crops with yaw/zoom/rotation/noise/occlusion/partial views; rendered landmark/icon composites; deterministic transforms with known truth | Redacted scene/minimap frames with manual annotations; plugin world/local/camera snapshot as cross-check label on recorded episodes | Top-1/top-5 landmark ID, localization error (px/tile), recall@tolerance, false-localization rate, yaw/zoom error, ECE, cross-source agreement | Template matching/ZNCC, clean-room coarse-to-fine search, feature matching, map-patch correlation from graph/catalog | Map/data license/provenance; held-out region/split; no private captures; no live control |
| **ENV-B5 Spatial reasoning** | Build/query graph; transform coordinates; path plan with blocked/cluster/doors/shortcuts; detect invalid/stale state | Deterministic synthetic grids/graphs: multi-cluster, blocked tiles, multi-plane/instances, conditional doors/shortcuts, noisy/missing observations, coordinate round-trips | Recorded redacted episodes combining plugin snapshots + frames + event sequences (offline); no live execution | Path validity %, optimal cost gap, reachability precision/recall, transform round-trip error, blocked-path rejection, replan/uncertainty detection, calibration | BFS/Dijkstra/A*; KD-tree nearest-node + cluster compatibility; naive distance baseline; graph validity invariants | Plan only; no clicks/routes executed; version/hash graph packs; reject unmodeled doors/unknowns |

### 5.3 Benchmark protocols and decision outputs

#### ENV-B1 — Inventory classification

- **Inputs:** frame observations of inventory/equipment/bank tabs + layout profile; optional separate
  provider snapshot for hybrid comparison.
- **Fixture design:** synthetic slot grids with exact slot boxes/masks; deterministic plugins:
  layout family (fixed/resizable/modern), spacing/scale, background/lighting, stack digit glyphs
  (1/2/3 digits, comma/format variants), charged items (dose numbers), noted/faded/selected/empty,
  hover highlight/tooltip, drag ghost, adjacent tabs/orbs; split by layout/transform generator seed.
- **Decision output:** which layout profiles, item-matching pipeline (color mask vs hash + masked
  ZNCC vs classifier), and confidence/abstention thresholds are robust enough for a first offline
  inventory observer; whether CV-only is viable or hybrid/provider-backed is needed for a task.
- **Evidence links:** results JSON/baseline/diagnostics under `experiments/env_inventory_v1/`; findings
  to knowledge registry with experiment refs; do not modify v0.5.

#### ENV-B2 — NPC recognition

- **Inputs:** frames/temporal sequences; optional plugin entity snapshots/events as labels/cross-check.
- **Fixture design:** retain existing validation/held-out sets for regression/comparison without
  tuning; add deterministic composition using authorized goblin references (13 good assets) and
  synthetic backgrounds/occluders/overlaps/lighting/blur/noise, plus temporal move/occlusion
  sequences with known IDs/tracks. Recorded episodes must be redacted (no player names/chat) and
  licensed for local use.
- **Decision output:** measurable improvement path over v0.5 for detection/ID/health/tracking; how much
  bridge-provider state improves verification vs CV-only; failure taxonomy (foliage/water/UI/overlap/
  occlusion).
- **Guardrails:** frozen v0.5 unchanged; `heldout_v0.5` not used for tuning; treat provider labels as
  one evidence source, never ground truth for all game versions; validate synthetic-to-real transfer
  separately.

#### ENV-B3 — Dialogue comprehension

- **Inputs:** dialogue/chat/option regions + temporal chat events + transcripts.
- **Fixture design:** synthetic text strips with game-like fonts/colours/backgrounds, line wrapping,
  truncation/scroll, modal/dim/hover states, compressed/blurred/scaled variants, controlled words/
  option sets/intents; recorded redacted dialogue episodes with transcript alignment; unseen
  vocabulary/quest split.
- **Decision output:** achievable transcription accuracy/calibration for dialogue/options, which OCR
  pipeline is viable beyond current limited atlas, and how reliably dialogue state/intent/options can
  be extracted; define abstention thresholds before any downstream use.
- **Guardrails:** no action selection/clicking; redact private text; report both raw transcription and
  semantic extraction; separate "option exists" from "option should be selected".

#### ENV-B4 — Landmark recognition/localization

- **Inputs:** scene/minimap frames, map/catalog assets, optional recorded plugin world/camera/minimap
  snapshot.
- **Fixture design:** synthetic map/minimap tiles from authorized/clean-generated maps with known
  rotation/zoom/translation/crop/noise/occlusion; rendered landmark/icon variants; multi-plane/
  region boundaries; recorded redacted frames with manual landmark/tile annotations; split by region
  and capture session.
- **Decision output:** landmark recognition/localization accuracy and calibration; minimum map/context
  needed; how well plugin position/camera cross-checks minimap visual match; false-localization rate
  under repeated textures.
- **Guardrails:** map/asset licensing/provenance; held-out regions; no live client dependency; no
  private captures committed.

#### ENV-B5 — Spatial reasoning

- **Inputs:** deterministic GraphPack + StateView (synthetic or recorded offline); optional minimap/
  provider observations for alignment.
- **Fixture design:** grid/graph generator with parameterized clusters, obstacles, multi-plane/instances,
  doors/shortcuts (conditional edges), disconnected components, noisy/missing state, stale/conflicting
  snapshots; coordinate transform round-trip cases (including negative/desktop pixels and minimap
  rotation/zoom); episodes of simulated state updates with ground-truth paths/reachability.
- **Decision output:** planner correctness/optimality and robustness; coordinate transform contract
  coverage; verification rules that catch stale/wrong/missing state; which graph representation is
  viable for Lumbridge→Varrock-scale research.
- **Guardrails:** no route execution or input; graph/packs versioned/hashed; explicitly reject paths
  through unmodeled doors/shortcuts/blocked nodes; record assumptions/unknowns.

---

## 6. Walkthrough ingestion and structured knowledge extraction

### 6.1 Scope and inputs

Goal: turn authorized walkthrough material (text transcripts/guides, recorded video keyframes,
screenshots, structured guide notes) into reviewable, versioned knowledge records that reasoning can
consult—not executable scripts or live control.

Allowed inputs:
- project-owned/authorized synthetic/sample transcripts and recordings;
- locally recorded, explicitly consented, redacted observations (frames + optional read-only bridge
  snapshots/events) stored under ignored local paths until curated/approved;
- public-domain/licensed guides/transcripts with provenance/license recorded;
- existing local experiment/knowledge artifacts.

Disallowed/default-excluded: credentials/account names/private chat; unlicensed third-party assets;
upstream code/data copied without license decision; any auto-generated action sequence sent to the
input layer.

### 6.2 Pipeline

```text
SourceManifest (rights, origin, hashes, privacy/redaction)
  → Transcript/Guide segmentation (timestamps, sections, utterances/steps)
  → Keyframe extraction (scene-change/hash/SSIM/interval; deterministic, local)
  → Temporal alignment (transcript spans ↔ keyframes ↔ snapshots/events via timestamps/keywords)
  → Observation extraction (authorized CV/OCR/state providers; frozen v0.5 untouched)
  → Structured extraction (objective/stage, preconditions, targets, expected observations, action hint)
  → Validation/review (schema, evidence refs, conflict/dedupe, human review, confidence)
  → WalkthroughPack (versioned, hashed, linked to ResearchKnowledge; guidance only)
```

Design details:
- **Manifest:** source title/author/license/usage rights, acquisition date, file SHA-256s, redaction
  applied, split (`synthetic_dev`/`recorded_dev`/`recorded_heldout`), retention/local-only flag.
- **Keyframes:** deterministic selection from local OpenCV/NumPy only (frame-difference/SSIM or
  hash-based scene change + min/max interval); store frame hash/dimensions/timestamps; no new
  dependencies without justification.
- **Transcript alignment:** timestamp proximity + keyword/anchor matching + optional manual correction;
  retain uncertainty when alignment is weak; no forced alignment claim.
- **Structured record schema (proposed `WalkthroughStepRecord`):**
  - `id`, `pack_id/version`, `objective/quest/stage` (nullable/unknown allowed), `step_index/order`,
  - `text`/`intent` summary + source evidence spans (transcript segment IDs, time ranges, keyframe
    hashes, event sequence ids, observation ids),
  - `entities/targets` (names/ids optional, world/zone/landmark refs, coordinate frame),
  - `preconditions` (declarative predicates over StateView; e.g., items/skills/zone/dialogue/quest var
    if known),
  - `expected_observations` (expected dialogue/options/interface/position/entity/graph changes),
  - `action_hint` (non-executable description; e.g., "talk to X", "use item A on B"),
  - `alternatives/branches/failure_notes`, `confidence`, `review_status`
    (`unreviewed|reviewed|disputed`), `assumptions`, `provenance/license`, `related_knowledge_ids`.
- **Relation to existing knowledge registry:** keep `experiments/knowledge/knowledge.json` schema and
  48 entries intact; store walkthrough packs as separate versioned JSON/pack artifacts with a shared
  validation/report approach; link pack findings to registry entries only through validated IDs/experiment
  refs. Do not silently introduce a new required entry type to the existing validator without a
  schema-version decision.
- **Validation/review:** deterministic schema/hash/reference checks; every step record must cite at
  least one evidence source; ambiguous/contradictory extraction remains `disputed`/`unknown`; human
  review before promotion; leakage check that held-out benchmark material is not extracted into
  training/dev packs; dedupe/conflict report.
- **Use:** reasoning may retrieve walkthrough steps as candidate guidance/knowledge; verification must
  still check preconditions/expected observations against current state; no direct execution.

---

## 7. Capability gap register and risks

| Gap / risk | Evidence | Impact | Next mitigation |
|---|---|---|---|
| No provider-independent `EnvironmentState`/fact provenance | Repo modules hold raw frames/snapshots/detections; bridge summary is flat; harness is image-centric | Reasoning would couple to one provider; stale/conflicting state not representable | Freeze contracts in ENV-0 under isolated package/experiments; pure reasoning tests |
| Provider fields incomplete for quest/spatial checks | Bridge snapshot lacks varps/quest, minimap geometry/compass/zoom, collision/scene, widget tree (`VisionStudioBridgePlugin.java`) | Can't cross-check minimap/quest state without CV; some reasoning unavailable live | Add optional read-only fields in later milestone after contract tests; use CV/minimap offline benchmarks first |
| RuneLite API/version fragility | Runtime jar `net/runelite/api/gameval/` empty; Quest Helper built on `latest.release`/gameval; dev-mode sideload; client-thread requirement | Constants/widgets/fields can change; plugin POC not distribution-ready | Provider version/capability descriptor; fallback CV provider; contract tests; no reflection/JNI |
| No episode/text/relation benchmark schema | Harness supports one image + mask/boxes/points/polygon | Can't evaluate dialogue, tracking, walkthrough, state transitions cleanly | Add separate versioned `ObservationEpisodeSet` schema/runner extension; preserve existing v1 fixtures |
| OCR limited beyond small templates | `docs/recognition_v0.5.md` says atlas only `W a l k h e r`; new templates only Attack/Take Bones/XP digits | Dialogue/UI/quest text comprehension unavailable today | Benchmark existing baseline; experiment with clean-room OCR/preprocessing; no general OCR claim until evaluated |
| CV detector recall/precision limits | Frozen v0.5 held-out P/R/F1 .419/.650/.510; known FPs/FNs | NPC/entity state from CV alone uncertain; inventory/landmark new domains untested | New versioned perception experiments/benchmarks; hybrid provider cross-check; never tune on heldout |
| Walkthrough extraction correctness/provenance | No ingestion pipeline/schema yet; upstream guides are live-plugin code not offline packs | Wrong/unsourced guidance could mislead reasoning/plans | Evidence-ref schema, human review, conflict/unknown policy, held-out leakage checks, local/redacted storage |
| Licensing/attribution | Repo has no root license; mixed BSD/GPL/no-license upstream | Copying code/assets could create incompatible obligations | Document provenance; clean-room math/ideas until explicit license/notice decision; separate game-data assets |
| Privacy/retention | Live captures/chat can contain player names/chat/account data; logs are local/ignored | Accidental commit/leak or policy violation | Redaction in observation envelope/pack manifest; local ignored recordings; no auto-persist private captures |
| Safety boundary creep | Existing input layer is opted-in/armed/foreground-gated | Reasoning/planning could be miswired to click | Enforce import isolation: reasoning/verification never import input; actuation only separate explicitly approved integration |

---

## 8. Prioritized implementation roadmap (proposal; nothing below implemented in ENV-001 discovery)

| Priority | Milestone | Scope / deliverables | Why now / dependencies | Exit criteria / verification |
|---|---|---|---|---|
| **P0** | **ENV-0: Contracts & benchmark schema** | Freeze pure contracts (`ObservationEnvelope`, `SemanticFact`, `EnvironmentState`, `Decision/Plan`, `VerificationResult`, capability descriptor) in an isolated research/backend-neutral module; add `ObservationEpisodeSet` schema v1 + validator + strict import-isolation checks; define `WalkthroughPack` validation; document license/provenance rules. No provider/input wiring. | Everything else depends on shared contracts; must be approved before code spreads; reuse harness/knowledge patterns; no v0.5 changes. | Schema unit tests; import-isolation test (no input/capture/network/plugin imports in reasoning); existing pytest/ruff/frontend build unchanged; contract review. |
| **P0** | **ENV-1: Spatial graph & coordinate benchmark (offline)** | Implement deterministic synthetic graph/coordinate fixtures + clean-room BFS/Dijkstra/A*/KD-tree/cluster-aware prototype in `experiments/`; test local/world/plane/instance/minimap round-trips and invalid/blocked path rejection; run harness result/baseline/diagnostics; record findings in knowledge registry. | Highest leverage, low risk, directly supports future Lumbridge→Varrock planning and provider-independent spatial state; no live dependency. | Reproducible results JSON/baseline; diagnostics; tests for transforms/paths; knowledge entries with experiment refs; zero production/frozen changes. |
| **P1** | **ENV-2: Offline perception benchmarks (inventory, NPC, dialogue, landmark)** | Add deterministic synthetic generators/fixtures + episode runner extension + metrics for B1–B4 (starting with synthetic-only, then curated redacted recorded episodes only after provenance/retention approval); evaluate clean-room baselines; preserve v0.5 as read-only reference. | Produces evidence for what CV can observe vs what needs provider state; exposes OCR/inventory/landmark gaps without live risk. | Per-benchmark result/baseline/diagnostics/README; no leakage from heldout; no modifications to frozen artifacts; benchmark findings linked in registry. |
| **P1** | **ENV-3: Recorded-observation reconciliation & minimap/compass validation** | Add episode recorder/replay for redacted local frames + existing bridge snapshots/events (offline files only); implement cross-provider verification checks (plugin tile/camera/canvas ↔ frame/minimap/compass patch); optionally add read-only bridge fields (minimap geometry/compass/zoom/widget text/varps) only after explicit review + contract tests. | Connects existing `StateProvider` seam to verification; validates the strongest redundancy idea (plugin state + minimap CV) offline before any live feature. | Replay tests show conflict/stale detection; minimap patch/compass agreement metrics; bridge schema/version tests; live input unchanged/dry-run; no private captures committed. |
| **P1/P2** | **ENV-4: Walkthrough ingestion prototype** | Ingest synthetic/authorized transcript + keyframe packs via deterministic keyframe/alignment/extraction pipeline; emit reviewable `WalkthroughPack` records with evidence refs; add validation/report/dedupe checks; connect to registry via IDs without breaking existing schema. | Needs ENV-0 schema and some ENV-2 observers; turns guides into reusable knowledge without touching live control. | Pack validates hashes/schema/evidence refs; review workflow demonstrated on small fixture; no executable action output; heldout leakage check. |
| **P2** | **ENV-5: Read-only environment diagnostics UI** | Render environment state/facts/provenance/verification/planned paths and minimap/compass checks in Vision Studio as read-only diagnostics (dry-run plan only). | Needs verified state/replay; keeps presentation separate from backend/contracts. | Frontend build/tests; UI shows provenance/uncertainty; no input endpoints/actions added by ENV; existing input loop unchanged. |
| **Deferred / explicit approval only** | **Actuation integration** | Only if separately requested: allow an explicitly armed/foreground-validated action layer to consume verified decisions via existing `InputManager` safety controls, one action at a time, with stop/release and re-observation. | Outside ENV-001 scope; rules/account risk must be explicitly accepted; never part of providers/reasoning/offline benchmarks. | Separate safety review/tests; dry-run default; no anti-cheat bypass/injection. |

### First experiment choice

If only one next implementation is approved, choose **ENV-1 (offline spatial graph & coordinate
benchmark)** because:
- it reuses the existing harness immediately with minimal schema extension;
- it tests the highest-risk architectural assumptions (coordinate spaces, graph validity, blocked/
  door/cluster handling, verification of stale state) without any live client dependency;
- it creates a directly useful provider-independent reasoning component for future navigation work;
- it preserves all frozen recognition artifacts and the read-only input boundary.

---

## 9. Open decisions for review

1. Approve the five-layer contract split and the **no-actuation-in-ENV-001** boundary.
2. Choose where contracts should live initially (`experiments/` isolated package vs a future neutral
   backend module); this report recommends starting under the isolated experiment boundary until
   contracts stabilize.
3. Confirm license/attribution policy before reusing any upstream code or assets (BSD-2 vs GPLv3 vs
   no-license legacy snapshot; game-data provenance).
4. Approve the privacy/retention policy for recorded observation episodes (redaction fields, local
   ignored storage, split/review requirements).
5. Approve which read-only bridge fields, if any, are worth extending in ENV-3 (candidates: minimap
   draw area/zoom/compass/player-minimap point, varps/varbits/quest state, widget text/geometry,
   scene objects/collision).
6. Choose the first implementation milestone (recommended: ENV-1).

---

## 10. Reproduction / evidence checks used in discovery

- Static inspection of local modules/docs/frozen artifacts and SHA-256 prefix check (no writes to
  production code or frozen artifacts).
- Static inspection of upstream archives in `C:\Users\jlam2\AppData\Local\Temp\opencode\upstream-study\`:
  Simba archive, SRL-T v0.1.3, WaspLib v1/v2, legacy WaspScripts in repo, RuneLite cached jars, and
  Quest Helper commit `b7cd9948b4c8ecadaa6856e5b9df5c089f75bc33` (shallow clone, read-only).
- Read-only loopback check of the already-running dev bridge `/health` and `/state` (`LOGIN_SCREEN`).
- Existing repository checks applicable to docs/knowledge changes:
  `uv run --locked pytest -q`, `uv run --locked ruff check backend`,
  `cd frontend && npm run build`, plus knowledge/fixture validation commands documented in
  `experiments/harness/README.md`.
