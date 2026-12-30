# Offline CV Knowledge Report

- **Schema version:** 1
- **Updated:** 2026-12-30T03:55:00Z
- **Entries:** 144 (research_finding=27, algorithm_description=12, hypothesis=6, validated_finding=30, failed_approach=10, known_limitation=21, architectural_decision=18, open_question=20)
- **Experiments referenced:** color-distance-v1, color-generalization-v1, cooks-assistant-quest-harness-v1, crosscode-environment-observations-v1, crosscode-login-handler-v1, illumination-robustness-v1, opencvbot-target-lens-targeting-v1, qe-005-romeo-juliet-questlens-v2, quest-grounding-benchmark-v1, ti-001-runescape-guide-benchmark-v1, ti-002-tutorial-island-evaluation-v1, ti-003-shared-session-infrastructure-v1, ti-004-continuous-curriculum-evaluation-v1, ti-005-real-tutorial-island-evidence-v1

This registry separates observations from interpretations. Entries marked `validated_finding` must cite one or more persisted experiments; failed approaches and negative results are preserved.

## Research findings

### QH-RF-001 — WaspQuests frames sequential quest solving as ordered repeatable steps with explicit terminal contracts

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** WaspQuests represents a quest as a linear array of typed steps (TStep) with action-specific solver procedures, default or custom completion predicates, retry attempts and global quest progression state.
- **Observation:** Static inspection of WaspQuests commit 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 found 19 STEP_TYPE values in backend/quest.simba:8-10; 501 Add*Step calls across 162 setups; TStep separates action fields from CompletionCondition and SpecialEvent callbacks in backend/quest.simba:18-37; backend/setupSteps.simba:6-245 builds steps; backend/questBackend.simba:182-236 loops index through steps with a 5-attempt failure limit; QuestSolver.simba:1-131 configures quest/start-step selection and invokes Quest.Run.
- **Interpretation:** A reusable pattern is the explicit step contract separating target/action, applicability/preconditions, repeatability and an independent terminal predicate. WaspQuests implements this procedurally in a mutable global record rather than as schema-versioned, evidence-bearing data.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 QuestSolver.simba:1-131`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/quest.simba:7-83`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/setupSteps.simba:6-306`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/questBackend.simba:85-248`
- **Related:** `QH-RF-002`, `QH-RF-003`, `QH-ALG-002`, `QH-ADR-001`
- **Limitations:** Static source review only; WaspQuests was not compiled or run against a client.; Counts are from regex/AST-like inspection of the cloned snapshot and reflect that commit only.; WaspQuests is GPLv3; only architectural ideas, not code, were reused.

### QH-RF-002 — WaspQuests Cook's Assistant reference depends on inventory, entity, spatial, dialogue and quest-action state

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The Cook's Assistant reference decomposes into a simple prepared-inventory path and an iron gathering path whose completion predicates depend on item possession/conversion, NPC/object targeting, positions/regions/ladders, dialogue choices and script-side actions.
- **Observation:** setups/cooksAssistant.simba:5-18 gates the simple path on Inventory.ContainsAll(['Egg','Bucket of milk','Pot of flour']) and runs Talk-to-Cook plus conversation [1,1]; lines 24-110 define Cook's Assistant Iron with inventory-count start condition, blocking areas, region/plane chunks, custom completion functions for grain/flour/bin/egg position, loot/click-tile/ladder/wait/milk/talk/conversation steps, a customized flour-bin object and a worldhopper special action.
- **Interpretation:** This provides a compact benchmark for typed objectives: gathering and processing steps need inventory preconditions/completions, entity preconditions for Cook/Dairy cow/flour bin, spatial region/plane/reachability checks, dialogue topic/option comprehension, and a separate whole-quest completion predicate.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 setups/cooksAssistant.simba:5-110`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/setupSteps.simba:53-160`
- **Related:** `QH-RF-001`, `QH-RF-003`, `QH-VAL-001`
- **Limitations:** Upstream paths and exact dialogue sequence were not executed; step consequences are read statically.; The benchmark authored for QH-001 is a clean-room abstraction, not a claim of exact game dialogue/world semantics.

### QH-RF-003 — WaspQuests default completion relies mainly on action acknowledgement plus ad hoc waits, with no evidence or independent final predicate

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Most WaspQuests steps default to StandardCompletion = actionSucceeded (click/interaction reported success), optionally layered with wait-coordinate, wait-item, wait-duration, special events and custom completion functions; the whole quest is declared complete after the final step index without an independent game-state predicate.
- **Observation:** backend/setupSteps.simba:6-9 defines StandardCompletion as actionSucceeded; backend/solveSteps.simba:6-752 shows handlers setting actionSucceeded on interaction calls and only conditionally overriding via waitCoord/waitItem/CompletionCondition; backend/questBackend.simba:182-236 breaks after the last step and sets Self.completed := True; only a few setups define custom completion functions (3/162 files matched completion-function patterns; 9/162 files set StartingConditions).
- **Interpretation:** Action acknowledgement is not semantic completion. Independent state predicates, stale/conflict rejection and a separate whole-objective completion condition are necessary to avoid false advancement.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/setupSteps.simba:6-10`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/solveSteps.simba:6-752`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/questBackend.simba:182-247`
- **Related:** `QH-RF-001`, `QH-ALG-002`, `QH-FAIL-001`
- **Limitations:** Some step handlers perform meaningful waits/checks (e.g. inventory item, position, bank inventory, chat presence), so the finding is about the default/dominant contract, not every handler.; No live failure-rate measurement of upstream scripts was performed.

### QH-RF-004 — WaspQuests spatial understanding combines minimap matching, cached position and cache-derived graph regions with script-side overrides

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** WaspQuests overworld navigation localizes position from minimap-to-map template matching, caches recent positions with timestamps, loads cache-derived webgraph/cluster/door/collision data and lets quests add regions, blocking areas and ladder/plane handling.
- **Observation:** backend/overworldWalker.simba:130-286 implements position JSON caching and coarse-to-fine minimap template search with similarity thresholds; lines 421-557 bound local area search and fall back to full overworld search; lines 559-629 load nodes/paths/clusters/doors/collision and set UseCollisionData; lines 585-629 record SHA1 cache version from map/heightmap/collision/objects/npcs/webgraph files; backend/questBackend.simba:113-125 configures chunks, door handler, collision data and blocking areas.
- **Interpretation:** The reusable pattern is explicit coordinate spaces, cached sensor evidence with freshness limits, versioned graph/catalog knowledge and spatial preconditions separate from action code. QH-001 keeps spatial facts in StateView with provenance/status and versioned fixtures.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/overworldWalker.simba:130-629`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 backend/questBackend.simba:113-125`
- **Related:** `QH-RF-002`, `QH-LIM-001`
- **Limitations:** Only static code reading; no map localization accuracy or cache dependency availability was measured.; Upstream graph/cache assets have separate provenance/licensing and were not copied or imported.

### QH-RF-005 — No ENV-002 implementation exists in the current checkout; only ENV-001 discovery and existing harness/knowledge infrastructure are present

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Repository search of the current POC checkout found the ENV-001 architecture report and existing offline harness/knowledge registry but no ENV-002 implementation files, commits, branches or stashes.
- **Observation:** Searches for ENV-002/env-002/env_002 across POC source, docs, knowledge registry, git history, branches, stashes and the recovery worktree found no implementation; POC/docs/research contains env-001-environment-architecture.md only and POC/backend/app has no environment contract module.
- **Interpretation:** QH-001 therefore implements its own isolated pure contracts under experiments/quest_harness aligned with ENV-001's proposed semantic-state principles and leaves a documented adapter seam rather than claiming integration with a missing ENV-002 implementation.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `POC/docs/research/env-001-environment-architecture.md`, `POC/experiments/harness/README.md`, `experiments/knowledge/README.md`
- **Related:** `QH-Q-002`, `QH-ADR-001`, `ADR-008`, `LIM-008`
- **Limitations:** Absence was verified only in the local checkout, its refs/stashes and the recovery worktree; an external or unshared ENV-002 branch may exist.

### QH2-RF-001 — Active repository grounding audit: real local data covers goblin/woodcutting/chat/minimap but not Cook's Assistant dialogue or quest progression

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The active and archived repository trees contain real tracked screenshots with frozen v0.5 goblin ground truth, open/closed inventory panels, chatbox crops, minimap/layout frames and login screens, but no annotated real NPC dialogue-choice frames, no recorded world-state feed, and no Cook's Assistant visual episodes.
- **Observation:** Phase A audit of opencvbot and POC assets/experiments found 8 usable real tracked frames/crops (woodcutting_scene, zoom_out_frame, heldout_01..03, chat_reach_fail, chat_no_fail, minimap_live) plus POC outputs/screenshots (ignored local). Search for recorded inventory/live bridge JSON found none. POC OCR atlas contains only W/a/l/k/h/e/r and Attack/Take templates.
- **Interpretation:** QH-002 can measure inventory occupancy, known chat templates, layout/minimap presence and frozen goblin entity detection on existing real evidence, but end-to-end quest progression requires new annotated real Cook's Assistant captures rather than synthetic semantic episodes.
- **Source refs:** `docs/research/qh-002-grounding-audit.md`, `experiments/quest_grounding/annotations/real_screenshots_v1.json`, `experiments/quest_grounding/annotations/cooks_assistant_capture_plan.json`, `opencvbot/tests/fixtures/`, `POC/experiments/heldout_v0.5/ground_truth.json`
- **Related:** `QH2-LIM-001`, `QH2-ADR-001`, `QH2-ALG-001`
- **Limitations:** Audit is specific to the local checkout; external or untracked captures may exist outside the repository.

### RF-001 — Simba normalizes color-space distances to a common 0-100 tolerance scale

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Simba converts RGB pixels into a selectable color space and divides weighted distance by the maximum weighted distance for that space, producing a percentage tolerance with optional channel multipliers.
- **Observation:** Static reading of Simba 2000 source found RGB, HSV, HSL, XYZ, LAB, LCH and DeltaE distance functions normalized by space-specific maxima, with 0-100 finder tolerance semantics.
- **Interpretation:** A normalized distance API can make color thresholds comparable across metrics while keeping metric-specific geometry and weights explicit.
- **Source refs:** `docs/research/upstream-architecture-study.md`, `Simba 2000 Source/simba.colormath_distance.pas:47-154,214-249`, `Simba 2000 DocGen/source/tutorials/Color Finding.rst`
- **Related:** `ALG-001`, `ALG-002`, `ALG-003`, `ALG-004`, `ALG-005`, `ALG-006`, `ALG-007`
- **Limitations:** Documented and statically inspected only; upstream was not executed.; Simba HSV/HSL/LAB units differ from OpenCV's default HSV ranges and require explicit conversion.

### RF-002 — Hue differences are gated for low-saturation or low-chroma colors

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The upstream HSV, HSL and LCH distance formulas scale hue difference by saturation/chroma and force hue difference to zero for near-gray colors.
- **Observation:** Simba source explicitly guards hue contribution when saturation or chroma is near zero and weights hue by max saturation or chroma otherwise.
- **Interpretation:** Unstable hue coordinates near neutral colors can inflate distances unless gated; this is transferable to any hue-based segmentation metric.
- **Source refs:** `docs/research/upstream-architecture-study.md`, `Simba 2000 Source/simba.colormath_distance.pas:58-96,128-149`
- **Related:** `ALG-002`, `ALG-003`, `ALG-006`
- **Limitations:** Gating removes hue sensitivity for gray decoys, so other channels must carry separation.; Exact gray thresholds and chroma scaling constants are implementation choices.

### RF-003 — WaspLib v2 uses explicit read-only capability flags for probes

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Modern WaspLib separates read-only probes from input-capable actions through WL_READ_ONLY/WL_TEST directives and distinct probe/act preludes.
- **Observation:** main/fakeinput.simba disables fake input under WL_READ_ONLY and makes WL_TEST imply read-only; tools/agents/probe.simba and act.simba are separate entry points.
- **Interpretation:** Offline research infrastructure should be structurally isolated from input paths, not merely documented as read-only.
- **Source refs:** `docs/research/upstream-architecture-study.md`, `WaspLib v2 main/fakeinput.simba:15-30`, `WaspLib v2 tools/agents/probe.simba:1-25`
- **Related:** `ADR-001`
- **Limitations:** Upstream flags are compile-time library controls, not a runtime security boundary.; Our harness isolation is enforced by module layout/tests rather than a sandbox.

### RF-004 — Mature upstream libraries separate cheap candidates from expensive verification

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** SRL-T/WaspLib item matching and map localization use cheap hashes, downscaled proposals or cached FFT correlations before local high-cost verification.
- **Observation:** Item finders combine hash/CRC candidate retrieval with aligned image comparison; map positioning performs downscaled template matching with top-K peaks and local full-resolution refinement.
- **Interpretation:** Template-matching experiment pipelines should expose proposal caching and verification stages separately so cost/accuracy trade-offs are measurable.
- **Source refs:** `docs/research/upstream-architecture-study.md`, `SRL-T v0.1.3 main/finders/itemfinder/itemfinder.simba:91-111,356-426`, `WaspLib v2 main/position/map/map.simba:246-317`
- **Related:** `ADR-005`
- **Limitations:** Candidate stages can miss true matches; collision/proposal recall needs offline validation.; Upstream shared cache semantics were not runtime tested.

### RF-005 — WaspLib ColorFinder composes morphology, clustering and zoom-normalized shape filters

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** TColorFinder combines color sets, primary-secondary proximity clusters, grow/erode operations, radius clustering, minimum-area-rectangle side filters and reference-distance normalization.
- **Observation:** colorfinder.simba composes these stages explicitly and normalizes design distances through MainScreen.NormalizeDistance.
- **Interpretation:** Color-mask post-processing is a testable pipeline of independent stages, not one monolithic threshold.
- **Source refs:** `docs/research/upstream-architecture-study.md`, `WaspLib v2 main/interfaces/mainscreen/finders/colorfinder.simba:89-267,271-310`, `WaspLib v2 main/projection/projection.simba:767-809`
- **Related:** `Q-004`
- **Limitations:** No upstream runtime tests were available for this pipeline.; Reference-distance normalization depends on known viewport/zoom geometry.

### RF-006 — Legacy WaspScripts lacked versioned fixtures and automated tests

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The legacy WaspScripts snapshot is procedural script code with hard-coded coordinates, fixed sleeps and ad-hoc debug scripts rather than reproducible experiment infrastructure.
- **Observation:** The snapshot has 45 .simba scripts, no tests or version manifest in its directory, and several debug scripts that loop position printing/overlays.
- **Interpretation:** This motivates versioned fixtures, explicit ground truth, deterministic configurations and machine-readable results in the new research framework.
- **Source refs:** `docs/research/upstream-architecture-study.md`, `legacy/waspscripts/Combat/gemstoneDebug.simba`, `legacy/waspscripts/Farming/titheDebug.simba`
- **Related:** `ADR-002`, `ADR-003`
- **Limitations:** Static audit only; legacy scripts were not executed.; Legacy files remain unchanged and are not used as runtime dependencies.

### RF-007 — SRL-T and WaspLib model slot interfaces as layout-resolved boxes with preconditions

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Both SRL-T and WaspLib represent slotted interfaces as named slot geometry resolved from the current client mode/layout and guarded by an open/precondition check, rather than fixed coordinates embedded in higher-level actions.
- **Observation:** SRL-T TInventory derives a 4x7 slot grid from GameTab bounds and exposes PointToSlot/GetSlotBox through TItemInterface; WaspLib v2 TSlotInterface holds static or dynamic slot boxes plus a precondition, TItemInterface composes slots with a recognize offset and precondition, TInventory uses 4x7x31x31 boxes spacing [11,5], and TInterfaceArea selects bounds per client mode (fixed, resizable, modern compact, modern wide).
- **Interpretation:** A provider-independent interface model should separate layout profiles, named regions, and slot boxes from item recognition/state semantics, and resolve geometry per capture with provenance.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `SRL-T main/interfaces/gametabs/inventory.simba:28-120`, `SRL-T main/interfaces/core/iteminterface.simba:12-61`, `WaspLib v2 main/interfaces/slotinterface.simba:50`, `WaspLib v2 main/interfaces/iteminterface.simba:51`, `WaspLib v2 main/interfaces/interfacearea.simba:24`
- **Related:** `ADR-008`, `LIM-008`
- **Limitations:** Static source inspection only; no upstream scripts/libraries were compiled or executed.; Upstream layouts still assume specific client modes/fonts and can change with game updates; hidden/covered interfaces and dynamic tabs are not solved.

### RF-008 — WaspLib v2 separates cache-derived object/NPC catalogs and collision graphs from runtime finders

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** WaspLib v2 stores object/NPC metadata and spawn coordinates as cache-derived knowledge (ids, names, actions, size, rotations, colours, minimap flags) and generates a walkable web graph from collision data, while runtime TEntity/TObject records hold image-finder, minimap-dot, UpText, and movement state.
- **Observation:** TMapNPCData/TMapNPCs (main/position/map/mapnpcs.simba:40,62) and TMapObjectData/TMapObjects (mapobjects.simba:40,60) contain cache-derived definitions/coordinates; TEntity/TObject (entities.simba:33, objects.simba:23) wrap runtime observation/interaction; TWebGraph (utils/webgraph.simba:30) holds Nodes, Paths, WalkableClusters, Blocking and a KD-tree; webgraphgen.simba:30 builds a graph from a collision image.
- **Interpretation:** A provider-independent environment abstraction should keep versioned, hash-addressed world catalogs and graph packs in a knowledge plane, separate from observation records and runtime entity/object observations.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `WaspLib v2 main/position/map/mapnpcs.simba:40,62`, `WaspLib v2 main/position/map/mapobjects.simba:40,60`, `WaspLib v2 main/position/map/entities.simba:33`, `WaspLib v2 main/position/map/objects.simba:23`, `WaspLib v2 utils/webgraph.simba:30,159,265,427,473`, `WaspLib v2 utils/webgraphgen.simba:30`
- **Related:** `RF-007`, `ADR-008`, `Q-011`
- **Limitations:** Static source inspection only; WaspLib v2 cache-reader/assets submodules were absent from the archive.; Cache-derived game data has separate provenance/licensing from the GPLv3 library and may change with game revisions.

### RF-009 — Quest Helper represents quest progress as declarative requirements and a conditional step graph

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Quest Helper models quests through Requirement predicates over items, skills, quests, varps/varbits, zones, NPCs, objects, widgets, dialogue and chat, plus ConditionalStep maps from requirements to QuestStep objects, updated from RuneLite ticks/events.
- **Observation:** Requirement.check(Client) is implemented across item/var/zone/npc/dialog/widget/condition classes; ConditionalStep holds an ordered LinkedHashMap<Requirement,QuestStep> and updates the active step each tick; QuestHelperQuest has about 284 quest entries with varp/varbit/skill/quest metadata and state heuristics; QuestHelperPlugin subscribes to game ticks, item container, varbit, menu and chat events.
- **Interpretation:** Environment reasoning should use versioned declarative objective predicates and step specs over a normalized StateView, rather than embedding live client calls or direct input actions in quest logic.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `Quest Helper 4.19.0 requirements/Requirement.java:45-52`, `Quest Helper 4.19.0 requirements/conditional/ConditionalStep.java:58,79,379`, `Quest Helper 4.19.0 questinfo/QuestHelperQuest.java:307,863,898`, `Quest Helper 4.19.0 questhelpers/QuestHelper.java:90,187,266`, `Quest Helper 4.19.0 QuestHelperPlugin.java:89,201,276,284,375,588,603`
- **Related:** `RF-010`, `ADR-008`, `Q-012`
- **Limitations:** Static source inspection only; Quest Helper was not built or run.; Its predicates are coupled to RuneLite latest.release/gameval and live Client state; many use history/timing and are not an offline-testable specification.

### RF-010 — RuneLite exposes direct read-only state only through client-thread plugin APIs; the cached runtime jar lacks gameval classes

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The RuneLite 1.13.10 public API provides read-only access to player/NPC/world/scene/collision/widget/item-container/varp/varbit/menu/camera state and events, but getters must run on the client thread and the cached runtime jar contains no generated gameval constant classes.
- **Observation:** javap listing of runelite-api-1.13.10-runtime.jar shows Client/WorldView/Scene/Tile/Widget/ItemContainer/Perspective methods; its net/runelite/api/gameval directory contains no classes; docs/RUNELITE_BRIDGE_POC.md records client-thread assertion failures, developer-mode sideload constraints, loopback-only read-only endpoints, and missing field coverage (minimap geometry, varps, scene/collision, widget tree, quest state).
- **Interpretation:** The existing local read-only bridge is the correct seam for direct provider state, subject to capability descriptors, version pinning, freshness checks, and cross-provider verification; it must not become an input/injection channel.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `runelite-api-1.13.10-runtime.jar`, `docs/RUNELITE_BRIDGE_POC.md`, `runelite-plugin/src/main/java/dev/visionstudio/bridge/VisionStudioBridgePlugin.java`, `backend/app/runelite_bridge.py`
- **Related:** `ADR-008`, `LIM-009`, `Q-008`
- **Limitations:** Only the cached RuneLite 1.13.10 runtime jar and existing bridge POC were inspected; other API versions or artifacts may differ.; The bridge relies on local developer-mode sideloading, not Plugin Hub distribution or Jagex approval.

### RF-011 — Simba, SRL-T and WaspLib are CV/input-oriented libraries without a provider-independent semantic environment layer

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The examined Simba/SRL-T/WaspLib codebases provide image kernels, UI geometry, map/entity catalogs, walkers and live-client interaction helpers, but no generic environment-state contract separating observations, semantic facts, knowledge, reasoning and verification across providers.
- **Observation:** Simba provides TTarget/TImage/finders/OCR; SRL-T and WaspLib use global records and screen/cache-derived models with live interaction methods; WaspLib v2 has explicit WL_READ_ONLY/WL_TEST capability flags and probes but remains a Simba library; legacy WaspScripts inline state, fixed sleeps and coordinates per script.
- **Interpretation:** ENV-001 should adopt the transferable decomposition patterns (slot/region abstraction, cache/knowledge catalogs, explicit transforms/graphs, declarative conditions, read-only flags) inside a new provider-independent contract rather than porting any upstream runtime/input layer.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `docs/research/upstream-architecture-study.md`, `WaspLib v2 main.simba`, `WaspLib v2 main/interfaces/setup.simba`, `WaspLib v2 utils/webgraph.simba`, `SRL-T main/interfaces/gametabs/inventory.simba`, `legacy/waspscripts/auto/BankStanding.simba`
- **Related:** `ADR-008`, `RF-007`, `RF-008`, `RF-009`
- **Limitations:** Static source review only; upstream runtime behavior and private/internal game state were not executed or observed.; The supplied archives omit some submodules and docs; findings are limited to available source.

### RF-012 — Quest Helper tests focus on bulk requirement setup, condition logic and puzzle solvers

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Quest Helper's test suite is JUnit 5/Mockito based and includes bulk instantiation/requirement validation across quest definitions plus targeted condition/puzzle tests, rather than live quest execution validation.
- **Observation:** The repository contains 16 test Java files including QuestHelperTest (iterates QuestHelperQuest values, initializes requirements and checks non-null/instantiation), ConditionsTest (AND/OR/NOR logic), ItemRequirementTest, SkillRequirementTest, and several quest-specific puzzle solver tests; build.gradle declares JUnit Jupiter 5.5.2 and Mockito 5.17.0.
- **Interpretation:** Bulk schema/instantiation checks over declarative knowledge packs are a reusable testing pattern for ENV-001 catalogs, quest guides and walkthrough packs, complemented by behavior benchmarks and human review.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `Quest Helper 4.19.0 src/test/java/com/questhelper/questhelpers/QuestHelperTest.java`, `Quest Helper 4.19.0 src/test/java/com/questhelper/requirements/conditional/ConditionsTest.java`, `Quest Helper 4.19.0 build.gradle`
- **Related:** `RF-009`, `ADR-008`
- **Limitations:** Tests were read statically and not executed; they validate structure/logic with mocks, not gameplay correctness.

### RF-013 — Cached RuneLite client exposes Jagex Auth panel but omits the separate jagexauth runtime artifact

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The cached RuneLite 1.13.10 client jar contains JagexAuthPlugin/JagexAuthPanel/JagexAuthService, but the official-launcher repository2 distribution lacks the runtimeOnly net.runelite:jagexauth:0.3 artifact that provides /net/runelite/jagexauth/JagexAuth-Win-amd64.exe; without it Add Jagex Account fails with 'jagexauth not found'.
- **Observation:** Official wiki pages describe launching via IDE developer mode and using the Jagex Accounts sidebar panel for manual login. Inspection of client-1.13.10.jar found the JagexAuth classes and icon but no JagexAuth-*.exe resources; repository2 had no jagexauth jar. JagexAuthService.getJagexAuthURL() returned null without the jar and returned jar:file:/.../jagexauth-0.3.jar!/net/runelite/jagexauth/JagexAuth-Win-amd64.exe with the official artifact. Upstream runelite-client/build.gradle.kts declares runtimeOnly(libs.rl.jagexauth), and libs.versions.toml pins net.runelite:jagexauth:0.3. Client logs previously showed 'jagexauth not found' when Add Jagex Account was clicked.
- **Interpretation:** The official IDE build is not required merely to expose the panel; a direct developer-mode launch can be compatible if it supplies the same official jagexauth runtime artifact. The human operator must still complete the Jagex login manually.
- **Source refs:** `https://github.com/runelite/runelite/wiki/Using-Jagex-Accounts`, `https://github.com/runelite/runelite/wiki/Using-the-client-developer-tools`, `https://raw.githubusercontent.com/runelite/runelite/master/runelite-client/src/main/java/net/runelite/client/rs/auth/JagexAuthService.java`, `https://raw.githubusercontent.com/runelite/runelite/master/runelite-client/build.gradle.kts`, `https://raw.githubusercontent.com/runelite/runelite/master/libs.versions.toml`, `runelite-plugin/run_dev_client.ps1`, `docs/RUNELITE_AUTH_DEV_MODE.md`
- **Related:** `ADR-009`, `LIM-010`
- **Limitations:** No credentialed Add Jagex Account/login flow was performed by the agent; that step is intentionally left to the human operator.; The artifact version/hash is tied to the RuneLite 1.13.10 / jagexauth 0.3 compatibility point and may change with RuneLite updates.; The observation is from a Windows amd64 client; other OS/architectures use different JagexAuth resource names.

### RF-014 — RuneLite bridge live in-game snapshot and event stream validated after manual Jagex authentication

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** After the human operator completed Jagex Account authentication on the developer-mode client, the read-only bridge produced live LOGGED_IN snapshots with player, NPCs, ground items, skills, inventory/equipment and a live event ring buffer; actor canvas projections and most NPC health ratios were not populated in the observed frame.
- **Observation:** Direct plugin /state returned game_state=LOGGED_IN, logged_in=true, game_tick=29, world=308, revision=243, top_level_interface_id=164, a player record, 39-60 NPCs including goblins with index/id/name/combat_level/world/local/animation/is_dead, 8 nearby players, ground items Hammer and Iron dagger with canvas coordinates, 11 inventory items, 5 equipment items, and skill XP/levels (attack 512/6, strength 1724/12, defence 332/4, hitpoints 1984/13, woodcutting 25/1). /events returned a 250-event ring buffer with interacting_changed (38), npc_despawned (53), npc_spawned (51), animation_changed (74), menu_option_clicked (2), PUBLICCHAT (3), hitsplat (19), stat_changed (10); snapshot sequence advanced by 5 over 1 second. Actor canvas fields were null for all player/NPC entries while ground-item canvas fields resolved; health_ratio was -1 for most NPCs and populated for 2 active health bars.
- **Interpretation:** The bridge is now a live-verified read-only structured state source for player/NPC/ground-item/inventory/skill/event data. Actor projection and health-bar population need a focused follow-up before relying on those fields for click targeting or death confirmation.
- **Source refs:** `docs/RUNELITE_BRIDGE_POC.md`, `docs/RUNELITE_AUTH_DEV_MODE.md`, `runelite-plugin/src/main/java/dev/visionstudio/bridge/VisionStudioBridgePlugin.java`, `backend/app/runelite_bridge.py`
- **Related:** `RF-013`, `ADR-009`, `LIM-010`
- **Limitations:** Single live observation window in one world/area; not a combat/loot or long-duration stability test.; Actor canvas projection returned null for player/NPC entries in this frame; ground-item projections worked.; health_ratio was populated for only 2 NPCs with active health bars; do not use it as universal HP truth yet.; No credentials/session files were inspected by the agent; authentication was performed manually by the operator.; Backend API on 127.0.0.1:8000 was not running at check time; plugin endpoint 127.0.0.1:8765 was verified directly.

### TI-RF-001 — Upstream Quest Helper v4.19.0 has no Tutorial Island helper or verified external API; TI reference guidance is a local recorded artifact

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** TI-001 must not depend on an assumed Quest Helper API or claim upstream Tutorial Island coverage; an optional locally recorded reference provider is the compatible integration boundary.
- **Observation:** Static review of upstream Quest Helper commit b7cd9948b4c8ecadaa6856e5b9df5c089f75bc33 (v4.19.0, BSD-2-Clause) found Cook's Assistant but no Tutorial Island helper/enum entry and no supported headless API. The tsps bridge README/catalog describes Tutorial Island as a server-native route rather than an upstream Quest Helper route. The local optional provider is a versioned wiki-derived recorded JSON artifact.
- **Interpretation:** Keep Quest Helper reference-only and independently disableable; a future bridge provider would require separate review and cannot be required for QH-001 reasoning.
- **Source refs:** `docs/research/ti-001-quest-helper-discovery.md`, `experiments/tutorial_island/reference/quest_helper_tutorial_island_reference_v1.json`, `tutorialisland/reference.py`
- **Related:** `TI-ADR-001`, `TI-FAIL-001`
- **Limitations:** Upstream inspection was static; the Plugin Hub jar was not decompiled or invoked.; The bridge coverage finding is reported from its README/catalog and was not executed live.

### TI2-RF-001 — Quest Helper latest upstream remains v4.19.0 with no Tutorial Island helper or exported service API; local Plugin Hub jar matches no-tutorial finding

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Upstream Quest Helper still provides no Tutorial Island route and no supported headless/external interface; TI must keep using a locally recorded optional reference artifact.
- **Observation:** GitHub API showed Zoinkwiz/quest-helper default branch master at b7cd9948b4c8ecadaa6856e5b9df5c089f75bc33 (4.19.0, 2026-12-13, BSD-2-Clause) with no releases/tags; the local quest-helper Plugin Hub jar (1,163 entries, minimal manifest) has no META-INF/services entries, no properties metadata, and no class/path containing tutorial; classes are com/questhelper QuestHelperPlugin and helpers coupled to RuneLite APIs.
- **Interpretation:** Do not couple TI completion or perception to Quest Helper internals or the unverified Plugin Hub jar; a separate reviewed bridge would be needed for any live integration.
- **Source refs:** `docs/research/ti-002-quest-helper-integration.md`, `docs/research/ti-001-quest-helper-discovery.md`, `tutorialisland/reference.py`
- **Related:** `TI-RF-001`, `TI2-ADR-001`
- **Limitations:** Jar inspection was static zip/manifest/class-name inspection; upstream code was not decompiled or executed.; GitHub tags endpoint was empty; latest commit is used as version evidence.

### TI3-RF-001 — Existing OpenCVBot login/session/window infrastructure is reusable; application coupling was limited to settings/UI and humanised input backends

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Existing OpenCVBot login, client-binding and window helpers provide the needed reusable primitives; application-specific dependencies are confined to UI/settings wiring, while session detection and canvas geometry can be shared cleanly.
- **Observation:** Static audit found opencvbot/login.py contains reusable screen classification (detect_auth_state/screen_features/detect_canvas_width), LoginHandler state machine and login_window/logout_window/is_logged_in helpers with no credential handling or RuneLite launch; win32.py provides list_game_windows/find_game_canvas/game_window_character/capture_window; gui.py adds app-specific Tk settings/client dropdown/TargetFeed filtering; tools/login.py is an explicit CLI wrapper. TutorialIsland previously duplicated some client capture selection and WorldObserver duplicated logged-in/out state sets and confidence mapping.
- **Interpretation:** Centralize pure detection/session/client helpers in one shared module and inject app-specific input/settings from each application rather than importing GUI/settings code across apps.
- **Source refs:** `docs/research/ti-003-shared-session.md`, `opencvbot/login.py`, `opencvbot/session.py`, `opencvbot/win32.py`, `opencvbot/gui.py`
- **Related:** `TI3-ADR-001`, `TI2-ADR-001`
- **Limitations:** Audit was static plus existing offline tests; live Jagex credential UI remains manually operated and was not automated.

### TI4-RF-001 — Real Tutorial Island progression remains blocked with SuperHehe at the Play Now screen; existing real TI and chatbox frames are the only available visual evidence

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** TI-004 cannot measure real Gielinor Guide stage perception or progress the real curriculum until a human logs in and operates SuperHehe through the guide dialogue sequence.
- **Observation:** Read-only live inspection found RuneLite - SuperHehe (PID 40096) logged out: earlier at play_now/logged_out, and at the final frozen-exe check its window was off-screen (rect y=-1034) with shared session detection reporting disconnected/logged_out, while RuneLite - AzDestroy0r is logged in in another window; no real Gielinor Guide welcome/experience/settings frames were captured (new_real_guide_frames=0). Available real TI frames remain superhehe_001 post-guide Moving-on chat and redacted superhehe_login_001, plus real chatbox calibration frames.
- **Interpretation:** Do not substitute simulation or chatbox fixtures for guide evidence; keep the capture CLI/GUI ready and request manual operation when the operator is available.
- **Source refs:** `docs/research/ti-004-continuous-curriculum.md`, `experiments/tutorial_island/benchmark/ti004_latest.json`, `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`
- **Experiment refs:** `ti-004-continuous-curriculum-evaluation-v1`
- **Related:** `TI4-LIM-001`, `TI3-LIM-001`
- **Limitations:** Only one live client was at the login screen; operator gameplay timing is outside agent control.; No positive real NPC dialogue-modal frame exists for modal recall measurement.

### TI5-RF-001 — User-operated SuperHehe session became available logged in on Tutorial Island at the post-guide Moving on stage and real live frames were recorded via the existing recorder

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Real Tutorial Island post-guide exit evidence is now available and recorded, while the Gielinor Guide dialogue stages remain unobserved because the user-operated character was already past them.
- **Observation:** Read-only inspection found RuneLite - SuperHehe (PID 40096) logged in on Tutorial Island at the post-Gielinor-Guide 'Moving on' exit stage with the door/controls overlay. Existing CLI/recorder captured ti005_live_001 (full client 1046x534, pre-fix) and ti005_live_002 (held-out canvas 765x503, post-fix); promoted to dataset frames superhehe_002/003 (manifest v1.5.0, 21 hash-verified files, including byte-identical real cross-layout session fixture copies for self-contained frozen evaluation). Capture plan now records real guide_stage_exit evidence but still lacks Gielinor Guide welcome/experience/settings/ambiguous frames.
- **Interpretation:** Use the new real exit-stage frames for session/world/perception evidence; do not treat post-guide exit frames as Gielinor Guide dialogue topics or objective completion.
- **Source refs:** `docs/research/ti-005-real-session-evidence.md`, `experiments/tutorial_island/datasets/recorded/superhehe_002.annotations.json`, `experiments/tutorial_island/datasets/recorded/superhehe_003.annotations.json`, `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`
- **Experiment refs:** `ti-005-real-tutorial-island-evidence-v1`
- **Related:** `TI5-VAL-001`, `TI5-LIM-001`
- **Limitations:** Live frames cover only guide_stage_exit; no real welcome/experience/settings dialogue frame was captured.; Held-out live frame shares stage/layout with development live frame.

### XC-RF-001 — OpenCVBot login handler preserves the Vision Studio auth state machine while adapting observation and input ownership

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The adapted opencvbot/login.py keeps the original CLICK_RATIOS, REGIONS, canvas-relative coordinate concept, state priorities and login/logout step sequence, while replacing AppServices/InputManager/WindowRegistry ownership with Win32 capture/canvas geometry, HumanMouse/BackgroundMouse, TargetFeed hints, a typed LoginResult and context-managed cleanup.
- **Observation:** Static comparison of POC/backend/app/runelite_auth.py and opencvbot/login.py shows identical click ratios and state names (plus new login_choice), original functions require services.input armed with dry_run=false and call bring_window_to_front plus desktop move + click through perform(), while LoginHandler accepts injected capture/mouse/feed/clock/sleep/guard/stop_event/focus_fn and exposes LoginResult dataclass and close()/context manager.
- **Interpretation:** The reusable core is the screen-state/click-ratio contract; destination integration boundaries (capture, input, feed, lifecycle, diagnostics) must be adapted rather than pasted, and dependency injection made the adapted handler offline-testable without the POC service stack.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../opencvbot/login.py`, `backend/app/runelite_auth.py`, `../opencvbot/tests/test_login.py`, `backend/tests/test_runelite_auth.py`
- **Related:** `XC-ADR-001`, `XC-VAL-001`, `XC-RF-002`
- **Limitations:** Static source comparison plus offline tests; module ownership differences are documented but no automated architectural diff metric was used.

### XC-RF-002 — Prior RuneLite bridge, auth-boundary and environment findings transferred directly into the OpenCVBot validation harness

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Existing POC knowledge (manual Jagex authentication boundary, developer-mode launch requirement, read-only bridge /state snapshot contract and stale-feed caution) was reused instead of building new auth/instrumentation; existing opencvbot win32 capture/geometry and humanised input modules were reused instead of porting POC AppServices.
- **Observation:** The validation session reused POC documented dev-mode launch/jagexauth findings and the running read-only Vision Studio bridge /health and /state endpoints, and reused opencvbot.win32.WindowCapture/find_game_canvas/get_client_rect plus TargetFeed and HumanMouse/BackgroundMouse. No new runtime dependencies were added and no credentials/session files were read.
- **Interpretation:** Cross-codebase transfer is strongest at the contract/knowledge level; existing destination primitives prevented reimplementation and retained safety boundaries.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `docs/RUNELITE_AUTH_DEV_MODE.md`, `docs/RUNELITE_BRIDGE_POC.md`, `../opencvbot/win32.py`, `../opencvbot/plugin_feed.py`, `experiments/knowledge/knowledge.json`
- **Related:** `XC-VAL-002`, `XC-LIM-001`, `RF-013`, `RF-014`, `ADR-009`
- **Limitations:** Knowledge reuse is evidenced by code/document inspection and session logs, not by a controlled before/after productivity experiment.

## Algorithm descriptions

### ALG-001 — RGB normalized Euclidean color distance

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Compute sqrt(sum(((RGB1-RGB2)*channel_weight)^2)) divided by sqrt(sum((255*channel_weight)^2)) and multiply by 100.
- **Observation:** Implemented in experiments/color_distance_v1/color_math.py using vectorized NumPy arrays.
- **Interpretation:** Fast and channel-interpretable, but not perceptually uniform and sensitive to global brightness shifts.
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `docs/research/upstream-architecture-study.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-001`, `FAIL-002`
- **Limitations:** Symmetric channel weighting by default ignores human luminance sensitivity.

### ALG-002 — HSV weighted distance with saturation-gated hue

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Convert RGB to hue (degrees), saturation and value (0-100), gate hue by max saturation and near-gray saturation, and normalize weighted deltas by sqrt(180^2+100^2+100^2).
- **Observation:** Implemented in color_math.py with explicit hue wraparound and saturation gating.
- **Interpretation:** Separates chromaticity from brightness better than RGB in principle, but hue and value remain coupled to lighting.
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `Simba 2000 Source/simba.colormath_distance.pas:61-78`
- **Experiment refs:** `color-distance-v1`
- **Related:** `RF-002`, `VAL-002`
- **Limitations:** Configured tolerance on a clean frame did not transfer across the synthetic brightness shift.

### ALG-003 — HSL weighted distance with saturation-gated hue

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Convert RGB to hue, saturation and lightness (0-100), gate hue by near-gray saturation, and normalize weighted deltas by sqrt(180^2+100^2+100^2).
- **Observation:** Implemented in color_math.py and calibrated identically to the other metrics on clean_patches.
- **Interpretation:** Lightness normalization offered strong shading-gradient mask retention in this synthetic experiment.
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `Simba 2000 Source/simba.colormath_distance.pas:84-101`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-003`, `VAL-004`
- **Limitations:** Hue/chroma geometry is not perceptually uniform.; Close-decoy precision still depends on the calibrated tolerance.

### ALG-004 — D65-normalized XYZ Euclidean distance

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Linearize sRGB, convert to D65-normalized XYZ, and compute weighted Euclidean distance normalized by 100 times the multiplier norm.
- **Observation:** Implemented in color_math.py using a clean-room sRGB linearization and D65 matrix.
- **Interpretation:** The normalized percent scale is compressed for this color pair, and the method performed worst on aggregate IoU in this experiment.
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `Simba 2000 Source/simba.colormath_conversion.pas:112-138`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-001`, `VAL-002`, `VAL-003`
- **Limitations:** The chosen normalization by 100 can make tolerance values much smaller than other spaces.; Synthetic results do not establish XYZ inferiority generally.

### ALG-005 — D65 CIELAB Euclidean distance

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Convert sRGB through linearization and D65 XYZ to CIELAB, then compute weighted Euclidean distance normalized by sqrt(100^2+200^2+200^2).
- **Observation:** Implemented in color_math.py; best aggregate mask metrics in color-distance-v1.
- **Interpretation:** The Lab lightness/chroma geometry aligned better with the synthetic brightness and shading perturbations under a single clean-calibrated tolerance.
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `Simba 2000 Source/simba.colormath_conversion.pas:140-168`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-001`, `VAL-002`, `VAL-003`, `VAL-004`
- **Limitations:** Not perceptually uniform equation-for-equation with CIEDE2000; D65 only.; Close-decoy precision was lower than DeltaE and HSL at the same calibration protocol.

### ALG-006 — CIELAB-derived LCh distance with chroma-gated hue

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Convert CIELAB to L, C=hypot(a,b), H=atan2(b,a), gate hue when chroma is below 0.4, scale hue by max chroma / 142, and normalize by sqrt(100^2+142^2+180^2).
- **Observation:** Implemented in color_math.py following the upstream architecture study's description of Simba's LCh formula.
- **Interpretation:** LCh precision on close decoys was low because the single clean-calibrated threshold admitted decoys, even though its threshold-free ranking stayed near perfect.
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `Simba 2000 Source/simba.colormath_distance.pas:132-154`
- **Experiment refs:** `color-distance-v1`
- **Related:** `RF-002`, `VAL-004`
- **Limitations:** Non-standard 142 hue scaling and chroma cutoff need broader validation against standard LCh definitions.; Near-gray decoys receive zero hue distance by design.

### ALG-007 — Simba-style CIE94-like DeltaE approximation

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Compute CIELAB lightness/chroma differences, derive a hue-orthogonal residual under the upstream condition, weight chroma/hue by 0.045/0.015 chroma factors, and normalize by the upstream corner-color maximum.
- **Observation:** Implemented in color_math.py as a clean-room approximation matching the documented upstream formula structure.
- **Interpretation:** It gave the best close-decoy precision (.992 IoU) but weaker brightness/shading transfer and lower aggregate IoU (.743) than LAB (.941).
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `Simba 2000 Source/simba.colormath_distance.pas:158-212`
- **Experiment refs:** `color-distance-v1`
- **Related:** `HYP-002`, `HYP-003`, `VAL-004`
- **Limitations:** The upstream formula uses non-standard approximations (including a sqrt(xDE) condition) and was not runtime-validated against Simba.; Results are specific to this synthetic fixture and calibration protocol.

### ALG-008 — Pixel mask and threshold-free ranking metrics

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Mask metrics count TP/FP/FN/TN; report accuracy, precision, recall, F1, IoU and Dice. Pixel average precision integrates the precision-recall envelope over per-pixel scores. Box metrics use greedy score-sorted IoU matching.
- **Observation:** Implemented in experiments/harness/metrics.py and covered by unit tests for masks, boxes, AP and timing statistics.
- **Interpretation:** Separating fixed-threshold mask metrics from threshold-free ranking metrics revealed calibration drift that mask IoU alone would hide.
- **Source refs:** `experiments/harness/metrics.py`, `backend/tests/test_experiment_harness.py`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-002`, `HYP-005`
- **Limitations:** Pixel AP is not object-level AP and does not encode semantic grouping.; Box metric support is tested synthetically but unused by the initial color experiment.

### QH-ALG-001 — Three-valued declarative predicates separate truth, falsity and unknown with observation evidence

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The QH predicate evaluator compiles/validates JSON predicate trees (all/any/not plus item, world, signal, quest status, skill, entity, spatial and dialogue predicates) and returns true/false/unknown with supporting evidence ids and child diagnostics.
- **Interpretation:** Stale, contradicted, low-confidence or malformed semantic blocks make affected predicates unknown; unknown is never treated as satisfied, and composite logic preserves unknown unless another branch deterministically settles the result.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/quest_harness/predicates.py`, `experiments/quest_harness/contracts.py`
- **Related:** `QH-RF-003`, `QH-ALG-002`, `QH-VAL-001`
- **Limitations:** Predicate vocabulary covers the Cook's Assistant benchmark and core entity/spatial/item/world/signal checks; arbitrary custom predicates require explicit extension and tests.; Confidence values are provenance metadata and thresholds, not calibrated probabilities.

### QH-ALG-002 — Typed conditional objectives use preconditions, independent completion predicates, persistent skip/completion records and a separate final completion predicate

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** QH-001 objectives are versioned JSON specs with objective preconditions, ordered steps containing optional applicability conditions (when), preconditions, independent completion predicates and expected observations, plus a whole-objective completion predicate and persisted state.
- **Interpretation:** A step completes only when its own state predicate is true; a false applicability condition is persisted as a resolved skip so linear progression cannot reactivate completed branches after items are consumed; goal completion is verified separately and remains independent of step count. Action acknowledgements are diagnostic only.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/quest_harness/objectives.py`, `experiments/quest_harness/session.py`, `experiments/cooks_assistant_quest_v1/fixtures/quest_guide.json`
- **Related:** `QH-RF-001`, `QH-ALG-001`, `QH-VAL-003`
- **Limitations:** Progression is linear over a single objective; nested subquests, parallel branches and parametrized/repeatable counters beyond boolean predicates are not implemented.; Skip persistence assumes a sequential branch decision; objectives needing transient condition re-evaluation would need an explicit re-arm contract.

### QH-ALG-003 — Policy-driven observation interpretation and deterministic dialogue topic matching provide auditable semantic state

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The interpreter validates payload hashes, freshness TTLs, duplicate/conflict conditions, item/entity normalization, confidence filtering, spatial structure and dialogue comprehension before constructing immutable StateView blocks; a separate dialogue matcher normalizes deterministic OCR-style noise and matches required term groups with fuzzy token similarity and abstention.
- **Interpretation:** Separating raw payload trust from fail-closed verification lets the same reasoning engine be evaluated under both policies, quantifying the contribution of validation and normalization.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/quest_harness/interpreter.py`, `experiments/quest_harness/dialogue.py`
- **Related:** `QH-LIM-001`, `QH-Q-001`, `QH-FAIL-002`
- **Limitations:** The OCR map and fuzzy dialogue matcher are fixture-scoped clean-room baselines, not general OCR or NLP.; Inventory/entity interpretation consumes structured observation fields and does not classify pixels.

### QH2-ALG-001 — Layout-independent inventory observation: per-frame panel geometry resolution plus explicit slot occupancy/identity states

- **Evidence kind:** `interpretation` | **Status:** `supported`
- **Statement:** Inventory perception resolves a panel rectangle per frame from dark-brown interior color runs and validates aspect ratio, derives a 4x7 slot grid from that rectangle, and separates slot occupancy (empty/occupied/unknown) from item identity (identified/unidentified/not_applicable/unknown) with a pluggable fail-closed classifier.
- **Observation:** Implemented in experiments/quest_grounding/inventory.py and contracts.py; default NullItemClassifier abstains on identity and occupancy uses foreground-distance thresholds with an unknown band; unidentified occupied slots convert to QH-001 unknown_slots.
- **Interpretation:** This adapts WaspLib/SRL-T slot-and-interface separation (ENV-F01/F02) without copying upstream code and without baking coordinates into semantic contracts.
- **Source refs:** `experiments/quest_grounding/inventory.py`, `experiments/quest_grounding/contracts.py`, `POC/docs/research/env-001-environment-architecture.md`, `docs/research/qh-002-grounding-audit.md`
- **Related:** `QH2-RF-001`, `QH2-VAL-001`
- **Limitations:** Occupancy thresholds were calibrated/validated only on 1x UI-scale 4x7 panels in tracked frames; 2x UI scale was manually spot-checked but not in the baseline.; Item identity requires an authoritative item-icon catalogue and labels that are not present locally.; Panel detector assumes dark-brown 4x7-style panel and bottom-right placement; other interfaces/tabs can be misclassified if visually similar.

## Experimental hypotheses

### HYP-001 — CIELAB transfers a clean-calibrated tolerance better than RGB/HSV/HSL/XYZ/LCh

- **Evidence kind:** `interpretation` | **Status:** `supported`
- **Statement:** Held-out synthetic fixtures with global brightness, contrast, shading and noise perturbations will favor CIELAB Euclidean distance over RGB, HSV, HSL, XYZ and LCh at a fixed clean-frame tolerance.
- **Observation:** LAB achieved IoU 0.9414 aggregate, 1.0 on bright_shift, 1.0 on shading_gradient and 0.863 on noisy_blurred; next best aggregate was HSL 0.7844.
- **Interpretation:** The hypothesis is supported on this fixture set, but the single fixture/target color limits external validity.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`, `experiments/color_distance_v1/config.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-001`, `VAL-002`
- **Limitations:** Only one target color, one geometry and six synthetic fixtures were tested.; Tolerances were calibrated on one frame.

### HYP-002 — DeltaE improves close-decoy discrimination relative to Lab

- **Evidence kind:** `interpretation` | **Status:** `supported`
- **Statement:** The Simba-style DeltaE approximation will have higher precision than CIELAB Euclidean on the close-decoys fixture.
- **Observation:** On close_decoys, DeltaE achieved precision/IoU 0.992 while LAB achieved precision/IoU 0.785; both recalled all target pixels.
- **Interpretation:** DeltaE's chroma/hue weighting helped reject nearby decoy colors at its calibrated threshold in this fixture.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `ALG-007`, `VAL-004`
- **Limitations:** Result is one decoy fixture with one calibration threshold.

### HYP-003 — DeltaE outperforms Lab across all perturbations

- **Evidence kind:** `interpretation` | **Status:** `refuted`
- **Statement:** The Simba-style DeltaE approximation will match or exceed CIELAB Euclidean aggregate IoU across the full fixture set.
- **Observation:** DeltaE aggregate IoU was 0.743 vs LAB 0.941; DeltaE had IoU 0.0 on bright_shift, 0.718 on shading_gradient and 0.751 on noisy_blurred.
- **Interpretation:** Better close-decoy precision did not imply broad perturbation robustness under this tolerance protocol.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `HYP-002`, `VAL-001`, `VAL-004`
- **Limitations:** Refutation is limited to this synthetic fixture set and clean-frame calibration.

### HYP-004 — Clean-frame calibration margin predicts cross-fixture robustness

- **Evidence kind:** `interpretation` | **Status:** `refuted`
- **Statement:** The percentage margin between maximum target distance and nearest background distance on clean_patches predicts which metric will keep the best fixed-threshold IoU on perturbed fixtures.
- **Observation:** RGB had the largest clean calibration margin (9.936 percentage points) but IoU 0.0 on bright_shift; LAB had margin 7.477 and IoU 1.0 on bright_shift and best aggregate IoU. XYZ had the smallest margin (2.590) and worst aggregate IoU.
- **Interpretation:** Clean-frame separation is not sufficient evidence of illumination robustness; the experiment needs held-out transformations and should not select metrics from calibration margin alone.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`, `experiments/color_distance_v1/results/latest_report.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `FAIL-002`, `VAL-005`
- **Limitations:** Only one counterexample pair (RGB vs LAB) was tested; more metrics/fixtures are needed to characterize the failure.

### HYP-005 — Pixel average precision predicts fixed-threshold usability

- **Evidence kind:** `interpretation` | **Status:** `refuted`
- **Statement:** A near-1.0 pixel AP on a perturbed fixture implies the clean-calibrated fixed threshold will produce a usable mask on that fixture.
- **Observation:** On bright_shift, HSL, HSV and LCh had pixel AP about 1.0 but fixed-threshold mask IoU about 0.0; LAB had AP 1.0 and IoU 1.0.
- **Interpretation:** Threshold-free ranking quality is not calibration transfer. Reports must show both AP and fixed-threshold IoU with the threshold that produced it.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-002`, `FAIL-003`, `ALG-008`
- **Limitations:** Observation is limited to one brightness-shift fixture and one calibration frame.

### XC-HYP-001 — Target Lens snapshots are not flushed on the login screen because sampling waits on ClientTick

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** TargetLensPlugin samples and marks the JSON dirty only from @Subscribe onClientTick and writes via a scheduled thread; if ClientTick is not dispatched on the unauthenticated login screen, no snapshot is ever marked dirty, whereas the bridge also samples on BeforeRender/GameTick and stays fresh.
- **Observation:** Source review shows TargetLensPlugin.startUp schedules flushFile every 40 ms and onClientTick calls sample(); flushFile returns early when !dirty || pendingJson == null. Plugin started with no errors but target-lens.json was absent. Bridge plugin subscribes to ClientTick, BeforeRender and GameTick and its snapshot sequence advanced at the login screen.
- **Interpretation:** A smallest read-only diagnostic/fix would write an initial snapshot in startUp or subscribe BeforeRender for snapshot publication (keeping <=20 Hz sampling and no input). This could enable structured login-screen state without changing automation behavior.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../runelite_plugin/src/main/java/targetlens/TargetLensPlugin.java`, `runelite-plugin/src/main/java/dev/visionstudio/bridge/VisionStudioBridgePlugin.java`
- **Related:** `XC-VAL-002`, `XC-Q-001`
- **Limitations:** Not experimentally confirmed by modifying/rebuilding the plugin or instrumenting ClientTick delivery; alternative causes (e.g. event delivery/config injection) remain possible.

## Validated findings

### QE5-VAL-001 — Quest Lens v2 toolkit completed Romeo & Juliet with independently verified reward, but exceeded all performance targets and had one automatic compaction

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Using Quest Lens v2 observation/planning/interface primitives plus an experiment-local helper, the agent completed Romeo & Juliet on the authorized live client and independently verified the reward interface (5 Quest Points, Antique Lamp, Total Quest Points 12), but missed elapsed, request, token, screenshot and compaction targets.
- **Observation:** Live execution window 2026-12-29 19:29:38-21:52:03 local on RuneLite PID 33328 (AzDestroy0r, World 326): wall 8544.8 s (142.4 min; ~49.1 min after excluding 5599.7 s user-wait), 158 assistant requests, 74,799,834 prompt tokens (74,544,896 cache-read + 254,938 uncached), 65,576 output, 89,856 reasoning, 174 tool calls (136 shell, 17 read, 20 edit, 1 write), 13 tool image reads + 2 user screenshots = 15 screenshot inspections, 5 human messages, 1 automatic compaction, 2 interrupted assistant steps. Reward interface detected live with six notices including "You have completed Romeo & Juliet!" and "5 Quest Points"; inventory Antique lamp=1; evidence snapshot and screenshot captured.
- **Interpretation:** The v2 toolkit is sufficient for end-to-end quest completion and semantic verification, but efficiency regressed versus RM/Ernest because of Varrock navigation failures, map/object click-point ambiguity, a long user pause/interruption, and one auto compaction. Correctness preserved; performance optimization targets remain unmet.
- **Source refs:** `experiments/quest_lens/romeo_juliet/qe005_latest.json`, `tutorial_island_data/quest_lens_romeo_juliet/evidence/quest_reward_state.json`, `outputs/RomeoJuliet_QuestLens_v2_Report.zip`
- **Experiment refs:** `qe-005-romeo-juliet-questlens-v2`
- **Related:** `QE5-VAL-002`, `QE5-VAL-003`, `QE5-FAIL-001`, `QE5-LIM-001`, `QE5-LIM-002`
- **Limitations:** Zero human gameplay assistance is unverified: two player-state transitions were not attributable to logged tool actions, although no user message reported direct gameplay input.; Single quest run on fixed-classic layout; no cross-client/layout generalization.; Metrics include an 87-minute user-wait gap and reporting-excluded cutoff at evidence capture.

### QE5-VAL-002 — Live quest organically validated Quest Lens v2 group-193 handoffs, reward interface, floor transitions, instanced cutscenes, door state and inventory changes

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The v2 collector exposed sprite dialogue group 193 item handoffs, quest reward interface notices, staircase floor changes, instanced cutscene scenes, door action/world identity changes and live inventory transitions during Romeo & Juliet.
- **Observation:** During the live quest: (1) Juliet handed over the Message via widget group 193 (id 12648448); Apothecary handoff "The Apothecary gives you a Cadava potion." (id 12648448/12648450, group 193); inventory showed Message 1 then {} then Cadava berries 753:1 then Cadava potion 756:1 then {} then Antique lamp 1. (2) Reward interface quest_reward=true with notices Congratulations! / You have completed Romeo & Juliet! / Total Quest Points: 12 / You are awarded: 5 Quest Points, An Antique Lamp. (3) Staircase Climb-up [3157,3435,0] moved player from plane 0 to [3158,3426,1]; Climb-down [3156,3435,1] returned to plane 0 [3159,3435,0]. (4) Cutscene instances reported scene.instance=true with bases [11608,14424] and [11800,14424], returned to overworld. (5) Door at [3159,3442] changed Open to Close/[3159,3441] after opening. (6) Cadava berries validated via Pick-from scenery bush, not ground-item pickup.
- **Interpretation:** All eight scheduled live-validation opportunities were exercised naturally except ground-item pickup specifically; Cadava berries validated inventory acquisition from a scenery object. Group-193 live coverage resolves the prior RM sprite-dialogue gap.
- **Source refs:** `experiments/quest_lens/romeo_juliet/qe005_latest.json`, `tutorial_island_data/quest_lens_romeo_juliet/actions.jsonl`, `opencvbot/tests/test_questlens_v2.py`
- **Experiment refs:** `qe-005-romeo-juliet-questlens-v2`
- **Related:** `QE5-VAL-001`, `QE5-LIM-001`
- **Limitations:** Ground-item pickup was not exercised: Cadava berries were obtained by Pick-from on a Cadava bush object.; One cutscene handoff briefly reported Please wait... as an option row and inventory lagged until cutscene end.; Validation ran on fixed-classic client only.

### QE5-VAL-003 — Shared v2 navigation solver removed RM start-node backtracking, but live long-distance walk_to still failed in Varrock and indoor/stairs contexts

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The v2 deterministic multi-source planner improved all four replayed routes and produced forward route previews live, yet global webwalk.walk_to still wandered/failed in Varrock and local planning has no multi-floor traversal.
- **Observation:** Preflight replay route lengths improved 360.48->352.047, 285.851->280.235, 378.028->377.663, 103.387->100.887 with local warm speedups 5.4-9.8x; post-quest webwalk.world_route median 5.49 ms / max 8.62 ms and walk_stepwise produced usable route previews. Live logged global walk attempts succeeded 0/3 (positions ended [3282,3429], [3163,3481], [3219,3405]); walk_stepwise short legs succeeded when endpoints were reachable (e.g., Apothecary, Romeo, Cadava) but failed with no_progress/no_local_route near stairs/blocked tiles 4/7 calls; route to [3157,3435] returned blocked_tile.
- **Interpretation:** The scoring fix addresses the observed RM route-selection defect, not general-purpose long-distance indoor/obstacle navigation. Short collision-checked legs plus explicit door/staircase interactions are currently required.
- **Source refs:** `experiments/quest_lens/romeo_juliet/qe005_latest.json`, `opencvbot/webwalk.py`, `tutorial_island_data/quest_lens_romeo_juliet/evidence/actions.jsonl`
- **Experiment refs:** `qe-005-romeo-juliet-questlens-v2`
- **Related:** `QE5-FAIL-001`, `QE5-VAL-001`
- **Limitations:** Live route checks used a fixed-classic 765x503 client; click calibration may differ on resizable/stretched layouts.; No multi-floor traversal planner exists; stairs require explicit object interaction.

### QH-VAL-001 — Verified QH-001 harness achieved 1.0 annotation accuracy on 11 Cook's Assistant demonstration episodes and 39 observations

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Across 11 synthetic/curated recorded-demonstration episodes (39 observations) covering full progression, partial-inventory conditional resume, stale/conflicting/corrupted observations, dialogue noise/abstention, inventory normalization/quantities, entity decoys/conflicts, spatial variants and external completion, the verified fail-closed harness matched every expected annotation.
- **Observation:** Result cooks-assistant-quest-harness-v1: verified all_annotations_passed_accuracy=1.0 (39/39), fail_closed_accuracy=1.0 (6/6), inventory item_f1=1.0 and quantity_accuracy=1.0, entity name_f1=1.0 and position_accuracy=1.0, spatial position/plane/region/reachability=1.0, dialogue topic_f1=1.0, option_f1=1.0 and abstention_accuracy=1.0, quest status/active-step/completed-steps/completion/diagnostic accuracy=1.0, persistence_reloads=28 with regression passed against baseline.
- **Interpretation:** The contracts and benchmark are internally consistent and deterministic on the authored Cook's Assistant demonstrations; this validates the harness mechanics, not real-game perception or generalization.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/cooks_assistant_quest_v1/results/latest.json`, `experiments/cooks_assistant_quest_v1/results/report.md`, `opencvbot/tests/test_quest_harness.py`
- **Experiment refs:** `cooks-assistant-quest-harness-v1`
- **Related:** `QH-RF-002`, `QH-ALG-001`, `QH-ALG-002`, `QH-FAIL-002`, `QH-LIM-001`
- **Limitations:** Expected annotations and fixtures were authored for this benchmark; perfect agreement is a contract/regression result, not independent real-world ground truth.; All 39 observations are synthetic/curated semantic payloads; no pixel CV, real OCR, live client or other quest was evaluated.

### QH-VAL-002 — Independent completion predicates outperformed action-acknowledgement completion on measured quest progression and fail-closed cases

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** On the same 39 annotated Cook's Assistant observations, the verified independent-predicate engine exceeded the action-acknowledgement-only baseline on status, active-step, completed-step and fail-closed metrics.
- **Observation:** Result cooks-assistant-quest-harness-v1: verified quest status_accuracy=1.0 vs action-ack baseline 0.692308; active_step_accuracy=1.0 vs 0.666667; completed_steps_accuracy=1.0 vs 0.769231; completion_accuracy=1.0 vs 0.923077; diagnostic_expectation_accuracy=1.0 vs 0.0; all_annotations_passed_accuracy=1.0 vs 0.461538; fail_closed_accuracy=1.0 vs 0.0. The action-ack baseline also failed on no-op acknowledgement, stale completion claim, partial resume and external-completion episodes.
- **Interpretation:** State-derived completion predicates, conditional skip persistence and fail-closed gating materially reduce false advancement/over-claiming relative to treating reported interaction success as terminal state.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/cooks_assistant_quest_v1/results/latest.json`, `experiments/quest_harness/session.py`, `experiments/quest_harness/evaluation.py`
- **Experiment refs:** `cooks-assistant-quest-harness-v1`
- **Related:** `QH-RF-003`, `QH-ALG-002`, `QH-FAIL-001`
- **Limitations:** The baseline is a deliberately minimal reconstruction of WaspQuests StandardCompletion semantics, not an execution of WaspQuests itself.; Benchmark episodes include adversarial states designed to distinguish the strategies; real-world effect size may differ.

### QH-VAL-003 — Persistent state JSON reloads preserved decisions and conditional skips across the benchmark episodes

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Serializing QuestStateStore to JSON, re-instantiating the session from serialized state between observations and resuming preserved decisions, completed/skipped step records and evidence.
- **Observation:** Result cooks-assistant-quest-harness-v1 reports persistence_reloads=28 across the 11 episodes with identical aggregate metrics vs in-memory behavior; dedicated test test_persistent_state_save_load_resume_and_objective_mismatch confirms first-8-observation save -> reload -> remaining-6-observation decisions match the uninterrupted run and rejects mismatched objective versions/unknown step ids; partial-resume final state persisted 4 skipped steps and 5 completed steps without reactivating skipped branches after inventory consumption.
- **Interpretation:** Persistent typed state with version/objective checks and resolved skip records is sufficient for deterministic offline resume in this benchmark.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/cooks_assistant_quest_v1/results/latest.json`, `experiments/quest_harness/session.py`, `opencvbot/tests/test_quest_harness.py`
- **Experiment refs:** `cooks-assistant-quest-harness-v1`
- **Related:** `QH-ALG-002`, `QH-VAL-001`
- **Limitations:** Persistence is local JSON only; concurrent writers, crash-recovery beyond atomic replace and migration across objective schema changes are out of scope.

### QH2-VAL-001 — Real real-screenshot inventory panel/slot occupancy observer achieved 1.0 accuracy on tracked 1x 4x7 frames while item identity correctly abstained

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The layout-independent inventory observer that resolves panel geometry from color runs and classifies slot occupancy with an unknown band matched all manually verified panel/slot labels on available tracked real screenshots; item identity remained deliberately unknown.
- **Observation:** On 2 real open-panel frames (woodcutting_scene.jpg, zoom_out_frame.jpg; 56 slots, 8 occupied) and 3 closed-panel heldout frames, panel presence accuracy was 1.0 (5/5), slot occupancy TP=8 FP=0 FN=0, accuracy/precision/recall/F1=1.0, false-positive rate 0.0, unknown-abstention 0.0; item identity abstained on 100% of occupied slots because no authoritative item labels/catalogue were supplied. Median inventory latency about 89 ms.
- **Interpretation:** Supports the geometry/occupancy contract and fail-closed identity stance on real frames, but the small 1x-scale sample does not establish general inventory accuracy across layouts, tabs or game items.
- **Source refs:** `experiments/quest_grounding/results/latest.json`, `experiments/quest_grounding/results/report.md`, `experiments/quest_grounding/annotations/real_screenshots_v1.json`, `experiments/quest_grounding/inventory.py`
- **Experiment refs:** `quest-grounding-benchmark-v1`
- **Related:** `QH2-ALG-001`, `QH2-LIM-001`
- **Limitations:** Only 2 panel-open real frames (both same 1920x1032 4x7 1x-scale scene) and 3 closed-panel frames were evaluated.; No item identity accuracy could be measured; no authoritative item icons/names were annotated.; A 2x-scaled local POC capture was manually spot-checked but is ignored/untracked and not part of the reproducible baseline.

### QH2-VAL-002 — Frozen POC v0.5 goblin detector on tracked heldout_01 real frame reproduces P/R/F1 0.419/0.650/0.510 with high false-positive rate and ~326 ms latency

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Existing frozen POC v0.5 goblin recognition provides identifiable real entity boxes but low precision and uncalibrated scores; coverage is goblin-only and cannot assert absence of other entity classes.
- **Observation:** Wrapped the frozen POC v0.5 recognizer read-only and evaluated on tracked heldout_01.png against existing manually reviewed 20-goblin ground truth (2 clipped ignored): detections 31, TP 13, FP 18, FN 7, precision 0.419355, recall 0.65, F1 0.509804, mean IoU 0.810098, 18 FP/frame, median latency 326 ms. Raw-score sweep floors 0/6/8/10 yielded F1 0.510/0.426/0.455/0.488, showing no useful threshold win on this frame.
- **Interpretation:** Confirms entity grounding is partially viable from existing CV on real frames, but needs provider cross-check or improved detector/class catalogue for Cook/cow/objects and must be fail-closed about missing classes.
- **Source refs:** `experiments/quest_grounding/results/latest.json`, `experiments/quest_grounding/entities.py`, `POC/experiments/heldout_v0.5/ground_truth.json`, `POC/experiments/heldout_v0.5/heldout_01.png`
- **Experiment refs:** `quest-grounding-benchmark-v1`
- **Related:** `QH2-ADR-001`, `QH2-LIM-001`, `QH-VAL-001`
- **Limitations:** Evaluation uses one tracked real frame with 20 manually reviewed goblins; uncertainty is wide.; Detector covers goblins only; Cook, dairy cow, objects and other NPCs have no validated detector.; Raw score confidence map score/(score+10) is uncalibrated and not probability-calibrated.

### QH2-VAL-003 — Chatbox panel detector and known reach-fail template achieved 1.0 accuracy on 4 real chat frames with 100% semantic dialogue abstention and zero false dialogue claims

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Existing chat/template recognition can verify chatbox presence and one known chat line on real screenshots while correctly withholding dialogue text/options when no validated OCR/choice backend exists.
- **Observation:** On woodcutting_scene, zoom_out_frame, chat_reach_fail and chat_no_fail real frames/crops: chatbox panel presence accuracy 1.0, reach_fail template TP 1/TN 3/FP 0/FN 0 accuracy 1.0, semantic dialogue abstention rate 1.0, false NPC-dialogue modal claims 0; median latency about 5.8 ms.
- **Interpretation:** Demonstrates read-only chatbox interface grounding and disciplined abstention, not general dialogue OCR or option recognition.
- **Source refs:** `experiments/quest_grounding/results/latest.json`, `experiments/quest_grounding/dialogue.py`, `experiments/quest_grounding/annotations/real_screenshots_v1.json`
- **Experiment refs:** `quest-grounding-benchmark-v1`
- **Related:** `QH2-LIM-001`, `QH2-RF-001`
- **Limitations:** No real annotated NPC dialogue-modal or choice-list screenshot is present, so dialogue text/option accuracy is unavailable.; Only the known 'I can't reach that!' chat template was validated; arbitrary chat/dialogue text is not recognized.; Abstention is mandatory because existing OCR is UpText/template-only.

### TI-VAL-001 — TI-001 authorized reasoning simulation achieved 1.0 decision and discrepancy accuracy across independent, reference-assisted and comparative modes

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** QH-001 declarative reasoning and the optional reference comparison behave consistently on the authorized simulation curriculum while preserving fail-closed completion semantics.
- **Observation:** On 11 explicitly authorized reasoning-simulation observations across 4 episodes and 3 modes, independent/reference-assisted/comparative decision accuracy was 1.0, comparative discrepancy accuracy was 1.0 with 2 expected discrepancy events, reference hint availability was 1.0, independent vs reference progression was identical true, reference never changed completion true, and baseline regression passed.
- **Interpretation:** This validates only the reasoning/comparative mechanics on curated semantic observations; it is not pixel perception evidence and must remain labeled as authorized simulation.
- **Source refs:** `experiments/tutorial_island/benchmark/latest.json`, `experiments/tutorial_island/benchmark/report.md`, `experiments/tutorial_island/datasets/simulation/runescape_guide_reasoning_sim_v1.json`, `tutorialisland/benchmark.py`
- **Experiment refs:** `ti-001-runescape-guide-benchmark-v1`
- **Related:** `TI-ADR-001`, `TI-FAIL-001`, `TI-VAL-002`
- **Limitations:** Observations are authorized synthetic/curated semantic payloads, not captured real perception measurements.; The simulation covers four authored episodes for the four Gielinor Guide setup steps and does not measure general Tutorial Island reasoning.

### TI-VAL-002 — Real SuperHehe post-guide frame measured dialogue panel/inventory presence at 1.0 with expected dialogue abstention and fail-closed QH decision

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The pixel-only observation path correctly detects the present dialogue panel and absent inventory panel on one real Tutorial Island frame while abstaining on dialogue text and refusing to claim progression without world evidence.
- **Observation:** On recorded real RuneLite - SuperHehe frame superhehe_001 (1036x493, post-guide Moving on, SHA-256 9ebe8d25...): dialogue panel accuracy 1.0, dialogue semantic abstention rate 1.0, dialogue text recall 0.0 on 2 manually annotated lines with 0 extracted and 0 false transcriptions, inventory panel accuracy 1.0, manual semantic input used false, and QH-001 failed closed with status blocked_unknown and completion false.
- **Interpretation:** Supports the fail-closed grounding contract on a real frame and confirms the existing capability gap in general dialogue OCR; it does not establish Gielinor Guide stage perception.
- **Source refs:** `experiments/tutorial_island/benchmark/latest.json`, `experiments/tutorial_island/benchmark/report.md`, `experiments/tutorial_island/datasets/recorded/superhehe_001.png`, `experiments/tutorial_island/datasets/recorded/superhehe_001.annotations.json`, `tutorialisland/observations.py`
- **Experiment refs:** `ti-001-runescape-guide-benchmark-v1`
- **Related:** `TI-VAL-001`, `TI-LIM-001`, `QH2-VAL-003`
- **Limitations:** Only one real post-guide frame is annotated; no Gielinor Guide welcome/experience/settings dialogue frames are measured.; Dialogue text recall is 0.0 because no general dialogue transcription is available; the observer abstains rather than fabricating text.; Real guide-stage perception remains unmeasured and is blocked on the capture plan.

### TI2-VAL-001 — Pixel world observer and dialogue panel geometry achieved 1.0 real-frame accuracy with high panel bbox IoU on bundled SuperHehe frames

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Adding read-only pixel world-state classification and dialogue panel geometry removes an avoidable world-block gap on available real frames without claiming guide completion or entity evidence.
- **Observation:** On two bundled real SuperHehe frames (in-game logout panel frame superhehe_001 and redacted login negative superhehe_login_001), WorldObserver achieved 1.0 accuracy with 0 false logged-in claims; DialogueObserver panel presence accuracy was 1.0 and mean bbox IoU was 0.992366 (detected [2,331,508,462] vs manual [2,331,508,461]). Replaying superhehe_001 changed world block unknown -> known (logged_in true) and QH decision blocked_unknown -> ready active locate_gielinor_guide with completion still false.
- **Interpretation:** Supports the reusable observer/adapter contract and preserves fail-closed completion while making the next unverified step visible to the operator.
- **Source refs:** `experiments/tutorial_island/benchmark/ti002_latest.json`, `experiments/tutorial_island/benchmark/ti002_report.md`, `experiments/quest_grounding/world.py`, `experiments/quest_grounding/dialogue.py`
- **Experiment refs:** `ti-002-tutorial-island-evaluation-v1`
- **Related:** `TI2-ADR-001`, `TI2-VAL-002`, `TI2-LIM-001`
- **Limitations:** Only two bundled real SuperHehe frames were evaluated for this metric; existing login fixtures are unit-tested but not included in the TI-002 bundle metric.; Panel bbox manual label comes from the tracked real frame; scaling/generalization to arbitrary stretched layouts remains unmeasured.

### TI2-VAL-002 — Clean-room real chatbox OCR improved held-out character accuracy from 0.0 baseline abstention to 0.932 LOO while fixed Tutorial Island serif font abstained OOD

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** A bundled clean-room glyph atlas with low-confidence abstention provides a measured real chatbox OCR improvement, while explicitly declining OOD fixed-classic Tutorial Island dialogue font recognition.
- **Observation:** On real manually transcribed OSRS chatbox frames (chat_no_fail, chat_reach_fail; 576 char glyphs across 15 lines), the baseline DialogueObserver without OCR emitted 0 characters and abstained on all frames. The optional ChatOcr atlas achieved 0.932292 held-out LOO char accuracy (537/576, 11 unknown, 0.733333 line exact), 0.940653 cross-frame no_fail->reach and 0.849372 reach->no_fail; on the fixed-classic Tutorial Island superhehe_001 serif dialogue frame it abstained (confidence 0.463, 26/159 unknown, mean distance 5.918) instead of emitting transcript lines.
- **Interpretation:** Retain the OCR seam and atlas for resizable chatbox observations; do not claim Tutorial Island guide dialogue text/option extraction until a validated fixed-font atlas and annotated guide frames exist.
- **Source refs:** `experiments/tutorial_island/datasets/ocr/chat_font_calibration_v1.json`, `experiments/tutorial_island/benchmark/ti002_latest.json`, `opencvbot/chat_ocr.py`, `opencvbot/assets/chat_ocr/font_atlas_v1.npz`
- **Experiment refs:** `ti-002-tutorial-island-evaluation-v1`
- **Related:** `TI2-ADR-001`, `TI2-VAL-001`, `TI2-LIM-001`, `TI2-FAIL-001`
- **Limitations:** Calibration/validation frames are real OpenCVBot chatbox fixtures, not Tutorial Island gameplay; they exercise the same chatbox font only at one UI scale.; Held-out metrics are character-level; word/dialogue-option semantics remain unmeasured.; The fixed-classic Tutorial Island serif dialogue font and options UI still require dedicated annotated frames.

### TI3-VAL-001 — Shared session layer matched WorldObserver on real frames, passed 5/5 authorized login-transition simulations and verified login redaction in source and frozen exe

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The shared session layer is reusable across OpenCVBot, QH-002 WorldObserver and the standalone frozen TI exe, with reproducible offline transition and privacy-redaction evidence.
- **Observation:** TI-003 evaluation: shared session logged-in accuracy 1.0 on two bundled real SuperHehe frames and shared-session/WorldObserver agreement 1.0; authorized offline LoginHandler simulations passed 5/5 (play_now->in_game, disconnected recovery, logout-panel close, in-game logout->play_now, login_choice rejection); feed overrides passed; client selection 4/4; login identity redaction changed only its reported regions and preserved play_now classification. Frozen TutorialIsland.exe fresh smoke ok=true TI-003 regression passed 5/5; frozen --session-state returned play_now/logged_in=false; frozen capture-window recorded redacted=true to isolated workspace; GUI launched/exited cleanly.
- **Interpretation:** Keep shared session logic as the single integration point and continue verifying frozen packaging when assets/spec change.
- **Source refs:** `experiments/tutorial_island/benchmark/ti003_latest.json`, `experiments/tutorial_island/benchmark/ti003_report.md`, `docs/research/ti-003-shared-session.md`, `tutorialisland/ti003.py`
- **Experiment refs:** `ti-003-shared-session-infrastructure-v1`
- **Related:** `TI3-ADR-001`, `TI3-VAL-002`, `TI3-LIM-001`
- **Limitations:** Real session frame count for bundled TI frames is two; additional real login fixtures are covered by source unit tests.; Simulated transitions test logic and coordinates with fake capture/mouse/feed, not live client behavior.

### TI3-VAL-002 — Constraining dialogue panel search to the layout chatbox region fixed oversized world-terrain matches and achieved exact bbox match on the real SuperHehe frame

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Reusing layout chatbox bounds as a localization prior removes a real dialogue-panel geometry false-positive failure while preserving login absence and OOD OCR abstention.
- **Observation:** Real TI-003 evaluation: on superhehe_001 detected panel rect [2,331,508,461] exactly matches manual [2,331,508,461], raising bbox IoU from TI-002 baseline 0.992366 to 1.0; login panel absence remains verified; fixed-classic Tutorial Island dialogue OCR still abstains. On real resizable fixtures woodcutting_scene/zoom_out_frame the previous huge world-terrain box [8,361,1440,1012] became plausible chatbox interior [16,882,504,1012].
- **Interpretation:** Keep panel detection layout-constrained yet geometry-resolved; future resizable/stretched validation should annotate additional panel bboxes.
- **Source refs:** `experiments/quest_grounding/dialogue.py`, `experiments/tutorial_island/benchmark/ti003_latest.json`, `docs/research/ti-003-shared-session.md`
- **Experiment refs:** `ti-003-shared-session-infrastructure-v1`
- **Related:** `TI3-VAL-001`, `TI2-VAL-001`, `TI3-LIM-001`
- **Limitations:** Manual bbox evaluation covers one real Tutorial Island frame; resizable fixture improvement is checked as plausible containment not yet an independently annotated IoU benchmark.; No fixed-classic dialogue text recognition is claimed.

### TI4-VAL-001 — Explicit normal-chatbox chrome detection eliminated a real false guide_welcome topic match from normal chat OCR

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Detecting explicit normal-chatbox chrome and marking it non-modal prevents ordinary system/player chat from being treated as active NPC dialogue or matching guide topics, while failing closed when modal status is unknown.
- **Observation:** On real chat_no_fail with real ChatOcr, keeping is_dialogue_modal unset (pre-TI-004 behavior) produced active dialogue and matched guide_welcome from the normal chat line 'Welcome to Old School RuneScape.'; after TI-004 chatbox chrome detection set is_dialogue_modal=False, semantic active became false and topics were empty. Non-modal specificity was 1.0 on 3 bundled real frames (superhehe_001 plus two chatbox fixtures); positive modal recall is unmeasured. Shared panel detector agreement across DialogueObserver/shared/ChatOcr was 1.0 on 3 frames.
- **Interpretation:** Keep chatbox messages as non-active chat observations; require real annotated NPC modal frames before enabling any positive modal claim or dialogue-topic recognition on fixed-font modals.
- **Source refs:** `experiments/quest_grounding/dialogue.py`, `opencvbot/chat.py`, `experiments/tutorial_island/benchmark/ti004_latest.json`, `docs/research/ti-004-continuous-curriculum.md`
- **Experiment refs:** `ti-004-continuous-curriculum-evaluation-v1`
- **Related:** `TI4-ADR-001`, `TI4-LIM-001`
- **Limitations:** No real positive NPC dialogue modal frame was available; only non-modal specificity was measured.; Normal chatbox OCR still remains non-authoritative for quest topics and fixed-font dialogue OCR abstains.

### TI4-VAL-002 — Observation-grounded abstract execution planner achieved 11/11 expected safe actions and preserved all negative scenarios in authorized simulation

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** A conservative planner that acts only on verified world/entity/dialogue state can execute abstract actions in authorized simulation while refusing speculative choices, bypassing order, or treating acknowledgements as completion.
- **Observation:** On the four authorized simulation episodes (11 observations), plan_next_action matched 11/11 expected action kinds/targets, emitted 0 unsafe actions, completed the full-success episode only via the independent completion predicate, and preserved all 3 negative episodes (abstained dialogue, action-ack-only, reference-order mismatch) without false completion. All intents had live_control_allowed=false.
- **Interpretation:** Retain the action-intent boundary for future execution work; require real guide observations before claiming live execution capability or advancing real curriculum.
- **Source refs:** `tutorialisland/execution.py`, `tutorialisland/ti004.py`, `experiments/tutorial_island/benchmark/ti004_latest.json`
- **Experiment refs:** `ti-004-continuous-curriculum-evaluation-v1`
- **Related:** `TI4-ADR-001`, `TI4-RF-001`, `TI4-LIM-001`
- **Limitations:** Simulation observations are authorized semantic payloads, not real pixel perception evidence.; No live game actions are emitted; scripted episode advancement is not live-game execution proof.

### TI5-VAL-001 — Warm-palette in-game fallback fixed real fixed-classic Tutorial Island session/world misclassification and generalized to a held-out live frame

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** A global warm-palette fraction distinguishes real in-game OSRS/Tutorial Island frames from cool/desaturated login/choice screens while existing explicit auth-region checks still guard logout_panel/play_now/lobby/login_choice cases.
- **Observation:** Before TI-005, real live SuperHehe Tutorial Island frames without the logout panel were classified connecting/logged_in=None because fixed-classic palette yellow fractions were below legacy thresholds; WorldObserver was unavailable and QH-001 returned blocked_unknown. Adding warm_fraction (canvas HSV hue 8..90, sat>=60, val>=40) with fallback >=0.35 and mean brightness >=40 changed real logged-in accuracy on 9 real frames from 0.777778 to 1.0, real in-game accuracy from 0.666667 to 1.0, held-out live superhehe_003 from 0.0 to 1.0, false logged-in claims remained 0, and WorldObserver agreement was 1.0.
- **Interpretation:** Retain explicit auth-region rules first and use the warm-palette fallback only for in-game classification; revalidate on any new layout class before broadening further.
- **Source refs:** `opencvbot/session.py`, `experiments/tutorial_island/benchmark/ti005_latest.json`, `experiments/tutorial_island/benchmark/ti005_report.md`
- **Experiment refs:** `ti-005-real-tutorial-island-evidence-v1`
- **Related:** `TI5-ADR-001`, `TI5-LIM-001`
- **Limitations:** Held-out set contains one fresh live Tutorial Island frame; layout diversity is limited.; Thresholds were chosen from real palette separation, not validated on every possible login/loading artwork.

### TI5-VAL-002 — Real observation->QH-001 precondition chain advanced from blocked_unknown to ready with zero completion claims and safe observe plans on live Tutorial Island frames

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Fixing world logged-in perception lets real observations satisfy the objective precondition and expose the correct next unverified step while still refusing completion and keeping live control disallowed.
- **Observation:** On two real live SuperHehe frames (superhehe_002/003) passed through observe_pixel_frame and TutorialIslandAgent, world known rate moved 0.0->1.0, QH ready rate 0.0->1.0, active step locate_gielinor_guide 1.0, completion claims 0, planned action was observe with live_control_allowed=false (safe plan rate 1.0), dialogue panel present 1.0 with exact manual bbox match 1.0, and fixed-classic dialogue OCR abstained 1.0 (text available 0.0). Authorized execution simulation remained 11/11 actions, 0 unsafe, 1 full-success completed, 3 negative episodes preserved.
- **Interpretation:** Use real observation chains to validate perception-to-reasoning preconditions; keep dialogue OCR/topic completion blocked until real guide dialogue frames and calibrated fixed-font OCR exist.
- **Source refs:** `tutorialisland/ti005.py`, `tutorialisland/observations.py`, `tutorialisland/reasoning.py`, `tutorialisland/execution.py`, `experiments/tutorial_island/benchmark/ti005_latest.json`
- **Experiment refs:** `ti-005-real-tutorial-island-evidence-v1`
- **Related:** `TI5-LIM-001`, `TI4-VAL-002`
- **Limitations:** World precondition progress is not objective completion; no real guide dialogue topics were observed.; Authorized execution simulation is scripted semantics, not live execution.

### VAL-001 — LAB gives the strongest aggregate mask accuracy; RGB is fastest

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** On synthetic_color_v1, CIELAB Euclidean distance achieved the best aggregate mask IoU, F1 and pixel AP, while RGB was the fastest metric.
- **Observation:** LAB aggregate IoU 0.941397, F1 0.967708, pixel AP 0.999421, median runtime 3.037 ms. RGB aggregate IoU 0.759357, F1 0.792784, pixel AP 0.962419, median runtime 0.632 ms. XYZ was lowest aggregate IoU 0.62404.
- **Interpretation:** There is a measurable accuracy/latency trade-off in this synthetic setting; LAB is a strong candidate for accuracy-sensitive experiments, RGB for speed baselines. Production switching is not justified from this single experiment.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`, `experiments/color_distance_v1/results/latest_report.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `ALG-001`, `ALG-005`, `HYP-001`
- **Limitations:** Timing is local Python/OpenCV/NumPy measurement and environment-dependent.; Synthetic 160x96 images and one target color do not represent all captures.; Frozen v0.5 recognizer was not involved.

### VAL-002 — Fixed-threshold mask IoU and pixel AP diverge under brightness shift

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Global brightness perturbation decoupled threshold-free ranking quality from fixed clean-threshold mask accuracy for several color metrics.
- **Observation:** On bright_shift, LAB mask IoU was 1.000; RGB/HSV/HSL/XYZ/LCh/DeltaE mask IoU was at or near 0.0. Pixel AP remained 1.0 for HSV, HSL and LCh, 0.785505 for RGB and DeltaE, and 0.208594 for XYZ.
- **Interpretation:** Threshold calibration drift is a distinct failure mode from ranking separability. Workbench experiments should report calibrated-threshold masks and threshold-free ranking metrics separately.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `HYP-005`, `FAIL-003`, `ALG-008`
- **Limitations:** The brightness shift is a synthetic uniform +38 RGB addition; real lighting changes include spatially varying color temperature.; Only one shift magnitude was tested.

### VAL-003 — Shading and noise produce metric-specific mask loss

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Shading gradients and blur/noise retained strong LAB performance but degraded RGB, HSV and XYZ to different degrees.
- **Observation:** On shading_gradient IoU was LAB 1.000, HSL 0.997, LCh 0.992, HSV 0.909, RGB 0.779, DeltaE 0.718, XYZ 0.221. On noisy_blurred IoU was LAB 0.863, RGB 0.846, LCh 0.841, DeltaE 0.751, HSL 0.736, HSV 0.705, XYZ 0.651. Low-contrast fixture gave IoU 1.000 for all seven metrics.
- **Interpretation:** Global uniform contrast is not a strong stress test for these normalized distances; spatial shading and noise are more discriminative synthetic stressors.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`, `experiments/color_distance_v1/diagnostics/shading_gradient.png`, `experiments/color_distance_v1/diagnostics/noisy_blurred.png`
- **Experiment refs:** `color-distance-v1`
- **Related:** `ALG-003`, `ALG-005`, `HYP-001`
- **Limitations:** The shading transform rescales both foreground and background by the same smooth field.; Blur and noise are combined in one fixture, so their separate effects are not isolated.

### VAL-004 — Close-decoys favor DeltaE and HSL but expose Lab/LCh false positives

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** At clean-calibrated tolerances on the close-decoys fixture, DeltaE achieved the best precision/IoU, while LAB and LCh included the most decoy pixels.
- **Observation:** Close-decoys IoU: DeltaE 0.992, HSL 0.973, RGB 0.931, XYZ 0.873, HSV 0.842, LAB 0.785, LCh 0.712. All seven had recall 1.000; errors were false positives from decoys.
- **Interpretation:** The metric that is best under illumination/shading perturbations is not automatically best when rejecting nearby colors; task-specific weighting or multiple metrics may be needed.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`, `experiments/color_distance_v1/diagnostics/close_decoys.png`
- **Experiment refs:** `color-distance-v1`
- **Related:** `ALG-006`, `ALG-007`, `HYP-002`, `Q-003`
- **Limitations:** Only three decoy colors were tested.; All tolerances came from a clean fixture without decoys, so the comparison measures calibration transfer as well as metric geometry.

### VAL-005 — Clean calibration margin did not predict perturbation robustness

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The metric with the largest calibration separation margin on clean_patches (RGB) failed the brightness-shift fixture, while LAB with a smaller margin retained perfect mask IoU.
- **Observation:** Calibration margins (nearest background minus max target distance, percentage points): RGB 9.936, LAB 7.477, LCh 6.507, HSV 6.284, HSL 5.380, DeltaE 4.716, XYZ 2.590. Bright-shift IoU was RGB 0.000, LAB 1.000.
- **Interpretation:** Selecting a metric or threshold solely by clean-frame margin is unsafe; evaluate on held-out perturbations from the start.
- **Source refs:** `experiments/color_distance_v1/results/latest_report.md`, `experiments/color_distance_v1/results/latest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `HYP-004`, `FAIL-002`
- **Limitations:** Only seven metrics and one calibration fixture were tested.; Margin in normalized percentage units depends on the chosen denominator per metric.

### VAL-006 — Versioned fixtures, tolerance calibration and baseline regression are reproducible

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The harness reproduced color-distance-v1 against its stored baseline with all configured mask metrics unchanged and all regression checks passing.
- **Observation:** The first run created results/baseline.json with regression status baseline_created; the second run recorded regression status passed with all comparisons for seven algorithms and five metrics true. Fixture SHA-256 validation passed for six fixtures.
- **Interpretation:** The deterministic metric path and baseline comparison are operational offline; timing checks remain disabled by default because wall-clock latency is hardware/load dependent.
- **Source refs:** `experiments/color_distance_v1/results/baseline.json`, `experiments/color_distance_v1/results/latest.json`, `backend/tests/test_experiment_harness.py`
- **Experiment refs:** `color-distance-v1`
- **Related:** `ADR-003`, `ADR-005`
- **Limitations:** Reproduction covers deterministic metrics, not exact latency values.; Baseline file currently stores one run's environment/timings alongside deterministic metrics.

### XC-VAL-001 — Real login fixtures exposed baseline state and canvas-geometry failures; adapted handler classifies both and resolves exact geometry

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** On sanitized real RuneLite frames, the original auth classifier returned disconnected for the Jagex Play Now screen and connecting for the legacy login choice, and detect_canvas_width returned full client widths including sidebar/chrome; the adapted classifier returns play_now and login_choice and resolves the real AWT canvas rects.
- **Observation:** Fixture login_play_now_live.png (940x609 frame, real canvas 6,31,901x578, welcome.yellow=0.0006<0.01): original=disconnected, adapted=play_now, geometry exact; login_choice_live.png (804x534 frame, real canvas 58,166,765x503, play.yellow=0.0307, lobby.white=0.1041): original=connecting, adapted=login_choice, geometry exact. Original detect_canvas_width returned 940/804 (+39 px each). Tests: 12 opencvbot login tests passed, full OpenCVBot suite 156 passed, Ruff clean, POC auth tests 15 passed.
- **Interpretation:** Synthetic fixtures were too idealized for live colour-region thresholds and frame-width sidebar exclusion; converting real observed failures into hashed fixtures plus runtime canvas geometry catches regressions offline while preserving live equivalence evidence.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../opencvbot/tests/fixtures/login_observations.json`, `../opencvbot/login.py`, `../opencvbot/tests/test_login.py`, `experiments/crosscode_login_validation_v1/results/latest.json`
- **Experiment refs:** `crosscode-login-handler-v1`, `crosscode-environment-observations-v1`
- **Related:** `XC-ADR-001`, `XC-FAIL-001`, `XC-LIM-001`, `XC-VAL-003`
- **Limitations:** Only two live login-screen states/resolutions were available; lobby, in-game, disconnected, connecting and logout-panel states remain synthetic-only.; Normal-launcher and developer-mode windows differed in configuration and authentication state, so they are not treated as equivalent environments.

### XC-VAL-002 — Target Lens JSON feed was absent on the login screen while the read-only Vision Studio bridge stayed fresh

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The running developer-mode client logged Target Lens startup with no plugin errors and had the expected output path configured, yet ~/.runelite/target-lens.json was absent; the co-loaded Vision Studio bridge on 127.0.0.1:8765 remained healthy and fresh with LOGIN_SCREEN and canvas geometry.
- **Observation:** Client log lines at 2026-12-25 14:07:22 CST show targetlens.TargetLensPlugin - Target Lens starting and Vision Studio Bridge 0.1.0 started (port 8765). A profile search found target-lens.outputPath=C:\Users\jlam2\.runelite\target-lens.json and writeIntervalMs=50. No target-lens.json existed under the user profile/.runelite during checks, and no Target Lens error was logged. Bridge /health returned ok=true snapshot_age_ms=65 and /state returned LOGIN_SCREEN, logged_in=false, canvas 765x503 at screen (58,166).
- **Interpretation:** Visual frame classification is required as the primary observation path for login screens; structured feed hints in the adapted handler must remain optional/stale-safe. The bridge demonstrates that read-only structured state is operationally available, but only on the developer-mode client.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../runelite_plugin/src/main/java/targetlens/TargetLensPlugin.java`, `../runelite_plugin/src/main/java/targetlens/TargetLensConfig.java`, `experiments/crosscode_environment_observations_v1/results/latest.json`, `docs/RUNELITE_BRIDGE_POC.md`
- **Experiment refs:** `crosscode-environment-observations-v1`
- **Related:** `XC-HYP-001`, `XC-Q-001`, `XC-LIM-001`
- **Limitations:** Root cause of the missing feed was not proven by instrumenting Java events; the ClientTick hypothesis remains unverified.; Bridge /state was observed only at LOGIN_SCREEN during this cross-codebase run; in-game bridge payloads are covered by prior POC experiments.

### XC-VAL-003 — Live developer-client login and logout flows succeeded after runtime geometry, door-tab and logout-panel calibration fixes

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** After preferring the physical AWT canvas child over logical feed canvas dimensions and calibrating the fixed-layout logout door tab and logout panel button region, the adapted handler completed live disconnected/lobby/Play Now login and live in-game->logout_panel->Play Now logout transitions.
- **Observation:** On developer client PID 20888 (physical canvas 1051x713, feed logical canvas 765x518): login from lobby 1 click/1.17s reached in_game; login from play_now 2 clicks/8.07s reached in_game; logout from open panel 1 click/1.60s reached play_now; full logout from in_game with settle_ms=1000 used logout door at desktop (1030,918) and Click here to logout at (1029,847), 2 clicks/3.14s, ended visual play_now and bridge LOGIN_SCREEN/logged_in=false. Offline login tests 13 passed; full OpenCVBot suite 155 passed, 1 skipped; Ruff clean.
- **Interpretation:** Runtime physical canvas geometry must be authoritative over plugin logical dimensions when display/stretched scaling is active; fixed-mode logout lives in the bottom-right door tab and the logout panel button must be calibrated to the stretched layout. Live validation closes the earlier end-to-end transition gap for the adapted handler.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../opencvbot/login.py`, `../opencvbot/tests/test_login.py`, `experiments/crosscode_login_validation_v1/results/latest.json`
- **Experiment refs:** `crosscode-login-handler-v1`, `crosscode-environment-observations-v1`
- **Related:** `XC-VAL-001`, `XC-ADR-001`, `XC-LIM-001`
- **Limitations:** Live validation covered the adapted handler on one developer client layout; original POC handler was not live-modified/re-tested after fixes.; Physical/logical canvas scale depends on local display/stretched settings; remaining UI states (logout panel variants) may differ across layouts.

### XC-VAL-004 — Target Lens targeting works across logical/physical scaling once feed coordinates, client capture and hover matching are resolution-aware

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** OpenCVBot combat targeting failed on a stretched/high-DPI RuneLite client because feed hit/screen coordinates were logical 765x518 while the AWT canvas was 1051x713, WindowCapture included a border offset, and hover tooltip templates searched only horizontal scale; after mapping feed points through live AWT canvas geometry, capturing/cropping the client area, and searching both-axis UI scales in HoverVerifier, live cursor and background attacks against goblins succeeded.
- **Observation:** On PID 20888, logical feed canvas 765x518 vs physical AWT canvas 1051x713 (scale ~1.374) at screen origin (145,232). Raw feed screen_hit moved cursor ~50px off; mapped point put bridge mouse canvas within ~1px of hit; captured overlay box centres matched mapped feed points within ~1-2px after WindowCapture client crop. HoverVerifier found live tooltip at ~1.37x vertical scale; cursor-mode attack verified a goblin at frame (386,291), score 0.79, targeting index confirmed, goblin died; background-mode attack verified goblin at (547,313), score 0.80, targeting confirmed, goblin died. Tests: 159+ OpenCVBot tests including mapping/capture/multi-scale hover fixtures; live goblin attack in both input modes.
- **Interpretation:** Coordinate correctness must be resolution-aware at the observation boundary and at the UI text verifier boundary; runtime AWT component geometry + client-area capture crop + both-axis scale search is the transferable pattern, not hard-coded coordinates or thresholds.
- **Source refs:** `../opencvbot/bot.py`, `../opencvbot/hover.py`, `../opencvbot/plugin_feed.py`, `../opencvbot/tests/fixtures/hover_scaled_goblin_strip.png`, `../opencvbot/tests/test_hover.py`, `../opencvbot/tests/test_plugin_feed.py`, `../opencvbot/win32.py`, `docs/research/crosscode-login-handler-integration-report.md`, `experiments/opencvbot_target_lens_targeting_v1/results/latest.json`
- **Experiment refs:** `opencvbot-target-lens-targeting-v1`, `crosscode-login-handler-v1`
- **Related:** `XC-VAL-003`
- **Limitations:** Validated on one Windows client/display scaling (137%) plus synthetic rescaled hover strips 0.75-2.0x; other DPI values/resizable layouts not live-tested.; Target Lens plugin still emits logical coordinates; Python consumer transformation requires the live AWT canvas child geometry on Windows.

### XC-VAL-005 — Classic fixed 765x503 mode gives 1:1 Target Lens targeting and fixes fixed-canvas layout exclusion geometry

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** With RuneLite Stretched Mode disabled and the OSRS client layout set to Fixed - Classic layout, Target Lens and the AWT game canvas are both 765x503 at the same screen origin, so feed targeting becomes 1:1; live cursor/background attacks and login/logout succeed once bot layout exclusions are computed from the live AWT canvas rectangle instead of the full client frame.
- **Observation:** On developer client PID 20888 in classic fixed mode (client 1046x534, AWT canvas 765x503 at screen (145,232), canvas origin in frame (4,27), feed canvas 765x503 at (145,232), scale 1.0x1.0): raw feed screen_hit error was 0.0 px and five detected Target Lens box centres matched mapped goblin points with median 2.0 px error (1.0-5.1 px). Logout used 2 clicks/3.78 s to play_now; login used 2 clicks/9.05 s to in_game. Cursor-mode lens-box attack hover 0.86, targeting confirmed, tracked goblin health 0/dead after 2 walk-retry clicks (attacks=3, kills=1). Background-mode attack hover 0.88, targeting confirmed, health 24->18->12->6->0/dead (attacks=1, kills=1). A classic-layout failure (full-frame auto layout picked resizable chatbox exclusion and aborted a click as moved) was fixed via layout.frame_canvas_rect/frame_exclusions used by GoblinBot and woodcutting; final suite 163 passed, 1 skipped; Ruff clean.
- **Interpretation:** Classic fixed mode is the most deterministic validation profile because logical and physical canvas coordinates collapse to identity and hover/scene scale stays 1:1. However, bot code must resolve the live game canvas inside the client frame: title bar, black margins and the RuneLite sidebar mean client-frame dimensions are not game-canvas dimensions.
- **Source refs:** `../opencvbot/layout.py`, `../opencvbot/bot.py`, `../opencvbot/bots/woodcutting.py`, `../opencvbot/tests/test_layout.py`, `docs/research/crosscode-login-handler-integration-report.md`, `experiments/opencvbot_target_lens_targeting_v1/results/latest.json`
- **Experiment refs:** `opencvbot-target-lens-targeting-v1`, `crosscode-login-handler-v1`
- **Related:** `XC-VAL-003`, `XC-VAL-004`
- **Limitations:** Validated on one Windows machine with classic fixed 765x503, compact 1046x534 client and RuneLite sidebar open on the right; other DPI values, sidebar placements and resizable modes were not part of this classic run.; Live canvas geometry lookup depends on Windows AWT child-window enumeration; offline or unavailable geometry falls back to the full captured frame.

## Failed approaches and negative results

### FAIL-001 — Reusing one clean-calibrated tolerance across global brightness shifts

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** A single tolerance calibrated on clean_patches did not transfer to the uniform +38 RGB brightness_shift fixture for six of seven metrics.
- **Observation:** Bright-shift mask IoU was 0.000 for RGB, HSV, HSL, XYZ and DeltaE, 0.001 for LCh, and 1.000 for LAB.
- **Interpretation:** This negative result rules out blind fixed-tolerance reuse as a general cross-lighting policy on this fixture set. Adaptive thresholding or illumination normalization is a candidate next experiment.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `LIM-001`, `Q-002`, `FAIL-003`
- **Limitations:** Six metrics are not proven universally unable to transfer; this is one shift magnitude and one target color.; LAB succeeded on this specific fixture, so the failure is protocol- and metric-specific.

### FAIL-002 — Choosing a color metric by clean-frame calibration margin

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Using the largest target/background margin on clean_patches as a metric-selection heuristic selected RGB, which failed the brightness-shift fixture.
- **Observation:** RGB margin 9.936 pp vs LAB 7.477 pp; bright-shift IoU RGB 0.000, LAB 1.000; aggregate IoU RGB 0.759, LAB 0.941.
- **Interpretation:** Do not use clean calibration separation as a surrogate for perturbation robustness; require held-out transforms.
- **Source refs:** `experiments/color_distance_v1/results/latest_report.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `HYP-004`, `VAL-005`
- **Limitations:** Only one counterexample; margin might still be useful within a single fixed-lighting domain.

### FAIL-003 — Treating high pixel AP as proof that a fixed threshold is usable

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Using near-perfect pixel AP as evidence that a clean-calibrated threshold generalizes failed on brightness_shift.
- **Observation:** HSV, HSL and LCh had pixel AP approximately 1.0 on brightness_shift while fixed-threshold mask IoU was 0.000-0.001.
- **Interpretation:** Average precision and fixed-threshold IoU answer different questions. Both must be reported, and threshold calibration must be tracked separately.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `HYP-005`, `VAL-002`
- **Limitations:** Pixel AP can still be useful for ranking/retrieval experiments where a threshold is not fixed.

### QE5-FAIL-001 — Global webwalk.walk_to as primary Varrock quest travel repeatedly wandered or stopped short

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Using webwalk.walk_to for long Varrock travel during live QE-005 produced detours, blocked approaches and zero logged successful trips; replacing it with short collision-checked local legs and explicit interactions was necessary.
- **Observation:** actions.jsonl records 5,6,12: global walks targeting [3152,3428] and [3213,3426] returned ok=false with final positions [3282,3429], [3163,3481], [3219,3405]. walk_stepwise against [3254,3483] initially returned no_local_route>no_progress; local legs later reached Father Lawrence, Apothecary and Romeo when targeting reachable nearby tiles.
- **Interpretation:** Global graph walking is not reliable inside dense Varrock building clusters with closed/ambiguous doors and multi-floor targets; local collision routes plus explicit object interactions should be preferred when route target is indoor/upper-floor.
- **Source refs:** `experiments/quest_lens/romeo_juliet/qe005_latest.json`, `tutorial_island_data/quest_lens_romeo_juliet/evidence/actions.jsonl`
- **Experiment refs:** `qe-005-romeo-juliet-questlens-v2`
- **Related:** `QE5-VAL-003`
- **Limitations:** Only 3 global walk attempts were explicitly logged; time lost estimates are approximate.; Foreground app switches and user interruptions may have contributed to interrupted walks.

### QH-FAIL-001 — Action-acknowledgement-only completion advances or declares success without verified semantic state

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** A WaspQuests-style StandardCompletion=actionSucceeded replay that advances one linear step per acknowledged action and declares quest completion after the last acknowledgment failed multiple benchmark episodes.
- **Observation:** In cooks-assistant-quest-harness-v1 the action-ack baseline scored quest status_accuracy=0.692308, active_step_accuracy=0.666667, completed_steps_accuracy=0.769231, completion_accuracy=0.923077 and diagnostic_expectation_accuracy=0.0, with 0.0 fail_closed_accuracy; it falsely advanced on cooks_noop_action_ack observation obs_noop_02_ack_without_dialogue and over-claimed completion before the separate final predicate.
- **Interpretation:** Do not use action acknowledgement as the terminal completion predicate; require independently evaluated state evidence and a separate whole-objective completion condition.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/cooks_assistant_quest_v1/results/latest.json`, `experiments/quest_harness/evaluation.py`
- **Experiment refs:** `cooks-assistant-quest-harness-v1`
- **Related:** `QH-RF-003`, `QH-VAL-002`
- **Limitations:** Baseline is a simplified clean-room replay, not measured behavior of compiled WaspQuests scripts in a live client.

### QH-FAIL-002 — Trusting unvalidated raw observations failed freshness, conflict, decoy, malformed-spatial and dialogue normalization checks

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Interpreting observation payloads without payload-hash/freshness validation, conflict detection, confidence filtering, canonical item/region/dialogue normalization or comprehension abstention produced many annotation mismatches.
- **Observation:** In cooks-assistant-quest-harness-v1 the raw baseline scored all_annotations_passed_accuracy=0.025641 (1/39), fail_closed_accuracy=0.166667 (1/6), inventory status_accuracy=0.923077 and item_f1=0.971429, entity name_f1=0.9375, spatial region_accuracy=0.0, dialogue option_f1=0.857143 and abstention_accuracy=0.972973, and quest status_accuracy=0.871795 with completion_accuracy=0.897436. It accepted a stale completed claim, contradictory inventory slots, corrupted payload and low-confidence decoy as known state.
- **Interpretation:** Provider payloads must be validated and normalized per contract before reasoning; trust in observation fields is not a substitute for freshness, integrity and conflict handling.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/cooks_assistant_quest_v1/results/latest.json`, `experiments/quest_harness/interpreter.py`
- **Experiment refs:** `cooks-assistant-quest-harness-v1`
- **Related:** `QH-VAL-001`, `QH-ALG-003`
- **Limitations:** Raw baseline deliberately disables normalization including region canonicalization, so its low aggregate score exaggerates failure relative to a partially validated observer.; Dialogue topic F1 remained 1.0 because fixture text retained literal milk/flour tokens; only option and abstention metrics captured that baseline deficiency.

### QH2-FAIL-001 — Rejected: substituting QH-001 synthetic semantic episodes as QH-002 real visual evidence

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Using existing synthetic/curated semantic episodes to claim visual Cook's Assistant progression accuracy is not valid evidence for QH-002.
- **Observation:** QH-002 benchmark records real_visual_episode_count=0 and reports quest progression as unavailable_missing_visual_dataset; synthetic QH-001 semantic fixtures were not fed as visual evidence.
- **Interpretation:** Keep QH-001 regression suite separate from QH-002 visual grounding; block quest progression claims until real annotated frames are captured.
- **Source refs:** `docs/research/qh-002-grounding-audit.md`, `experiments/quest_grounding/annotations/cooks_assistant_capture_plan.json`, `experiments/quest_grounding/results/latest.json`
- **Experiment refs:** `quest-grounding-benchmark-v1`
- **Related:** `QH2-RF-001`, `QH2-LIM-001`
- **Limitations:** The milestone remains incomplete until a real dataset is captured; this negative result records why synthetic substitution was not accepted.

### TI-FAIL-001 — Rejected: treating TI-001 reasoning simulation as real perception evidence or assuming upstream Quest Helper supplies Tutorial Island guidance

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Synthetic reasoning episodes cannot support real perception accuracy claims, and upstream Quest Helper cannot be assumed to provide a Tutorial Island provider/API.
- **Observation:** TI-001 benchmark schema labels the simulation provenance as authorized_simulation with perception_evidence=false and reports real_guide_stage_perception_measured=false. Upstream Quest Helper v4.19.0 static review has no Tutorial Island helper and no verified external API.
- **Interpretation:** Keep simulation and real-capture metrics separate, fail closed on unmeasured real stages, and use an explicitly optional local recorded reference provider with provenance.
- **Source refs:** `experiments/tutorial_island/benchmark/report.md`, `experiments/tutorial_island/datasets/simulation/runescape_guide_reasoning_sim_v1.json`, `docs/research/ti-001-quest-helper-discovery.md`
- **Experiment refs:** `ti-001-runescape-guide-benchmark-v1`
- **Related:** `TI-VAL-001`, `TI-RF-001`, `TI-LIM-001`
- **Limitations:** The negative result records why real capture is still required; it does not measure or refute any specific OCR implementation.

### TI2-FAIL-001 — Rejected: applying the resizable chatbox OCR atlas to fixed-classic Tutorial Island dialogue as if it were validated recognition

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** A glyph atlas calibrated on one real chatbox scale/font cannot be treated as validated OCR for the different fixed-classic Tutorial Island serif dialogue font.
- **Observation:** Running the bundled chatbox atlas on the real fixed-classic superhehe_001 dialogue frame produced low-confidence/unknown garbage (confidence 0.463, 26/159 unknown glyphs, mean distance 5.918); raising confidence/OOD thresholds caused the provider to abstain instead of emitting text.
- **Interpretation:** Keep the OCR provider optional and fail-closed; create a separately calibrated/annotated fixed-font dataset before enabling fixed-font transcript claims.
- **Source refs:** `experiments/tutorial_island/benchmark/ti002_latest.json`, `experiments/tutorial_island/datasets/ocr/chat_font_calibration_v1.json`, `opencvbot/chat_ocr.py`
- **Experiment refs:** `ti-002-tutorial-island-evaluation-v1`
- **Related:** `TI2-VAL-002`, `TI2-LIM-001`
- **Limitations:** Records a negative OOD result; it does not measure the upper bound of a dedicated fixed-font OCR implementation.

### XC-FAIL-001 — Synthetic auth frames and frame-width sidebar heuristic did not transfer to live RuneLite login screens

- **Evidence kind:** `observation` | **Status:** `recorded`
- **Statement:** Using synthetic 1038x503 frames with a 273px sidebar and a welcome-yellow threshold of 0.01 failed on real 940x609 and 804x534 RuneLite windows; the original handler misclassified both live login screens and every click coordinate was computed from the wrong canvas geometry.
- **Observation:** Baseline metrics on two live fixtures: 0/2 expected classifications, welcome.yellow 0.0006 and 0.0003 below 0.01, detect_canvas_width returned 940 and 804 instead of 901 and 765 because the live sidebar/chrome did not satisfy the heuristic dark-column run threshold. Synthetic tests alone still passed before the fix.
- **Interpretation:** Tests that only synthesize pixels from the classifier regions can confirm code branches but not real rendering geometry; real-client screenshots must become versioned fixtures, and runtime canvas child geometry should be preferred over image heuristics.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../opencvbot/tests/fixtures/login_observations.json`, `../opencvbot/login.py`, `backend/app/runelite_auth.py`, `experiments/crosscode_login_validation_v1/results/latest.json`
- **Experiment refs:** `crosscode-login-handler-v1`
- **Related:** `XC-VAL-001`, `XC-ADR-001`
- **Limitations:** Two live frames do not cover all client layouts, resizable modes or UI scales.

## Known limitations

### LIM-001 — Initial color fixtures are synthetic and narrow

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** synthetic_color_v1 contains six 160x96 synthetic images with one geometry and one warm target color.
- **Observation:** Fixture manifest records six fixtures generated deterministically from seed 20261223; no real screenshots or multiple target colors were used.
- **Interpretation:** Results demonstrate the harness and raise hypotheses; they are not general claims about game or camera imagery.
- **Source refs:** `experiments/fixtures/v1/manifest.json`, `experiments/fixtures/generate_synthetic_color_v1.py`
- **Experiment refs:** `color-distance-v1`
- **Related:** `Q-001`
- **Limitations:** Limited color diversity; Limited illumination models; No JPEG/compression artifacts or real sensor noise calibration

### LIM-002 — Clean-room color formulas are not runtime-validated against upstream binaries

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The color metric implementations follow documented formulas from the architecture study but upstream Simba code was not executed for binary parity.
- **Observation:** Setup metadata in latest.json states clean-room mathematical parity; no upstream runtime comparison exists.
- **Interpretation:** Small differences in LUT precision, operation order, gray thresholds or upstream quirks could shift exact distances.
- **Source refs:** `experiments/color_distance_v1/results/latest_report.md`, `experiments/color_distance_v1/algorithms.py`, `docs/research/upstream-architecture-study.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `Q-005`, `LIM-006`
- **Limitations:** Simba float32 vs NumPy float64 arithmetic; No upstream golden numeric vectors under the no-execution constraint

### LIM-003 — Calibration uses one frame and a midpoint rule

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Each metric gets one tolerance from clean_patches using the midpoint between max target distance and min background distance; no cross-validation or uncertainty estimate is computed.
- **Observation:** All seven metrics used the midpoint method with calibration IoU 1.0; the overlap fallback in select_tolerance was unit-tested but did not occur in the experiment.
- **Interpretation:** Threshold uncertainty and calibration-set sensitivity remain unknown.
- **Source refs:** `experiments/color_distance_v1/algorithms.py`, `experiments/color_distance_v1/results/latest_report.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `Q-002`
- **Limitations:** Single calibration image; Midpoint assumes one tolerance works uniformly across the image

### LIM-004 — Runtime measurements are local and include Python/NumPy overhead

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Reported median/p95 timings measure full Python calls on 160x96 images including color conversion and metric computation.
- **Observation:** Latest run median range: RGB 0.632 ms to LCh 3.190 ms across 30 samples per algorithm; timing checks are disabled in regression.
- **Interpretation:** Timings are useful only for relative ordering within the same machine/runtime, not as portable SLAs.
- **Source refs:** `experiments/color_distance_v1/results/latest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `ADR-005`, `VAL-001`
- **Limitations:** No memory peak measurement; No compiled/vectorized alternative benchmark; Image size is small

### LIM-005 — Pixel mask metrics do not measure semantic object detection

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Color-distance experiment evaluates pixel masks and pixel AP only; it does not evaluate boxes, object identity, or temporal stability.
- **Observation:** The harness supports box_metrics and unit tests it, but the initial fixture has only target_mask annotations and no object boxes.
- **Interpretation:** Good color mask IoU does not guarantee good recognition or OCR performance.
- **Source refs:** `experiments/harness/metrics.py`, `experiments/fixtures/v1/manifest.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `Q-004`, `Q-006`
- **Limitations:** No box/object ground truth; No temporal sequences

### LIM-006 — Some upstream documentation and submodules were unavailable

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** docs.waspscripts.com was unreachable and WaspLib v2 wasplib-docs/cache-reader submodules were absent from the supplied archive.
- **Observation:** The architecture study documents the HTTPS retrieval failure and empty/missing submodules.
- **Interpretation:** Cache/CRC internals and rendered upstream documentation were not inspected; our research findings rely on in-repo source/comments.
- **Source refs:** `docs/research/upstream-architecture-study.md`, `WaspLib v2 .gitmodules`
- **Related:** `LIM-002`
- **Limitations:** Online docs could not be independently checked; Submodule-dependent behavior remains unknown

### LIM-007 — Experiments are intentionally isolated from live and frozen recognition paths

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The harness and color-distance experiment do not import capture/input/recognition production modules and do not modify the frozen v0.5 baseline.
- **Observation:** Experiment imports are limited to standard library, NumPy/OpenCV and experiments.harness/color modules; tests exercise only offline fixtures.
- **Interpretation:** Results cannot be directly interpreted as live capture or production-recognizer performance.
- **Source refs:** `AGENTS.md`, `experiments/harness/runner.py`, `experiments/color_distance_v1/algorithms.py`
- **Related:** `ADR-001`, `ADR-007`
- **Limitations:** No live-client validation; No production-contract integration in this phase

### LIM-008 — Offline harness fixtures are single-image and do not model episodes, text, relations or state transitions

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The current fixture manifest supports one image per fixture with mask/boxes/points/polygon annotations, and AlgorithmResult supports mask/score/boxes; there is no generic sequence, transcript, relation or state-transition benchmark schema.
- **Observation:** experiments/harness/fixtures.py validates per-image annotations; runner.py iterates fixtures and AlgorithmResult; config.py defines per-experiment algorithm/timing/regression fields; experiments/harness/README.md documents this image-oriented contract.
- **Interpretation:** ENV-001 needs a separate versioned ObservationEpisodeSet/episode runner extension rather than mutating fixture schema v1; existing color/image experiments must remain reproducible.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `experiments/harness/fixtures.py`, `experiments/harness/runner.py`, `experiments/harness/config.py`, `experiments/harness/README.md`
- **Related:** `ADR-008`, `LIM-001`, `Q-012`
- **Limitations:** Proposed episode schema is not yet implemented or validated on recorded episodes.

### LIM-009 — Current RuneLite bridge snapshot omits minimap/quest/world-graph/widget details

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The existing read-only bridge publishes player/NPC/player/ground-item/inventory/skills/menu/canvas/camera/events fields but not minimap geometry/zoom/compass/player-minimap point, varps/varbits/quest state, collision/scene graph data, or a generic widget text/tree snapshot.
- **Observation:** VisionStudioBridgePlugin.buildSnapshot() writes the listed fields only; docs/RUNELITE_BRIDGE_POC.md explicitly lists these coverage gaps; backend/app/runelite_bridge.py summary reflects the same subset.
- **Interpretation:** Minimap/quest/spatial verification requires either CV-derived observations, future optional read-only bridge fields behind contract tests, or recorded fixtures; no field should be added as an input channel.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `docs/RUNELITE_BRIDGE_POC.md`, `runelite-plugin/src/main/java/dev/visionstudio/bridge/VisionStudioBridgePlugin.java`, `backend/app/runelite_bridge.py`
- **Related:** `RF-010`, `Q-008`, `Q-010`
- **Limitations:** Describes only plugin version 0.1.0 against the cached RuneLite 1.13.10 environment.

### LIM-010 — Jagex Account authentication remains a manual operator step outside automated validation

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Automated validation covers artifact resolution, launcher classpath, plugin startup and bridge health, but not an actual credentialed Jagex login or character selection.
- **Observation:** Reflection probe resolved the official JagexAuth-Win-amd64.exe resource with the jar; updated launcher started the dev client and bridge /health returned ok with fresh LOGIN_SCREEN snapshot. No Add Jagex Account or login action was sent by the agent.
- **Interpretation:** Future automation must treat authentication as an explicit human intervention boundary unless a separately approved, policy-compliant flow is designed.
- **Source refs:** `docs/RUNELITE_AUTH_DEV_MODE.md`, `runelite-plugin/run_dev_client.ps1`
- **Related:** `RF-013`, `ADR-009`
- **Limitations:** The end-to-end Jagex login, character list and Play Now flow were not verified by the agent.; Account/session state is managed by RuneLite/Jagex and intentionally not inspected.

### QE5-LIM-001 — Entity projection bounds center is not a guaranteed clickable point; overlapping NPC/player and stairs cause move-instead-of-interact

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Quest Lens v2 bounds do not expose a validated clickable interaction point, so center clicks can hit floor/overlap and move the player instead of triggering Talk-to or Climb-up.
- **Observation:** Staircase [3157,3435,0] bounds center clicks repeatedly failed or moved player east/west; clicking Juliet/Romeo while overlapping their tile moved onto the NPC tile without opening dialogue; only after stepping adjacent and clicking fresh center did Talk-to open. Background posted right-click menus auto-close because the real cursor stays outside the menu.
- **Interpretation:** A typed clickable-point/reachability-adjacent targeting primitive and menu-safe interaction path are needed; until then helpers must validate NPC visibility/overlap and retry with fresh projection.
- **Source refs:** `experiments/quest_lens/romeo_juliet/qe005_latest.json`, `questlens/observation.py`
- **Experiment refs:** `qe-005-romeo-juliet-questlens-v2`
- **Related:** `QE5-VAL-002`, `QE5-LIM-002`
- **Limitations:** No rendered pixel/hull clickability verification exists in Quest Lens plugin (occlusion unknown).; Right-click menu behavior differs between focus and background posted input.

### QE5-LIM-002 — Bounded observation retries help but do not eliminate feed unavailable/transition lag; auto compaction and screenshot budget were exceeded

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Transient world observation unavailable still surfaced in helper loops, plane/inventory transitions lagged across snapshots, one automatic compaction occurred mid-quest, and 15 screenshot inspections exceeded the <15 target.
- **Observation:** ObservationError world observation unavailable occurred after world-map close and during the second staircase climb loop; later retries succeeded. Between staircase clicks, observed positions jumped [3157,3437,0]->[3165,3434,0]->[3158,3426,1]; cutscene inventory retained Cadava potion until cutscene exit. One automatic compaction message recorded at 21:42:22 (reason auto). Image inspections: 13 tool reads + 2 user attachments = 15.
- **Interpretation:** Retry bounds reduce failures but tool loops must catch ObservationError per step and wait for plane/inventory settle; auto compaction triggers need earlier context discipline or smaller phase resets; visual inspection budget needs stricter crop/state queries.
- **Source refs:** `experiments/quest_lens/romeo_juliet/qe005_latest.json`, `tutorial_island_data/quest_lens_romeo_juliet/evidence/telemetry_summary.json`, `opencvbot/tests/test_questlens_v2.py`
- **Experiment refs:** `qe-005-romeo-juliet-questlens-v2`
- **Related:** `QE5-VAL-001`, `QE5-LIM-001`
- **Limitations:** Some transition lag may be external client input or server tick timing, not only feed latency.; Auto compaction counts from OpenCode DB assistant/session messages, not per-request token usage.

### QH-LIM-001 — Cook's Assistant QH-001 benchmark uses synthetic/curated semantic observations rather than pixel CV, OCR or live client captures

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The QH benchmark validates parsing/validation of structured observation payloads and semantic dialogue text; it does not validate visual perception, live RuneLite bridge completeness or autonomous client interaction.
- **Observation:** The 11 episodes/39 observations are deterministically generated JSON payloads in experiments/cooks_assistant_quest_v1/fixtures with provenance synthetic_recorded_demonstration; no private screenshots, live snapshots, CV detector outputs or general OCR were captured or evaluated.
- **Interpretation:** Results are regression evidence for harness contracts and reasoning semantics; they are not evidence of live-game perception accuracy or end-to-end quest automation.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/cooks_assistant_quest_v1/README.md`, `experiments/cooks_assistant_quest_v1/fixtures/manifest.json`
- **Related:** `QH-ALG-003`, `QH-Q-001`, `QH-VAL-001`
- **Limitations:** Requires recorded redacted real observations and calibrated providers before claiming environmental/live validation.

### QH-LIM-002 — QH-001 covers one clean-room Cook's Assistant objective and does not implement actuation or general quest completeness

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** The initial QH benchmark models one quest with nine steps and eight domain capabilities; it does not implement a general quest corpus, nested subquests, combat/shop/ladder mutations, exact copyrighted dialogue text or any input/click layer.
- **Observation:** The fixture set contains one objective guide (cooks_assistant_cleanroom_v1), 11 episodes covering archive-friendly variants, and zero input/capture/network imports verified by backend/tests/test_quest_harness.py.
- **Interpretation:** Cook's Assistant is a reference benchmark for reusable contracts, not a claim of broad quest coverage; additional guides need only JSON objective data plus tests.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/cooks_assistant_quest_v1/fixtures/quest_guide.json`, `opencvbot/tests/test_quest_harness.py`
- **Related:** `QH-LIM-001`, `QH-Q-001`, `QH-ALG-002`
- **Limitations:** Other quest patterns such as subquests, random events, combat verification and Grand Exchange/bank state are not benchmarked yet.

### QH2-LIM-001 — QH-002 end-to-end Cook's Assistant visual progression is blocked on a missing annotated real dataset; exact capture plan required

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** No real recorded Cook's Assistant frames with independently annotated inventory, dialogue text/options, entities, spatial state and quest progression exist in the repository; quest progression accuracy, including interrupted/ambiguous/partial states, is unavailable and milestone_complete is false.
- **Observation:** capture plan experiments/quest_grounding/annotations/cooks_assistant_capture_plan.json specifies minimum 22 unique real frames across 2 episodes (full-flow >=14, interrupted/ambiguous/partial >=8) covering dialogue modals/options, ingredient inventory identities/quantities, Cook/cow/field/windmill entities, quest journal states, negative/closed-panel/ambiguous frames, redaction and independent annotations.
- **Interpretation:** Next work is manual/recorded capture and annotation by the operator; then the existing grounding adapter and QH-001 replay can be extended with dialogue OCR/choice extraction and real quest progression measurement without architecture rework.
- **Source refs:** `experiments/quest_grounding/annotations/cooks_assistant_capture_plan.json`, `experiments/quest_grounding/results/latest.json`, `docs/research/qh-002-grounding-audit.md`
- **Related:** `QH2-RF-001`, `QH2-VAL-003`, `QH2-Q-001`
- **Limitations:** Without captures, only sub-domain grounding on unrelated real frames is measured; no claim is made about Cook's Assistant accuracy, world position truth or item identity.

### TI-LIM-001 — Real Gielinor Guide stage perception is unmeasured and blocked on annotated real dialogue frames

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** TI-001 cannot claim measured real-world perception or completion accuracy for the four Gielinor Guide steps until annotated real frames are captured and evaluated.
- **Observation:** The TI-001 aggregate reports real_guide_stage_perception_measured=false; the capture plan status is required_missing_real_guide_frames with minimum_frames 6 and blocking_reason recording the missing annotated welcome/experience/settings dialogue frames. Only the post-guide SuperHehe Moving on frame exists in the tracked TI dataset.
- **Interpretation:** Next work is operator-captured read-only real frames with independent annotations per the capture plan, followed by rerunning the real pixel observation benchmark; do not substitute reasoning simulation for this evidence.
- **Source refs:** `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`, `experiments/tutorial_island/benchmark/latest.json`, `experiments/tutorial_island/benchmark/report.md`
- **Experiment refs:** `ti-001-runescape-guide-benchmark-v1`
- **Related:** `TI-VAL-002`, `TI-Q-001`
- **Limitations:** The required Gielinor Guide dialogue frames are not present locally; no fabricated or synthetic frames were substituted.; Dialogue OCR/option extraction capability gap also blocks full real dialogue semantics.

### TI2-LIM-001 — Real Gielinor Guide stage perception and dialogue OCR remain blocked by missing manually operated frames and fixed-font coverage

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** TI-002 cannot claim measured Gielinor Guide stage perception, topic matching or subsequent tutorial progression until real manually operated guide frames and valid dialogue/entity evidence exist.
- **Observation:** SuperHehe was observed at the RuneLite play_now login screen (logged_in=false) with no guide dialogue frames available; the real guide capture plan still requires missing welcome/experience/settings frames. On superhehe_001, ChatOcr abstains for fixed-classic serif font, entities remain unknown (goblin-only provider), dialogue topics remain unknown, and completion remains false despite world known=true.
- **Interpretation:** Next blocked step requires operator gameplay or an authorized manual capture session with the new read-only capture CLI; do not substitute login frames, chatbox fixtures or simulation for guide evidence.
- **Source refs:** `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`, `experiments/tutorial_island/benchmark/ti002_latest.json`, `docs/research/ti-002-quest-helper-integration.md`
- **Experiment refs:** `ti-002-tutorial-island-evaluation-v1`
- **Related:** `TI2-VAL-001`, `TI2-VAL-002`, `TI2-Q-001`
- **Limitations:** No automated gameplay/login input was used; SuperHehe login state cannot be changed by the agent under authorized read-only scope.; No Gielinor Guide entity/object class detector exists in the current player/entity grounding providers.

### TI3-LIM-001 — Real Gielinor Guide frames, live authentication validation and fixed-font dialogue OCR remain blocked/manual

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** TI-003 cannot claim real Gielinor Guide interpretation or live authenticated transition behavior until a human operates the account manually and real guide frames/updated captures are available.
- **Observation:** SuperHehe remains at the Play Now login screen; no live login/gameplay clicks were performed by the agent and real guide frames are still missing from the capture plan. The fixed-classic Tutorial Island dialogue serif OCR abstains, entity/dialogue evidence for the guide remains unknown and completion remains false. Frozen auth tests cover offline simulation and read-only probes, not live Jagex authentication or RuneLite UI changes.
- **Interpretation:** Ask the operator to perform manual authentication/gameplay and use the explicit TI capture/check-session CLI or GUI; keep synthetic simulation evidence clearly separate from live perception.
- **Source refs:** `docs/research/ti-003-shared-session.md`, `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`, `experiments/tutorial_island/benchmark/ti003_latest.json`
- **Experiment refs:** `ti-003-shared-session-infrastructure-v1`
- **Related:** `TI3-VAL-001`, `TI3-Q-001`, `TI2-LIM-001`
- **Limitations:** Manual user interaction is genuinely required to log in/play; no automation of credentials or gameplay was added.; RuneLite UI/font changes could require updated login regions or OCR calibration.

### TI4-LIM-001 — Real guide-stage perception and positive dialogue-modal recall remain unmeasured; manual SuperHehe gameplay is the immediate blocker

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** TI-004 demonstrates improved chat-topic safety and simulated action safety, but does not establish real Gielinor Guide perception, positive modal recognition, fixed-font dialogue OCR, or live execution.
- **Observation:** SuperHehe remains logged out (earlier at Play Now; final check off-screen/disconnected); the capture plan requires real guide welcome/experience/settings/options/exit/negative frames. No positive real NPC dialogue-modal frames exist, and fixed-classic Tutorial Island serif dialogue OCR abstains OOD. TI-004 execution evidence is simulation-only with no live game control.
- **Interpretation:** Next meaningful step requires human-operated login and gameplay to Gielinor Guide; capture with --capture-window then annotate independently before training/evaluating fixed-font dialogue perception and progressing the real curriculum.
- **Source refs:** `docs/research/ti-004-continuous-curriculum.md`, `experiments/tutorial_island/benchmark/ti004_latest.json`, `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`
- **Experiment refs:** `ti-004-continuous-curriculum-evaluation-v1`
- **Related:** `TI4-RF-001`, `TI4-VAL-001`, `TI4-VAL-002`
- **Limitations:** Requires user interaction/permissions for Jagex authentication and gameplay; the agent must not automate credentials or gameplay.; Fixed-font OCR and positive modal detection need new annotated real frames.

### TI5-LIM-001 — Real Gielinor Guide dialogue stages and independently verified guide objective completion remain blocked; fixed-classic OCR abstains and no Guide entity detector exists

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** TI-005 demonstrates real perception/precondition improvement on post-guide exit frames but does not establish Gielinor Guide dialogue perception, fixed-font OCR, or completed objective progression.
- **Observation:** SuperHehe is already past the Gielinor Guide dialogues at the post-guide Moving on stage; real guide_discovery/welcome/experience/settings frames available=0. Fixed-classic dialogue OCR abstained on both live frames (text available 0.0) and manual annotations were not substituted as automatic perception. The frozen goblin-only entity provider returned low-confidence OOD detections with no Gielinor Guide entity. Real objective completion verified=false.
- **Interpretation:** Next meaningful real evidence requires a fresh user-operated Tutorial Island character/session at the Gielinor Guide welcome/experience/settings dialogue (or separately captured annotated frames), followed by dedicated fixed-font OCR and Guide entity detection evaluation; explicitly report blocked rather than substituting synthetic observations.
- **Source refs:** `docs/research/ti-005-real-session-evidence.md`, `experiments/tutorial_island/benchmark/ti005_latest.json`, `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`
- **Experiment refs:** `ti-005-real-tutorial-island-evidence-v1`
- **Related:** `TI5-RF-001`, `TI5-VAL-002`, `TI4-LIM-001`
- **Limitations:** Requires user interaction/permissions for login and gameplay; agent never automates credentials or live gameplay.; Post-guide frames cannot reconstruct unseen guide dialogue topics.

### XC-LIM-001 — Live end-to-end login/logout transitions and equivalent dual-implementation environments were not fully available

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Live evidence originally covered Play Now and legacy login choice; follow-up closed adapted login/logout flows (disconnected/lobby/play_now/in_game/logout_panel/play_now) on one stretched fixed-layout dev client, while original-handler parity and other states/resolutions remain limited.
- **Observation:** Only normal client PID 42976 at Jagex-authenticated Play Now and dev client PID 33620 at legacy login choice were observed; Target Lens JSON was absent on the dev client; the normal client did not expose the bridge. No hover/click/gameplay input was sent by the agent during cross-codebase validation. Other state transitions were validated only with synthetic unit tests from the earlier login handler work.
- **Interpretation:** Acceptance evidence is sufficient for classification/geometry correctness on available real observations and for non-regression, but not for claiming full live end-to-end transition coverage or structured-vs-visual parity across all auth states.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `experiments/crosscode_login_validation_v1/results/latest.json`, `experiments/crosscode_environment_observations_v1/results/latest.json`, `../opencvbot/tests/test_login.py`
- **Experiment refs:** `crosscode-login-handler-v1`, `crosscode-environment-observations-v1`
- **Related:** `XC-VAL-001`, `XC-VAL-002`, `XC-Q-002`
- **Limitations:** Human operator participation is required for account authentication and live screen transitions; no credentials or session stores were inspected.

## Architectural decisions

### ADR-001 — Keep offline research under experiments/ and import-isolated from production/input code

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** All Phase 2 harness, fixtures, experiment code and knowledge data live under experiments/; experiment modules must not import backend live capture/input/recognition modules.
- **Observation:** Implemented by package layout and tested offline runner; no production files were modified for the experiment.
- **Interpretation:** This preserves isolation and makes accidental live integration harder.
- **Source refs:** `experiments/harness/runner.py`, `backend/tests/test_experiment_harness.py`, `AGENTS.md`
- **Related:** `RF-003`, `LIM-007`
- **Limitations:** Import isolation is enforced by review/tests, not a runtime sandbox.

### ADR-002 — Represent experiments with JSON config/results and generated Markdown reports

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** Experiment definitions use schema-versioned JSON configs; runs emit machine-readable JSON results and derived Markdown reports.
- **Observation:** Implemented in experiments/harness/config.py, runner.py and report.py; color-distance-v1 produced config.json, latest.json, baseline.json and latest_report.md.
- **Interpretation:** JSON is diffable, dependency-free with the standard library, and easy to consume from future tooling; Markdown provides human review.
- **Source refs:** `experiments/harness/config.py`, `experiments/harness/report.py`, `experiments/color_distance_v1/config.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `ADR-003`, `ADR-005`
- **Limitations:** No database/query layer yet; interpretation must be maintained separately in knowledge registry.

### ADR-003 — Version fixtures with SHA-256 manifests and deterministic generators

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** Each fixture has an id, version, dimensions, image SHA-256, annotation SHA-256 and optional metadata; fixture sets have set_id and version and are verified whenever loaded.
- **Observation:** experiments/fixtures/v1/manifest.json and generate_synthetic_color_v1.py implement this; load_fixture_set rejects tampered files in tests.
- **Interpretation:** Hashes make silent fixture drift detectable and support reproducibility/regression claims.
- **Source refs:** `experiments/harness/fixtures.py`, `experiments/fixtures/v1/manifest.json`, `experiments/fixtures/generate_synthetic_color_v1.py`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-006`
- **Limitations:** Manifest does not store Git commit of generator code; result records current repo commit.

### ADR-004 — Use a typed knowledge registry with observation/interpretation separation and experiment links

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** The knowledge registry stores fixed entry types, explicit evidence_kind, status, separate observation/interpretation fields, source and experiment references, and limitations. Validated findings must link to persisted experiments.
- **Observation:** experiments/knowledge/knowledge.json and experiments/harness/knowledge.py implement and test these constraints; the validator rejects missing/unknown experiment refs.
- **Interpretation:** Negative results and hypotheses can be retained without being confused with validated observations.
- **Source refs:** `experiments/knowledge/knowledge.json`, `experiments/harness/knowledge.py`, `backend/tests/test_experiment_harness.py`
- **Related:** `RF-006`
- **Limitations:** Free-text entries still require human review for scientific quality.

### ADR-005 — Compare deterministic metrics strictly; keep latency checks optional

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** Baseline regression fails when configured mask/AP metrics drop beyond min_delta; latency comparison is opt-in because wall-clock results depend on environment/load.
- **Observation:** compare_to_baseline returns passed for color-distance-v1 rerun; latency check is disabled in config while median/p95 are still stored.
- **Interpretation:** This avoids CI flakiness from runtime noise while preserving timing measurements for human comparison.
- **Source refs:** `experiments/harness/runner.py`, `experiments/color_distance_v1/config.json`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-006`, `LIM-004`
- **Limitations:** No statistical tolerance for floating-point rounding beyond 1e-9; no cross-machine timing normalization.

### ADR-006 — Use only existing pinned dependencies for Phase 2

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** The harness uses Python standard library plus already pinned OpenCV and NumPy; no dependency or lockfile changes were introduced.
- **Observation:** No pyproject/uv.lock edits were made; JSON, argparse, SHA-256, dataclasses and NumPy/CV2 cover the harness needs.
- **Interpretation:** This minimizes supply-chain/license/maintenance risk for research infrastructure.
- **Source refs:** `pyproject.toml`, `experiments/harness/runner.py`
- **Related:** `LIM-004`
- **Limitations:** No schema library; validation is hand-written.

### ADR-007 — Use clean-room math and attribute upstream ideas without copying code

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** Color-distance formulas were independently implemented in NumPy from the documented mathematical definitions; no upstream scripts were executed and no upstream code/assets were copied.
- **Observation:** experiments/color_distance_v1/color_math.py and knowledge source references point back to docs/research/upstream-architecture-study.md and Simba paths.
- **Interpretation:** This respects GPLv3 upstream licensing and supports an offline-only research posture.
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `docs/research/upstream-architecture-study.md`, `AGENTS.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `LIM-002`, `LIM-007`
- **Limitations:** Clean-room implementations can diverge from upstream details; formal license review is still needed before reusing any upstream code.

### ADR-008 — Use a layered provider-independent environment abstraction with actuation outside ENV-001

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** Propose a provider-independent Environment Understanding architecture separating Observation, Semantic State, Knowledge, Reasoning/Planning and Verification, reusing the existing StateProvider seam and offline harness while keeping all input/actuation outside ENV-001.
- **Observation:** Repository modules expose raw frames/detections/snapshots, an image-centric fixture runner and a flat bridge summary; upstream projects confirm the value of layout/region abstractions, cache-derived catalogs/graphs, declarative conditions and read-only capability flags but none provides the full contract.
- **Interpretation:** Five-layer contracts with evidence/provenance/freshness per fact, fail-closed verification and versioned knowledge packs allow offline benchmarks and eventual read-only diagnostics without coupling reasoning to a client/provider or enabling live control.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `docs/RUNELITE_BRIDGE_POC.md`, `experiments/harness/README.md`, `experiments/knowledge/README.md`, `backend/app/runelite_bridge.py`
- **Related:** `RF-007`, `RF-008`, `RF-009`, `RF-010`, `ADR-001`, `ADR-004`, `ADR-007`
- **Limitations:** Architecture report only; contracts/harness extension/benchmarks are proposals and not yet implemented or validated.; Provider capability coverage and licensing choices remain open decisions before implementation.

### ADR-009 — Supply official jagexauth runtime artifact in the direct developer-mode launcher; keep authentication manual and read-only

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** run_dev_client.ps1 downloads/caches the official net.runelite:jagexauth:0.3 jar from repo.runelite.net, verifies its SHA-256, and adds it to the direct developer-mode client classpath so the Jagex Accounts sidebar panel works without requiring the full IDE workflow; the human operator completes authentication manually and the bridge remains read-only.
- **Observation:** The script caches outputs/runelite-dev-deps/jagexauth-0.3.jar with SHA-256 36048b7c23726906bd2cba4318ab56a4d9d330a7392ce5fd63910379d941ad18, supports -JagexAuthJar and -NoJagexAuth, and keeps -ea --developer-mode while omitting -Drunelite.launcher.version.
- **Interpretation:** Reusing RuneLite's own runtime artifact preserves the official auth flow and security controls while removing an avoidable packaging mismatch in the cached launcher distribution.
- **Source refs:** `runelite-plugin/run_dev_client.ps1`, `runelite-plugin/README.md`, `docs/RUNELITE_AUTH_DEV_MODE.md`
- **Related:** `RF-013`, `LIM-010`
- **Limitations:** First launch requires network access if the Git-ignored jar cache is absent; -JagexAuthJar can supply a local copy.; The harness does not automate credential entry, read session files, or alter account security controls.

### QE5-ADR-001 — Keep QE-005 engineering changes scoped to validated v2 commit 6bc8ec1 plus experiment-local helper; defer EXE rebuild and architectural expansion

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Quest Lens v2 implementation was committed separately as 6bc8ec1; subsequent QE-005 artifacts are experiment-local evidence/registry/ledger only, and the helper qrtool.py remains ignored under tutorial_island_data rather than core bot code.
- **Observation:** Commit 6bc8ec1 touched 14 files (+1321/-151) covering questlens observation/planning/tools/outcomes/diagnostics, webwalk planner, plugin group-193/interface/write retries and regression tests. Preflight validation: Ruff clean, 148 focused tests, 372 passed/1 skipped full suite, Java stub and real API build passed, jar installed 17241 bytes. During execution no core source changes were made; only qrtool.py helper patches (background input, sprite continue, local stepping) were used.
- **Interpretation:** The evaluation demonstrated no need for another quest-specific framework; next work should address demonstrated click-point/navigation/observation gaps narrowly and only after direct evidence.
- **Source refs:** `experiments/quest_lens/romeo_juliet/qe005_latest.json`, `tutorial_island_data/quest_lens_romeo_juliet/evidence/source_changes/commit_stat.txt`
- **Experiment refs:** `qe-005-romeo-juliet-questlens-v2`
- **Related:** `QE5-VAL-001`, `QE5-VAL-003`
- **Limitations:** Helper behavior changes are not part of core tests; qrtool.py is experiment-local and ignored.; Windows EXE was intentionally not rebuilt per task instruction.

### QH-ADR-001 — Implement QH-001 as an isolated clean-room experiments.quest_harness package with GPLv3 boundary and no live control

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** QH-001 lives under isolated pure-Python experiments/quest_harness with declarative Cook's Assistant fixtures under experiments/cooks_assistant_quest_v1, standard-library-only dependencies, no capture/input/network/client imports, no code/assets copied from GPLv3 WaspQuests, and no changes to frozen v0.5 artifacts.
- **Interpretation:** This preserves the offline research boundary, avoids new dependency and licensing entanglement, keeps automated live-game control outside scope, and produces result JSON compatible with the existing knowledge registry and experiment ledger.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `experiments/quest_harness/README.md`, `experiments/cooks_assistant_quest_v1/README.md`, `WaspQuests 1fe525854636e7dfabaa5cd462aea60e0b22b8c9 LICENSE (GPL-3.0)`
- **Related:** `QH-RF-005`, `QH-LIM-001`, `ADR-008`
- **Limitations:** If upstream WaspQuests code/assets were ever reused, GPLv3 obligations and repository licensing would need an explicit decision; this implementation avoids that by clean-room design.; The repository POC checkout itself has no root LICENSE file observed in this pass; QH fixtures assert project-owned clean-room provenance only.

### QH2-ADR-001 — Grounded pixel observations map only substantiated semantic blocks into QH-001 and fail closed on partial/abstained/unknown blocks

- **Evidence kind:** `interpretation` | **Status:** `supported`
- **Statement:** The QH-002 adapter emits hash-verified QH-001 observation envelopes from pixel observations only; closed inventory panels, abstained dialogue, partial-coverage entity detectors and world-unverified spatial state are omitted so QH-001 marks them unknown rather than inferring absence.
- **Observation:** Implemented in experiments/quest_grounding/adapter.py; adapter smoke on woodcutting_scene produced inventory known with unknown_slots [0,3,4,7] and dialogue/entities/spatial/world unknown; heldout_01 with closed panel produced all blocks unknown; tampered payload rejected with payload_integrity_mismatch.
- **Interpretation:** Preserves QH-001 fail-closed contracts and separates provider coverage from semantic truth; prevents goblin-only or panel-closed frames from fabricating absent-item/absent-quest facts.
- **Source refs:** `experiments/quest_grounding/adapter.py`, `experiments/quest_grounding/contracts.py`, `experiments/quest_grounding/results/latest.json`
- **Experiment refs:** `quest-grounding-benchmark-v1`
- **Related:** `QH2-RF-001`, `QH-ADR-001`, `QH-Q-002`
- **Limitations:** No real Cook's Assistant episode has yet exercised the full adapter-to-QuestSession replay path.

### TI-ADR-001 — Standalone Tutorial Island Agent Lab isolates TI datasets/data and keeps reference guidance outside independent completion checks

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** A standalone read-only application can reuse QH-001/QH-002 and OpenCV primitives while preserving existing OpenCVBot/Cook's Assistant artifacts and keeping optional reference guidance informational only.
- **Observation:** tutorialisland/ owns the Tkinter UI, observation wrapper, reasoning modes, benchmark and entry point; experiments/tutorial_island/ holds the manifest-hashed curriculum, reference, authorized simulation, real SuperHehe capture annotation and capture plan. User data uses TUTORIAL_ISLAND_DATA, frozen %LOCALAPPDATA%\Tutorial Island Agent Lab\data, or source tutorial_island_data/. QH-002 pixel observations are adapted into QH-001 observations, and reference guidance is never passed as a completion predicate input.
- **Interpretation:** Keep the app independent of live game control and avoid new runtime dependencies; continue treating missing/abstained perception as unknown rather than negative evidence.
- **Source refs:** `tutorialisland/README.md`, `tutorialisland/paths.py`, `tutorialisland/reasoning.py`, `tutorialisland/tutorialisland.spec`, `experiments/tutorial_island/manifest.json`
- **Related:** `TI-RF-001`, `TI-VAL-001`, `TI-VAL-002`, `TI-LIM-001`
- **Limitations:** The standalone exe does not bundle the archived POC detector, so the frozen entity observer degrades to an explicitly unavailable block in the frozen build.; Live capture remains a read-only human-operated RuneLite window workflow; no automated gameplay input was implemented.

### TI2-ADR-001 — TI-002 adds pixel world-state, dialogue panel geometry, optional OCR seam and capture CLI while freezing TI-001 benchmark regression

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Reusable perception and capture improvements can be added without invalidating TI-001 regression baselines or allowing unvalidated OCR/reference guidance to claim completion.
- **Observation:** experiments/quest_grounding/world.py maps explicit login visual states into QH-001 world payload with abstention; DialogueObserver reports panel_rect and accepts an optional OCR provider; opencvbot/chat_ocr.py loads a bundled real-chatbox atlas calibrated from hash-verified real frames; tutorialisland/capture.py and CLI capture-window record read-only frames into the independent data workspace. tutorialisland/benchmark.py keeps include_world=False for the frozen TI-001 real-capture metric while tutorialisland/ti002.py evaluates before/after on the same real dataset.
- **Interpretation:** Keep TI-001 benchmark artifacts frozen and evaluate improvements in a separate TI-002 report; make new perception fail-closed and explicit about domain coverage.
- **Source refs:** `docs/research/ti-002-quest-helper-integration.md`, `tutorialisland/ti002.py`, `experiments/quest_grounding/world.py`, `opencvbot/chat_ocr.py`, `tutorialisland/capture.py`
- **Related:** `TI2-RF-001`, `TI2-VAL-001`, `TI2-VAL-002`, `TI2-LIM-001`
- **Limitations:** Frozen bundle must include new OCR/chat assets; spec was updated accordingly.; World/OCR evaluation covers real SuperHehe frames and real chatbox fixtures, not missing Gielinor Guide dialogue frames.

### TI3-ADR-001 — TI-003 centralizes shared session-state/client geometry in opencvbot.session and adds explicit user-initiated login with independent TI settings and redaction

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** A shared session module plus explicit user confirmation gives TI reliable session detection and user-controlled authentication support without duplicate implementations or coupling to OpenCVBot settings/data or credentials.
- **Observation:** Added opencvbot/session.py with SessionState, detect_session_state/classify_session_state, resolve_effective_state, shared auth screen functions/click points, canvas geometry/canvas view, GameClient/list/select, optional TargetFeed factory and login identity redaction. LoginHandler and WorldObserver/Capture/TI GUI delegate to it; TI GUI exposes Check session/Log in to game with confirmation and background-input checkbox, persists client_pid/client_title/login_background only in TUTORIAL_ISLAND_DATA/settings.json, and redacts Play Now character strip on login captures.
- **Interpretation:** Retain this boundary: shared session code stays UI-free except explicit actions invoked by each app's controller; login credentials remain external/manual and TI completion never depends on login automation.
- **Source refs:** `docs/research/ti-003-shared-session.md`, `opencvbot/session.py`, `tutorialisland/gui.py`, `tutorialisland/capture.py`, `opencvbot/login.py`, `experiments/quest_grounding/world.py`
- **Related:** `TI3-RF-001`, `TI3-VAL-001`, `TI3-LIM-001`
- **Limitations:** Login automation remains user-initiated; live clicking was verified only through authorized simulation and frozen packaging checks, not by clicking the live account screen.; Redaction covers the observed Play Now character strip fraction; new UI layouts would need updated coverage.

### TI4-ADR-001 — TI-004 keeps execution plans abstract/offline, unifies panel geometry in opencvbot.chat and treats normal chat as non-active dialogue

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Reusable perception/planning improvements should remain fail-closed and decoupled from live input; shared geometry belongs in the common chat module while action intents stay offline until real evidence justifies live execution work.
- **Observation:** Moved panel rectangle detection into opencvbot.chat.detect_chat_panel_rect and delegated QH-002 DialogueObserver and ChatOcr wrappers to it. Added tutorialisland/execution.py with ActionIntent/plan_next_action emitting observe/interact_npc/continue_dialogue/select_option/stop intents only (live_control_allowed false). DialogueObserver now sets is_dialogue_modal=False when explicit chat tabs/scrollbar chrome is detected and leaves unknown modal status None otherwise.
- **Interpretation:** Continue using abstract execution simulation to validate decision/action safety, and avoid duplicating UI geometry or adding speculative live-control layers.
- **Source refs:** `opencvbot/chat.py`, `opencvbot/chat_ocr.py`, `tutorialisland/execution.py`, `experiments/quest_grounding/dialogue.py`, `docs/research/ti-004-continuous-curriculum.md`
- **Related:** `TI4-VAL-001`, `TI4-VAL-002`, `TI4-LIM-001`
- **Limitations:** No positive modal dataset exists to calibrate broader modal detection.; Abstract action intents are not wired to live mouse/keyboard input by design.

### TI5-ADR-001 — Shared session in-game fallback uses global warm-palette palette fraction after explicit auth-region checks

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** Extend the shared session detector with a general pixel palette feature rather than per-frame hashes or screenshot-specific branches; keep the feature in session.py so login handler, WorldObserver and TI reuse it.
- **Observation:** screen_features now reports warm_fraction over the canvas; _auth_state_from_features checks logout_panel, lobby, play_now/disconnected, legacy yellow in_game and login_choice first, then in_game when logout red<0.20, warm_fraction>=0.35 and mean_brightness>=40. TI-005 evaluation reproduces pre-fix behavior by zeroing warm_fraction in legacy feature copy and validates on real frames including one post-fix held-out live frame.
- **Interpretation:** Any future detection change should keep explicit auth-state precedence and add a new real held-out frame for measurement rather than tuning only on existing fixtures.
- **Source refs:** `opencvbot/session.py`, `tutorialisland/ti005.py`, `docs/research/ti-005-real-session-evidence.md`
- **Experiment refs:** `ti-005-real-tutorial-island-evidence-v1`
- **Related:** `TI5-VAL-001`
- **Limitations:** Feature assumes in-game OSRS world palette; extreme full-screen overlays or unusual UI skins are not covered by current real frames.

### XC-ADR-001 — Resolve auth canvas geometry from runtime feed/AWT child with heuristic fallback, and model legacy login choice explicitly

- **Evidence kind:** `interpretation` | **Status:** `recorded`
- **Statement:** The adapted handler resolves click/canvas geometry from a fresh compatible feed canvas, then the real AWT game-canvas child via win32.find_game_canvas, then client rect plus heuristic fallback; it adds a login_choice state so the legacy New User/Existing User screen raises a clear manual-auth LoginError instead of being treated as connecting.
- **Observation:** Implementation in opencvbot/login.py and regression tests: real fixture tests classify both screens, geometry-preference test mocks AWT canvas 6,31,901x578 and asserts click (456,333); full suite 156 passed and Ruff clean.
- **Interpretation:** Runtime geometry is authoritative for click coordinate contracts while the heuristic remains an offline fallback; explicit unsupported-state failure prevents silently clicking a non-existent Play Now button during legacy authentication.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../opencvbot/login.py`, `../opencvbot/tests/test_login.py`, `../opencvbot/tests/fixtures/login_observations.json`
- **Experiment refs:** `crosscode-login-handler-v1`
- **Related:** `XC-VAL-001`, `XC-FAIL-001`
- **Limitations:** Feed geometry is accepted without verifying it belongs to the specific hwnd when multiple clients are open; this is harmless when only one feed writer exists but should be guarded if multi-feed support is added.; Visual regions still use client-frame height including window chrome; two live sizes passed but more scales should be fixture-tested.

## Outstanding research questions

### Q-001 — Does the LAB advantage hold on real offline captures and multiple colors?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Do LAB's aggregate IoU and brightness-shift advantages persist across existing non-private offline screenshots, multiple target colors, scales and real client rendering?
- **Interpretation:** The synthetic fixture set should be followed by a curated offline real-image fixture set with masks and provenance.
- **Source refs:** `experiments/color_distance_v1/README.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-001`, `LIM-001`
- **Limitations:** Requires careful provenance/redaction and leaving held-out captures untouched.

### Q-002 — Can adaptive calibration recover brightness-shift failures?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Do illumination normalization, per-image robust statistics, local adaptive thresholds, or chromaticity-only metrics restore fixed-threshold mask quality under global and spatial lighting shifts?
- **Interpretation:** This is the highest-value immediate follow-up suggested by FAIL-001/FAIL-003 and the AP vs mask IoU divergence.
- **Source refs:** `experiments/color_distance_v1/README.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `FAIL-001`, `FAIL-003`, `VAL-002`
- **Limitations:** Must stay offline and not tune on held-out captures.

### Q-003 — Should the workbench expose weighted distance metrics beside HSV bounds?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Which normalized distance metric and channel multipliers should be offered as offline workbench diagnostics without changing the frozen recognizer?
- **Interpretation:** LAB is promising for accuracy, RGB for speed and DeltaE for close hue decoys; human-facing tooling needs clearer defaults and unit conversion.
- **Source refs:** `experiments/color_distance_v1/README.md`, `docs/WORKBENCH.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `VAL-001`, `VAL-004`, `Q-001`
- **Limitations:** Adding production UI/API would require backend/frontend tests and contract docs.

### Q-004 — How do morphology, clustering and shape filters interact with color metrics?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Can the Phase 2 harness measure incremental IoU/precision/recall gains from grow/erode, color-cluster co-occurrence, radius clustering, minimum-area-rect side filters and zoom normalization?
- **Interpretation:** This maps directly to the ColorFinder architecture finding and our existing HSV contour workbench.
- **Source refs:** `docs/research/upstream-architecture-study.md`
- **Related:** `RF-005`, `Q-003`
- **Limitations:** Needs additional fixture annotations/geometry and stage-by-stage ablation configuration.

### Q-005 — How can upstream mathematical parity be checked without executing upstream scripts?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Can a table of static documented examples and hand-computed expected distances validate formula transcription sufficiently while respecting the no-execution constraint?
- **Interpretation:** Future tests could add golden values derived from upstream documentation/math and explicitly record their provenance; they must not claim binary runtime parity.
- **Source refs:** `experiments/color_distance_v1/color_math.py`, `docs/research/upstream-architecture-study.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `LIM-002`
- **Limitations:** Without executing upstream, only mathematical/independent-reference parity is possible.

### Q-006 — Which next offline CV experiment gives the highest information gain?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Should the next experiment stress adaptive/lighting-robust color masks, or move to masked template matching/cache parity using the same harness?
- **Interpretation:** Priority recommendation: adaptive illumination/threshold test first because the brightness failure is the clearest measured gap; then template-matching cache parity to exercise the box/score and timing paths.
- **Source refs:** `experiments/color_distance_v1/README.md`, `docs/research/upstream-architecture-study.md`
- **Experiment refs:** `color-distance-v1`
- **Related:** `Q-002`, `FAIL-001`, `VAL-002`
- **Limitations:** Priority is an interpretation based on one experiment.

### Q-007 — How robust is CV inventory classification across layouts, stack/fade states and lighting?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Can a provider-independent inventory observer classify occupancy, item identity and quantities reliably across fixed/resizable/modern layouts, stack digits, hover/fade/DnD states and lighting/compression changes, and where is hybrid/provider-backed state required?
- **Interpretation:** Design ENV-B1 with deterministic synthetic slot grids and layout profiles first, then curated redacted captures; compare color/template matching, hash+masked ZNCC and provider dropdown separately.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `WaspLib v2 main/interfaces/slotinterface.simba`, `SRL-T main/interfaces/gametabs/inventory.simba`, `Quest Helper 4.19.0 requirements/item/ItemRequirement.java`
- **Related:** `RF-007`, `LIM-008`, `ADR-008`
- **Limitations:** Benchmark not yet implemented; no inventory-specific local dataset exists yet.

### Q-008 — How much does provider/CV cross-validation improve NPC and world-state reliability?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** What agreement, failure-detection and confidence gains come from cross-checking RuneLite bridge state (player/NPC/canvas/camera/events) against frame-based CV observations, including minimap/compass/position checks?
- **Interpretation:** Use recorded redacted episodes with both frames and bridge snapshots/events; measure conflict detection, stale-state detection and agreement stratified by CV baseline limitations.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `docs/RUNELITE_BRIDGE_POC.md`, `backend/app/runelite_bridge.py`, `docs/recognition_v0.5.md`
- **Related:** `RF-010`, `LIM-009`, `Q-010`
- **Limitations:** Requires recorded paired observations and careful clock/sequence alignment; bridge fields are incomplete.

### Q-009 — What OCR/parser architecture is needed for dialogue comprehension beyond the limited UpText atlas?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** How accurately can clean-room OCR and parsing extract dialogue speakers, lines, options, intents and state transitions across fonts/backgrounds/wrapping/compression, and what confidence/abstention thresholds are required?
- **Interpretation:** Design ENV-B3 with synthetic text/option panels and redacted dialogue episodes; evaluate transcription and semantic extraction separately; do not select/click options.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `docs/recognition_v0.5.md`, `WaspLib v2 main/interfaces/chat/chatoptions.simba`, `Quest Helper 4.19.0 requirements/npc/DialogRequirement.java`
- **Related:** `RF-009`, `ADR-008`
- **Limitations:** Redacted recorded dialogue data and a general OCR baseline are not yet available.

### Q-010 — How accurately can landmarks be recognized and localized against map/minimap context?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** What top-k landmark identification, tile/region localization error and false-localization rate are achievable using template/feature matching and coarse-to-fine map search under yaw/zoom/occlusion/noise, and how well does it agree with bridge world/camera state?
- **Interpretation:** Design ENV-B4 with synthetic transformed map/minimap fixtures and region-held-out recorded episodes; evaluate against clean-room baseline and provider cross-check only offline.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `WaspLib v2 main/position/map/map.simba`, `SRL-T main/map/map.simba`, `Quest Helper 4.19.0 steps/tools/QuestPerspective.java`
- **Related:** `RF-008`, `RF-010`, `LIM-009`
- **Limitations:** Map asset licensing/provenance and held-out region curation are unresolved.

### Q-011 — Which graph/coordinate contract gives the most reliable offline spatial reasoning?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** What graph representation, cluster/blocking rules, coordinate transform contract and verification checks best reject invalid/blocked/unmodeled-door paths and maintain round-trip/localization consistency across synthetic and recorded episodes?
- **Interpretation:** Prioritize an offline synthetic graph/coordinate benchmark (ENV-1) comparing BFS/Dijkstra/A*, KD-tree snapping and transform invariants before any navigation feature.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `WaspLib v2 utils/webgraph.simba`, `WaspLib v2 main/position/map/maploader.simba`, `SRL-T main/mm2ms.simba`, `Quest Helper 4.19.0 steps/tools/QuestPerspective.java`
- **Related:** `RF-008`, `LIM-008`, `ADR-008`
- **Limitations:** Graph/cache data provenance and licensing require separate approval.

### Q-012 — How can walkthrough transcripts/keyframes be extracted into validated non-executable knowledge?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Can an offline pipeline deterministically align transcripts to keyframes and extract WalkthroughStepRecords with evidence references, preconditions/expected observations and review status while preventing leakage and accidental action execution?
- **Interpretation:** Prototype ENV-4 using synthetic/authorized transcript and keyframe fixtures first; validate schema/hash/evidence coverage and human review before any real walkthrough corpus.
- **Source refs:** `docs/research/env-001-environment-architecture.md`, `experiments/knowledge/knowledge.json`, `experiments/harness/fixtures.py`, `Quest Helper 4.19.0 questhelpers/QuestHelper.java`
- **Related:** `RF-009`, `RF-012`, `ADR-008`
- **Limitations:** No ingestion pipeline/fixtures exist yet; transcript/keyframe rights and redaction must be handled first.

### QH-Q-001 — How do real recorded observations and CV/OCR providers populate the QH quest harness contract?

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** What accuracy, abstention calibration and conflict-detection behavior result when actual redacted frames, OCR transcriptions and read-only bridge snapshots are adapted into QH StateView observations?
- **Interpretation:** Next milestone should add a provider adapter layer behind the pure contracts using permitted recorded episodes, compare CV-only vs bridge/provider states, and preserve frozen recognition baselines; live control stays out of scope.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `POC/docs/research/env-001-environment-architecture.md`, `experiments/quest_harness/README.md`
- **Related:** `QH-LIM-001`, `QH-ALG-003`, `QH-Q-002`
- **Limitations:** Requires recorded redacted datasets, privacy/retention decision and provider availability; absent in current QH-001.

### QH-Q-002 — How should the missing or future ENV-002 implementation connect provider facts into quest harness StateView?

- **Evidence kind:** `observation` | **Status:** `supported`
- **Statement:** If ENV-002 exists elsewhere or is implemented later, what adapter/versioning contract should map its EnvironmentState/semantic facts into QH-001 StateView blocks and evidence ids without coupling reasoning to a provider?
- **Interpretation:** Prefer a thin adapter that preserves fact provenance/freshness/conflicts and QH's fail-closed unknown propagation; keep quest objectives pure and provider-independent.
- **Source refs:** `docs/research/qh-001-waspquests-architecture.md`, `POC/docs/research/env-001-environment-architecture.md`, `experiments/quest_harness/contracts.py`
- **Related:** `QH-RF-005`, `QH-ADR-001`, `ADR-008`
- **Limitations:** Cannot be resolved until ENV-002 implementation or its contract is available in the checkout; absence verified locally only.

### QH2-Q-001 — What validated dialogue text/choice OCR or read-only widget provider should supply real dialogue semantics for QH-002?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Which approach should be evaluated first for real NPC dialogue lines/options: a clean-room pixel-font OCR benchmark on captured frames, or a recorded read-only RuneLite widget/chat provider snapshot accompanying the captures?
- **Interpretation:** Prefer a separate, measured provider seam that preserves raw/uncertain text and abstention; plugin-provided widget text could serve as offline oracle or separate provider, never as synthetic visual input when evaluating pixel OCR.
- **Source refs:** `experiments/quest_grounding/dialogue.py`, `experiments/quest_grounding/annotations/cooks_assistant_capture_plan.json`, `POC/docs/research/env-001-environment-architecture.md`
- **Related:** `QH2-LIM-001`, `QH2-VAL-003`, `QH-Q-002`
- **Limitations:** Cannot be answered until annotated real dialogue-choice screenshots and optional read-only provider snapshots are captured.

### TI-Q-001 — What read-only dialogue text/choice provider should ground real Gielinor Guide conversation semantics for TI-001?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Which clean-room pixel-font OCR benchmark or optional recorded read-only RuneLite widget/chat provider should supply Tutorial Island dialogue lines and options while preserving abstention and provenance?
- **Interpretation:** Evaluate a separate measured provider seam that preserves raw/uncertain text and never treats absent detection as negative evidence; record the provider kind separately from pixel-only perception.
- **Source refs:** `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`, `tutorialisland/observations.py`, `experiments/quest_grounding/dialogue.py`
- **Related:** `TI-LIM-001`, `QH2-Q-001`
- **Limitations:** Cannot be resolved until annotated real Gielinor Guide frames exist and the capture plan is executed.

### TI2-Q-001 — What fixed-font Dialogue OCR and option extraction approach best grounds Gielinor Guide conversation semantics?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Should TI build a dedicated clean-room serif glyph atlas with multi-scale segmentation from annotated Gielinor Guide frames, or evaluate an optional recorded read-only widget/dialogue snapshot provider as a separate oracle?
- **Interpretation:** Evaluate candidate providers on annotated real guide frames with abstention/confidence and separate pixel-only from provider-assisted metrics; never let reference guidance supply dialogue facts.
- **Source refs:** `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`, `docs/research/ti-002-quest-helper-integration.md`, `opencvbot/chat_ocr.py`
- **Related:** `TI2-LIM-001`, `TI-Q-001`
- **Limitations:** Cannot be resolved until real annotated Gielinor Guide frames are collected; SuperHehe is currently at the login screen.

### TI3-Q-001 — Which protocol should validate future RuneLite authentication UI changes and fixed-font dialogue providers against the shared session layer?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Should the project add recorded real login-screen fixture updates per RuneLite version plus a separate annotated fixed-serif dialogue-frame dataset before enabling live authentication and guide OCR progression?
- **Interpretation:** Keep versioned real login fixtures and explicit abstention contracts; record new fixtures only from manually operated/redacted captures and never use synthetic fixtures as real perception evidence.
- **Source refs:** `opencvbot/tests/fixtures/login_observations.json`, `experiments/tutorial_island/datasets/capture_plan/runescape_guide_capture_plan_v1.json`, `docs/research/ti-003-shared-session.md`
- **Related:** `TI3-LIM-001`, `TI3-VAL-001`, `TI3-VAL-002`
- **Limitations:** Requires operator-captured real frames and RuneLite version updates; answered only with new measured evidence.

### XC-Q-001 — Should Target Lens publish a login-screen snapshot from startup/BeforeRender while staying read-only?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** Can a minimal Target Lens change (initial snapshot in startUp and/or BeforeRender fallback) supply fresh LOGIN_SCREEN state and canvas geometry on the login screen without adding input, while preserving the <=20 Hz client-thread sampling and light CPU constraints?
- **Interpretation:** This is a valuable environment-instrumentation follow-up because the adapted handler already supports optional fresh feed hints and geometry, but live login validation currently cannot exercise that path.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../runelite_plugin/src/main/java/targetlens/TargetLensPlugin.java`, `../opencvbot/plugin_feed.py`, `AGENTS.md`
- **Related:** `XC-VAL-002`, `XC-HYP-001`
- **Limitations:** Would modify Target Lens plugin assets/jars and require a rebuild/install/restart before validation; should stay on its own isolated branch/change set.

### XC-Q-002 — Do accepted login/logout click coordinates and state transitions succeed on a human-operated live client?

- **Evidence kind:** `interpretation` | **Status:** `proposed`
- **Statement:** During a human-operated sequence (Play Now -> lobby -> in-game -> minimap X -> logout panel -> Play Now) on equivalent developer-mode/normal windows, do both implementations classify every transition, click the intended controls at the resolved canvas coordinates, and report consistent diagnostics/cleanup?
- **Interpretation:** Use the sanitized fixture metadata and report as baseline; capture timestamped frames plus bridge snapshots at each human-controlled transition, then compare original vs adapted classifications and coordinate mappings without automating authentication.
- **Source refs:** `docs/research/crosscode-login-handler-integration-report.md`, `../opencvbot/login.py`, `backend/app/runelite_auth.py`
- **Related:** `XC-LIM-001`, `XC-VAL-001`
- **Limitations:** Requires human participation for account auth and live interactions; account session secrets must not be read.
