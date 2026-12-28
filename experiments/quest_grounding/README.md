# QH-002 Grounded Observation Layer

Read-only pixel-to-semantics grounding for the QH-001 quest harness. It reuses existing project
recognition where possible, adds no dependencies, never drives the game client, and never substitutes
synthetic semantic observations for real visual evidence.

## Modules

| Module | Responsibility |
|---|---|
| `contracts.py` | Provider-independent observation records: resolved `Rect` geometry, provenance/evidence, inventory slot occupancy/identity states, dialogue extraction/abstention, entity observations with class coverage, spatial state, QH observation envelope/hash helpers |
| `inventory.py` | Layout-independent inventory panel detector (color-run geometry, 4x7 grid; resolved per frame, no hard-coded screen coordinates), slot occupancy classifier, pluggable item classifier (default fails closed: `NullItemClassifier`) |
| `dialogue.py` | Chatbox panel detector, known template extraction (`I can't reach that!` via existing `opencvbot.chat.ChatWatcher`), explicit abstention when no validated NPC dialogue text/choice OCR exists |
| `entities.py` | Read-only wrapper around the frozen archived POC v0.5 goblin detector; preserves raw scores and class-coverage partiality |
| `spatial.py` | Existing `opencvbot.layout`/`minimap` layout + minimap dot observation; world position/plane/region stay unclaimed without recorded world-state evidence |
| `adapter.py` | Converts grounded pixel observations to QH-001 observation envelopes with payload SHA-256; omits unavailable/partial/abstained blocks so QH-001 keeps them `unknown` |
| `dataset.py` | Hash-verified annotation manifest loader and Cook's Assistant capture-plan loader |
| `benchmark.py` / `run.py` | Deterministic real-screenshot benchmark, baseline regression check, JSON results and Markdown report |

## Dataset and annotations

- `annotations/real_screenshots_v1.json` — 8 existing tracked real client screenshots/crops referenced
  in place (not copied), SHA-256 verified, with manually verified annotations for inventory panel/slots,
  chatbox/reach-fail template, layout/minimap presence and the existing held-out goblin ground truth.
- `annotations/cooks_assistant_capture_plan.json` — exact missing Cook's Assistant capture specification
  (minimum 22 frames across 2 episodes, required states/annotations, redaction/ground-truth rules).

## Commands

```powershell
# Run benchmark and regression check
uv run --locked python -m experiments.quest_grounding

# Validate the merged knowledge registry
uv run --locked python -m experiments.knowledge validate --registry experiments/knowledge/knowledge.json
uv run --locked python -m experiments.knowledge report --registry experiments/knowledge/knowledge.json --output experiments/knowledge/REPORT.md

# Tests
uv run --locked pytest -q opencvbot/tests/test_quest_grounding.py
```

## Current measured result

See `results/latest.json` and `results/report.md`. Summary:

- Inventory occupancy on real open-panel frames: panel presence **1.0**; slot occupancy **accuracy/precision/recall/F1 = 1.0** on 2 frames / 56 slots; item identity abstained **1.0** (no authoritative item-icon labels/catalogue).
- Dialogue: chatbox panel presence and known chat template **1.0** over 4 real chat frames; semantic dialogue abstention **1.0**; **0** false NPC-dialogue modal claims; NPC dialogue text/option accuracy **unavailable** (no annotated real dialogue frames; existing OCR is UpText/template-only).
- Entity: frozen POC v0.5 on tracked `heldout_01.png` (20 manually reviewed goblins, 2 ignored clipped) precision **0.419355**, recall **0.65**, F1 **0.509804**, mean IoU **0.810098**; goblin-only coverage.
- Spatial: layout/minimap presence **1.0** on 6 frames; world position/plane/region accuracy **unavailable** (abstention 1.0; no recorded world-state ground truth).
- Pixel-to-QH adapter smoke: **passed**; produced hash-verified observation payloads only from pixels; unidentified occupied slots fail closed to QH-001 `unknown_slots`; closed panel/absent blocks stay `unknown`.
- End-to-end Cook's Assistant quest progression: **unavailable_missing_visual_dataset**, synthetic substitution **false**, milestone **not complete** until the capture plan is fulfilled.
