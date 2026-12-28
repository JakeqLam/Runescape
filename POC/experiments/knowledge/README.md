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

- Registry: 80 entries covering all eight categories (16 research findings, 8 algorithms, 6 hypotheses,
  11 validated findings, 4 failed approaches, 11 limitations, 10 architectural decisions, 14 open questions).
- Linked experiments: `color-distance-v1`, `color-generalization-v1`, `illumination-robustness-v1`,
  `crosscode-login-handler-v1`, `crosscode-environment-observations-v1` and
  `opencvbot-target-lens-targeting-v1`.
- Cross-codebase login-handler validation entries (`XC-RF-001`/`XC-RF-002`, `XC-VAL-001`/`XC-VAL-002`,
  `XC-FAIL-001`, `XC-ADR-001`, `XC-LIM-001`, `XC-HYP-001`, `XC-Q-001`/`XC-Q-002`) link the
  repository recovery, architecture comparison, real login-frame fixtures, environment capability map
  and learning assessment to `docs/research/crosscode-login-handler-integration-report.md`. The
  feature branch adds these entries on top of the 67-entry baseline; the concurrently developed
  recovery registry (86 entries) remains isolated in `Runescape-poc-recovery`.
- Note: `backend/tests/test_experiment_harness.py` still expects only `color-distance-v1` in its
  repository-knowledge assertion; that failure predates this contribution (committed phase-3
  experiment results already added two more IDs). The registry itself validates cleanly with all six
  experiments discovered.
- Classic fixed-mode validation entry `XC-VAL-005` links the 765x503 live repeat validation,
  the full-client-frame layout-exclusion fix and report Addendum 3.
- ENV-001 discovery entries (`RF-007`..`RF-012`, `ADR-008`, `LIM-008`/`LIM-009`, `Q-007`..`Q-012`)
  link the environment-understanding architecture to `docs/research/env-001-environment-architecture.md`.
- RuneLite developer-mode Jagex Account auth discovery (`RF-013`, `ADR-009`, `LIM-010`) links the
  official `net.runelite:jagexauth:0.3` compatibility finding and manual-operator launch procedure
  to `docs/RUNELITE_AUTH_DEV_MODE.md`; `RF-014` records the live in-game bridge snapshot/event
  validation after manual operator authentication.
- Humility rule: results from one synthetic fixture set are observations within that scope; they are not
  proof of general camera/game performance.
