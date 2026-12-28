# QH-001 — WaspQuests Architectural Study and Quest Harness

**Date:** 2026-12-27  
**Scope:** Static review of the upstream WaspQuests repository, comparison against the local
ENV-001 discovery, existing offline experiment harness and knowledge registry, plus implementation
and offline benchmark of an independent Python quest reasoning/evaluation harness using Cook's
Assistant as the reference objective.  
**Out of scope / unchanged:** No live-game control, capture, input, plugin or network integration was
added. No frozen v0.5 recognition artifact, WaspQuests code/asset or game data was copied or
modified. No production file under `backend/app/` or frontend was changed.

**Relocation note (2026-12-27):** This work was implemented under the archived `POC/` tree and then
moved into the active repository root: harness/benchmark to `experiments/`, tests to
`opencvbot/tests/test_quest_harness.py`, knowledge registry to `experiments/knowledge/`, and QH ledger
records to `logs/experiments.jsonl`. Measurements below are the QH-001 results preserved unchanged;
historical `POC/`-relative paths in the original narrative are retained for provenance.

**Evidence convention**

- **Observed (static/local):** read directly from checked-out source or measured by local deterministic
  execution of the new harness. No upstream code was compiled or run.
- **Interpretation:** design conclusion, finding or limitation deduced from observations.

---

## 1. Executive summary

1. **WaspQuests is a useful sequential-state-machine reference, not a portable quest-state model.**
   Its core abstraction is an ordered, repeatable step sequence (`TStep` in `backend/quest.simba`)
   with typed action kinds, optional custom completion callbacks, wait helpers and a retry loop
   (`backend/questBackend.simba:182-236`). Steps are mutable procedural records with global quest
   state; there is no schema versioning, evidence/provenance, persistent progress record across
   restarts (apart from an optional start index and cached overworld position) and no independent
   whole-quest completion predicate.
2. **Cook's Assistant demonstrates the semantic dependency classes a quest harness must separate.**
   Its two upstream setups (`setups/cooksAssistant.simba:5-18`, `:24-110`) exercise inventory
   acquisition/conversion, NPC/object targeting and customization, dialogue option selection,
   position/region/plane/ladder transitions, custom completion callbacks, blocking areas and special
   side effects (world hop). The iron path also contains anti-patterns relevant to verification:
   hard-coded coordinates/waits, and completion callbacks that perform gameplay actions instead of
   only evaluating state.
3. **Default WaspQuests completion is action acknowledgement, not verified state.**
   `TStep.StandardCompletion` is `actionSucceeded` (`backend/setupSteps.simba:6-9`), with only optional
   wait-coordinate/wait-item/custom predicate overrides in many handlers. `TQuest.Solve` sets
   `completed := True` after the step array is exhausted regardless of any independent final
   condition (`backend/questBackend.simba:182-236`). Optional quest-status OCR scanning exists in
   `wloptional/quests.simba`, but is not referenced by `backend/` or `setups/`.
4. **Local baseline gap confirmed:** the local checkout has ENV-001 architecture discovery,
   the image-oriented experiment harness, persistent knowledge registry and experiment ledger, but
   **no ENV-002 implementation exists** in the checkout, git refs/stashes or recovery worktree
   (search evidence in §2.2). QH-001 therefore freezes its own pure contracts inside the isolated
   `experiments/quest_harness/` package, aligned with ENV-001's proposed separation, rather than
   claiming an integration that is not present.
5. **Implemented QH-001:** a standard-library-only offline harness with typed declarative objectives,
   three-valued fail-closed predicates, independent step and whole-objective completion predicates,
   conditional progression with persisted resolved skips, atomic JSON persistent state, evidence-backed
   diagnostics, versioned hashed observation episodes and a benchmark runner. The Cook's Assistant
   benchmark has **11 episodes / 39 observations**, all **39/39** verified annotations match
   (`all_annotations_passed_accuracy = 1.0`, `fail_closed_accuracy = 1.0`) with **28** state
   JSON reload cycles and baseline regression passing. Negative baselines score **0.025641**
   (raw unvalidated observer) and **0.461538** (action-acknowledgement replay) all-annotation
   pass accuracy; action-ack quest status accuracy is **0.692308** vs **1.0** verified.
6. **Licensing respected:** WaspQuests is **GPLv3** (`LICENSE`). It was cloned read-only into a temp
   directory for static reading only; no code, assets, webgraph, cache data or wording was copied.
   The benchmark objective/fixtures are clean-room, project-owned data. The only upstream ideas
   reused are non-copyrightable architectural concepts (sequential steps, predicates, evidence).

---

## 2. Existing local baseline and comparison

### 2.1 Current pieces

| Local piece | State observed in this pass | Relevance to QH-001 |
|---|---|---|
| `docs/research/env-001-environment-architecture.md` | Full discovery/architecture report proposing Observation → Semantic State → Knowledge → Reasoning/Planning → Verification, with `SemanticFact`, `EnvironmentState`, `Decision/Plan`, `VerificationResult`, episode schema + benchmark ENV-B1..B5 proposals. No code. | QH-001 adopts the pure semantic-state/evidence/fail-closed concepts in an isolated package; does not modify the report. |
| ENV-002 implementation | **Not present.** No file/module/branch/stash/commit matching `ENV-002`/`env-002`/`env_002`; no environment contract module in `POC/backend/app/`. `env-001` doc is the only env-named research artifact. | QH harness is self-contained; provides a documented adapter seam/question `QH-Q-002`. This absence is recorded in the knowledge registry. |
| `experiments/harness/` | Versioned image fixture manifests with SHA-256, JSON experiment configs, mask/box/AP/timing metrics, diagnostics, reports, baseline regression, knowledge validation. Single image per fixture; no sequence/text/state-transition schema. | QH reuses the conventions (schema version, hashed manifest, results JSON with `experiment.id` + `aggregate`, baseline regression, Markdown report, knowledge links) without mutating existing harness/experiments. |
| `experiments/knowledge/knowledge.json` + `REPORT.md` + `harness/knowledge.py` | 80 entries / 8 types before QH; evidence observation/interpretation split; `validated_finding` requires experiment result links; `failed_approach` preserved; validation/report CLI. | Extended to 98 entries with 18 `QH-*` entries; report regenerated; validated. Existing stale test assertion updated to compare against all discovered results. |
| Experiment ledger `logs/experiments.jsonl` (`backend/app/experiment_log.py`) | Append-only JSONL decisions/validation/before-after metrics, git-ignored. | Two QH records appended (architecture review + benchmark/validation). |
| Frozen v0.5 artifacts | SHA-256 prefixes checked before and after: `recognition_model.npz` `df66e12941600c37…`, `uptext_atlas.npz` `82ef4d15dc29dd91…`, `xp_template.png` `ddffb1e82ba647fd…`, `benchmark_results.json` `03a5374a7f1334af…`. Unchanged; enforced by a new test. | Frozen baseline preserved. |
| Pre-existing tests | `144 passed, 1 failed` before changes; failure was stale `test_repository_knowledge_registry_validates_with_experiment_links` expecting only `color-distance-v1`. | After QH changes + fixing that stale assertion to compare all discovered result IDs: **153 passed**, Ruff clean. |

### 2.2 ENV-002 absence evidence (observed)

- Recursive search of `POC/` source/docs/registry for `ENV-002`/`env-002`/`env_002`: no hits.
- `git log --all`, branches, stashes and recovery worktree (`Runescape-poc-recovery`) checked: no
  ENV-002 implementation or commit.
- `POC/backend/app/` contains capture/coordinate/recognition/OCR/input/bridge modules only.
- The existing `test_experiment_harness.py` repository test was failing on outdated experiment-list
  equality before QH; corrected in QH-001 to check discovered IDs consistently.

**Interpretation:** The requested "compare against ENV-002 implementation" can only report that the
implementation is absent locally; QH-001 supplies clean pure contracts that a future ENV-002 adapter
can populate without changing objectives/predicates.

---

## 3. WaspQuests architectural study

Upstream examined: `https://github.com/maximedelboo/WaspQuests`, shallow clone commit
`1fe525854636e7dfabaa5cd462aea60e0b22b8c9` (release metadata 0.9.12, dated 2026-01-05), GPLv3.
Repository snapshot: 205 non-git files; 162 quest setup files (`setups/*.simba`) totaling ~1,914
lines; 8 backend files ~4,661 lines; bundled webgraph/cache resources (~40 MB) were not used or copied.
All upstream findings below are static observation; upstream was not built or executed.

### 3.1 Entry point and sequential machine philosophy (`QuestSolver.simba`, `README.md`)

- README distinguishes a **sequential state machine** (knows step history) from a context-only FSM:
  steps have clear terminal/success conditions, are repeatable from their beginning, and success
  advances; failure retries.
- `QuestSolver.simba:1-131` is a Simba form wrapper: lists quests from `QuestArray`, calls each
  quest's `SetupProcedure()` to count/inspect steps, shows quest info, lets the operator pick a
  starting step index (`QuestStartIndex`), and calls `Quest.Run(MaxActions, MaxTime)`.
- Observation: the architecture relies on **history/index** for progression, but the only persistence
  is the operator-chosen start step; quest state is not reconstructed from game state on restart.

### 3.2 Data contracts (`backend/quest.simba`)

- `STEP_TYPE` has **19 values**: `INTERACT_NPC, TALKTO, KILL, INTERACT_OBJECT, INTERACT_INVENTORY,
  CONVERSATION, QUERY, COMBINE, LOOT, WALK, WAIT, CUTSCENE, BANK, CLICK_TILE, USE_ON_NPC,
  USE_ON_OBJECT, GE_BUY, GE_SELL, CUSTOM` (`quest.simba:8-10`).
- `TStep` (`quest.simba:18-37`) mixes:
  - action/target parameters (`NPC_target`, `objectTarget`, `item1/item2`, `action`, `name`, `answer`,
    `coordinate`, `colors`, `prayers`, `bank items`, `GE items`, `conversation`, `webWalk`),
  - verification/wait fields (`waitItem`, `waitCoord`, `waitRange`, `time`, `height`, `combatTime`),
  - control/outcome fields (`actionSucceeded`, `completed`, `exceptions`, `depositAll`, `SpecialEvent`,
    `CompletionCondition`).
- `TQuest` (`quest.simba:49-65`) holds `steps`, `index`, metadata (`questName`, `questInfo`,
  `startTile/endTile`, `region`, `blockingAreas`, `reqStats`, `DisableLadders`), callbacks
  (`SetupProcedure`, `StartingConditions`) and flags (`completed`, `forceQuit`). `TStatCheck` is a
  flat record of 23 skill thresholds + combat level (`quest.simba:41-47`). Globals `QuestArray`,
  `Quest` are mutable (`quest.simba:74-76`).
- **Observation:** action-specific data, procedural control and verification are conflated in one
  record; callbacks/closures cannot be serialized or audited; there is no schema/version/hash/provenance;
  `completed` on a step is a boolean overwritten each attempt; no evidence link to why a step completed.

### 3.3 Step construction contract (`backend/setupSteps.simba`)

- `Add*Step` builders (roughly lines 11-245) populate a `TStep` with defaults, set `CompletionCondition`
  and `SpecialEvent` callbacks, and append to `Self`. Builders exist for all 19 types, plus:
  - `CustomizeNPC/Object/Color` to attach engine-specific finder/target objects;
  - `CustomWaitTile`, `CustomWaitItem`, `CustomPrayerArray`, `SaveConversation`;
  - `CreateNPC`/`CreateObject` helpers requiring client/walker/finder objects.
- Legal/permitted patterns: optional completion predicate callback per step; `nil` falls back to
  `StandardCompletion`; special event hook runs actions every attempt regardless of completion;
  wait-coordinate/range/time and wait-item fields supplement handler outcome.
- **Observed usage across 162 setup files (case-insensitive regex):**
  - 501 `Add*Step` calls total, led by `AddConversationStep` 113, `AddInteractObjectStep` 91,
    `AddTalkToStep` 81, `AddWalkStep` 60, `AddWaitStep` 38, `AddInteractInventoryStep` 21,
    `AddInteractNPCStep` 22, `AddClickTileStep` 16, `AddCutsceneStep` 14, `AddCustomStep` 10,
    `AddLootStep` 9, `AddCombineStep` 6, `AddUseOnObjectStep` 6, `AddKillStep` 6,
    `AddUseOnNPCStep` 1; bank/GE/query builders are defined but 0 uses in setups.
  - 6/162 files define custom completion/complete functions (some with multiple nested helpers);
    7/162 reference `@custom*` callbacks; 9/162 assign `StartingConditions`; 2/162 set `reqStats`;
    2/162 use blocking areas; 5/162 set `startTile`; 5/162 use custom wait helpers; 7/162 customize
    targets/colors; 0/162 use `SaveConversation`.
  - Distribution is highly skewed: most setups are linear sequences of talk/conversation/object
    interaction/walk steps with default completion; complex custom completion is rare.

### 3.4 Step handlers and verification semantics (`backend/solveSteps.simba`)

Every handler follows the same control pattern: reset `actionSucceeded := False`, locate target,
attempt action, optionally wait for tile/item, run `SpecialEvent`, then set `completed` from
`CompletionCondition` if supplied else `StandardCompletion` (`actionSucceeded`). Key variations:

| Step kind | Action/verification observed | Completion class / weakness |
|---|---|---|
| `INTERACT_NPC`, `TALKTO` | Resolve nearest NPC by name/color/coordinate, click option; `TALKTO` waits for chat continue/options title (`:45-79`) | `actionSucceeded` from selector; dialogue presence only loosely checked, not semantic topic/answer state |
| `KILL` | Click `Attack`, wait entering combat, wait out of combat up to `combatTime` (`:81-135`) | Combat exit, not target death or quest state; optional wait item; no health/target identity verification |
| `INTERACT_OBJECT` | Resolve/customize object; `SelectOption`/`WalkSelectOption`; try/except prints error (`:137-178`) | Action click acknowledged; wait coordinate/item optional |
| `INTERACT_INVENTORY` | Open inventory, check item present, click first slot with action (`:180-203`) | Failure exits without setting explicit completion; click success |
| `CONVERSATION` | Wait chat, append `0`, click continue until options, fuzzy-match option string or click by number; optionally save conversation; fuzzy `FindBestMatch` (`:205-282`) | Clicking options is treated as success; no independent check that the dialogue branch/state changed as intended |
| `QUERY` | Similar option loop with `ChatToNumberOrQuery` (`:284-376`) | Same, plus chat query string check |
| `COMBINE` | Require both items, `Inventory.Use(item1,item2)` (`:378-394`) | Click accepted; optional wait item |
| `LOOT` | Minimap item dots, right-click, choose option, wait inventory contains item (`:396-430`) | Inventory state check is genuine; depends on minimap dots/visibility |
| `BANK` | If inventory already correct skip; else walk/open bank, deposit/withdraw, verify `Inventory.ContainsAll(withdrawItems)` (`:432-465`) | Inventory state verification; bank UI assumptions |
| `WALK` | Ladderwalk/webwalk; wait position within 5 tiles unless custom wait coord/time (`:467-488`) | Position predicate; no path validity/freshness semantics |
| `WAIT` | Sleep then optional wait item, custom condition can do arbitrary work (`:490-501`) | Time-only default; custom callbacks often run gameplay |
| `CUTSCENE` | Wait for chat continue up to time (`:503-513`) | Chat presence only |
| `CLICK_TILE` | Click coordinate/action, optional wait tile/item (`:515-530`) | Click success |
| `USE_ON_NPC/OBJECT` | Click item Use, find clusters, hover until `'-> '+name` UpText, click, `DidRedClick` (`:532-653`) | Click/red overlay; optional waits |
| `GE_SELL/BUY` | Bank/GE interfaces, create offers, count offer slots, collect, verify inventory/deposit (`:655-740`) | Interface/inventory checks; hardcoded wait times |
| `CUSTOM` | `actionSucceeded := True`, optional wait item, special event, custom completion (`:742-752`) | Entirely callback-dependent; no built-in semantic contract |

**Interpretation:** WaspQuests' implicit `VerificationClass` varies by step: action acknowledgement
(default), UI presence, inventory count, tile/position, colleague callbacks, or click-DidRedClick.
Only inventory/tile/bank handlers approach independent state predicates; there is no typed evidence
or explicit unknown state.

### 3.5 Quest orchestration and progression (`backend/questBackend.simba`)

- `TStatCheck.Check` checks combat level and 23 skill levels via `stats.GetLevel` (`:20-47`).
- `TQuest.Init` (`:85-127`): configure runtime settings (disable HUD report, mouse speed/distribution,
  brightness max, antiban timer, attack-option left-click), call `SetupProcedure`, initialize
  `OW` overworld walker, check `reqStats` (skipped only if quest name contains `Tutorial`), load map
  chunks/regions with ladder setup option, enable door handler + collision webgraph, build NPC/object
  catalogs from map, install walker task callback (antiban), block `blockingAreas`, set `index := QuestStartIndex`.
- `PreQuestRoutine` (`:144-164`): may walk to `startTile` using cached position if timestamp condition
  appears recent (note: condition is written as `(tp.Time - UnixTime()) > 120`, a sign/orientation
  worth cautioning in upstream; no runtime test performed), else overworld fallback.
- `TQuest.Solve` (`:182-236`): loop while index <= high(steps); wait until player not moving; dispatch
  handler by `STEP_TYPE`; check forceQuit; if `Self.completed` break; if current step completed,
  increment index, reset attempts to 0, wait 1s; else increment attempts, antiban rotate, terminate
  after **attempts > 5** with error. After loop set `Self.completed := True`, log "Quest solved".
- `TQuest.Run` (`:238-248`): Init; if start index 0 check `StartingConditions` and run pre-quest
  routine; then Solve.
- **Progress tracking:** only integer `index`, per-step boolean `completed`, integer attempts and
  quest boolean `completed` exist. Step progress is lost on restart unless operator selects a start
  step; no evidence log or checkpoint file. No independent final verification (e.g. game quest state)
  is called after `Solve`; even a step's terminal predicate is often action ack. Optional
  `wloptional/quests.simba` can OCR the quest tab and cache status per display name (with wiki HTTP
  list scrape and fuzzy matching), but no backend/setup code references it; `TAccountStatus` likewise
  exposes `GetQuestStatus` but is unused by WaspQuests core.

### 3.6 Spatial/overworld layer (`backend/overworldWalker.simba`)

- `TRSOverworldWalker` holds cache path, area bitmap, similarity threshold, last position, graph,
  walker, object/NPC JSON parsers (`:7-18`).
- `TWebGraphV2.Filter` clips nodes/paths/blocking/walkable clusters/object clusters/doors to a box
  and reindexes (`:24-128`), a reusable spatial integrity operation.
- Position caching: `CachePosition` writes JSON `{x,y,timestamp}` under per-display-name config path;
  `CachedTimePos` reads it; `Position()` template-matches clean minimap against local cache area
  at downscale 2, updates area if outside center, writes cache every 15s when similarity >0.5
  (`:130-148`, `:421-496`). `OverworldPosition()` rescales minimap to 8px/1 tile, searches full
  overworld downscaled map with coarse top peaks then full-resolution refinement, threshold >0.6
  (`:217-286`).
- `InitWalker` loads `webgraph.txt`, node/path text, walkable/object clusters, walkable space,
  shifts coordinates to overworld offset, blocks global areas, sets collision + door handler
  (`:559-605`). `Init` derives cache version from SHA1 of map/heightmap/collision/objects/npcs/webgraph
  files (`:607-629`). `OnMap` deep check compares two positions after antiban rotate (`:631-646`).
  `GetToOverworldPoint` retries limited times and uses home teleport/return-to-known-territory
  (`:685-735`).
- **Reusable patterns:** explicit minimap/world coordinate conversion; template-match confidence
  threshold; timestamped position cache; versioned cache key; graph filter/cluster/blocking model;
  plane/ladder structure.
- **Limitations:** template matching can ambiguously match repeated terrain; static sleeps and limited
  retries; cache/webgraph assets have separate provenance/licensing; position cache is a single
  point-in-time file with no sequence/uncertainty; upstream code is runtime/input-coupled, not a
  pure spatial state API.

### 3.7 Cook's Assistant reference decomposition

Upstream contains two setup variants: a simple already-prepared path (`cooksAssistant.simba:5-18`)
and an iron gathering path (`:24-110`). Table maps the phase to semantic dependency, upstream
mechanism and the clean-room QH contract response.

| Phase | Semantic dependencies | Upstream mechanism / completion | QH-001 contract response |
|---|---|---|---|
| Simple start | Inventory has Egg, Bucket of milk, Pot of flour | `CooksStart`: `Inventory.ContainsAll` (`:5-8`) | Objective `when`/completion predicates + conditional skips; partial-inventory episode verifies skip persistence |
| Iron start | Inventory free/count budget (<= 21 occupied/22 max) | `CooksStartIron`: `Inventory.Count < 22` (`:24-27`) | Inventory `complete`, `occupied_slots`, quantity state; not hard-coded count semantics |
| Talk to Cook | Cook NPC proximity, chat modal, spoken request options | `AddTalkToStep` default completion = click/selector success; waits chat open (`solveSteps.simba:45-79`); `AddConversationStep([1,1])` fuzzy option index (`:205-282`) | `entity_near Cook` precondition; dialogue topic predicate `cook_requests_ingredients`; no option clicking; abstention on ambiguous text |
| Down trapdoor / ladder transitions | Region/plane change, walker ladder state | `AddInteractObjectStep('Trapdoor','Climb-down',...,@customCompletion3)`: custom predicate waits `Map.Position` region (`cooksAssistant.simba:47-55,85`); `AddWaitStep` customCompletion2 performs clicks/walks/climbs *inside* completion (`:35-45,98`) | Pure independent completion predicates over spatial block/region/plane; actions are never embedded in verification; benchmark spatial variants cover plane/region/malformed state |
| Loot bucket / pot / egg | Ground item visibility, item entity interaction, inventory possession, world-hop edge case | `AddLootStep` checks inventory item (`solveSteps.simba:396-430`), custom `CustomCompletion1` waits inventory Grain (`cooksAssistant:30-33`), special `customAction1` may `worldhopper.Hop(...)` (`:57-60,87,91,93`) | `has_item` independent completion; entity/ground-item semantics separate; no network/world-hop/actuation in harness |
| Milk dairy cow | Dairy cow NPC near, bucket item consumed -> bucket of milk | `AddWaitStep` then `AddInteractObjectStep('Dairy cow','Milk',...,True)` (`:102-103`); wait time/hard-coded order | Step preconditions `has_item Bucket` + `entity_near Dairy cow`; completion `has_item Bucket of milk`; low-confidence decoy filtered |
| Pick grain | Object/tile interaction, grain item creation | `AddWalkStep` custom completion cluster check (`:92`), `AddClickTileStep('Pick grain', [8548,37254],'Pick')` (`:94-95`) | `pick_grain` completion `has_item Grain`; spatial block separate fact not hard-coded coordinate |
| Flour conversion | Grain + pot -> pot of flour across windmill/hopper/bin/ladders with object customization | Ladders + waits + `CustomizeObject(flourBin)` color/uptext/size/rotations (`:63-73,96-101`); customCompletion2 above; `AddWaitStep` fixed times | Explicit `preconditions` has grain/pot + in region `lumbridge_windmill`; completion `has_item Pot of flour`; transformation consumes inputs in fixture state; object `hopper` entity recognition tested |
| Return/finish talk | Inventory all three, Cook proximity, dialogue delivery, quest completed status | `AddTalkToStep('Talk to cook','Cook')`, `AddConversationStep([1,1])` (`:104-105`); then loop ends and sets `completed := True` without checking quest state | Separate `return_to_cook` spatial/entity completion; `give_ingredients` dialogue topic completion; *independent* final predicate `quest status completed AND logged_in`; awaiting-final state visible |
| Quest prerequisites/info | Skills/stats, starting items, informational guidance | `reqStats` struct (2/162 setups use), `questInfo` strings (8/162), `Init` checks stats once; no per-objective preconditions | Objective preconditions (e.g. logged in) re-evaluated fail-closed; state unknown blocks |

**Reusable architectural patterns identified:** (1) sequential state machine with repeatable step
contracts and attempt limits; (2) optional completion predicate distinct from action; (3) explicit
wait conditions (item/position/time); (4) typed target entities/objects/regions; (5) spatial graph
clusters/blocking/cache versioning; (6) map chunk/region seeding; (7) operator step selection hint
for resuming.

**Limitations/anti-patterns identified:** (1) completion default is action acknowledgement; (2) no
independent final quest completion check; (3) mutable global quest/step state with callbacks/pointers;
(4) completion predicates can execute actions (side effects in verification); (5) hard-coded
coordinates/fixed sleeps/colors and UI layout assumptions; (6) no persistent progress/evidence or
schema/versioning; (7) success/failure conflated with click/red-overlay; (8) optional quest-status
OCR/caching is disconnected and approximate; (9) heavy runtime/client coupling and GPLv3 licensing
limit direct reuse; (10) unknown/conflict/stale states are not first-class.

---

## 4. QH-001 contract and harness design

Implemented under `experiments/quest_harness/` (pure standard library; no input/capture/network
imports; import isolation enforced by AST test). Benchmark data under
`experiments/cooks_assistant_quest_v1/`.

### 4.1 Layering

```text
Recorded observation episode (hashed JSON payload)
  -> dataset.py manifest/hash/schema verification
  -> interpreter.py validation/normalization policy -> StateView (immutable semantic blocks + evidence)
  -> predicates.py three-valued declarative evaluation -> PredicateResult + evidence ids
  -> objectives.py declarative ObjectiveSpec / StepSpec
  -> session.py QuestSession + QuestStateStore -> Decision + diagnostics + persistent JSON state
  -> evaluation.py expected annotation checks + metrics + negative baselines
  -> runner.py results/latest.json, baseline regression, report.md
  -> knowledge_registry + experiment ledger (measured findings)
```

### 4.2 Typed semantic state and evidence

- `EvidenceRef`: observation id, source kind/id, captured/evaluated timestamps, sequence, confidence,
  coordinate space, redaction flag, payload SHA-256.
- `BlockMeta`: status (`known` / `stale` / `unknown` / `contradicted`), confidence, source ids,
  observed/valid-until timestamps, assumptions, conflicts.
- `StateView` blocks: `WorldState` (logged-in/game_state), `InventoryState` (container/layout, slots with
  item/quantity/flags, derived item counts, occupied slots, completeness/unknown slots),
  `EntityCollection` (id/name/kind/position/plane/actions/confidence/visible),
  `SpatialState` (position/plane/region/reachable tiles), `DialogueState` (active/speaker/lines/options/
  topics/seen topics/abstention/confidence), signal facts (quest status, skills, flags),
  `ActionObservation` (passive acknowledgement only), evidence refs.
- `SemanticFact` wraps signal values with `BlockMeta` and provenance (`observed` vs derived/inferred/unknown).

### 4.3 Declarative predicates and independent completion

- JSON predicate DSL validated before use; supports boolean composition and item/world/signal/quest/
  skill/entity/spatial/dialogue checks (README lists vocabulary).
- Three-valued results: `true` / `false` / `unknown`; `unknown` is never satisfied; negation of unknown
  remains unknown; `any` true overrides unknown; `all` false/unknown rules. Every result returns
  deduplicated evidence ids and nested diagnostics.
- Objective guide separates:
  1. **objective preconditions** (world/logged-in gate),
  2. **step `when` applicability** (conditional branch/skip),
  3. **step preconditions** (action prerequisites e.g. entity/region/items),
  4. **step completion predicate** (independent state predicate; not action result),
  5. **expected observations** (verification guidance),
  6. **whole-objective completion predicate** (independent of step index/count).
- Completion predicates are checked before preconditions in each observation (so resumed/already-
  satisfied/externally completed state is recognized truthfully). `when: false` is persisted as a
  resolved skip once encountered; `when: unknown` blocks; `when` is evaluated after completion so a
  state-satisfied goal is recorded completed, not skipped.

### 4.4 Conditional progression, persistent state and diagnostics

- `QuestStateStore` persists objective id/version/quest id, completed step records (observation id,
  evidence ids, timestamp, predicate type/detail), resolved skipped records, attempts per active step,
  seen dialogue topics, monotonic objective completion record, status, revision, created/updated
  timestamps, last observation id and bounded history. `save()` writes temp + `os.replace`; `load()`
  validates schema/objective/step ids. Wrong objective id/version or unknown step ids raise
  `SessionError`.
- `Decision` contains status (`ready`, `blocked_preconditions`, `blocked_unknown`,
  `awaiting_final_completion`, `completed`), completion bool, active step/id/title, non-executable
  action hint only when ready, completed/skipped/just-completed steps, completion predicate tree,
  diagnostics, evidence ids, revision and timestamp.
- Diagnostics are evidence-backed: observation issue codes (`observation_stale`,
  `payload_integrity_mismatch`, `inventory_slot_conflict`, `entity_id_conflict`, `spatial_malformed`,
  `dialogue_comprehension_abstained`, …), engine blockers (`objective_precondition_false/unknown`,
  `step_condition_unknown`, `step_precondition_false/unknown`, `final_completion_not_observed/unknown`),
  and `action_ack_without_completion` (reported acknowledgement ignored for completion; attempts
  persisted). Each includes predicate tree/details and evidence ids.

### 4.5 Observation policies and dialogue comprehension

- `VERIFIED_POLICY`: integrity SHA-256 match, TTL freshness (future/invalid rejected), duplicate
  inventory slot/entity id conflicts contradicted, malformed spatial/sections unknown, canonical item/
  region normalization, confidence threshold on entities, dialogue normalization + fuzzy topic
  matching with abstention as unknown (fails closed, does not advance).
- `RAW_POLICY`: negative baseline only; disables all guards/normalization/abstention.
- Dialogue matcher: deterministic normalization (case/punctuation/underscore, fixture-scoped `+ -> t`
  OCR confusion map) + token/group similarity via `difflib.SequenceMatcher`; topic specs declare
  required term groups, minimum group similarity and confidence; options normalized and compared as
  sets. No option selection/click is modeled or emitted.

---

## 5. Cook's Assistant benchmark and measured results

### 5.1 Fixtures and provenance

- `experiments/cooks_assistant_quest_v1/fixtures/quest_guide.json`: 9-step clean-room objective
  (`talk_to_cook`, `obtain_egg`, `obtain_bucket`, `obtain_pot`, `milk_dairy_cow`, `pick_grain`,
  `mill_flour`, `return_to_cook`, `give_ingredients`), 2 dialogue topics, objective/final predicates.
- `episodes.json`: 11 episodes / 39 observations; each observation has structured payload
  (world/inventory/entities/spatial/dialogue/signals/optional action), `payload_sha256`, timestamps/TTL
  and expected annotations for inventory, entities, spatial, dialogue and quest. Manifest hashes both
  files; loader verifies hashes/schema and sequences.
- Provenance: deterministic synthetic/curated recorded demonstrations, redacted=true, project-owned
  clean-room data; no private captures/chat/credentials/upstream assets. Generator idempotent.

### 5.2 Metrics (from `results/latest.json` / `results/report.md`, run 2026-12-27)

| Metric | Verified harness | Raw unvalidated baseline | Action-ack baseline |
|---|---:|---:|---:|
| All annotations passed accuracy | **1.000000** | 0.025641 | 0.461538 |
| Fail-closed case accuracy | **1.000000** | 0.166667 | 0.000000 |
| Inventory status accuracy | 1.000000 | 0.923077 | — |
| Inventory item-set exact accuracy | 1.000000 | 0.972222 | — |
| Inventory item micro-F1 | 1.000000 | 0.971429 | — |
| Inventory quantity accuracy | 1.000000 | 0.971429 | — |
| Inventory occupied-slot accuracy | 1.000000 | 1.000000 | — |
| Entity status accuracy | 1.000000 | 0.923077 | — |
| Entity name-set exact accuracy | 1.000000 | 0.916667 | — |
| Entity name micro-F1 | 1.000000 | 0.937500 | — |
| Entity position accuracy | 1.000000 | 0.967742 | — |
| Spatial status accuracy | 1.000000 | 0.948718 | — |
| Spatial position accuracy | 1.000000 | 1.000000 | — |
| Spatial plane accuracy | 1.000000 | 1.000000 | — |
| Spatial region accuracy | 1.000000 | 0.000000 | — |
| Spatial reachability accuracy | 1.000000 | 1.000000 | — |
| Dialogue status accuracy | 1.000000 | 0.923077 | — |
| Dialogue topic micro-F1 | 1.000000 | 1.000000* | — |
| Dialogue option micro-F1 | 1.000000 | 0.857143 | — |
| Dialogue abstention accuracy | 1.000000 | 0.972973 | — |
| Quest status accuracy | 1.000000 | 0.871795 | 0.692308 |
| Quest active-step accuracy | 1.000000 | 0.897436 | 0.666667 |
| Quest completed-steps accuracy | 1.000000 | 0.948718 | 0.769231 |
| Quest completion accuracy | 1.000000 | 0.897436 | 0.923077 |
| Quest diagnostic expectation accuracy | 1.000000 | 0.583333 | 0.000000 |

\* Raw dialogue topic F1 remained 1.0 because unnormalized fixture lines retained literal "milk"/
"flour" tokens satisfying term groups; option F1/abstention/status captured the baseline's dialogue
deficiencies. This is retained honestly rather than tuning baseline/data to inflate separation.

Additional measured facts:

- Verified harness: **11/11 episodes pass, 39/39 observations pass**, **6/6 fail-closed cases pass**,
  **28 state JSON save/reload cycles** between observations (all episodes re-instantiated from
  serialized state; regression baseline **passed**).
- Per-capability evidence validated by benchmark episodes: inventory normalization/stack/flags/
  quantity/occupied-slot; entity confidence decoy filtering, name normalization, id conflict,
  position; spatial position/plane/region/reachability/malformed; dialogue topic/option/abstention
  and OCR-noise recovery; quest conditional skip persistence, independent completion, separate final
  completion, no-op ack rejection, stale/conflict/corruption fail-closed + recovery, external
  already-complete recognition.
- Action-ack baseline specific failures: `cooks_noop_action_ack` observation
  `obs_noop_02_ack_without_dialogue` falsely advanced on acknowledged talk without dialogue;
  `cooks_full_from_scratch` obs 13 over-claimed quest completion before the observed quest-completed
  status; partial resume / external completion / stale/conflict/corruption fail-closed cases missed.
- Raw baseline specific failures: accepted stale completion claim (`obs_full`-like all-ingredient
  completed state in `cooks_stale_observation`), contradicted duplicate inventory slots as known,
  trusted corrupted payload hash, included low-confidence Goblin decoy, failed region canonicalization
  across all spatial annotations, failed option OCR noise, failed malformed spatial fail-closed cases.
- Regression/test validation: **153 passed** in POC backend suite (pre-existing stale knowledge
  assertion corrected to discovered result IDs); Ruff clean on `backend`, `experiments/quest_harness`,
  `experiments/cooks_assistant_quest_v1`. Frozen artifact prefixes unchanged.

---

## 6. Comparison against ENV-001 / ENV-002 / harness / registry

| Aspect | WaspQuests pattern | ENV-001 proposal | ENV-002 implementation | Existing harness/knowledge | QH-001 delivered |
|---|---|---|---|---|---|
| Observation vs state | Runtime settle values and UI clicks mixed in step records | `ObservationEnvelope` + `SemanticFact` + `EnvironmentState`; provenance/freshness/confidence | **Absent locally** | Fixture manifests + hashes; single images; knowledge entries | Hashed observation episodes + normalized `StateView` blocks with `BlockMeta` evidence/freshness/confidence; validated/normalized |
| Objectives/steps | Procedural `TStep` array + callbacks; linear; default action ack | Declarative objective predicates + `WalkthroughStepRecord` proposed | **Absent** | No episode/state-transition benchmark | Declarative `ObjectiveSpec` + `StepSpec`, predicates, conditional `when`, independent completion, expected obs, separate final predicate |
| Verification | Action ack, wait item/tile, custom callback (sometimes side effects) | Fail-closed verification checks/cross-provider/required re-observation persistence | **Absent** | Mask/box/AP metrics + baseline regression | Three-valued predicates with evidence ids; stale/unknown/contradicted never satisfied; final predicate; baseline regression |
| Persistence | Index/attempts in memory; optional start-step hint; cached position file | StateView/records/replay, local storage policy proposed | **Absent** | JSON result/baseline files; knowledge JSON; ledger | Versioned atomic JSON session state (completed/skipped records, attempts, topics, completion, history); reload tested 28x |
| Diagnostics | Debug logs, attempt counts, termination on >5 attempts | Evidence-backed checks/required re-observation | **Absent** | JSON diagnostics + Markdown reports | Predicate trees + evidence ids in every decision/diagnostic; report + per-observation result JSON |
| Dialogue | Chat option fuzzy selection/clicking; fixed chat presence waits | Temporal dialogue transcript/interpretation separate from OCR/action | **Absent** | OCR limited UpText atlas; no dialogue episodes | Recorded transcript/topic/option comprehension with normalization, confidence and abstention; no selection/click |
| Inventory/entity/spatial | Slot/item finders, target records, map graphs/cache | Layout + slots + entity observations + graph/coordinate packs | **Absent** | Goblin detector v0.5 frozen; no inventory/entity/spatial state | Structured state blocks and predicates; benchmark observed fields only; pixel CV remains future adapter |
| Licensing/isolation | GPLv3; client/input coupled | BSD/GPL caution; clean-room ideas; no actuation | N/A | Offline harness isolated from capture/input/network; no root license observed | Clean-room standard-library package; no upstream code/assets; AST import isolation + frozen hash tests |
| Live control | Performs clicks/keys/gameplay | Explicitly out of scope | N/A | Input boundary separate | None; `action_hint` guidance only; no live control |

**Observation vs interpretation:** QH-001's benchmark result is an internal contract/regression
validation on authored synthetic/curated semantic observations. It validates the reasoning/evaluation
architecture and demonstrates measurable failure modes of naive completion/raw observation trust; it
does **not** establish live-game CV/OCR accuracy, ENV-002 compatibility, or general quest coverage.

---

## 7. Recorded knowledge and ledger

- Added 18 registry entries (`QH-RF-001..005`, `QH-ALG-001..003`, `QH-VAL-001..003`,
  `QH-FAIL-001/002`, `QH-ADR-001`, `QH-LIM-001/002`, `QH-Q-001/002`). Registry now **98 entries**
  across all 8 types; validates cleanly with 7 discovered experiment IDs including
  `cooks-assistant-quest-harness-v1`. `experiments/knowledge/REPORT.md` regenerated.
- Ledger `logs/experiments.jsonl` appended with:
  - `QH-001-waspquests-architecture-review` (accepted; static source/licensing/comparison observation,
    ENV-002 absence, no code copied);
  - `QH-001-quest-harness-benchmark` (accepted; measured verified vs raw/action baselines, 153 tests,
    Ruff clean, persistence/reloads, frozen hashes unchanged, limitations).

## 8. Limitations and open questions

1. **Synthetic/curated semantic fixtures, not real perception.** No pixel inventory/NPC/spatial
   recognition, real OCR/dialogue transcription, live bridge snapshot or real client episode was
   evaluated. `QH-Q-001` records the provider-adapter question.
2. **Only Cook's Assistant objective** (9 steps) — no subquests, combat/shop/bank/GE/ladders
   execution, random events or broad quest corpus. Linear single-objective progression; skip
   persistence assumes sequential branch resolution (re-arm semantics not modeled).
3. **No ENV-002 implementation locally**; adapter mapping to any future/external ENV-002 contract is
   an open question (`QH-Q-002`). ENV-002 absence verified only in this checkout/recovery worktree.
4. **Dialogue normalization/fuzzy matching is fixture-scoped**, not a general NLP/OCR baseline; raw
   baseline topic-F1 stayed 1.0 due term group ambiguity (honestly reported).
5. **Baselines are clean-room simplified strategies**, not executed WaspQuests scripts; measured
   comparison demonstrates conceptual failure modes, not upstream runtime accuracy.
6. **Upstream static review only** (no Simba compile/run); WaspQuests GPLv3 means any future direct
   reuse of code/assets would require explicit license/attribution decision. QH-001 copied none.
7. **Actuation remains out of scope**; no click/input/path execution exists in the harness.

## 9. Reproduction commands

```powershell
# POC directory; .venv has existing locked deps (no new packages added)
.\.venv\Scripts\python.exe -m experiments.cooks_assistant_quest_v1.generate_fixtures
.\.venv\Scripts\python.exe -m experiments.quest_harness run-benchmark `
  --manifest experiments/cooks_assistant_quest_v1/fixtures/manifest.json `
  --output experiments/cooks_assistant_quest_v1/results/baseline.json `
  --report experiments/cooks_assistant_quest_v1/results/report.md `
  --baseline experiments/cooks_assistant_quest_v1/results/baseline.json --write-baseline
.\.venv\Scripts\python.exe -m experiments.cooks_assistant_quest_v1.run
.\.venv\Scripts\python.exe -m experiments.harness knowledge validate --registry experiments/knowledge/knowledge.json
.\.venv\Scripts\python.exe -m experiments.harness knowledge report --registry experiments/knowledge/knowledge.json --output experiments/knowledge/REPORT.md
.\.venv\Scripts\python.exe -m pytest -q backend/tests
.\.venv\Scripts\python.exe -m ruff check backend experiments/quest_harness experiments/cooks_assistant_quest_v1
```

## 10. Evidence references

- Upstream clone (temp only, not committed): `WaspQuests` commit
  `1fe525854636e7dfabaa5cd462aea60e0b22b8c9`, `LICENSE`, `README.md`, `QuestSolver.simba`,
  `QuestTemplate.simba`, `setups/cooksAssistant.simba`, `backend/quest.simba`,
  `backend/setupSteps.simba`, `backend/solveSteps.simba`, `backend/questBackend.simba`,
  `backend/overworldWalker.simba`, `wloptional/quests.simba`, `wloptional/accountstatus.simba`.
- Local: `docs/research/env-001-environment-architecture.md`, `experiments/harness/README.md`,
  `experiments/knowledge/knowledge.json` (+ `REPORT.md`, `README.md`), `experiments/quest_harness/*`,
  `experiments/cooks_assistant_quest_v1/*`, `backend/tests/test_quest_harness.py`,
  `backend/tests/test_experiment_harness.py`, `logs/experiments.jsonl`.
