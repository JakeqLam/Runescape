# QH-001 Quest Reasoning and Evaluation Harness

A clean-room, standard-library-only Python package for offline quest reasoning and evaluation.
It is isolated from live capture, input, authentication, network, plugin and game-client code.
No WaspQuests source, assets or game data is copied or imported; the upstream GPLv3 repository
was inspected statically for architectural comparison only (`docs/research/qh-001-waspquests-architecture.md`).

## What it provides

| Module | Responsibility |
|---|---|
| `contracts.py` | Immutable evidence/fact/state contracts (`EvidenceRef`, `BlockMeta`, `SemanticFact`, `StateView`, inventory/entity/spatial/dialogue blocks, diagnostics, canonicalization/hash helpers) |
| `predicates.py` | Validated JSON predicate DSL evaluated with three-valued logic (`true` / `false` / `unknown`) and evidence ids; unknown is never satisfied |
| `dialogue.py` | Deterministic clean-room dialogue topic/option comprehension with abstention; consumes transcribed text, performs no pixel OCR and selects/clicks nothing |
| `interpreter.py` | Fail-closed observation validation/normalization into `StateView`: payload hash, freshness TTL, duplicate/conflict gates, item/entity/spatial/dialogue parsing, signals and passive action acknowledgement |
| `objectives.py` | Typed `ObjectiveSpec` / `StepSpec` loaded from declarative JSON: prerequisites, optional `when` applicability conditions, step preconditions, independent completion predicates, expected observations and separate whole-objective completion |
| `session.py` | `QuestSession` progression engine + `QuestStateStore` persistent state (completed and resolved-skipped steps, attempts, seen dialogue topics, monotonic completion, revision/history, atomic JSON save/load) |
| `dataset.py` | Versioned episode manifest loading with SHA-256 verification and schema checks |
| `evaluation.py` | Episode runner, expected-annotation comparison, metrics aggregation, action-acknowledgement baseline and raw-observation baseline |
| `runner.py` | Benchmark orchestration, result JSON, baseline regression check and Markdown report |
| `__main__.py` | `python -m experiments.quest_harness run-benchmark ...` CLI |

## Contracts in brief

- **Typed objective:** `ObjectiveSpec` has `objective_id`, `version`, `quest_id`, `preconditions`, `dialogue_topics`, ordered `StepSpec`s and a separate `completion` predicate. Provenance/license fields are required.
- **Declarative predicates:** `all`, `any`, `not`, `always`, `never`, `has_item`, `world_equals`, `signal_equals`, `signal_at_least`, `signal_in`, `quest_status_in`, `skill_at_least`, `entity_present`, `entity_near`, `in_region`, `at_position`, `plane_is`, `tile_reachable`, `dialogue_active`, `dialogue_topic`, `dialogue_topic_seen`, `dialogue_option_contains`.
- **Independent completion:** a step completes only when its own `completion` predicate evaluates `true` against semantic state. Reported action acknowledgements are diagnostic only (`action_ack_without_completion`). Objective completion uses the separate whole-objective predicate and is never inferred from finishing a step list.
- **Conditional progression:** `when: false` resolves a step as persistently skipped once encountered; `when: unknown` blocks; preconditions distinguish false (`blocked_preconditions`) from unknown (`blocked_unknown`). Evaluated completion takes precedence over applicability, so already-satisfied goals are recorded truthfully. A `when: false` skip is persisted so branches do not reactivate after items are consumed later.
- **Persistent state:** `QuestStateStore` stores objective identity/version, completed/skipped step records with observation/evidence ids, attempts, seen dialogue topics, whole-objective completion record, revisions and bounded history. `save()` writes JSON via temporary file + atomic replace; `from_json()`/`load()` re-validate objective compatibility and step ids.
- **Evidence-backed diagnostics:** every `PredicateResult` and `Diagnostic` carries observation evidence ids; blocked decisions include nested predicate trees and details in the persisted result JSON.

## Observation policies

- `VERIFIED_POLICY` (default): validates payload SHA-256, freshness TTL, future timestamps, duplicate slots, duplicate entity ids, malformed spatial payloads, confidence thresholds, canonical item/region names and dialogue comprehension abstention.
- `RAW_POLICY`: deliberately naive negative baseline used only in the benchmark. It disables freshness/integrity/conflict/normalization/abstention checks to quantify their value.

## Commands

```powershell
# Validate/run the Cook's Assistant benchmark (see cooks_assistant_quest_v1)
uv run --locked python -m experiments.cooks_assistant_quest_v1.run

# Generic harness CLI
uv run --locked python -m experiments.quest_harness run-benchmark `
  --manifest experiments/cooks_assistant_quest_v1/fixtures/manifest.json `
  --output experiments/cooks_assistant_quest_v1/results/latest.json `
  --report experiments/cooks_assistant_quest_v1/results/report.md `
  --baseline experiments/cooks_assistant_quest_v1/results/baseline.json
```

## Boundaries and limitations

- Pure offline module: no imports of `backend`, capture, input, OpenCV, NumPy, network, plugin or client code; enforced by `opencvbot/tests/test_quest_harness.py`.
- Structured observations and transcribed dialogue only. It does not detect items/entities/landmarks from pixels or transcribe real OCR.
- No actuation/click/key input exists in any contract; `action_hint` is non-executable guidance text.
- Predicate vocabulary and progression model are intentionally small and explicit; unsupported concepts should be added with tests rather than hidden in callbacks.
