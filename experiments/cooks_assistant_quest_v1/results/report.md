# QH-001 Cook's Assistant quest reasoning and observation evaluation harness

- **Experiment:** `cooks-assistant-quest-harness-v1` v1.0.0
- **Generated:** 2026-12-28T05:46:12Z
- **Fixture set:** `cooks_assistant_recorded_demonstrations_v1` v1.0.0
- **Objective:** `cooks_assistant_cleanroom_v1` v1.0.0 (sha256 `59d139b566cfe50b...`)
- **License/provenance:** Project-owned clean-room fixture data; Project-owned deterministic synthetic/curated semantic observation demonstrations; no private captures, credentials, chat logs or upstream code/assets.
- **Episodes:** 11 (11 fully passing under verified harness)
- **Regression:** passed

## Aggregate metrics

| Metric | Verified harness | Raw unvalidated baseline | Action-ack baseline |
|---|---:|---:|---:|
| All annotations passed accuracy | 1.000000 | 0.025641 | 0.461538 |
| Fail-closed accuracy | 1.000000 | 0.166667 | 0.000000 |
| Inventory status accuracy | 1.000000 | 0.923077 | - |
| Inventory item-set exact accuracy | 1.000000 | 0.972222 | - |
| Inventory item micro-F1 | 1.000000 | 0.971429 | - |
| Inventory quantity accuracy | 1.000000 | 0.971429 | - |
| Inventory occupied-slot accuracy | 1.000000 | 1.000000 | - |
| Entity status accuracy | 1.000000 | 0.923077 | - |
| Entity name-set exact accuracy | 1.000000 | 0.916667 | - |
| Entity name micro-F1 | 1.000000 | 0.937500 | - |
| Entity position accuracy | 1.000000 | 0.967742 | - |
| Spatial status accuracy | 1.000000 | 0.948718 | - |
| Spatial position accuracy | 1.000000 | 1.000000 | - |
| Spatial plane accuracy | 1.000000 | 1.000000 | - |
| Spatial region accuracy | 1.000000 | 0.000000 | - |
| Spatial reachability accuracy | 1.000000 | 1.000000 | - |
| Dialogue status accuracy | 1.000000 | 0.923077 | - |
| Dialogue topic micro-F1 | 1.000000 | 1.000000 | - |
| Dialogue option micro-F1 | 1.000000 | 0.857143 | - |
| Dialogue abstention accuracy | 1.000000 | 0.972973 | - |
| Quest status accuracy | 1.000000 | 0.871795 | 0.692308 |
| Quest active-step accuracy | 1.000000 | 0.897436 | 0.666667 |
| Quest completed-steps accuracy | 1.000000 | 0.948718 | 0.769231 |
| Quest completion accuracy | 1.000000 | 0.897436 | 0.923077 |
| Quest diagnostic expectation accuracy | 1.000000 | 0.583333 | 0.000000 |

Persistence: `28` state JSON save/reload cycles were performed; every episode was re-instantiated from serialized persistent state between observations.

## Episodes

| Episode | Split | Observations | Verified pass | Raw baseline pass | Action-ack pass |
|---|---|---:|---|---|---|
| `cooks_full_from_scratch` | synthetic_dev | 14 | yes | no | no |
| `cooks_partial_inventory_resume` | synthetic_dev | 3 | yes | no | no |
| `cooks_noop_action_ack` | synthetic_dev | 3 | yes | no | no |
| `cooks_stale_observation` | synthetic_dev | 2 | yes | no | no |
| `cooks_conflicting_inventory` | synthetic_dev | 3 | yes | no | no |
| `cooks_corrupted_payload` | synthetic_dev | 2 | yes | no | no |
| `cooks_dialogue_comprehension` | synthetic_dev | 2 | yes | no | no |
| `inventory_understanding_variants` | synthetic_dev | 2 | yes | no | yes |
| `entity_recognition_variants` | synthetic_dev | 3 | yes | no | no |
| `spatial_reasoning_variants` | synthetic_dev | 4 | yes | no | no |
| `cooks_external_completion` | synthetic_dev | 1 | yes | no | no |

## Measured findings

- Verified harness annotated-observation pass accuracy: **1.000000**.
- Raw/unvalidated observation baseline annotated-observation pass accuracy: **0.025641**.
- Verified fail-closed case accuracy: **1.000000**; raw baseline fail-closed accuracy: **0.166667**.
- Verified quest completion-predicate accuracy: **1.000000**; action-acknowledgement baseline completion accuracy: **0.923077**.
- Action-acknowledgement baseline quest status accuracy: **0.692308**; completed-steps accuracy: **0.769231**.
- Verified inventory item micro-F1 / quantity accuracy: **1.000000** / **1.000000**.
- Verified entity name micro-F1 / position accuracy: **1.000000** / **1.000000**.
- Verified spatial position / plane / region / reachability accuracy: **1.000000** / **1.000000** / **1.000000** / **1.000000**.
- Verified dialogue topic / option micro-F1 and abstention accuracy: **1.000000** / **1.000000** / **1.000000**.

## Baseline failure examples

- **Raw unvalidated baseline:**
  - `cooks_full_from_scratch` / `obs_full_01_start`
  - `cooks_full_from_scratch` / `obs_full_02_cook_requests`
  - `cooks_full_from_scratch` / `obs_full_03_quest_started`
  - `cooks_full_from_scratch` / `obs_full_04_egg_picked`
  - `cooks_full_from_scratch` / `obs_full_05_bucket_picked`
  - `cooks_full_from_scratch` / `obs_full_06_pot_picked`
- **Action-ack baseline:**
  - `cooks_full_from_scratch` / `obs_full_06_pot_picked`
  - `cooks_full_from_scratch` / `obs_full_09_grain_picked`
  - `cooks_full_from_scratch` / `obs_full_13_ingredients_delivered`
  - `cooks_full_from_scratch` / `obs_full_14_quest_complete`
  - `cooks_partial_inventory_resume` / `obs_partial_01_already_has_ingredients`
  - `cooks_partial_inventory_resume` / `obs_partial_02_dialogue_accepts`

## Scope and limitations

- Fixtures are deterministic, redacted semantic observation demonstrations; the dialogue and inventory layers validate interpretation of recorded fields/text, not pixel OCR or live CV.
- WaspQuests upstream code (GPLv3) was inspected for architecture only; no upstream code, assets, webgraph or game data is copied or imported by this harness.
- Automated live-game control, input, capture and network clients are intentionally outside this harness and are not imported.
- The benchmark's semantic annotations are authored for Cook's Assistant; real client provider accuracy and generalization to other quests remain open empirical questions.

## Reproduction

```powershell
uv run --locked python -m experiments.cooks_assistant_quest_v1.run
```
