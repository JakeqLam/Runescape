"""Tests for TI-001 standalone Tutorial Island Agent Lab."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import pytest

from tutorialisland import APP_VERSION, data_dir
from tutorialisland.app_entry import smoke_test
from tutorialisland.benchmark import EXPERIMENT_ID, run_benchmark
from tutorialisland.curriculum import (
    load_capture_plan,
    load_chat_ocr_calibration,
    load_curriculum,
    load_login_annotations,
    load_login_frame_path,
    load_manifest,
    load_recorded_annotations,
    load_recorded_frame_path,
    load_reference,
    load_simulation,
)
from tutorialisland.observations import (
    append_annotation,
    load_episode,
    observe_pixel_frame,
    record_frame_files,
)
from tutorialisland.reasoning import (
    MODE_COMPARATIVE,
    MODE_INDEPENDENT_VISUAL,
    MODE_REFERENCE_ASSISTED,
    TutorialIslandAgent,
)
from tutorialisland.reference import OptionalReferenceProvider
from tutorialisland.run import run_and_write


def test_ti_manifest_curriculum_reference_and_capture_plan_validate():
    manifest = load_manifest()
    assert manifest.dataset_id == "ti001_tutorial_island_v1"
    assert manifest.version == "1.5.0"
    assert len(manifest.files) == 21
    objective = load_curriculum()
    assert objective.objective_id == "tutorial_island_gielinor_guide_v1"
    assert objective.step_ids == (
        "locate_gielinor_guide",
        "talk_to_gielinor_guide",
        "choose_experience_path",
        "review_settings_briefing",
    )
    reference = load_reference()
    assert (
        reference["quest_helper_upstream"]["tutorial_island_helper_supported"] is False
    )
    assert reference["quest_helper_upstream"]["license"] == "BSD-2-Clause"
    assert (
        "native Tutorial Island route" in reference["tsps_bridge_reference"]["finding"]
    )
    simulation = load_simulation()
    assert simulation["provenance"]["kind"] == "authorized_simulation"
    assert simulation["provenance"]["perception_evidence"] is False
    assert len(simulation["episodes"]) == 4
    plan = load_capture_plan()
    assert plan["status"] == "required_missing_real_guide_frames"
    assert plan["minimum_frames"] >= 6
    assert plan["captured_evidence"][0]["frame_id"] == "guide_stage_exit"
    assert plan["captured_evidence"][0]["frames"] == [
        "superhehe_001",
        "superhehe_002",
        "superhehe_003",
    ]
    assert "guide_welcome_dialogue" in plan["remaining_missing_frames"]
    annotations = load_recorded_annotations()
    recorded_annotations = annotations["frames"][0]["annotations"]
    assert recorded_annotations["dialogue_panel_present"] is True
    assert recorded_annotations["dialogue_panel_bbox_manual"] == [2, 331, 508, 461]
    assert recorded_annotations["logged_in_manual"] is True
    frame = cv2.imread(str(load_recorded_frame_path()))
    assert frame is not None and frame.shape[1] == 1036 and frame.shape[0] == 493
    login_annotations = load_login_annotations()
    login_frame_entry = login_annotations["frames"][0]
    assert login_frame_entry["annotations"]["logged_in_manual"] is False
    assert login_frame_entry["annotations"]["dialogue_panel_present"] is False
    login_frame = cv2.imread(str(load_login_frame_path()))
    assert login_frame is not None and login_frame.shape == (503, 1042, 3)
    for frame_id, shape in (
        ("superhehe_002", (534, 1046, 3)),
        ("superhehe_003", (503, 765, 3)),
    ):
        frame = cv2.imread(str(manifest.files[frame_id]))
        assert frame is not None and frame.shape == shape
        ann_raw = json.loads(
            manifest.files[f"{frame_id}.annotations"].read_text(encoding="utf-8")
        )
        ann = ann_raw["frames"][0]["annotations"]
        assert ann["stage"] == "tutorial_after_gielinor_guide_moving_on"
        assert ann["capture_plan_frame_id"] == "guide_stage_exit"
        assert ann["logged_in_manual"] is True
        assert ann["dialogue_panel_present"] is True
        assert ann["dialogue_modality_manual"] == "chatbox_message_not_npc_modal"
    calibration = load_chat_ocr_calibration()
    assert calibration["provenance"]["manual_transcription"] is True
    assert len(calibration["frames"]) == 2


def test_ti_reference_provider_is_optional_and_never_controls_completion(monkeypatch):
    objective = load_curriculum()
    sim = load_simulation()
    episode = next(e for e in sim["episodes"] if e["id"] == "guide_full_success")
    provider_on = OptionalReferenceProvider(enabled=True)
    provider_off = OptionalReferenceProvider(enabled=False)
    assert provider_on.available and not provider_off.available
    assert provider_on.status_dict()["mandatory_dependency"] is False

    agent_on = TutorialIslandAgent(
        objective, mode=MODE_REFERENCE_ASSISTED, reference_provider=provider_on
    )
    agent_off = TutorialIslandAgent(
        objective, mode=MODE_INDEPENDENT_VISUAL, reference_provider=provider_off
    )
    for obs in episode["observations"]:
        r_on = agent_on.step(obs)
        r_off = agent_off.step(obs)
        for key in ("status", "active_step", "completed_steps", "completion"):
            assert r_on.decision_dict[key] == r_off.decision_dict[key]
        if r_off.decision.active_step:
            assert r_off.reference["guidance"] is None
    assert agent_on.session.store.objective_completed is True
    assert agent_off.session.store.objective_completed is True
    # Disabling reference via environment is safe and explicit.
    monkeypatch.setenv("TUTORIAL_ISLAND_DISABLE_REFERENCE", "1")
    assert OptionalReferenceProvider().available is False


def test_ti_benchmark_reasoning_modes_real_superhehe_capture_and_regression(tmp_path):
    result = run_benchmark()
    assert result["experiment"]["id"] == EXPERIMENT_ID
    agg = result["aggregate"]
    assert agg["reasoning_observation_count"] == 11
    assert agg["independent_decision_accuracy"] == 1.0
    assert agg["reference_assisted_decision_accuracy"] == 1.0
    assert agg["comparative_decision_accuracy"] == 1.0
    assert agg["comparative_discrepancy_accuracy"] == 1.0
    assert agg["reference_hint_availability"] == 1.0
    assert agg["independent_vs_reference_progression_identical"] is True
    assert agg["reference_never_changes_completion"] is True
    assert agg["real_frame_dialogue_panel_accuracy"] == 1.0
    assert agg["real_frame_dialogue_abstention_rate"] == 1.0
    assert agg["real_frame_dialogue_text_recall"] == 0.0
    assert agg["real_frame_inventory_panel_accuracy"] == 1.0
    assert agg["real_frame_fail_closed_without_world_evidence"] is True
    assert agg["real_guide_stage_perception_measured"] is False
    real = result["real_capture"]
    assert real["source_window"] == "RuneLite - SuperHehe"
    assert real["manual_semantic_input_used"] is False
    assert real["pixel_observation_latency_ms"] >= 0.0
    assert real["capability_gap"]
    # No synthetic perception claim: simulation explicitly not perception evidence.
    assert (
        result["reasoning_simulation"]["modes"][MODE_COMPARATIVE][
            "comparative_discrepancy_accuracy"
        ]
        == 1.0
    )
    assert "authorized simulation" in result["limitations"][0].lower()
    # Persisted result/baseline/report regression works in an isolated output dir.
    written = run_and_write(output_dir=tmp_path)
    assert written["aggregate"] == result["aggregate"]
    assert written["regression"] == {
        "status": "passed",
        "path": "baseline.json",
        "mismatches": [],
    }
    assert (tmp_path / "baseline.json").is_file()
    baseline = json.loads((tmp_path / "baseline.json").read_text(encoding="utf-8"))
    assert baseline["regression"]["status"] == "baseline_created"
    assert (tmp_path / "latest.json").is_file()
    assert written["manifest"]["path"] == "experiments/tutorial_island/manifest.json"
    assert (tmp_path / "report.md").is_file()
    again = run_and_write(output_dir=tmp_path)
    assert again["regression"] == {
        "status": "passed",
        "path": "baseline.json",
        "mismatches": [],
    }
    report = (
        Path(__file__).resolve().parents[2]
        / "experiments"
        / "tutorial_island"
        / "benchmark"
        / "report.md"
    )
    assert report.is_file() and "SuperHehe" in report.read_text(encoding="utf-8")


def test_ti_real_recording_replay_annotation_and_independent_storage(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("TUTORIAL_ISLAND_DATA", str(tmp_path))
    assert data_dir() == tmp_path
    frame_path = load_recorded_frame_path()
    episode_path = record_frame_files(
        [frame_path],
        episode_id="test_recording",
        source_id="RuneLite - SuperHehe",
        output_path=tmp_path / "recordings" / "test_recording.json",
    )
    episode = load_episode(episode_path)
    assert episode["kind"] == "recorded_real_pixel_frames"
    assert episode["provenance"]["manual_semantic_input_used"] is False
    frame_entry = episode["frames"][0]
    assert (episode_path.parent / frame_entry["image_path"]).is_file()
    observation = frame_entry["observation"]
    assert observation["source_kind"] == "recorded_pixel_frame"
    assert observation["payload_sha256"]
    assert "grounding" in observation["payload"]
    # Pixel world observer supplies logged-in truth for this in-game frame, but
    # entity/dialogue evidence is still missing so QH-001 advances only to the
    # next unverified step and never claims completion.
    assert observation["payload"]["world"] == {
        "logged_in": True,
        "game_state": "logged_in",
    }
    objective = load_curriculum()
    agent = TutorialIslandAgent(objective, mode=MODE_INDEPENDENT_VISUAL)
    result = agent.step(observation)
    assert result.decision_dict["status"] == "ready"
    assert result.decision_dict["completion"] is False
    assert result.decision_dict["active_step"] == "locate_gielinor_guide"
    assert result.state_summary["world"]["status"] == "known"
    assert result.state_summary["dialogue"]["status"] == "unknown"
    # Annotation workflow persists independently.
    note_path = append_annotation(
        episode_path,
        note="manual review of post-guide Moving on frame",
        expected_status="blocked_unknown",
        expected_active_step="",
        frame_index=0,
    )
    assert note_path.is_file()
    saved = json.loads(note_path.read_text(encoding="utf-8"))
    assert saved["annotations"][0]["note"].startswith("manual review")
    assert (
        load_episode(episode_path)["annotations"][0]["expected_status"]
        == "blocked_unknown"
    )


def test_ti_pixel_observation_uses_qh002_without_manual_semantics():
    frame = cv2.imread(str(load_recorded_frame_path()), cv2.IMREAD_COLOR)
    observed = observe_pixel_frame(
        frame,
        observation_id="obs_real",
        sequence=1,
        source_id="RuneLite - SuperHehe",
        captured_at_ms=1000,
    )
    assert observed["manual_semantic_input_used"] is False
    assert observed["observation"]["payload_sha256"]
    assert observed["perception"]["dialogue"]["panel_present"] is True
    assert observed["perception"]["dialogue"]["abstained"] is True
    assert observed["perception"]["inventory"]["panel_present"] is False
    assert "dialogue" not in observed["observation"]["payload"]


def test_ti003_shared_session_infrastructure_and_continued_evaluation(tmp_path):
    from tutorialisland.ti003 import EXPERIMENT_ID as TI003_ID
    from tutorialisland.ti003 import run_and_write as run_ti003_and_write

    result = run_ti003_and_write(output_dir=tmp_path)
    assert result["experiment"]["id"] == TI003_ID
    assert result["experiment"]["baseline_commit"] == "e38c89d"
    agg = result["aggregate"]
    assert agg["real_session_logged_in_accuracy"] == 1.0
    assert agg["shared_world_agreement_accuracy"] == 1.0
    assert (
        agg["authorized_simulated_transitions_passed"]
        == agg["authorized_simulated_transition_count"]
    )
    assert agg["feed_override_passed"] is True
    assert agg["client_selection_passed"] == agg["client_selection_total"]
    assert agg["login_identity_redaction_verified"] is True
    assert agg["panel_bbox_iou"] == 1.0
    assert agg["panel_bbox_exact_match"] is True
    assert agg["login_panel_absent"] is True
    assert agg["fixed_dialogue_ocr_abstained"] is True
    assert agg["real_guide_stage_perception_measured"] is False
    assert result["regression"] == {
        "status": "passed",
        "path": "ti003_baseline.json",
        "mismatches": [],
    }
    assert (tmp_path / "ti003_latest.json").is_file()
    assert (tmp_path / "ti003_report.md").is_file()
    report = (tmp_path / "ti003_report.md").read_text(encoding="utf-8")
    assert "TI-003" in report and "Shared session infrastructure" in report


def test_ti004_continuous_curriculum_and_authorized_execution_simulation(tmp_path):
    from tutorialisland.ti004 import EXPERIMENT_ID as TI004_ID
    from tutorialisland.ti004 import run_and_write as run_ti004_and_write

    result = run_ti004_and_write(output_dir=tmp_path)
    assert result["experiment"]["id"] == TI004_ID
    assert result["experiment"]["baseline_commit"] == "125398b"
    agg = result["aggregate"]
    assert agg["chatbox_non_modal_specificity"] == 1.0
    assert agg["chatbox_modal_frame_count"] == 3
    assert agg["spurious_guide_topic_before"] is True
    assert agg["spurious_guide_topic_after"] is False
    assert agg["chatbox_false_topic_eliminated"] is True
    assert agg["shared_panel_detector_agreement"] == 1.0
    assert agg["authorized_execution_observations"] == 11
    assert agg["authorized_execution_action_accuracy"] == 1.0
    assert agg["authorized_execution_unsafe_actions"] == 0
    assert agg["authorized_execution_completed_episodes"] == 1
    assert agg["authorized_execution_negative_episodes_preserved"] == 3
    assert agg["real_guide_frames_captured"] == 0
    assert agg["real_guide_stage_perception_measured"] is False
    assert result["regression"] == {
        "status": "passed",
        "path": "ti004_baseline.json",
        "mismatches": [],
    }
    execution = result["authorized_execution"]
    assert execution["live_control_allowed"] is False
    assert all(episode["all_actions_safe"] for episode in execution["episodes"])
    assert all(episode["all_actions_matched"] for episode in execution["episodes"])
    assert (tmp_path / "ti004_latest.json").is_file()
    assert (tmp_path / "ti004_report.md").is_file()
    report = (tmp_path / "ti004_report.md").read_text(encoding="utf-8")
    assert "TI-004" in report and "Authorized execution simulation" in report


def test_ti005_real_tutorial_island_session_evidence(tmp_path):
    from tutorialisland.ti005 import EXPERIMENT_ID as TI005_ID
    from tutorialisland.ti005 import run_and_write as run_ti005_and_write

    result = run_ti005_and_write(output_dir=tmp_path)
    assert result["experiment"]["id"] == TI005_ID
    assert result["experiment"]["baseline_commit"] == "1a0b0ea"
    agg = result["aggregate"]
    assert agg["real_frame_count"] == 9
    assert agg["real_logged_in_accuracy_before"] == 0.777778
    assert agg["real_logged_in_accuracy_after"] == 1.0
    assert agg["real_in_game_accuracy_before"] == 0.666667
    assert agg["real_in_game_accuracy_after"] == 1.0
    assert agg["real_false_logged_in_claims"] == 0
    assert agg["real_world_observer_agreement"] == 1.0
    assert agg["held_out_real_frame_count"] == 1
    assert agg["held_out_logged_in_accuracy_before"] == 0.0
    assert agg["held_out_logged_in_accuracy_after"] == 1.0
    assert agg["live_observation_frame_count"] == 2
    assert agg["live_world_known_before_rate"] == 0.0
    assert agg["live_world_known_after_rate"] == 1.0
    assert agg["live_qh_ready_before_rate"] == 0.0
    assert agg["live_qh_ready_after_rate"] == 1.0
    assert agg["live_active_step_locate_guide_after_rate"] == 1.0
    assert agg["live_objective_completion_claims"] == 0
    assert agg["live_safe_plan_rate"] == 1.0
    assert agg["live_dialogue_panel_present_rate"] == 1.0
    assert agg["live_dialogue_panel_bbox_exact_match_rate"] == 1.0
    assert agg["live_dialogue_ocr_abstention_rate"] == 1.0
    assert agg["live_dialogue_text_available_rate"] == 0.0
    assert agg["authorized_simulation_action_accuracy"] == 1.0
    assert agg["authorized_simulation_unsafe_actions"] == 0
    assert agg["authorized_simulation_completed_episodes"] == 1
    assert agg["authorized_simulation_negative_episodes_preserved"] == 3
    assert agg["real_guide_dialogue_frames_available"] == 0
    assert agg["real_guide_stage_objective_completion_verified"] is False
    assert result["regression"] == {
        "status": "passed",
        "path": "ti005_baseline.json",
        "mismatches": [],
    }
    assert (tmp_path / "ti005_latest.json").is_file()
    assert (tmp_path / "ti005_report.md").is_file()
    report = (tmp_path / "ti005_report.md").read_text(encoding="utf-8")
    assert "TI-005" in report and "held-out" in report.lower()
    assert "guide_stage_exit" in report


def test_ti_smoke_test_and_gui_launch_structure(tmp_path, monkeypatch):
    monkeypatch.setenv("TUTORIAL_ISLAND_DATA", str(tmp_path))
    output = tmp_path / "smoke.json"
    assert smoke_test(str(output)) == 0
    smoke = json.loads(output.read_text(encoding="utf-8"))
    assert smoke["ok"] is True
    assert smoke["version"] == APP_VERSION
    assert smoke["reference_optional"] is True
    assert smoke["gui_importable"] is True
    assert smoke["ti003_experiment"] == "ti-003-shared-session-infrastructure-v1"
    assert smoke["ti003_regression"] == "passed"
    assert smoke["ti003_aggregate"]["authorized_simulated_transitions_passed"] == 5
    assert smoke["ti003_aggregate"]["login_identity_redaction_verified"] is True
    assert smoke["ti004_experiment"] == "ti-004-continuous-curriculum-evaluation-v1"
    assert smoke["ti004_regression"] == "passed"
    assert smoke["ti004_aggregate"]["chatbox_false_topic_eliminated"] is True
    assert smoke["ti004_aggregate"]["authorized_execution_action_accuracy"] == 1.0
    assert smoke["ti005_experiment"] == "ti-005-real-tutorial-island-evidence-v1"
    assert smoke["ti005_regression"] == "passed"
    assert smoke["ti005_aggregate"]["real_logged_in_accuracy_after"] == 1.0
    assert smoke["ti005_aggregate"]["held_out_logged_in_accuracy_after"] == 1.0
    assert smoke["ti005_aggregate"]["live_qh_ready_after_rate"] == 1.0
    assert (
        smoke["ti005_aggregate"]["real_guide_stage_objective_completion_verified"]
        is False
    )
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover
        pytest.skip(f"no display: {exc}")
    root.withdraw()
    try:
        from tutorialisland.gui import TutorialIslandApp

        app = TutorialIslandApp(root)
        assert app.tabs.index("end") == 4
        assert app.login_button.winfo_exists()
        assert app.session_var.get().startswith("Session:")
        assert app.login_background_var.get() in {True, False}
        assert app.curriculum_tree.exists("locate_gielinor_guide")
        assert app.reference.available is True
        app.mode_var.set("Independent visual reasoning")
        app._on_mode_changed()
        assert app.agent.mode == MODE_INDEPENDENT_VISUAL
        app.mode_var.set("Comparative evaluation")
        app._on_mode_changed()
        assert app.agent.mode == MODE_COMPARATIVE
        app.load_bundled_replay()
        assert app._episode is not None
        app.replay_all()
        assert app._last_result is not None
        assert app._last_result.decision_dict["status"] == "completed"
        assert app._last_result.decision_dict["completion"] is True
        assert app.curriculum_tree.exists("__objective__")
        assert app.guidance_text.get("1.0", "end").strip()
        assert app.reasoning_text.get("1.0", "end").strip()
        # Recorded real frame can be loaded/replayed independently with no reference.
        record_frame_files(
            [load_recorded_frame_path()],
            episode_id="gui_real",
            source_id="RuneLite - SuperHehe",
            output_path=tmp_path / "recordings" / "gui_real.json",
        )
        app._refresh_episode_list()
        app.episode_var.set("file:gui_real.json")
        app.load_selected_episode()
        app.step_replay()
        assert app._last_result.decision_dict["status"] == "ready"
        assert app._last_result.decision_dict["completion"] is False
        assert app._last_result.decision_dict["active_step"] == "locate_gielinor_guide"
        assert app.reference.available is True
        root.update_idletasks()
    finally:
        root.destroy()


def test_ti_packaging_files_target_standalone_exe():
    root = Path(__file__).resolve().parents[2]
    spec = (root / "tutorialisland" / "tutorialisland.spec").read_text(encoding="utf-8")
    build = (root / "tutorialisland" / "build_exe.ps1").read_text(encoding="utf-8")
    assert 'name="TutorialIsland"' in spec
    assert "experiments/tutorial_island" in spec
    assert "opencvbot/assets/chat_ocr" in spec
    assert "TutorialIsland.exe" in build
    assert "--smoke-test" in build
    assert (
        root / "experiments" / "tutorial_island" / "benchmark" / "latest.json"
    ).is_file()
    assert (
        root / "experiments" / "tutorial_island" / "benchmark" / "report.md"
    ).is_file()
    assert (root / "opencvbot" / "assets" / "chat_ocr" / "font_atlas_v1.npz").is_file()


def test_ti002_world_panel_ocr_and_before_after_replay(tmp_path):
    from tutorialisland.ti002 import EXPERIMENT_ID as TI002_ID
    from tutorialisland.ti002 import run_and_write as run_ti002_and_write

    result = run_ti002_and_write(output_dir=tmp_path)
    assert result["experiment"]["id"] == TI002_ID
    assert result["experiment"]["baseline_commit"] == "a2f55c2"
    agg = result["aggregate"]
    assert agg["world_real_frame_accuracy"] == 1.0
    assert agg["world_false_logged_in_claims"] == 0
    assert agg["dialogue_panel_presence_accuracy"] == 1.0
    assert agg["dialogue_panel_mean_bbox_iou"] > 0.95
    assert agg["ocr_baseline_character_accuracy"] == 0.0
    assert agg["ocr_baseline_abstention_rate"] == 1.0
    assert agg["ocr_heldout_loo_character_accuracy"] > 0.9
    assert agg["ocr_cross_frame_no_fail_to_reach_accuracy"] > 0.9
    assert agg["ocr_fixed_tutorial_font_abstained"] is True
    assert agg["real_frame_world_known_before"] is False
    assert agg["real_frame_world_known_after"] is True
    assert agg["real_frame_decision_status_before"] == "blocked_unknown"
    assert agg["real_frame_decision_status_after"] == "ready"
    assert agg["real_frame_active_step_after"] == "locate_gielinor_guide"
    assert agg["real_frame_completion_before"] is False
    assert agg["real_frame_completion_after"] is False
    assert agg["real_frame_completion_fail_closed"] is True
    assert agg["real_guide_stage_perception_measured"] is False
    assert result["regression"] == {
        "status": "passed",
        "path": "ti002_baseline.json",
        "mismatches": [],
    }
    assert (tmp_path / "ti002_latest.json").is_file()
    assert (tmp_path / "ti002_report.md").is_file()
    report = (tmp_path / "ti002_report.md").read_text(encoding="utf-8")
    assert "TI-002" in report and "OOD" in report


def test_ti_optional_chat_ocr_recognizes_real_chat_and_abstains_on_fixed_font():
    from experiments.quest_grounding.dialogue import DialogueObserver
    from opencvbot.chat_ocr import ChatOcr

    ocr = ChatOcr()
    assert ocr.available
    fixture = Path(__file__).parent / "fixtures" / "chat_no_fail.png"
    frame = cv2.imread(str(fixture))
    assert frame is not None
    observed = DialogueObserver(ocr=ocr).observe(frame, crop_mode=True)
    assert observed.panel_present and not observed.abstained
    assert observed.text_available and len(observed.lines) == 7
    assert observed.lines[0] == "Welcome to Old School RuneScape."
    assert observed.is_dialogue_modal is False
    semantic = observed.to_semantic_payload()
    assert semantic is not None and semantic["active"] is False
    # Fixed-classic Tutorial Island dialogue font is out of atlas distribution:
    # OCR must abstain instead of emitting hallucinated transcript lines.
    tutorial = cv2.imread(str(load_recorded_frame_path()))
    fixed = DialogueObserver(ocr=ocr).observe(tutorial)
    assert fixed.panel_present and fixed.panel_rect is not None
    assert fixed.abstained and fixed.lines == ()
    assert fixed.abstention_reason == "dialogue_ocr_unavailable_or_abstained"
