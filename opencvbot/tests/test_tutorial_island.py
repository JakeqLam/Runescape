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
    load_curriculum,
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
    assert manifest.version == "1.0.0"
    assert len(manifest.files) == 6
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
    annotations = load_recorded_annotations()
    assert annotations["frames"][0]["annotations"]["dialogue_panel_present"] is True
    frame = cv2.imread(str(load_recorded_frame_path()))
    assert frame is not None and frame.shape[1] == 1036 and frame.shape[0] == 493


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
    # Frame is post-guide; no manual world evidence -> QH-001 must fail closed.
    objective = load_curriculum()
    agent = TutorialIslandAgent(objective, mode=MODE_INDEPENDENT_VISUAL)
    result = agent.step(observation)
    assert result.decision_dict["status"] == "blocked_unknown"
    assert result.decision_dict["completion"] is False
    assert result.decision_dict["active_step"] is None
    assert result.state_summary["world"]["status"] == "unknown"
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


def test_ti_smoke_test_and_gui_launch_structure(tmp_path, monkeypatch):
    monkeypatch.setenv("TUTORIAL_ISLAND_DATA", str(tmp_path))
    output = tmp_path / "smoke.json"
    assert smoke_test(str(output)) == 0
    smoke = json.loads(output.read_text(encoding="utf-8"))
    assert smoke["ok"] is True
    assert smoke["version"] == APP_VERSION
    assert smoke["reference_optional"] is True
    assert smoke["gui_importable"] is True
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
        assert app._last_result.decision_dict["status"] == "blocked_unknown"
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
    assert "TutorialIsland.exe" in build
    assert "--smoke-test" in build
    assert (
        root / "experiments" / "tutorial_island" / "benchmark" / "latest.json"
    ).is_file()
    assert (
        root / "experiments" / "tutorial_island" / "benchmark" / "report.md"
    ).is_file()
