# QH-002 — Semantic Environment Grounding Audit and Results

**Date:** 2026-12-27  
**Scope:** QH-002 Phases A–E on the active repository root. Read-only pixel observers and offline
replay only; no automated live-game control, no new dependencies, no frozen artifact edits.  
**Status:** Sub-domain measurement implemented and validated on available real tracked screenshots.
End-to-end Cook's Assistant quest progression is **blocked by a missing real annotated visual
dataset**; no synthetic semantic observations were substituted.

## Phase A — Repository and knowledge reconciliation

- Verified QH-001 regression baseline: Cook's Assistant benchmark **11/11 episodes**, 39/39
  annotations, regression passed, knowledge registry validates, 8 QH harness tests pass.
- Reconciled the knowledge registry: active root `experiments/knowledge/knowledge.json` now merges the
  80 archived POC entries and the 18 relocated `QH-*` entries (**98 entries**), restores cross-registry
  `related` links, and validates by discovering experiments in active `experiments/` plus read-only
  archived `POC/experiments/`.
- Existing recognition capabilities audited:
  - OpenCV/NumPy geometry/capture/player/ship primitives in `opencvbot/layout.py`,
    `minimap.py`, `chat.py`, `vision.py`, `hover.py`, `lens.py`, `plugin_feed.py`.
  - Archived POC frozen v0.5 goblin detector (`POC/backend/app/recognition.py`, frozen model/atlas/
    benchmark hashes) and UpText/template OCR (`ocr.py`: UpText atlas only `W/a/l/k/h/e/r` plus
    Attack/Take templates, XP digits; no general dialogue OCR).
  - Existing persistent knowledge/ledger infrastructure.
- Existing real data identified: tracked real screenshots/crops under `opencvbot/tests/fixtures/`
  (woodcutting/open-inventory frames, chatbox crops, minimap frame, login frames) and
  `POC/experiments/heldout_v0.5/` (3 timestamped real captures; `heldout_01` has 20 manually reviewed
  goblin boxes + 2 ignored clipped boxes). No recorded RuneLite feed/snapshot JSON, no annotated NPC
  dialogue-choice screenshots, and no Cook's Assistant quest screenshots exist.

## Phase B — Inventory perception

- Studied existing upstream research from WaspLib v1/v2 and SRL-T (documented in
  `POC/docs/research/env-001-environment-architecture.md`, ENV-F01/F02 and
  `upstream-architecture-study.md` F10/F11): inventory is a named slot-grid geometry provider plus
  per-slot item/quantity/flags semantics; item matching separates cheap candidate retrieval from
  cleaned/masked correlation; reasoning must not bake slot coordinates in.
- Implemented layout-independent contracts and observer:
  - `InventoryObservation` / `InventorySlotObservation`: resolved panel `Rect`, grid dimensions, slot
    boxes, explicit states `empty` / `occupied` / `unknown`, identity statuses
    `not_applicable` / `unidentified` / `identified` / `unknown`, confidence, per-slot diagnostics.
  - Panel geometry is resolved per frame from dark-brown panel color runs and validated aspect ratio;
    works across 1x/2x UI scale without fixed screen coordinates. Slot grid is derived from detected
    panel bounds.
  - Occupancy uses background-distance foreground fraction with fail-closed unknown band; item
    identity is a pluggable classifier defaulting to abstention (`NullItemClassifier`) because no
    authoritative item-icon catalogue/labels exist in the repository.
  - QH adapter maps unidentified/unknown occupied slots to QH-001 `unknown_slots` (`___` canonical
    empty) so they cannot satisfy item predicates.
- Real-screenshot validation: **2 open-panel frames × 28 slots = 56 slots** (4 occupied each) and
  **3 closed-panel frames**: panel presence **5/5 (1.0)**, occupancy **TP 8 / FP 0 / FN 0 / TN 48**,
  accuracy/precision/recall/F1 **1.0**, false-positive rate **0.0**, slot unknown abstention **0.0**,
  item identity abstention **1.0** (accuracy not evaluable). Median inventory latency **~89 ms**.

## Phase C — Dialogue perception

- Evaluated existing OCR/interface recognition: UpText OCR atlas covers only `W a l k h e r` plus
  Attack/Take Bones templates; XP digit templates; `opencvbot.chat.ChatWatcher` matches only the
  `I can't reach that!` chat template. There is no general dialogue text or option recognizer.
- Implemented `DialogueObserver`: detects chatbox panel/parchment region, extracts only template-
  verified messages, records `is_dialogue_modal=None`, keeps lines/options empty, and explicitly
  abstains with reason `dialogue_transcript_and_choice_ocr_not_available`.
- Real-screenshot validation on **4 real chat/chatbox frames**: chatbox panel presence **1.0**,
  known reach-fail template **TP 1 / TN 3 / FP 0 / FN 0 (accuracy 1.0)**, semantic dialogue
  abstention **1.0**, false NPC-dialogue modal claims **0**. NPC dialogue text/option accuracy is
  **unavailable**: no annotated real NPC dialogue/choice screenshots exist. Median latency **~5.8 ms**.

## Phase D — Entity and spatial perception

- Wrapped the frozen archived POC v0.5 goblin detector read-only (no math/threshold/artifact edits)
  as a partial-coverage entity provider: goblin entities only, raw score preserved alongside a fixed
  monotonic uncalibrated `score/(score+10)` confidence map. Partial coverage never emits a QH-001
  entity block claiming absence of Cook/cows/objects.
- Real-screenshot entity validation on tracked `heldout_01.png` against the existing independently
  manually reviewed ground truth (20 visible goblins, 2 ignored clipped): **TP 13 / FP 18 / FN 7**,
  precision **0.419355**, recall **0.65**, F1 **0.509804**, mean IoU **0.810098**, **18 FP/frame**.
  Raw-score threshold sweep (`0, 6, 8, 10`) is persisted in results to show the
  precision/recall/uncertainty trade-off without tuning on heldout. Median latency **~326 ms**.
- Spatial: reuses `opencvbot.layout` and `opencvbot.minimap` for layout classification and minimap
  dot observation. Layout classification **1.0** and minimap presence **1.0** over 6 annotated real
  frames. World position/plane/region/collision truth is not present in screenshots or recorded
  provider snapshots and is deliberately **not asserted** (abstention **1.0**; QH spatial block
  omitted -> `unknown`). Minimap dot ground truth was not independently annotated, so dot counts are
  descriptive only, not accuracy claims. Median latency **~2.4 ms**.

## Phase E — Integration

- `build_qh_observation` creates hash-verified QH-001 observation envelopes solely from pixel-derived
  observations:
  - Includes inventory only when an inventory panel is detected; closed panels and abstained
    dialogue/partial entities/spatial world state are omitted so QH-001 keeps those blocks `unknown`.
  - Unidentified occupied slots become `unknown_slots` with `inventory_slot_unreadable` diagnostic.
  - Adapter smoke on real `woodcutting_scene.jpg`: inventory `known` with unknown slots
    `[0, 3, 4, 7]`, world/entities/spatial/dialogue `unknown`, payload hash verified; tampered payload
    rejected as `payload_integrity_mismatch`.
  - Adapter smoke on closed-panel `heldout_01.png`: all semantic blocks `unknown`.
- End-to-end Cook's Assistant replay against real visual evidence is **not runnable** because the
  repository lacks a real recorded Cook's Assistant visual episode dataset. The QH-001 synthetic
  episodes were explicitly not used as visual evidence.

## Missing dataset and exact capture requirement

Full requirement: `experiments/quest_grounding/annotations/cooks_assistant_capture_plan.json`.
Minimum: **22 unique real frames across 2 episodes** (full-flow ≥14 frames, interrupted/ambiguous/
partial ≥8 frames), including:

- dialogue intro/accept/delivery/completion modal frames with speaker, full text and exact options;
- inventory empty + egg/bucket of milk/pot of flour/grain/pot/bucket with slot occupancy, item
  identity/display name, quantities and hover/focus state;
- Cook, dairy cow, wheat/field, windmill/flour-bin entities/objects with bboxes/labels;
- quest journal/status in not-started/in-progress/completed states;
- at least one legitimately ambiguous/occluded dialogue or partial state annotated with expected
  abstention;
- layout metadata (resizable and fixed 765x503 where available), timestamps, SHA-256, redacted
  frames, independent manual annotations.

Once supplied, run the same grounded adapter over those frames, map pixels only into QH-001, replay
`QuestSession`, and compare predicted status/active step/completed steps/completion against the
independent annotations for quest progression accuracy including interrupted, ambiguous and partially
completed states.

## Measured summary

| Domain | Metric | Result |
|---|---|---|
| Inventory | panel presence accuracy | 1.0 (5/5) |
| Inventory | slot occupancy accuracy / F1 | 1.0 / 1.0 (56 slots) |
| Inventory | false-positive rate / abstention | 0.0 / 0.0 |
| Inventory | item identity accuracy / abstention | unavailable / 1.0 |
| Dialogue | chatbox panel / known template accuracy | 1.0 / 1.0 (4 frames) |
| Dialogue | semantic abstention / false dialogue claims | 1.0 / 0 |
| Dialogue | NPC text / option accuracy | unavailable |
| Entities | goblin precision / recall / F1 | 0.419355 / 0.65 / 0.509804 |
| Entities | mean IoU / FP per frame | 0.810098 / 18 |
| Spatial | layout / minimap presence accuracy | 1.0 / 1.0 (6 frames) |
| Spatial | world position accuracy / abstention | unavailable / 1.0 |
| Integration | pixel-only QH adapter smoke | passed |
| Quest | Cook's Assistant progression accuracy | unavailable (blocked) |

Results: `experiments/quest_grounding/results/latest.json`,
`experiments/quest_grounding/results/baseline.json`,
`experiments/quest_grounding/results/report.md`.
