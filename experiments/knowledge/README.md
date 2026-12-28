# Experiment Knowledge Registry

`knowledge.json` is the persistent, machine-validated research memory reconciled from the archived
`POC/experiments/knowledge/` registry (80 entries), the relocated 18 `QH-*` entries created for
QH-001, 9 QH-002 grounded-observation entries (`QH2-*`), 7 TI-001 entries (`TI-*`), 7 TI-002 entries (`TI2-*`), 6 TI-003 entries (`TI3-*`), 5 TI-004 entries (`TI4-*`) and 5 TI-005 entries (`TI5-*`), for **137 entries** total; `REPORT.md`
is generated from it. `discover_experiment_ids()` scans the active root `experiments/` tree plus
archived `POC/experiments/` read-only so historical entries keep validating against their immutable
persisted results.

## Entry types

All eight categories are supported: `research_finding`, `algorithm_description`, `hypothesis`,
`validated_finding`, `failed_approach`, `known_limitation`, `architectural_decision`,
`open_question`.

## Evidence rules

- Every entry separates `statement`, `observation`, `interpretation` and `limitations`.
- Every `validated_finding` has `evidence_kind: "observation"`, non-empty `observation`,
  at least one `experiment_ref` discovered from persisted result JSON under `experiments/`, and
  non-empty `limitations`.
- Every `failed_approach` references an experiment and preserves the negative result.
- Experiment IDs are discovered from persisted result JSON documents under `experiments/`
  (schema v1 with `experiment.id` and `aggregate`). A reference to an unknown experiment fails
  validation.

## Commands

```powershell
uv run --locked python -m experiments.knowledge validate --registry experiments/knowledge/knowledge.json
uv run --locked python -m experiments.knowledge report --registry experiments/knowledge/knowledge.json --output experiments/knowledge/REPORT.md
```

Validation is also covered by `opencvbot/tests/test_quest_harness.py`.

## Relocation notes

- Phase A reconciliation merged the 80 archived POC entries with the 18 relocated QH entries into
  this root registry; cross-registry `related` links are restored.
- Source references to POC documents are retained with `POC/` paths where applicable.
- QH-001 measured results remain unchanged (`cooks-assistant-quest-harness-v1`); QH-002 adds
  `QH2-*` entries linked to `quest-grounding-benchmark-v1` with measured real-screenshot metrics
  and the explicit Cook's Assistant capture gap (`QH2-LIM-001`).
- Ledger records for QH experiments live in local/git-ignored `logs/experiments.jsonl`.
