# Cook's Assistant Quest Benchmark (`cooks-assistant-quest-harness-v1`)

QH-001's initial reference benchmark using a clean-room Cook's Assistant objective and
versioned recorded/curated semantic demonstration episodes. It validates inventory
interpretation, entity recognition, spatial state, dialogue comprehension and quest
progression contracts offline.

## Provenance and licence

- Fixture data is **project-owned, deterministic, synthetic/curated semantic observation data**.
  No private captures, account data, credentials, chat logs, game assets or upstream WaspQuests code
  are included or imported.
- The clean-room objective is authored from public quest structure and architectural comparison with
  WaspQuests `setups/cooksAssistant.simba` (GPLv3 upstream; static inspection only, no code copied).
- Generator: `generate_fixtures.py` (deterministic; rewrites the three fixture files and manifest).

## Files

- `fixtures/quest_guide.json` — declarative objective `cooks_assistant_cleanroom_v1` v1.0.0:
  objective preconditions, dialogue topic specs, 9 ordered steps with conditional `when` guards,
  preconditions, independent completion predicates and expected observations, plus separate final
  completion predicate.
- `fixtures/episodes.json` — 11 episodes / 39 observations with expected annotations for all five
  capability domains plus quest progression; each observation carries `payload_sha256`.
- `fixtures/manifest.json` — versioned manifest with SHA-256 of the guide and episode files.
- `results/latest.json` — full benchmark result (verified harness, raw-observer baseline,
  action-acknowledgement baseline, regression check, per-observation decisions/evidence).
- `results/baseline.json` — persisted baseline used for regression checks.
- `results/report.md` — generated human-readable report.
- `run.py` — runs the benchmark using existing baseline.

## Episodes

| Episode | Focus |
|---|---|
| `cooks_full_from_scratch` | Full 14-observation progression: dialogue topic request, item gathering/conversion, spatial blocking at field, entity proximity for milking/return, final dialogue delivery, separate final completion status |
| `cooks_partial_inventory_resume` | Already holds all ingredients: conditional skips persist; completion predicates verify existing state; dialogue delivery; final status |
| `cooks_noop_action_ack` | Acknowledged talk action without dialogue must not advance; later genuine dialogue completes |
| `cooks_stale_observation` | Old snapshot claims ingredients + completed status; TTL rejects all blocks; fresh re-observation recovers |
| `cooks_conflicting_inventory` | Duplicate slot conflict is contradicted, blocks progression; next consistent snapshot resolves |
| `cooks_corrupted_payload` | `payload_sha256` mismatch causes fail-closed unknown state; fresh observation recovers |
| `cooks_dialogue_comprehension` | Truncated dialogue abstains without progress; noisy OCR-like transcription is normalized/fuzzy-matched |
| `inventory_understanding_variants` | Name canonicalization, stacks, empty slots, noted/faded flags |
| `entity_recognition_variants` | Low-confidence decoy excluded; snake_case name canonicalization; duplicate entity id conflict |
| `spatial_reasoning_variants` | Reachable/unreachable probe tiles, plane/region change, malformed spatial payload |
| `cooks_external_completion` | Whole-objective completion predicate detects already-completed quest without fabricating step completions |

## Measured result (latest run)

- Verified harness: **11/11 episodes pass; 39/39 annotations match (1.000000)**; fail-closed cases
  **6/6 (1.000000)**; **28** persistent-state JSON save/reload cycles with identical behavior;
  regression vs baseline **passed**.
- Verified domain metrics all **1.000000**: inventory status/item-set/item-F1/quantity/occupied-slot,
  entity status/name-set/name-F1/position, spatial status/position/plane/region/reachability,
  dialogue status/topic-F1/option-F1/abstention, quest status/active-step/completed-steps/completion/diagnostics.
- Raw unvalidated observer baseline: all-annotations pass **0.025641**, fail-closed **0.166667**,
  inventory status **0.923077** / item-F1 **0.971429**, entity name-F1 **0.9375**, spatial region
  accuracy **0.0**, dialogue option-F1 **0.857143** / abstention **0.972973**, quest status
  **0.871795** / completion **0.897436**.
- Action-acknowledgement-only baseline: all-annotations pass **0.461538**, fail-closed **0.0**,
  quest status **0.692308**, active-step **0.666667**, completed-steps **0.769231**, completion
  **0.923077**, diagnostic expectations **0.0**.

See `results/report.md` and `results/latest.json` for per-observation evidence and details.
Findings and limitations are recorded in `experiments/knowledge/knowledge.json` (`QH-*` entries) and
the experiment ledger (`logs/experiments.jsonl`, local/git-ignored).

## Reproduce

```powershell
# Regenerate deterministic fixtures (optional; verifies generator reproducibility)
uv run --locked python -m experiments.cooks_assistant_quest_v1.generate_fixtures

# Re-create baseline deliberately (only after an intended contract/data change)
uv run --locked python -m experiments.quest_harness run-benchmark `
  --manifest experiments/cooks_assistant_quest_v1/fixtures/manifest.json `
  --output experiments/cooks_assistant_quest_v1/results/baseline.json `
  --report experiments/cooks_assistant_quest_v1/results/report.md `
  --baseline experiments/cooks_assistant_quest_v1/results/baseline.json --write-baseline

# Normal run with baseline regression check
uv run --locked python -m experiments.cooks_assistant_quest_v1.run
```

## Scope limits

- Semantic structured observations and transcribed dialogue only — not pixel CV, real OCR, live
  bridge capture or client control.
- One Cook's Assistant objective; no general quest corpus/actuation.
- Expected labels are authored for this benchmark; perfect agreement is contract/regression evidence,
  not independent real-game ground truth.
