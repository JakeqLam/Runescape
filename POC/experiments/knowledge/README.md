# Offline CV Knowledge Registry

`knowledge.json` is the persistent, machine-validated research memory. `REPORT.md` is generated from it.

## Entry types

All eight required categories are represented:

1. `research_finding` — documented/statically validated upstream engineering facts.
2. `algorithm_description` — implemented mathematical methods and their assumptions.
3. `hypothesis` — falsifiable expectations, including refuted ones.
4. `validated_finding` — observations backed by persisted experiment result files.
5. `failed_approach` — negative results preserved so they are not silently repeated.
6. `known_limitation` — scope, data, dependency and measurement limitations.
7. `architectural_decision` — choices for the offline research infrastructure.
8. `open_question` — prioritized unresolved questions.

## Evidence rules

- Every entry separates `statement`, `observation`, `interpretation`, and `limitations`.
- `evidence_kind` is either `observation` or `interpretation`.
- Every `validated_finding` must:
  - have `evidence_kind: "observation"` and a non-empty `observation`;
  - reference at least one discovered experiment result via `experiment_refs`;
  - have non-empty `limitations`;
  - use status `supported`, `refuted`, or `inconclusive`.
- Every `failed_approach` must reference an experiment and preserves the negative result.
- Experiment IDs are discovered from persisted result JSON documents under `experiments/` (schema v1 with
  `experiment.id` and `aggregate`). A reference to an unknown experiment fails validation.

## Commands

```powershell
uv run --locked python -m experiments.harness knowledge validate `
  --registry experiments/knowledge/knowledge.json
uv run --locked python -m experiments.harness knowledge report `
  --registry experiments/knowledge/knowledge.json `
  --output experiments/knowledge/REPORT.md
```

Validation and the persistent registry are covered by `backend/tests/test_experiment_harness.py`.

## Current state

- Registry: 67 entries covering all eight categories (14 research findings, 8 algorithms, 5 hypotheses,
  6 validated findings, 3 failed approaches, 10 limitations, 9 architectural decisions, 12 open questions).
- Linked experiment: `color-distance-v1` (`experiments/color_distance_v1/results/latest.json`).
- ENV-001 discovery entries (`RF-007`..`RF-012`, `ADR-008`, `LIM-008`/`LIM-009`, `Q-007`..`Q-012`)
  link the environment-understanding architecture to `docs/research/env-001-environment-architecture.md`.
- RuneLite developer-mode Jagex Account auth discovery (`RF-013`, `ADR-009`, `LIM-010`) links the
  official `net.runelite:jagexauth:0.3` compatibility finding and manual-operator launch procedure
  to `docs/RUNELITE_AUTH_DEV_MODE.md`; `RF-014` records the live in-game bridge snapshot/event
  validation after manual operator authentication.
- Humility rule: results from one synthetic fixture set are observations within that scope; they are not
  proof of general camera/game performance.
