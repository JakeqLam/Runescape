# Agent Runtime Harness — Discovery, Architecture & Initial Specs

Date: 2026-12-25
Status: **read-only discovery + design package**. No runtime/code behavior was changed in this pass;
no live input was sent; frozen recognition artifacts were untouched. The existing uncommitted
working tree remains uncommitted.

Scope: evolve Vision Studio into an extensible, goal-oriented research agent harness while reusing
the existing `StateProvider` abstraction, CV infrastructure, experiment ledger, knowledge registry
and continuous engineering methodology.

---

## 1. Capability inventory (Phase A)

### 1.1 Existing providers and observation paths

| Capability | Location | State | Evidence |
|---|---|---|---|
| Win32 window discovery/validation + DPI-aware client geometry | `backend/app/windows.py`, `coordinates.py` | Implemented; Windows live-verified in prior work | `WindowService.resolve` live bounds for RuneLite/dev client |
| Visible client-area capture (MSS) | `backend/app/capture.py` | Implemented; live-verified | `grab_client_area` used by capture/assets/live UI |
| Frozen v0.5 goblin detector | `backend/app/recognition.py` + frozen NPZ/atlas | Implemented; frozen benchmark + live-verified gated clicks | Frozen hashes unchanged; `benchmark_results.json` |
| UpText `Attack Goblin` / `Take ...` templates | `backend/app/ocr.py`, `uptext_attack_templates.npz` | Implemented; live samples verified; synthetic/unit tested | Standard/large client templates; confidence 1.0 live samples |
| Sidebar XP OCR (`Gained: N`) | `backend/app/xp_tracker.py`, `xp_digit_templates.npz` | Implemented; live-verified values at confidence 1.0 | Many live values in progress report/ledger |
| Bone sprite detector | `backend/app/loot.py`, `loot_templates.npz` | Implemented/unit-tested; live component verified, full live kill→loot chain not observed | Bone score 1.0 (0.88 hover), `Take Bones` UpText 1.0 |
| Auth screen state + login/logout | `backend/app/runelite_auth.py` | Implemented; live-verified login/logout/disconnect recovery | Ledger `FEATURE-runeLite-auth-handler`, `FIX-runeLite-disconnect-recovery` |
| Legacy XP panel watcher | `backend/app/xp_watch.py` | Synthetic-tested; live sidebar mismatch remains | `docs/PROGRESS_GOBLIN_AUTOMATION.md` |
| RuneLite read-only plugin bridge | `runelite-plugin/`, `backend/app/runelite_bridge.py`, `api/bridge_routes.py` | POC implemented; live login-screen verified; in-game payloads synthetic-tested only | `docs/RUNELITE_BRIDGE_POC.md` |
| `StateProvider` abstraction | `backend/app/runelite_bridge.py` | Implemented: `StateProvider`, `ProviderResult`, `PluginStateProvider`, `FallbackStateProvider` | 8 bridge tests |
| OpenCV provider as `StateProvider` | — | **Gap:** CV is exposed via `AppServices` callables, not yet a `StateProvider` adapter | `services.py` hooks |
| Manual game observation assets | `experiments/heldout_v0.5/` (3 frames, 20 GT on heldout_01), `experiments/recognition_v0.5.0/`, fixtures | Existing read-only perception validation material | `captures.json`, `ground_truth.json` |
| Offline image diagnostics | `backend/app/workbench.py` (`POST /api/analyze`) | Implemented; UI removed, endpoint retained | HSV bounds/contours/pixel diagnostics |
| Asset Library | `backend/app/assets.py` + `docs/ASSETS.md` | Implemented; provenance-rich manifests, GrabCut previews | 11 asset endpoints, manifests/checksums |

### 1.2 Existing API surface (read/write classification)

**Read-only observation/system**
- `GET /api/health`
- `GET /api/windows`
- `GET /api/fixtures`, `GET /api/fixtures/goblin`
- `POST /api/capture` (read-only capture; optional `recognize`)
- `POST /api/analyze` (offline image diagnostic; no client mutation)
- `GET /api/bridge/health`, `GET /api/bridge/state`, `GET /api/bridge/events`
- `GET /api/input/state`, `GET /api/input/goblin/status` (status telemetry)
- `POST /api/input/coordinates` (coordinate resolution; no input)
- Asset read endpoints: `GET /api/assets/windows`, `GET /api/assets`, asset files/contact sheet

**Input / mutation (must stay outside agent read-only tools in early phases)**
- `POST /api/input/config`, `POST /api/input/stop`, `POST /api/input/action`
- `POST /api/input/goblin/start`, `POST /api/input/goblin/stop`
- Asset write endpoints: capture/import/preview/create/patch/retry

### 1.3 Existing skills and knowledge

- **Skill:** `.opencode/skills/vision-studio/` with `SKILL.md` + references for architecture,
  setup/capture, recognition, input/history. Current skill is engineering guidance for this repo;
  there are no versioned reusable agent skill contracts yet.
- **Experiment ledger:** `backend/app/experiment_log.py` + `logs/experiments.jsonl` (Git-ignored).
  Append-only JSONL; 15 records currently (13 accepted, 2 rejected), CLI `summary`/`list`.
  Fields: id, status, tags, observation, problem, hypothesis, alternatives, decision, experiment,
  validation, before/after metrics, notes, extra. It records engineering experiments, not agent
  episodes/traces.
- **Knowledge registry:** `experiments/knowledge/knowledge.json` (schema v1, 48 entries) +
  `harness/knowledge.py` validator/report. Eight types: research_finding, algorithm_description,
  hypothesis, validated_finding, failed_approach, known_limitation, architectural_decision,
  open_question. Enforces observation/interpretation separation, source refs, limitations, and
  experiment refs for validated findings/failed approaches. Currently linked to `color-distance-v1`.
- **Offline experiment harness:** `experiments/harness/` (fixtures, config, metrics, diagnostics,
  report, runner, knowledge, CLI). Versioned JSON configs/results, deterministic synthetic fixtures,
  baseline regression. Isolated from live capture/input by design.
- **Research notes:** `docs/research/upstream-architecture-study.md`,
  `docs/research/phase-2-learning-report.md` (untracked, pre-existing).
- **Tools directory:** only `tools/input_test_window.py` (controlled Win32 message test window).

### 1.4 Existing control/automation capabilities (not agent tools yet)

- Generic input layer `backend/app/input.py`: `DesktopInput`, `WindowInput`, `InputManager`
  (dry-run default, explicit arming, foreground validation, button release on error, log),
  `ClickLoopRunner`, `LoopDecision`/`LoopStatus`.
- Smooth human-like motion `mouse_motion.py`; remote click targeting correction in
  `GoblinClickService`.
- Application loop `interaction.py`: capture → XP watch → detect → UpText gate → click → combat
  hold → breaks → opportunistic bone loot; `GoblinSession` feed/stats.
- Human-like breaks and combat pacing; estimated kills from XP delta remain unreliable (loot paused).

### 1.5 RuneLite bridge POC: implemented vs synthetically tested vs live-verified

| Layer | Implemented | Synthetically tested | Live-verified |
|---|---|---|---|
| Java plugin build + sideload | Source, `build.ps1`, `run_dev_client.ps1`, jar install | — | Side-load log + plugin start log in developer-mode client |
| HTTP endpoints | `/health`, `/state`, `/events`, GET-only, loopback-only | — | `/health` ok, `/state` fresh, sequence incrementing, `/events` envelope |
| Snapshot schema | canvas/camera/mouse/player/NPCs/players/ground items/skills/inventory/equipment/menu/events | Synthetic snapshots in 8 Python tests | Login-screen snapshot: canvas `765×503`, screen origin `(917,323)`, `LOGIN_SCREEN`, empty world lists |
| Client-thread snapshot cache | `BeforeRender`/`ClientTick`/`GameTick`; 250 ms throttle | — | Fixed `must be called on client thread`; live snapshots observed |
| Canvas→client mapping | `canvas_to_client_point` | Unit test | Live: canvas origin `(917,323)` + client bounds `(913,296,804,534)` → offset `(4,27)` |
| Python provider/freshness/fallback | `PluginBridgeClient`, `PluginStateProvider`, `FallbackStateProvider` | 8 tests (fresh/stale/offline/fallback/errors) | `PluginBridgeClient` live read; provider freshness live via `/api/bridge/state` |
| Vision Studio bridge routes | `/api/bridge/{health,state,events}` | Route test with fake client | Live `reachable=true`, `fresh=true`, summary at `LOGIN_SCREEN` |
| In-game NPC/target HP/ground items/XP/menu/events | Plugin getters/events + summary normalization | Synthetic summary/event tests | **Not yet live-verified in-game**; existing normal in-game client was left running; dev client was at login screen |
| Real target/death/loot accuracy or CV parity | Provider seam only | — | **Not verified** |
| Multi-client | Port override property/env | — | Not tested; one dev client only |

**Conclusion:** the bridge is a solid read-only state-source POC, not yet a proven in-game source of
truth. The smallest next validation is a logged-in developer-mode snapshot/parity run, not more
plugin features.

---

## 2. Gaps and reuse opportunities

### 2.1 Gaps blocking a goal-oriented agent harness

1. **No discoverable tool registry** — capabilities are functions/modules/HTTP routes with ad-hoc
   dict payloads; no typed tool contracts, discovery, permissions, or invocation telemetry.
2. **No normalized observation envelope** — bridge snapshots, CV detections, OCR results and asset
   metadata each have different shapes; provenance/freshness/uncertainty are not uniform.
3. **No semantic world state** — `summarize_snapshot()` is a flat summary; no entity identity,
   spatial relationships, observed/inferred/domain-knowledge separation, or explicit uncertainty.
4. **No task/objective/acceptance-criteria model** — goblin behavior is a hardcoded loop; no
   lifecycle, planning hierarchy, verification, recovery, or human-intervention policy.
5. **No reusable skill contracts** — auth/login/logout, combat hold, looting and navigation-like
   behaviors are code paths, not versioned contracts with preconditions/effects/verification.
6. **No episodic memory** — session feed is an in-memory deque; ledger records experiments, not
   task episodes/traces; knowledge registry has no agent-skill/episode links.
7. **No controlled simulator or agent benchmark** — offline harness evaluates CV algorithms, not
   goal decomposition, spatial reasoning, planning, tool selection, recovery or retention.
8. **Bridge live coverage gap** — in-game payloads and target/death accuracy are unverified live;
   no CV-vs-plugin parity diagnostic exists.
9. **No MCP compatibility layer** — tool schemas do not exist yet to export/evaluate; no framework
   should be adopted before the canonical in-process contract is stable.
10. **Provider boundary is blurry** — `AppServices` mixes environment hooks, services and input;
    agent core must not import Windows/CV/RuneLite/network modules.

### 2.2 Reuse before new abstractions

- **Reuse `StateProvider`/`ProviderResult`** as the environment adapter contract; add an OpenCV
  adapter later and wrap existing `PluginStateProvider`/`FallbackStateProvider` rather than
  replacing them.
- **Reuse `experiment_log`** for engineering decisions/baselines and **`harness/knowledge.py`**
  for evidence rules/observation-vs-interpretation separation; extend schemas rather than creating
  a parallel knowledge store.
- **Reuse offline harness patterns** (versioned JSON configs, deterministic fixtures, metrics,
  diagnostics, baseline regression, generated reports) for the agent benchmark instead of a new
  evaluation framework.
- **Reuse `heldout_v0.5` / fixtures** for read-only perception validation; no new private captures
  needed for the first benchmark.
- **Reuse existing input safety** later; do not duplicate or bypass `InputManager` gates.
- **Keep stdlib + pinned dependencies**; no MCP SDK/planner/LLM framework yet.

---

## 3. Architecture proposal (Phase B/C)

### 3.1 Layers and ownership

```text
Environment adapters (outside reusable core)
  RuneLite plugin bridge -> PluginBridgeClient / PluginStateProvider
  OpenCV capture + detection + OCR (existing modules)
  Controlled navigation simulator
        │  normalized observations
        ▼
Agent core (pure Python, environment-agnostic, no cv2/win32/network imports)
  contracts      Observation, Fact, Entity, WorldState, Task, Plan, SkillContract, Episode
  tool registry  ToolSpec, ToolResult, permissions, freshness, provenance, telemetry
  world model    observation merge -> semantic world state + uncertainty
  planning       goal decomposition, hierarchical plan, precondition/postcondition checks
  verification   step-level and objective-level acceptance criteria
  memory         episodic store + knowledge-registry bridges
        │  tool calls (read-only observation / knowledge / diagnostics / simulation)
        ▼
Thin interfaces
  FastAPI /api/agent/* (discovery + invoke, local-only)
  Optional MCP adapter later (JSON-RPC over local stdio/HTTP)
```

**Proposed locations (not created yet):**
- `backend/app/agent/` (or top-level `agent_core/`) — pure reusable core; stdlib-only.
- `backend/app/providers/` — environment adapters: `runelite.py` (wraps existing bridge),
  `opencv.py` (wraps existing capture/detect/OCR), `simulator.py` (navigation world).
- `experiments/agent_nav_v1/` — deterministic benchmark configs/scenarios/results/reports.
- `logs/agent/` (Git-ignored) — tool telemetry + episodic traces; benchmark artifacts persist under
  `experiments/agent_nav_v1/results/` like the existing harness.
- `experiments/knowledge/knowledge.json` — extend with agent skill/environment/episode-linked
  knowledge (backward-compatible schema evolution), or add a sibling registry validated by the
  same `harness/knowledge.py` rules if strict separation is preferred.

**Non-negotiables:** frozen v0.5 artifacts/math untouched; plugin stays read-only; real input stays
behind existing dry-run/arming/foreground gates and is not exposed as an agent tool in early
milestones; environment-specific code never enters agent core.

### 3.2 Dependency direction

```text
agent core  <-  provider adapters  <-  existing backend modules / plugin / simulator
API routes  ->  agent core (thin)
experiments ->  agent core + simulator adapter (no live input/capture)
```

No core imports from `backend.app.windows`, `capture`, `input`, `recognition`, `runelite_bridge`,
`cv2`, `numpy` or FastAPI. Providers translate into core dataclasses.

---

## 4. Tool registry specification (Phase B)

### 4.1 `ToolSpec` (discoverable contract)

```json
{
  "name": "observe.bridge_snapshot",
  "version": "1.0.0",
  "title": "Read RuneLite bridge snapshot",
  "description": "Returns the latest read-only normalized snapshot from the local bridge.",
  "category": "observation",
  "input_schema": {
    "type": "object",
    "properties": {"max_age_ms": {"type": "integer", "minimum": 0}},
    "additionalProperties": false
  },
  "output_schema": {
    "type": "object",
    "properties": {
      "observation_id": {"type": "string"},
      "game_state": {"type": ["string", "null"]},
      "fresh": {"type": "boolean"},
      "world": {"type": "object"}
    },
    "required": ["observation_id", "fresh"]
  },
  "permissions": ["observe.bridge"],
  "side_effects": "none",
  "freshness": {"max_age_ms": 1500, "stale_behavior": "reject_or_flag"},
  "provenance": {"source": "runelite_plugin", "schema_version": 1},
  "timeout_ms": 1500,
  "idempotent": true,
  "errors": ["INVALID_ARGUMENTS", "PERMISSION_DENIED", "NOT_FRESH", "PROVIDER_UNAVAILABLE"]
}
```

Requirements:
- **Typed inputs/outputs:** JSON Schema subset at API/MCP edge; core validates against dataclasses
  and a minimal schema validator (no new dependency). Unknown fields rejected by default.
- **Structured errors:** `{code, message, retryable, details, cause?}` with stable codes:
  `INVALID_ARGUMENTS`, `PERMISSION_DENIED`, `NOT_FRESH`, `PROVIDER_UNAVAILABLE`, `TIMEOUT`,
  `NOT_FOUND`, `CONFLICT`, `UNSUPPORTED`, `INTERNAL`.
- **Capability descriptions:** name, version, title, description, category, tags/capabilities.
- **Observation provenance:** every observation/result carries provider/tool/version/method,
  source timestamp, receipt time, sequence/frame id, coordinate space, artifact/plugin schema hash.
- **State freshness:** tool declares max age/stale behavior; result always includes `fresh`,
  `age_ms`, `observed_at_ms`, `source`; stale data is never silently treated as current.
- **Execution permissions:** tool declares required permissions; registry checks a policy context.
  Initial permission sets: `observe.bridge`, `observe.cv`, `read.knowledge`, `read.ledger`,
  `diagnose.local`, `simulate`. Real input permissions (`input.mouse`) are not registered in M1.
- **Invocation telemetry:** append-only JSONL (and bounded in-memory ring): call_id, trace_id,
  task_id, step_id, tool name/version, args digest, permission decision, status/error code,
  started/ended, duration, observation_ids, freshness, provenance summary, truncated/redacted args.
  Args are hashed by default; sensitive values never logged.

### 4.2 Registry behavior

- `register(spec, handler)` validates unique name+version, schemas, category and permission names.
- `discover(category=None, permission=None, query=None)` returns deterministic sorted specs.
- `invoke(name, args, context)` → validate args → permission check → timeout → handler → validate
  result envelope → attach provenance/freshness/telemetry → return `ToolResult`.
- `ToolResult` envelope: `{ok, data, error, observation_ids, provenance, freshness, telemetry_id,
  warnings}`. Handlers return data or raise typed `ToolError`; registry never lets raw exceptions
  escape as unstructured errors.

### 4.3 Initial tool set (read-only/diagnostic/simulation only)

| Tool | Category | Permission | Source |
|---|---|---|---|
| `observe.bridge_snapshot` | observation | `observe.bridge` | Existing `PluginStateProvider` + `summarize_snapshot` |
| `observe.cv_frame` / `observe.uptext` / `observe.xp` | observation | `observe.cv` | Existing capture/detect/OCR (later adapter) |
| `knowledge.search` / `knowledge.get` | knowledge | `read.knowledge` | `experiments/knowledge/knowledge.json` |
| `ledger.summary` / `ledger.list` | knowledge | `read.ledger` | `backend/app/experiment_log.py` |
| `diagnose.bridge_health` | diagnostic | `diagnose.local` | `/health` + provider status |
| `diagnose.provider_parity` | diagnostic | `diagnose.local` | Plugin snapshot vs CV/heldout observations (later) |
| `diagnose.fixtures` | diagnostic | `diagnose.local` | Existing harness fixture validation |
| `sim.reset` / `sim.observe` / `sim.move` | simulation | `simulate` | Controlled navigation simulator (M2/M3) |

No `input.*` tools in the first registry. If added later, they require the existing
`InputManager` armed/dry-run/foreground checks and a separate explicit human grant; the agent core
must never arm input automatically.

### 4.4 MCP compatibility evaluation

- **Mapping:** `ToolSpec` maps cleanly to MCP `tools/list` (`name`, `description`, `inputSchema`,
  optional `outputSchema`) and `tools/call` (`name`, `arguments` → content + structured content).
- **Metadata:** permissions, freshness, provenance and telemetry are out-of-band policy metadata;
  MCP is transport, not a safety model. The in-process registry remains canonical.
- **Recommendation:** defer an MCP adapter until the registry/tool schemas are stable and tested.
  Then add a thin local stdio adapter exposing only read-only/diagnostic/simulation tools; no new
  framework dependency, no network listener beyond loopback, no input tools. Record an ADR before
  adopting MCP SDK/serialization details.

---

## 5. World-state schema (Phase C)

### 5.1 Normalized observation

```json
{
  "observation_id": "obs_...",
  "source": "runelite_plugin | opencv | simulator | knowledge",
  "provider": "PluginStateProvider",
  "tool": "observe.bridge_snapshot",
  "tool_version": "1.0.0",
  "method": "plugin_snapshot",
  "observed_at_ms": 0,
  "received_at_ms": 0,
  "sequence": 0,
  "age_ms": 0,
  "fresh": true,
  "stale_after_ms": 1500,
  "coordinate_space": "canvas | client | desktop | sim_grid",
  "provenance": {"plugin_version": "0.1.0", "schema": 1, "artifact_sha256": null},
  "payload": {},
  "confidence": 1.0,
  "uncertainty": {},
  "errors": []
}
```

### 5.2 Semantic world state

```json
{
  "schema_version": 1,
  "state_id": "ws_...",
  "created_at_ms": 0,
  "environment": "sim_nav_v1 | runelite_bridge | opencv_frame",
  "tick": null,
  "freshness": {"fresh": true, "oldest_source_age_ms": 0, "stale_sources": []},
  "coordinate_frames": {"canvas": {"width": 765, "height": 503}, "client": {"left": 913, "top": 296}},
  "agent": {
    "entity_id": "player",
    "position": {"space": "sim_grid", "x": 0, "y": 0},
    "activity": "idle",
    "attributes": {}
  },
  "entities": [
    {
      "entity_id": "npc:12",
      "kind": "npc | player | ground_item | landmark | obstacle | destination",
      "label": "Goblin",
      "position": {"space": "canvas", "x": 300, "y": 250},
      "attributes": {"health_fraction": 0.2},
      "last_seen_ms": 0,
      "observed_by": ["obs_..."],
      "confidence": 1.0,
      "uncertainty": {"position_px": 12}
    }
  ],
  "relations": [{"type": "targeting", "subject": "player", "object": "npc:12", "confidence": 1.0}],
  "facts": [
    {
      "fact_id": "f_...",
      "subject": "npc:12",
      "predicate": "alive",
      "value": true,
      "epistemic_kind": "observed | inferred | domain_knowledge",
      "status": "supported | uncertain | contradicted",
      "confidence": 1.0,
      "evidence_refs": ["obs_..."],
      "knowledge_refs": [],
      "observed_at_ms": 0,
      "expires_at_ms": 0,
      "derivation": null
    }
  ],
  "uncertainty": {
    "global_confidence": 1.0,
    "stale_fields": [],
    "conflicts": [],
    "missing_observations": []
  },
  "provenance": {"observation_ids": ["obs_..."], "providers": ["runelite_plugin"]}
}
```

Rules:
- **Observed facts** come directly from observations (plugin getter/event, CV/OCR, simulator
  observation) with evidence refs and timestamps.
- **Inferred facts** are produced by explicit rules/models with `derivation` (e.g., “target is
  dead” from `is_dead`/despawn/hitsplat sequence, not from XP threshold alone) and confidence.
- **Human/domain knowledge** is referenced from `experiments/knowledge/knowledge.json` via
  `knowledge_refs`; it is never presented as a live observation.
- Conflicts/stale fields are explicit; merging prefers fresh direct observations and records
  contradictions instead of silently overwriting.
- Entity identity: stable keys per provider (`npc:<index>` for plugin, track IDs for CV, IDs for
  simulator); provider-specific identities map into the same schema.

---

## 6. Task lifecycle and skill contracts (Phase C)

### 6.1 Task/objective model

```json
{
  "task_id": "task_...",
  "objective": "Reach destination B and verify arrival",
  "environment": "sim_nav_v1",
  "constraints": {"max_steps": 40, "max_human_interventions": 1, "forbidden_actions": []},
  "permissions": ["observe", "simulate"],
  "acceptance_criteria": [
    {"id": "ac_1", "type": "predicate", "expr": "agent.location == destination_B", "required": true},
    {"id": "ac_2", "type": "verification", "expr": "observe confirms destination_B", "required": true}
  ],
  "deadline_ms": null,
  "metadata": {}
}
```

### 6.2 Lifecycle states

```text
created -> validated -> planned -> executing -> verifying -> succeeded
                                      |            |
                                      v            v
                                  recovering <- failed
                                      |
                                      v
                              needs_human / aborted
```

- **Validate:** permissions, objective/acceptance criteria, initial observation freshness.
- **Plan:** hierarchical decomposition: Goal → Subgoal(s) → Step(s); each step has tool, args,
  preconditions, expected observation/postcondition, fallback, verification.
- **Execute:** tool registry call with telemetry; update world state from observations.
- **Verify:** step postconditions and final acceptance criteria evaluated separately; objective
  completion is never inferred from “all tools returned ok.”
- **Recover:** unexpected state/failed step triggers bounded retry/re-observe/replan; repeated
  failure or missing permission/ambiguous state escalates to `needs_human` with explicit reason.
- **Record:** episode (initial/final state, plan, tool calls, observations, errors, human
  interventions, outcome, lessons) persisted as episodic memory; aggregated findings can be
  promoted to the knowledge registry/experiment ledger with evidence links.

### 6.3 Skill contract

```json
{
  "skill_id": "skill.navigate_to_landmark",
  "version": "1.0.0",
  "preconditions": ["agent.location known", "destination resolved"],
  "parameters": {"destination": "string", "max_steps": "integer"},
  "steps": ["observe", "plan_route", "execute_step", "verify_arrival"],
  "effects": ["agent.location == destination"],
  "verification": ["observation confirms location"],
  "failure_modes": ["path blocked", "stale map", "landmark missing"],
  "human_intervention": "when no safe route exists or permissions missing",
  "environment_scope": "sim_nav_v1"
}
```

Skills are versioned, discoverable and independently testable; later existing behaviors
(auth login/logout, gated attack, looting) can be wrapped as skills only where permissions and
verification are explicit.

### 6.4 Episodic memory

- Per-episode JSONL under `logs/agent/episodes.jsonl` (Git-ignored) with schema version, task,
  environment, seed, plan, tool telemetry ids, state digests, outcome, human interventions,
  duration, failure/recovery notes.
- Cross-session retention is measured by comparing independent sessions with memory enabled vs
  disabled (same benchmark scenarios/seeds); retained knowledge must be validated (not just
  stored), with failed approaches preserved.

---

## 7. First reproducible agent benchmark (Phase D)

### 7.1 Controlled destination-navigation simulator

Propose `experiments/agent_nav_v1/` (offline, deterministic, no live input/capture):
- Grid/graph world with named regions/landmarks, walls/doors, teleport/one-way transitions,
  destination markers, optional partial observability/fog and sensor uncertainty.
- Tools: `sim.reset`, `sim.observe`, `sim.move`, `sim.interact` (e.g., open door), `sim.verify`.
- Deterministic seeds and JSON scenario configs; results/reports persisted like existing harness.
- Environment-specific adapter only; agent core sees normalized observations/world state.

### 7.2 Scenario suite (initial ~10 tasks)

| Tier | Scenario | Evaluates |
|---|---|---|
| T1 | Direct route to adjacent landmark | Basic spatial reasoning, tool selection |
| T1 | Multi-leg route via intermediate landmark | Goal decomposition |
| T2 | Blocked direct path requiring detour/door | Recovery/replanning |
| T2 | Misleading/stale observation requiring re-observe | Freshness/uncertainty handling |
| T2 | Tool/provider temporarily unavailable | Structured error handling/fallback |
| T3 | Ambiguous landmark/conflicting observations | Human intervention/escalation |
| T3 | Sequence objective (visit A then B, return) | Hierarchical plan/verification |
| T3 | Cross-session retention (same scenario, memory vs cold) | Knowledge retention across sessions |

### 7.3 Baselines and metrics

Baselines: (a) greedy reactive (no plan), (b) flat planner, (c) hierarchical planner with
verification/recovery. Metrics:
- objective completion rate; plan correctness (valid next step / invalid action count);
- tool selection accuracy and call efficiency; path optimality/spatial reasoning;
- recovery rate after injected unexpected state; human interventions per task;
- cross-session retention delta (warm vs cold sessions);
- component-level tests (planner/preconditions/verification/registry) reported separately from
  objective-level benchmark outcomes.

**Perception validation (read-only):** validate normalized observations/world-state mapping
against existing manual game captures (`experiments/heldout_v0.5/` with `ground_truth.json`,
`experiments/fixtures/v1/`) and the live bridge snapshot at login screen; do not send input or
tune on held-out data. In-game plugin fields require a separate live logged-in verification pass.

### 7.4 Continuous learning loop

Reuse: Observe → Baseline → Hypothesize → Experiment → Validate → Decide → Retain → Repeat.
Every benchmark change records baseline metrics, hypothesis, experiment config, validation
(component vs objective), decision, and retains failed approaches in the experiment ledger and
knowledge registry. Benchmark acceptance is not claimed until measured and persisted.

---

## 8. Phased roadmap and smallest useful milestone

### M1 — Smallest useful milestone: **Read-only Agent Tool Surface v0**
Goal: prove the tool architecture end-to-end on existing read-only capabilities with minimal new
code and zero input/game risk.

Scope:
1. Pure agent-core package: `ToolSpec`, `ToolResult`, structured errors, permission context,
   provenance/freshness fields, registry with validation/discovery/invocation, JSONL telemetry.
2. Minimal normalized `Observation` envelope + one bridge adapter wrapping existing
   `PluginStateProvider`/`summarize_snapshot`.
3. Register first read-only tools: `knowledge.search`, `knowledge.get`, `ledger.summary`,
   `ledger.list`, `diagnose.bridge_health`, `observe.bridge_snapshot` (and optionally
   `diagnose.fixtures`).
4. Expose local discovery/invoke routes: `GET /api/agent/tools`, `POST /api/agent/tools/{name}`
   (read-only permission only).
5. Tests for schemas, permissions, structured errors, freshness/stale/offline, telemetry,
   discovery/invoke, and knowledge/ledger retrieval. Live-check against the running bridge at
   login screen.

Explicitly out of M1: world-state planner, simulator, episodic memory, MCP adapter, any input
tool, any frozen recognition change.

**Why this is smallest useful:** it establishes the contract seam, permission/freshness/provenance
discipline and observability on top of already-verified components, and gives immediate diagnostic
value without waiting for a planner or simulator.

### M2 — World-state + provider parity
- Add normalized observation/world-state merge with observed/inferred/domain-knowledge separation
  and uncertainty.
- Add OpenCV `StateProvider` adapter and plugin-vs-CV parity diagnostics; validate against
  `heldout_v0.5`/fixtures read-only.
- Live in-game bridge validation on a developer-mode client (NPCs/target/ground items/XP/events).
- Record parity metrics and limitations in ledger/knowledge.

### M3 — Simulator benchmark v1 + task lifecycle
- Implement deterministic navigation simulator and scenario suite.
- Add task/objective/acceptance-criteria lifecycle, hierarchical planner baseline, verification,
  recovery/human-intervention policy, and benchmark runner/report.
- Persist baseline metrics; distinguish component-level vs objective-level validation.

### M4 — Skill contracts + episodic memory + retention
- Extract reusable skill contracts (navigation/observe/verify) and episodic store.
- Add cross-session retention experiments and knowledge-registry promotion with evidence links.
- Evaluate failed approaches and record them.

### M5 — Optional MCP adapter + later live integration
- Evaluate thin local MCP adapter over stable registry schemas (read-only/diagnostic/simulation).
- Only after explicit approval, wrap existing gated input/auth/combat/loot flows as skills behind
  existing safety/permission controls; multi-client scheduling remains a separate milestone.

---

## 9. Open decisions / risks

1. **Core location/naming:** `backend/app/agent/` vs top-level `agent_core/`. Recommendation:
   `backend/app/agent/` for import simplicity with tests, but enforce no environment imports via
   import-boundary tests.
2. **Knowledge registry evolution:** extend `knowledge.json` schema v2 with agent entry types vs
   sibling registry validated by shared code. Decide before M2/M4; preserve existing 48 entries.
3. **Bridge in-game validation:** need a logged-in developer-mode client run; existing in-game
   normal client should not be restarted without explicit authorization.
4. **Benchmark simulator scope:** start with deterministic grid/landmark graph, no LLM dependency;
   keep planner baseline deterministic and inspectable.
5. **Permissions model:** simple capability sets + policy context in M1; do not claim security
   isolation until human-grant/arming integration is designed.
6. **Detection/compliance:** bridge remains read-only loopback local POC; not stealth/ToS approval.
7. **No new dependencies:** stdlib-only core + existing pinned stack; MCP SDK only if adapter
   evaluation justifies it later.
