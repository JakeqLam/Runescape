# QH-002 Grounding Benchmark Report

- Experiment: `quest-grounding-benchmark-v1` (1.0.0)
- Dataset: `real_screenshot_grounding_v1` v1.0.0 (8 real frames referenced in place)
- Milestone complete: `False`

## Measured results on real screenshots

### Inventory

- Panel-presence accuracy: **1.0**
- Slot occupancy accuracy / precision / recall / F1: **1.0 / 1.0 / 1.0 / 1.0**
- Slot false-positive rate: **0.0**
- Slot unknown-abstention rate: **0.0**
- Item identity accuracy: `None` (abstention rate 1.0)

### Dialogue

- Chatbox panel presence accuracy: **1.0**
- Known chat template accuracy: **1.0**
- Semantic dialogue abstention rate: **1.0**
- False NPC-dialogue modal claims: **0**
- NPC dialogue text/option accuracy: `None` / `None` (no annotated real dialogue frames)

### Entities

- Frozen v0.5 goblin precision / recall / F1: **0.419355 / 0.65 / 0.509804**
- Mean IoU: **0.810098**; false positives/frame: **18.0**

### Spatial

- Layout classification accuracy: **1.0**
- Minimap presence accuracy: **1.0**
- World position accuracy: `None` (abstention rate 1.0)

### Integration and quest progression

- Pixel-to-QH adapter smoke passed: **True**
- Quest progression status: **unavailable_missing_visual_dataset**
- Synthetic semantic substitution used: **False**

## Latency

- inventory: median **173.577 ms**, p95 **233.566 ms**, max **233.566 ms**
- dialogue: median **7.383 ms**, p95 **42.494 ms**, max **42.494 ms**
- entities: median **447.816 ms**, p95 **447.816 ms**, max **447.816 ms**
- spatial: median **2.735 ms**, p95 **3.921 ms**, max **3.921 ms**

## Blocking capture gap

The repository contains real screenshots for goblin/woodcutting/chat/minimap verification only; it has no real annotated NPC dialogue-choice or Cook's Assistant quest progression screenshots.

Required capture plan: `experiments/quest_grounding/annotations/cooks_assistant_capture_plan.json` (minimum 22 frames across 2 episodes).

## Limitations

- The milestone's end-to-end Cook's Assistant visual replay cannot be evaluated: no real recorded Cook's Assistant screenshots/transcripts/annotations exist in the repository.
- Synthetic semantic episodes from QH-001 were deliberately not substituted as visual evidence.
- Threshold calibration and generalization across UI scales/resolutions remain unvalidated beyond the tracked fixtures.
