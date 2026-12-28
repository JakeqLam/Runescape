"""Tests for QH-002 real-screenshot grounded observation contracts/observers."""

from __future__ import annotations

import copy
from pathlib import Path

import cv2
import numpy as np
import pytest

from experiments.quest_grounding.adapter import (
    GroundedFrameObservation,
    build_qh_observation,
    interpret_grounded_observation,
)
from experiments.quest_grounding.benchmark import run_benchmark
from experiments.quest_grounding.contracts import (
    InventorySlotObservation,
    Rect,
    rect_iou,
    sha256_payload,
)
from experiments.quest_grounding.dataset import (
    CAPTURE_PLAN_PATH,
    REPO_ROOT,
    load_annotations,
    load_capture_plan_status,
    load_goblin_ground_truth,
)
from experiments.quest_grounding.dialogue import DialogueObserver
from experiments.quest_grounding.entities import (
    FrozenGoblinEntityObserver,
    raw_score_to_confidence,
)
from experiments.quest_grounding.inventory import (
    InventoryObserver,
    detect_inventory_panel,
    slot_boxes_from_panel,
)
from experiments.quest_grounding.spatial import SpatialObserver
from experiments.quest_grounding.world import WorldObserver
from experiments.quest_harness.interpreter import VERIFIED_POLICY, interpret_observation
from experiments.quest_harness.objectives import load_objective

FIXTURES = REPO_ROOT / "opencvbot" / "tests" / "fixtures"
POC_HELDOUT = REPO_ROOT / "POC" / "experiments" / "heldout_v0.5"


def _read(path: Path):
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    assert image is not None, path
    return image


def test_annotation_dataset_and_capture_plan_are_hash_verified():
    dataset = load_annotations()
    assert dataset.dataset_id == "real_screenshot_grounding_v1"
    assert len(dataset.frames) == 8
    assert {frame.frame_id for frame in dataset.frames} >= {
        "woodcutting_scene",
        "zoom_out_frame",
        "heldout_01",
        "chat_reach_fail",
        "minimap_live",
    }
    heldout = dataset.by_id("heldout_01")
    positives, ignored = load_goblin_ground_truth(heldout)
    assert len(positives) == 20 and len(ignored) == 2
    status = load_capture_plan_status()
    assert status["status"] == "required_missing_dataset"
    assert status["minimum_unique_frames"] >= 20
    assert CAPTURE_PLAN_PATH.is_file()


def test_inventory_observer_reads_real_open_and_closed_panels():
    observer = InventoryObserver()
    open_frame = _read(FIXTURES / "woodcutting_scene.jpg")
    observation = observer.observe(open_frame)
    assert observation.available and observation.panel_present
    assert observation.panel_rect is not None
    assert len(observation.slots) == 28
    occupied = [slot.slot for slot in observation.slots if slot.state == "occupied"]
    assert occupied == [0, 3, 4, 7]
    assert all(
        slot.identity_status == "unidentified"
        for slot in observation.slots
        if slot.state == "occupied"
    )
    assert 0.0 < observation.confidence <= 1.0
    payload = observation.to_semantic_payload()
    assert payload is not None
    assert payload["capacity"] == 28
    # Unidentified occupied slots fail closed to QH-001 unknown slots.
    raw_slots = {entry["slot"]: entry for entry in payload["slots"]}
    assert raw_slots[0]["item"] == "___"

    closed = observer.observe(_read(POC_HELDOUT / "heldout_02.png"))
    assert closed.panel_present is False
    assert closed.to_semantic_payload() is None

    # Layout contract geometry is resolved from the detected panel rectangle.
    boxes = slot_boxes_from_panel(Rect(100, 200, 300, 500), columns=4, rows=7)
    assert len(boxes) == 28
    assert boxes[0].x1 == 100 and boxes[0].y1 == 200
    assert boxes[0].x2 == 150 and boxes[0].y2 == 243
    assert boxes[-1].to_list() == [250, 457, 300, 500]
    assert detect_inventory_panel(_read(FIXTURES / "chat_no_fail.png")) is None


def test_contracts_validate_and_preserve_unknown():
    clamped = InventorySlotObservation(
        slot=0,
        bbox=Rect(0, 0, 10, 10),
        state="occupied",
        identity_status="identified",
        item_name="Egg",
        quantity=1,
        confidence=2.0,
    )
    assert clamped.confidence == 1.0
    assert clamped.to_semantic_slot()["item"] == "Egg"
    with pytest.raises(ValueError):
        InventorySlotObservation(
            slot=0,
            bbox=Rect(0, 0, 1, 1),
            state="invented",
            identity_status="not_applicable",
        )
    unknown = InventorySlotObservation(
        slot=1,
        bbox=Rect(0, 0, 10, 10),
        state="unknown",
        identity_status="unknown",
        confidence=0.2,
    )
    assert unknown.to_semantic_slot()["item"] == "___"
    assert rect_iou(Rect(0, 0, 10, 10), Rect(5, 0, 15, 10)) == pytest.approx(1 / 3)
    assert sha256_payload({"a": 1}) == sha256_payload({"a": 1})


def test_dialogue_observer_detects_chatbox_known_template_and_abstains():
    observer = DialogueObserver()
    reach = observer.observe(_read(FIXTURES / "chat_reach_fail.png"), crop_mode=True)
    clean = observer.observe(_read(FIXTURES / "chat_no_fail.png"), crop_mode=True)
    assert reach.panel_present and clean.panel_present
    assert reach.matched_templates == ("reach_fail",)
    assert reach.recognized_messages == ("I can't reach that!",)
    assert clean.matched_templates == ()
    assert reach.abstained and clean.abstained
    assert reach.to_semantic_payload() is None
    assert clean.to_semantic_payload() is None
    full = observer.observe(_read(FIXTURES / "woodcutting_scene.jpg"))
    assert full.panel_present and not full.matched_templates
    assert full.abstention_reason == "dialogue_transcript_and_choice_ocr_not_available"


def test_entity_observer_wraps_frozen_recognizer_with_uncalibrated_confidence():
    observer = FrozenGoblinEntityObserver()
    heldout = _read(POC_HELDOUT / "heldout_01.png")
    result = observer.observe(heldout)
    assert result.available and result.coverage == ("goblin",)
    assert len(result.entities) >= 20
    assert all(0.0 <= entity.confidence <= 1.0 for entity in result.entities)
    assert all(entity.provider_score is not None for entity in result.entities)
    assert result.to_semantic_payload() is None
    assert result.to_semantic_payload(complete_inventory_of_entities=True) is not None
    assert raw_score_to_confidence(0) == 0.0
    assert raw_score_to_confidence(10) == pytest.approx(0.5)


def test_world_observer_classifies_real_login_and_tutorial_frames():
    observer = WorldObserver()
    play_now = observer.observe(_read(FIXTURES / "login_play_now_live.png"))
    login_choice = observer.observe(_read(FIXTURES / "login_choice_live.png"))
    assert play_now.available and play_now.logged_in is False
    assert play_now.visual_state == "play_now"
    assert play_now.to_semantic_payload() == {
        "logged_in": False,
        "game_state": "play_now",
    }
    assert login_choice.available and login_choice.logged_in is False
    assert login_choice.visual_state == "login_choice"
    tutorial_root = (
        REPO_ROOT / "experiments" / "tutorial_island" / "datasets" / "recorded"
    )
    tutorial = observer.observe(_read(tutorial_root / "superhehe_001.png"))
    assert tutorial.available and tutorial.logged_in is True
    assert tutorial.visual_state == "logout_panel"
    assert tutorial.to_semantic_payload() == {
        "logged_in": True,
        "game_state": "logged_in",
    }
    # A blank frame must abstain instead of claiming a login state.
    blank = observer.observe(np.zeros((503, 765, 3), dtype=np.uint8))
    assert blank.available is False and blank.logged_in is None
    assert blank.to_semantic_payload() is None
    assert "indeterminate_state_abstained" in blank.diagnostics


def test_dialogue_panel_geometry_returns_real_tutorial_bbox_and_login_absence():
    observer = DialogueObserver()
    tutorial_root = (
        REPO_ROOT / "experiments" / "tutorial_island" / "datasets" / "recorded"
    )
    tutorial = observer.observe(_read(tutorial_root / "superhehe_001.png"))
    assert tutorial.panel_present and tutorial.panel_rect is not None
    assert tutorial.panel_rect.to_list() == [2, 331, 508, 462]
    assert tutorial.abstained  # no OCR provider supplied
    login = observer.observe(_read(tutorial_root / "superhehe_login_001.png"))
    assert login.panel_present is False and login.panel_rect is None
    assert login.abstained and login.abstention_reason == "chatbox_panel_not_detected"


def test_spatial_observer_reports_minimap_but_never_invents_world_position():
    observer = SpatialObserver()
    frame = _read(FIXTURES / "minimap_live.jpg")
    observation = observer.observe(frame, layout="resizable")
    assert observation.available and observation.minimap_present
    assert observation.layout_name == "resizable"
    assert observation.minimap_geometry == (1197, 110, 82)
    assert len(observation.npc_dots) >= 5
    assert observation.world_position is None
    assert observation.to_semantic_payload() is None


def test_adapter_builds_hash_verified_fail_closed_qh_observation_from_pixels():
    frame = _read(FIXTURES / "woodcutting_scene.jpg")
    captured = 1_800_000_000_000
    grounded = GroundedFrameObservation(
        inventory=InventoryObserver().observe(frame),
        dialogue=DialogueObserver().observe(frame),
        entities=FrozenGoblinEntityObserver().observe(frame),
        spatial=SpatialObserver().observe(frame),
    )
    observation = build_qh_observation(
        grounded,
        observation_id="grounded_real_frame",
        sequence=1,
        source_id="test_real_frame",
        captured_at_ms=captured,
        evaluated_at_ms=captured + 50,
    )
    assert observation["payload_sha256"] == sha256_payload(observation["payload"])
    assert set(observation["payload"]) >= {"confidence", "inventory", "grounding"}
    assert "dialogue" not in observation["payload"]
    assert "entities" not in observation["payload"]
    assert "spatial" not in observation["payload"]
    objective = load_objective(
        REPO_ROOT
        / "experiments"
        / "cooks_assistant_quest_v1"
        / "fixtures"
        / "quest_guide.json"
    )
    interpreted = interpret_grounded_observation(observation, objective=objective)
    assert interpreted.state.inventory.meta.status == "known"
    assert interpreted.state.inventory.unknown_slots == (0, 3, 4, 7)
    assert interpreted.state.inventory.complete is False
    assert interpreted.state.world.meta.status == "unknown"
    assert interpreted.state.entities.meta.status == "unknown"
    assert interpreted.state.spatial.meta.status == "unknown"
    assert interpreted.state.dialogue.meta.status == "unknown"
    codes = {diagnostic.code for diagnostic in interpreted.diagnostics}
    assert "inventory_slot_unreadable" in codes

    tampered = copy.deepcopy(observation)
    tampered["payload"]["confidence"] = 0.5
    rejected = interpret_observation(
        tampered, objective.dialogue_topics, policy=VERIFIED_POLICY
    )
    assert rejected.state.inventory.meta.status == "unknown"
    assert "payload_integrity_mismatch" in {item.code for item in rejected.diagnostics}


def test_grounding_benchmark_reports_real_metrics_and_missing_quest_dataset():
    result = run_benchmark()
    assert result["experiment"]["id"] == "quest-grounding-benchmark-v1"
    aggregate = result["aggregate"]
    assert aggregate["inventory_panel_presence_accuracy"] == 1.0
    assert aggregate["inventory_slot_occupancy_accuracy"] == 1.0
    assert aggregate["inventory_slot_f1"] == 1.0
    assert aggregate["inventory_item_identity_accuracy"] is None
    assert aggregate["inventory_item_identity_abstention_rate"] == 1.0
    assert aggregate["dialogue_panel_presence_accuracy"] == 1.0
    assert aggregate["dialogue_known_template_accuracy"] == 1.0
    assert aggregate["dialogue_semantic_abstention_rate"] == 1.0
    assert aggregate["dialogue_false_modal_claims"] == 0
    assert aggregate["entity_precision"] == pytest.approx(0.419355, abs=1e-6)
    assert aggregate["entity_recall"] == pytest.approx(0.65)
    assert aggregate["entity_f1"] == pytest.approx(0.509804, abs=1e-6)
    assert aggregate["spatial_world_position_accuracy"] is None
    assert aggregate["integration_smoke_passed"] is True
    assert aggregate["milestone_complete"] is False
    quest = result["quest_progression"]
    assert quest["status"] == "unavailable_missing_visual_dataset"
    assert quest["synthetic_substitution_used"] is False
    assert quest["blocked_on"]["status"] == "required_missing_dataset"
