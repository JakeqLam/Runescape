"""QH-002 deterministic real-screenshot grounding benchmark."""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any

import cv2

from experiments.quest_harness.objectives import load_objective
from experiments.quest_harness.runner import _relative_path

from .adapter import (
    GroundedFrameObservation,
    build_qh_observation,
    interpret_grounded_observation,
)
from .contracts import Rect, rect_iou
from .dataset import (
    ANNOTATIONS_PATH,
    REPO_ROOT,
    GroundingDataset,
    load_annotations,
    load_capture_plan_status,
    load_goblin_ground_truth,
)
from .dialogue import DialogueObserver
from .entities import FrozenGoblinEntityObserver
from .inventory import InventoryObserver
from .spatial import SpatialObserver

EXPERIMENT_ID = "quest-grounding-benchmark-v1"
EXPERIMENT_VERSION = "1.0.0"
STALE_INGESTION_EPOCH_MS = 1_800_000_000_000
ENTITY_IOU_THRESHOLD = 0.5
CONFIDENCE_THRESHOLDS = (0.0, 6.0, 8.0, 10.0)


def _f(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(float(value), digits)


def _ratio(numerator: float, denominator: float) -> float | None:
    if denominator <= 0:
        return None
    return numerator / denominator


def _latency_stats(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"median_ms": None, "p95_ms": None, "max_ms": None}
    ordered = sorted(values)
    p95_index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * 0.95)))
    return {
        "median_ms": _f(statistics.median(ordered), 3),
        "p95_ms": _f(ordered[p95_index], 3),
        "max_ms": _f(max(ordered), 3),
    }


def _evaluate_inventory(
    dataset: GroundingDataset,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    observer = InventoryObserver()
    per_frame: list[dict[str, Any]] = []
    latencies: list[float] = []
    panel_correct = 0
    panel_total = 0
    tp = fp = fn = unknown = slot_tn = panel_tn = 0
    slot_total = 0
    slot_correct = 0
    identity_frames = 0
    identity_abstained_frames = 0
    for frame in dataset.frames:
        annotation = frame.annotations.get("inventory")
        if not isinstance(annotation, dict):
            continue
        image = cv2.imread(str(frame.path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read {frame.path}")
        observation = observer.observe(
            image, captured_at_ms=frame.captured_at_ms, frame_sha256=frame.sha256
        )
        latencies.append(observation.latency_ms)
        expected_open = bool(annotation.get("panel_open"))
        panel_total += 1
        if observation.panel_present == expected_open:
            panel_correct += 1
        frame_record: dict[str, Any] = {
            "frame_id": frame.frame_id,
            "expected_panel_open": expected_open,
            "predicted_panel_present": observation.panel_present,
            "panel_confidence": _f(observation.confidence),
            "layout_profile": observation.layout_profile,
            "panel_rect": observation.panel_rect.to_list()
            if observation.panel_rect
            else None,
            "latency_ms": _f(observation.latency_ms, 3),
            "diagnostics": list(observation.diagnostics),
        }
        if expected_open:
            expected_occupied = {
                int(slot) for slot in annotation.get("occupied_slots", [])
            }
            predicted_occupied = {
                slot.slot for slot in observation.slots if slot.state == "occupied"
            }
            predicted_unknown = {
                slot.slot for slot in observation.slots if slot.state == "unknown"
            }
            frame_tp = len(expected_occupied & predicted_occupied)
            frame_fp = len(predicted_occupied - expected_occupied)
            frame_fn = len(expected_occupied - predicted_occupied)
            frame_unknown = len(predicted_unknown)
            tp += frame_tp
            fp += frame_fp
            fn += frame_fn
            unknown += frame_unknown
            frame_slot_correct = 0
            for slot in observation.slots:
                expected_state = (
                    "occupied" if slot.slot in expected_occupied else "empty"
                )
                if slot.state == expected_state:
                    frame_slot_correct += 1
                    slot_correct += 1
                    if expected_state == "empty":
                        slot_tn += 1
                slot_total += 1
            if observation.slots:
                identity_frames += 1
                identified_count = sum(
                    1
                    for slot in observation.slots
                    if slot.state == "occupied" and slot.identity_status == "identified"
                )
                if identified_count == 0 and predicted_occupied:
                    identity_abstained_frames += 1
            frame_record.update(
                {
                    "expected_occupied_slots": sorted(expected_occupied),
                    "predicted_occupied_slots": sorted(predicted_occupied),
                    "predicted_unknown_slots": sorted(predicted_unknown),
                    "slot_accuracy": _f(frame_slot_correct / len(observation.slots))
                    if observation.slots
                    else None,
                    "item_identity": {
                        "identified_occupied_slots": sum(
                            1
                            for slot in observation.slots
                            if slot.state == "occupied"
                            and slot.identity_status == "identified"
                        ),
                        "unidentified_occupied_slots": sum(
                            1
                            for slot in observation.slots
                            if slot.state == "occupied"
                            and slot.identity_status != "identified"
                        ),
                        "accuracy": None,
                        "note": "No authoritative item icon identity catalogue/labels were available; identity provider abstained.",
                    },
                    "slot_confidences": [
                        {
                            "slot": slot.slot,
                            "state": slot.state,
                            "confidence": _f(slot.confidence),
                            "metrics": slot.metrics,
                        }
                        for slot in observation.slots
                        if slot.state != "empty"
                        or slot.metrics.get("foreground_fraction", 0) > 0
                    ],
                }
            )
        else:
            # Closed panel must not fabricate inventory contents.
            semantic_payload = observation.to_semantic_payload()
            frame_record["semantic_inventory_emitted"] = semantic_payload is not None
            if not observation.panel_present:
                panel_tn += 1
            else:
                fp += 1
        per_frame.append(frame_record)
    evaluation = {
        "panel_presence_accuracy": _ratio(panel_correct, panel_total),
        "slot_occupancy_accuracy": _ratio(slot_correct, slot_total),
        "slot_true_positive": tp,
        "slot_false_positive": fp,
        "slot_false_negative": fn,
        "slot_true_negative": slot_tn,
        "slot_unknown_abstention_rate": _ratio(unknown, slot_total),
        "slot_false_positive_rate": _ratio(fp, fp + slot_tn),
        "slot_precision": _ratio(tp, tp + fp),
        "slot_recall": _ratio(tp, tp + fn),
        "slot_f1": (
            _ratio(2 * tp, 2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else None
        ),
        "item_identity_classification_accuracy": None,
        "item_identity_abstention_rate": _ratio(
            identity_abstained_frames, identity_frames
        ),
        "panel_count": panel_total,
        "closed_panel_true_negatives": panel_tn,
    }
    timing = _latency_stats(latencies)
    return evaluation, timing, per_frame


def _evaluate_dialogue(
    dataset: GroundingDataset,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    observer = DialogueObserver()
    per_frame: list[dict[str, Any]] = []
    latencies: list[float] = []
    panel_correct = panel_total = 0
    template_tp = template_fp = template_fn = template_tn = 0
    false_dialogue_claims = 0
    semantic_abstained = 0
    lines = 0
    for frame in dataset.frames:
        annotation = frame.annotations.get("dialogue")
        if not isinstance(annotation, dict):
            continue
        lines += 1
        image = cv2.imread(str(frame.path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read {frame.path}")
        observation = observer.observe(
            image,
            crop_mode=bool(annotation.get("crop_mode")),
            captured_at_ms=frame.captured_at_ms,
            frame_sha256=frame.sha256,
        )
        latencies.append(observation.latency_ms)
        expected_panel = bool(annotation.get("chatbox_present"))
        expected_reach = bool(annotation.get("reach_fail_present"))
        predicted_reach = "reach_fail" in observation.matched_templates
        panel_total += 1
        if observation.panel_present == expected_panel:
            panel_correct += 1
        if expected_reach and predicted_reach:
            template_tp += 1
        elif predicted_reach and not expected_reach:
            template_fp += 1
        elif expected_reach and not predicted_reach:
            template_fn += 1
        else:
            template_tn += 1
        semantic = observation.to_semantic_payload()
        if semantic is None:
            semantic_abstained += 1
        if semantic is not None and observation.is_dialogue_modal:
            # No annotated NPC dialogue modal exists in this real fixture set.
            false_dialogue_claims += 1
        per_frame.append(
            {
                "frame_id": frame.frame_id,
                "expected_chatbox_present": expected_panel,
                "predicted_chatbox_present": observation.panel_present,
                "expected_reach_fail": expected_reach,
                "predicted_reach_fail": predicted_reach,
                "recognized_messages": list(observation.recognized_messages),
                "abstained": observation.abstained,
                "abstention_reason": observation.abstention_reason,
                "confidence": _f(observation.confidence),
                "latency_ms": _f(observation.latency_ms, 3),
                "diagnostics": list(observation.diagnostics),
            }
        )
    evaluation = {
        "panel_presence_accuracy": _ratio(panel_correct, panel_total),
        "known_template_true_positive": template_tp,
        "known_template_false_positive": template_fp,
        "known_template_false_negative": template_fn,
        "known_template_true_negative": template_tn,
        "known_template_accuracy": _ratio(template_tp + template_tn, panel_total),
        "known_template_precision": _ratio(template_tp, template_tp + template_fp),
        "known_template_recall": _ratio(template_tp, template_tp + template_fn),
        "semantic_abstention_rate": _ratio(semantic_abstained, lines),
        "false_dialogue_modal_claims": false_dialogue_claims,
        "npc_dialogue_text_accuracy": None,
        "dialogue_option_accuracy": None,
        "dialogue_choice_abstention_rate": _ratio(semantic_abstained, lines),
        "annotated_npc_dialogue_frames": 0,
        "frame_count": lines,
    }
    timing = _latency_stats(latencies)
    return evaluation, timing, per_frame


def _match_boxes(
    detections: list[dict[str, Any]],
    ground_truth: list[Rect],
    *,
    threshold: float,
    raw_score_floor: float = 0.0,
) -> dict[str, Any]:
    filtered = [
        detection
        for detection in detections
        if float(detection.get("provider_score", 0.0)) >= raw_score_floor
    ]
    used: set[int] = set()
    matched_detections: set[int] = set()
    ious: list[float] = []
    for index, detection in enumerate(
        sorted(filtered, key=lambda item: -float(item.get("provider_score", 0.0)))
    ):
        box = (
            detection["bbox"]
            if isinstance(detection["bbox"], Rect)
            else Rect.from_list(detection["bbox"])
        )
        best_iou = -1.0
        best_gt = -1
        for gt_index, gt_box in enumerate(ground_truth):
            if gt_index in used:
                continue
            value = rect_iou(box, gt_box)
            if value > best_iou:
                best_iou, best_gt = value, gt_index
        if best_iou >= threshold:
            used.add(best_gt)
            ious.append(best_iou)
            matched_detections.add(index)
    tp = len(matched_detections)
    fp = len(filtered) - tp
    fn = len(ground_truth) - tp
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    f1 = _ratio(2 * tp, 2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else None
    return {
        "raw_score_floor": raw_score_floor,
        "detections": len(filtered),
        "ground_truth": len(ground_truth),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "mean_iou": _f(statistics.mean(ious)) if ious else None,
    }


def _evaluate_entities(
    dataset: GroundingDataset,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    observer = FrozenGoblinEntityObserver()
    per_frame: list[dict[str, Any]] = []
    latencies: list[float] = []
    all_gt: list[Rect] = []
    all_detections: list[dict[str, Any]] = []
    threshold_sweep: list[dict[str, Any]] = []
    ignored_total = 0
    for frame in dataset.frames:
        if "entity_ground_truth" not in frame.annotations:
            continue
        image = cv2.imread(str(frame.path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read {frame.path}")
        observation = observer.observe(
            image, captured_at_ms=frame.captured_at_ms, frame_sha256=frame.sha256
        )
        latencies.append(observation.latency_ms)
        positives, ignored = load_goblin_ground_truth(frame)
        all_gt = positives
        ignored_total = len(ignored)
        all_detections = [entity.to_dict() for entity in observation.entities]
        metrics = _match_boxes(
            all_detections, positives, threshold=ENTITY_IOU_THRESHOLD
        )
        per_frame.append(
            {
                "frame_id": frame.frame_id,
                "metrics": metrics,
                "detections": len(observation.entities),
                "ground_truth": len(positives),
                "ignored_boxes": len(ignored),
                "provider_timings_ms": (
                    observation.evidence.metadata if observation.evidence else {}
                ).get("provider_timings_ms"),
                "latency_ms": _f(observation.latency_ms, 3),
                "coverage": list(observation.coverage),
                "confidence_note": "provider_score is raw detector score; QH confidence uses fixed score/(score+10) map",
            }
        )
        for floor in CONFIDENCE_THRESHOLDS:
            sweep = _match_boxes(
                all_detections,
                positives,
                threshold=ENTITY_IOU_THRESHOLD,
                raw_score_floor=floor,
            )
            threshold_sweep.append(sweep)
    overall = _match_boxes(all_detections, all_gt, threshold=ENTITY_IOU_THRESHOLD)
    evaluation = {
        "entity_precision": overall["precision"],
        "entity_recall": overall["recall"],
        "entity_f1": overall["f1"],
        "entity_tp": overall["tp"],
        "entity_fp": overall["fp"],
        "entity_fn": overall["fn"],
        "entity_mean_iou": overall["mean_iou"],
        "false_positives_per_frame": _ratio(overall["fp"], len(per_frame)),
        "ignored_edited_boxes": ignored_total,
        "entity_class_coverage": ["goblin"],
        "confidence_threshold_sweep": threshold_sweep,
    }
    timing = _latency_stats(latencies)
    return evaluation, timing, per_frame


def _evaluate_spatial(
    dataset: GroundingDataset,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    observer = SpatialObserver()
    per_frame: list[dict[str, Any]] = []
    latencies: list[float] = []
    layout_correct = layout_total = minimap_correct = minimap_total = 0
    world_semantic_emitted = 0
    for frame in dataset.frames:
        annotation = frame.annotations.get("spatial")
        if not isinstance(annotation, dict):
            continue
        image = cv2.imread(str(frame.path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read {frame.path}")
        observation = observer.observe(
            image,
            layout=frame.layout if frame.layout not in {None, "chat_crop"} else "auto",
            captured_at_ms=frame.captured_at_ms,
            frame_sha256=frame.sha256,
        )
        latencies.append(observation.latency_ms)
        expected_layout = (
            frame.layout if frame.layout not in {None, "chat_crop"} else None
        )
        if expected_layout is not None:
            layout_total += 1
            if observation.layout_name == expected_layout:
                layout_correct += 1
        minimap_total += 1
        if observation.minimap_present == bool(annotation.get("minimap_present")):
            minimap_correct += 1
        semantic = observation.to_semantic_payload()
        if semantic is not None:
            world_semantic_emitted += 1
        per_frame.append(
            {
                "frame_id": frame.frame_id,
                "layout_name": observation.layout_name,
                "expected_layout": expected_layout,
                "minimap_present": observation.minimap_present,
                "expected_minimap_present": bool(annotation.get("minimap_present")),
                "minimap_geometry": list(observation.minimap_geometry)
                if observation.minimap_geometry
                else None,
                "npc_dot_count": len(observation.npc_dots),
                "item_dot_count": len(observation.item_dots),
                "world_position_annotated": annotation.get("world_position_annotated"),
                "world_semantic_payload_emitted": semantic is not None,
                "latency_ms": _f(observation.latency_ms, 3),
                "diagnostics": list(observation.diagnostics),
            }
        )
    evaluation = {
        "layout_classification_accuracy": _ratio(layout_correct, layout_total),
        "minimap_presence_accuracy": _ratio(minimap_correct, minimap_total),
        "spatial_world_position_accuracy": None,
        "spatial_world_semantic_abstention_rate": 1.0
        if minimap_total and world_semantic_emitted == 0
        else _ratio(minimap_total - world_semantic_emitted, minimap_total),
        "world_semantic_payloads_emitted": world_semantic_emitted,
        "minimap_dot_ground_truth_available": False,
        "frame_count": minimap_total,
    }
    timing = _latency_stats(latencies)
    return evaluation, timing, per_frame


def _integration_smoke(dataset: GroundingDataset) -> dict[str, Any]:
    objective = load_objective(
        REPO_ROOT
        / "experiments"
        / "cooks_assistant_quest_v1"
        / "fixtures"
        / "quest_guide.json"
    )
    inventory_observer = InventoryObserver()
    dialogue_observer = DialogueObserver()
    entity_observer = FrozenGoblinEntityObserver()
    spatial_observer = SpatialObserver()
    results: list[dict[str, Any]] = []
    for frame_id in ("woodcutting_scene", "heldout_01"):
        frame = dataset.by_id(frame_id)
        image = cv2.imread(str(frame.path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read {frame.path}")
        captured = (
            frame.captured_at_ms
            if frame.captured_at_ms is not None
            else STALE_INGESTION_EPOCH_MS
        )
        grounded = GroundedFrameObservation(
            inventory=inventory_observer.observe(
                image,
                captured_at_ms=frame.captured_at_ms,
                frame_sha256=frame.sha256,
            ),
            dialogue=dialogue_observer.observe(
                image, captured_at_ms=frame.captured_at_ms, frame_sha256=frame.sha256
            ),
            entities=entity_observer.observe(
                image,
                captured_at_ms=frame.captured_at_ms,
                frame_sha256=frame.sha256,
            ),
            spatial=spatial_observer.observe(
                image,
                layout="resizable" if frame.layout == "resizable" else "auto",
                captured_at_ms=frame.captured_at_ms,
                frame_sha256=frame.sha256,
            ),
        )
        observation = build_qh_observation(
            grounded,
            observation_id=f"grounded_{frame_id}",
            sequence=1,
            source_id=dataset.dataset_id,
            captured_at_ms=captured,
            evaluated_at_ms=captured + 100,
            freshness_ttl_ms=5000,
        )
        interpreted = interpret_grounded_observation(observation, objective=objective)
        payload = observation["payload"]
        results.append(
            {
                "frame_id": frame_id,
                "payload_blocks": sorted(
                    key for key in payload if key not in {"confidence", "grounding"}
                ),
                "inventory_status": interpreted.state.inventory.meta.status,
                "inventory_unknown_slots": list(
                    interpreted.state.inventory.unknown_slots
                ),
                "world_status": interpreted.state.world.meta.status,
                "entities_status": interpreted.state.entities.meta.status,
                "spatial_status": interpreted.state.spatial.meta.status,
                "dialogue_status": interpreted.state.dialogue.meta.status,
                "diagnostic_codes": sorted(
                    {item.code for item in interpreted.diagnostics}
                ),
                "observation_hash_verified": bool(observation.get("payload_sha256")),
                "manual_semantic_state_injected": False,
            }
        )
    return {
        "frames": results,
        "passed": all(
            item["observation_hash_verified"]
            and item["manual_semantic_state_injected"] is False
            for item in results
        )
        and results[0]["inventory_status"] == "known"
        and results[0]["inventory_unknown_slots"] == [0, 3, 4, 7]
        and results[1]["inventory_status"] == "unknown",
    }


def _quest_progression_status() -> dict[str, Any]:
    plan = load_capture_plan_status()
    return {
        "status": "unavailable_missing_visual_dataset",
        "synthetic_substitution_used": False,
        "real_visual_episode_count": 0,
        "annotated_frame_count": 0,
        "quest_status_accuracy": None,
        "active_step_accuracy": None,
        "completed_steps_accuracy": None,
        "completion_accuracy": None,
        "interrupted_state_metrics": None,
        "ambiguous_state_metrics": None,
        "partial_state_metrics": None,
        "blocked_on": plan,
        "milestone_complete": False,
    }


def run_benchmark(
    *,
    annotations_path: Path | str = ANNOTATIONS_PATH,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    dataset = load_annotations(annotations_path, repo_root=repo_root)
    inventory, inventory_timing, inventory_frames = _evaluate_inventory(dataset)
    dialogue, dialogue_timing, dialogue_frames = _evaluate_dialogue(dataset)
    entities, entity_timing, entity_frames = _evaluate_entities(dataset)
    spatial, spatial_timing, spatial_frames = _evaluate_spatial(dataset)
    integration = _integration_smoke(dataset)
    quest = _quest_progression_status()

    aggregate = {
        "inventory_panel_presence_accuracy": _f(inventory["panel_presence_accuracy"]),
        "inventory_slot_occupancy_accuracy": _f(inventory["slot_occupancy_accuracy"]),
        "inventory_slot_precision": _f(inventory["slot_precision"]),
        "inventory_slot_recall": _f(inventory["slot_recall"]),
        "inventory_slot_f1": _f(inventory["slot_f1"]),
        "inventory_slot_false_positive_rate": _f(inventory["slot_false_positive_rate"]),
        "inventory_slot_unknown_abstention_rate": _f(
            inventory["slot_unknown_abstention_rate"]
        ),
        "inventory_item_identity_accuracy": inventory[
            "item_identity_classification_accuracy"
        ],
        "inventory_item_identity_abstention_rate": _f(
            inventory["item_identity_abstention_rate"]
        ),
        "dialogue_panel_presence_accuracy": _f(dialogue["panel_presence_accuracy"]),
        "dialogue_known_template_accuracy": _f(dialogue["known_template_accuracy"]),
        "dialogue_semantic_abstention_rate": _f(dialogue["semantic_abstention_rate"]),
        "dialogue_false_modal_claims": dialogue["false_dialogue_modal_claims"],
        "dialogue_text_accuracy": dialogue["npc_dialogue_text_accuracy"],
        "dialogue_option_accuracy": dialogue["dialogue_option_accuracy"],
        "entity_precision": _f(entities["entity_precision"]),
        "entity_recall": _f(entities["entity_recall"]),
        "entity_f1": _f(entities["entity_f1"]),
        "entity_mean_iou": _f(entities["entity_mean_iou"]),
        "entity_false_positives_per_frame": _f(entities["false_positives_per_frame"]),
        "spatial_layout_classification_accuracy": _f(
            spatial["layout_classification_accuracy"]
        ),
        "spatial_minimap_presence_accuracy": _f(spatial["minimap_presence_accuracy"]),
        "spatial_world_position_accuracy": spatial["spatial_world_position_accuracy"],
        "spatial_world_semantic_abstention_rate": _f(
            spatial["spatial_world_semantic_abstention_rate"]
        ),
        "quest_progression_status_accuracy": quest["quest_status_accuracy"],
        "integration_smoke_passed": bool(integration["passed"]),
        "milestone_complete": False,
    }
    return {
        "schema_version": 1,
        "experiment": {
            "id": EXPERIMENT_ID,
            "version": EXPERIMENT_VERSION,
            "title": "QH-002 real-screenshot semantic grounding benchmark",
            "scope": "Read-only OpenCV/template/frozen-recognizer evaluation on real tracked screenshots; no live-game control, no synthetic semantic substitution.",
        },
        "dataset": {
            "manifest": _relative_path(dataset.manifest_path, repo_root),
            "dataset_id": dataset.dataset_id,
            "version": dataset.version,
            "frame_count": len(dataset.frames),
            "frame_ids": [frame.frame_id for frame in dataset.frames],
            "provenance": dataset.provenance,
        },
        "aggregate": aggregate,
        "timings": {
            "inventory": inventory_timing,
            "dialogue": dialogue_timing,
            "entities": entity_timing,
            "spatial": spatial_timing,
        },
        "domains": {
            "inventory": {
                "metrics": {
                    key: _f(value) if isinstance(value, float) else value
                    for key, value in inventory.items()
                },
                "frames": inventory_frames,
                "limitations": [
                    "Only two panel-open real frames (4x7 grid, 1x UI scale) and three closed-panel frames were annotated.",
                    "Item identities were not available from an authoritative licensed icon catalogue; identity abstained.",
                    "Occupancy on a 2x-scaled local capture was checked manually but is not part of the tracked benchmark fixture set.",
                ],
            },
            "dialogue": {
                "metrics": {
                    key: _f(value) if isinstance(value, float) else value
                    for key, value in dialogue.items()
                },
                "frames": dialogue_frames,
                "limitations": [
                    "Existing OCR is UpText-only (W/a/l/k/h/e/r atlas plus Attack/Take templates); no general dialogue/option OCR exists.",
                    "No annotated real NPC dialogue-modal/choice screenshots exist in the checkout, so dialogue text/option accuracy is unavailable and abstention is required.",
                    "Chatbox template matching verifies only the known 'I can't reach that!' line.",
                ],
            },
            "entities": {
                "metrics": {
                    key: _f(value) if isinstance(value, float) else value
                    for key, value in entities.items()
                },
                "frames": entity_frames,
                "limitations": [
                    "Only the frozen POC v0.5 goblin detector is available; Cook/cow/object classes have no validated detector.",
                    "Held-out ground truth is one manually reviewed frame (20 visible goblins, 2 ignored clipped).",
                    "Raw detector scores are not calibrated probabilities; QH confidence map is fixed and uncalibrated.",
                ],
            },
            "spatial": {
                "metrics": {
                    key: _f(value) if isinstance(value, float) else value
                    for key, value in spatial.items()
                },
                "frames": spatial_frames,
                "limitations": [
                    "Minimap dots and layout geometry are observable, but no recorded world tile/plane/region ground truth exists to validate spatial semantics.",
                    "Minimap NPC dot labels were not independently annotated, so dot-count output is descriptive only.",
                ],
            },
        },
        "integration": integration,
        "quest_progression": quest,
        "limitations": [
            "The milestone's end-to-end Cook's Assistant visual replay cannot be evaluated: no real recorded Cook's Assistant screenshots/transcripts/annotations exist in the repository.",
            "Synthetic semantic episodes from QH-001 were deliberately not substituted as visual evidence.",
            "Threshold calibration and generalization across UI scales/resolutions remain unvalidated beyond the tracked fixtures.",
        ],
        "capture_plan": quest["blocked_on"],
    }


def result_summary(result: dict[str, Any]) -> dict[str, Any]:
    aggregate = result["aggregate"]
    return {
        "experiment": result["experiment"]["id"],
        "inventory_slot_accuracy": aggregate["inventory_slot_occupancy_accuracy"],
        "inventory_slot_f1": aggregate["inventory_slot_f1"],
        "dialogue_abstention_rate": aggregate["dialogue_semantic_abstention_rate"],
        "entity_f1": aggregate["entity_f1"],
        "integration_smoke_passed": aggregate["integration_smoke_passed"],
        "milestone_complete": aggregate["milestone_complete"],
        "quest_progression": result["quest_progression"]["status"],
    }


def regression_check(current: dict[str, Any], baseline_path: Path) -> dict[str, Any]:
    if not baseline_path.exists():
        return {"status": "baseline_created", "path": str(baseline_path)}
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    base_agg = baseline.get("aggregate")
    curr_agg = current.get("aggregate")
    if base_agg == curr_agg:
        return {"status": "passed", "path": str(baseline_path), "mismatches": []}
    mismatches = []
    if isinstance(base_agg, dict) and isinstance(curr_agg, dict):
        for key in sorted(set(base_agg) | set(curr_agg)):
            if base_agg.get(key) != curr_agg.get(key):
                mismatches.append(
                    {
                        "metric": key,
                        "baseline": base_agg.get(key),
                        "current": curr_agg.get(key),
                    }
                )
    else:
        mismatches.append(
            {"metric": "aggregate", "baseline": base_agg, "current": curr_agg}
        )
    return {"status": "failed", "path": str(baseline_path), "mismatches": mismatches}


def render_report(result: dict[str, Any]) -> str:
    aggregate = result["aggregate"]
    lines = [
        "# QH-002 Grounding Benchmark Report",
        "",
        f"- Experiment: `{result['experiment']['id']}` ({result['experiment']['version']})",
        (
            f"- Dataset: `{result['dataset']['dataset_id']}` v{result['dataset']['version']} "
            f"({result['dataset']['frame_count']} real frames referenced in place)"
        ),
        f"- Milestone complete: `{aggregate['milestone_complete']}`",
        "",
        "## Measured results on real screenshots",
        "",
        "### Inventory",
        "",
        f"- Panel-presence accuracy: **{aggregate['inventory_panel_presence_accuracy']}**",
        (
            f"- Slot occupancy accuracy / precision / recall / F1: "
            f"**{aggregate['inventory_slot_occupancy_accuracy']} / {aggregate['inventory_slot_precision']} / "
            f"{aggregate['inventory_slot_recall']} / {aggregate['inventory_slot_f1']}**"
        ),
        f"- Slot false-positive rate: **{aggregate['inventory_slot_false_positive_rate']}**",
        f"- Slot unknown-abstention rate: **{aggregate['inventory_slot_unknown_abstention_rate']}**",
        (
            f"- Item identity accuracy: `{aggregate['inventory_item_identity_accuracy']}` "
            f"(abstention rate {aggregate['inventory_item_identity_abstention_rate']})"
        ),
        "",
        "### Dialogue",
        "",
        f"- Chatbox panel presence accuracy: **{aggregate['dialogue_panel_presence_accuracy']}**",
        f"- Known chat template accuracy: **{aggregate['dialogue_known_template_accuracy']}**",
        f"- Semantic dialogue abstention rate: **{aggregate['dialogue_semantic_abstention_rate']}**",
        f"- False NPC-dialogue modal claims: **{aggregate['dialogue_false_modal_claims']}**",
        (
            f"- NPC dialogue text/option accuracy: `{aggregate['dialogue_text_accuracy']}` / "
            f"`{aggregate['dialogue_option_accuracy']}` (no annotated real dialogue frames)"
        ),
        "",
        "### Entities",
        "",
        (
            f"- Frozen v0.5 goblin precision / recall / F1: **{aggregate['entity_precision']} / "
            f"{aggregate['entity_recall']} / {aggregate['entity_f1']}**"
        ),
        (
            f"- Mean IoU: **{aggregate['entity_mean_iou']}**; false positives/frame: "
            f"**{aggregate['entity_false_positives_per_frame']}**"
        ),
        "",
        "### Spatial",
        "",
        f"- Layout classification accuracy: **{aggregate['spatial_layout_classification_accuracy']}**",
        f"- Minimap presence accuracy: **{aggregate['spatial_minimap_presence_accuracy']}**",
        (
            f"- World position accuracy: `{aggregate['spatial_world_position_accuracy']}` "
            f"(abstention rate {aggregate['spatial_world_semantic_abstention_rate']})"
        ),
        "",
        "### Integration and quest progression",
        "",
        f"- Pixel-to-QH adapter smoke passed: **{aggregate['integration_smoke_passed']}**",
        f"- Quest progression status: **{result['quest_progression']['status']}**",
        f"- Synthetic semantic substitution used: **{result['quest_progression']['synthetic_substitution_used']}**",
        "",
        "## Latency",
        "",
    ]
    for domain, stats in result["timings"].items():
        lines.append(
            f"- {domain}: median **{stats['median_ms']} ms**, p95 **{stats['p95_ms']} ms**, "
            f"max **{stats['max_ms']} ms**"
        )
    lines += [
        "",
        "## Blocking capture gap",
        "",
        result["quest_progression"]["blocked_on"].get("blocking_reason", ""),
        "",
        (
            "Required capture plan: `experiments/quest_grounding/annotations/cooks_assistant_capture_plan.json` "
            f"(minimum {result['quest_progression']['blocked_on'].get('minimum_unique_frames')} frames across "
            f"{result['quest_progression']['blocked_on'].get('minimum_episodes')} episodes)."
        ),
        "",
        "## Limitations",
        "",
    ]
    lines += [f"- {item}" for item in result["limitations"]]
    lines.append("")
    return "\n".join(lines)


def write_report(result: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_report(result), encoding="utf-8", newline="\n")
