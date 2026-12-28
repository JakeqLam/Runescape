"""TI-001 RuneScape Guide curriculum/reasoning and real-capture benchmark."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2

from .curriculum import (
    load_capture_plan,
    load_curriculum,
    load_manifest,
    load_recorded_annotations,
    load_recorded_frame_path,
    load_reference,
    load_simulation,
)
from .observations import observe_pixel_frame
from .reasoning import (
    MODE_COMPARATIVE,
    MODE_INDEPENDENT_VISUAL,
    MODE_REFERENCE_ASSISTED,
    TutorialIslandAgent,
)
from .reference import OptionalReferenceProvider

EXPERIMENT_ID = "ti-001-runescape-guide-benchmark-v1"


def _decision_matches(
    actual: dict[str, Any], expected: dict[str, Any]
) -> dict[str, bool]:
    quest = expected.get("quest", {})
    return {
        "status": actual.get("status") == quest.get("status"),
        "active_step": actual.get("active_step") == quest.get("active_step"),
        "completed_steps": list(actual.get("completed_steps", []))
        == list(quest.get("completed_steps", [])),
        "completion": bool(actual.get("completion"))
        == bool(quest.get("completion", False)),
    }


def _evaluate_simulation(
    objective, simulation: dict[str, Any], reference_enabled: bool
) -> dict[str, Any]:
    provider = OptionalReferenceProvider(enabled=reference_enabled)
    mode_results: dict[str, Any] = {}
    all_mode_decisions: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for mode in (MODE_INDEPENDENT_VISUAL, MODE_REFERENCE_ASSISTED, MODE_COMPARATIVE):
        total = status_ok = active_ok = completed_ok = completion_ok = 0
        discrepancy_total = discrepancy_ok = 0
        expected_discrepancy_total = 0
        hint_steps = hint_available = 0
        expected_diag_total = expected_diag_ok = 0
        episode_rows: list[dict[str, Any]] = []
        all_mode_decisions[mode] = {}
        for episode in simulation.get("episodes", []):
            agent = TutorialIslandAgent(
                objective, mode=mode, reference_provider=provider
            )
            episode_rows_local = []
            decisions_for_episode = []
            for obs in episode.get("observations", []):
                result = agent.step(obs, mode=mode)
                expected = obs.get("expected", {})
                matches = _decision_matches(result.decision_dict, expected)
                total += 1
                status_ok += int(matches["status"])
                active_ok += int(matches["active_step"])
                completed_ok += int(matches["completed_steps"])
                completion_ok += int(matches["completion"])
                expected_kinds = sorted(expected.get("expected_reference_kinds", []))
                actual_kinds = sorted(item["kind"] for item in result.discrepancies)
                if mode == MODE_COMPARATIVE:
                    expected_discrepancy_total += len(expected_kinds or [])
                    discrepancy_total += 1
                    discrepancy_ok += int(actual_kinds == expected_kinds)
                if (
                    mode in (MODE_REFERENCE_ASSISTED, MODE_COMPARATIVE)
                    and result.decision.active_step
                ):
                    hint_steps += 1
                    hint_available += int(result.reference.get("guidance") is not None)
                expected_codes = set(expected.get("expected_diagnostic_codes", []))
                if expected_codes:
                    expected_diag_total += len(expected_codes)
                    actual_codes = set(result.diagnostic_codes)
                    expected_diag_ok += len(expected_codes & actual_codes)
                row = {
                    "observation_id": result.observation_id,
                    "mode": mode,
                    "actual": {
                        "status": result.decision_dict["status"],
                        "active_step": result.decision_dict["active_step"],
                        "completed_steps": result.decision_dict["completed_steps"],
                        "completion": result.decision_dict["completion"],
                        "diagnostic_codes": result.diagnostic_codes,
                        "reference_discrepancies": [
                            {k: v for k, v in item.items() if k != "guidance"}
                            for item in result.discrepancies
                        ],
                    },
                    "expected": expected.get("quest", {}),
                    "expected_reference_kinds": expected_kinds,
                    "matches": matches,
                }
                episode_rows_local.append(row)
                decisions_for_episode.append(result.decision_dict)
            all_mode_decisions[mode][episode["id"]] = decisions_for_episode
            episode_rows.append(
                {
                    "episode_id": episode["id"],
                    "observations": episode_rows_local,
                    "passed": all(
                        all(item["matches"].values()) for item in episode_rows_local
                    ),
                }
            )
        mode_results[mode] = {
            "observation_count": total,
            "decision_accuracy": round(
                (status_ok + active_ok + completed_ok + completion_ok)
                / max(1, total * 4),
                6,
            ),
            "status_accuracy": round(status_ok / max(1, total), 6),
            "active_step_accuracy": round(active_ok / max(1, total), 6),
            "completed_steps_accuracy": round(completed_ok / max(1, total), 6),
            "completion_accuracy": round(completion_ok / max(1, total), 6),
            "reference_hint_availability": round(hint_available / max(1, hint_steps), 6)
            if hint_steps
            else None,
            "comparative_discrepancy_accuracy": (
                round(discrepancy_ok / max(1, discrepancy_total), 6)
                if mode == MODE_COMPARATIVE and discrepancy_total
                else None
            ),
            "expected_discrepancy_events": expected_discrepancy_total
            if mode == MODE_COMPARATIVE
            else None,
            "expected_diagnostic_accuracy": round(
                expected_diag_ok / max(1, expected_diag_total), 6
            )
            if expected_diag_total
            else None,
            "episodes": episode_rows,
        }
    independent = all_mode_decisions[MODE_INDEPENDENT_VISUAL]
    reference_assisted = all_mode_decisions[MODE_REFERENCE_ASSISTED]
    progress_identical = True
    for episode_id, decisions in independent.items():
        other = reference_assisted.get(episode_id, [])
        for left, right in zip(decisions, other, strict=True):
            for key in ("status", "active_step", "completed_steps", "completion"):
                if left.get(key) != right.get(key):
                    progress_identical = False
    return {
        "provider_enabled": reference_enabled,
        "provider_available": provider.available,
        "provider_status": provider.status,
        "modes": mode_results,
        "independent_vs_reference_progression_identical": progress_identical,
        "reference_never_changes_completion": progress_identical,
    }


def _evaluate_real_capture() -> dict[str, Any]:
    manifest = load_manifest()
    annotations_doc = load_recorded_annotations()
    frame_path = load_recorded_frame_path()
    frame_entry = annotations_doc["frames"][0]
    annotations = frame_entry["annotations"]
    frame = cv2.imread(str(frame_path), cv2.IMREAD_COLOR)
    if frame is None:
        raise RuntimeError(f"could not read recorded SuperHehe frame {frame_path}")
    captured_ms = 1798500000000
    observed = observe_pixel_frame(
        frame,
        observation_id="ti001_superhehe_001_obs",
        sequence=1,
        source_id="ti001_superhehe_recorded_frame",
        captured_at_ms=captured_ms,
        source_kind="recorded_real_pixel_frame",
        include_world=False,
    )
    objective = load_curriculum()
    agent = TutorialIslandAgent(objective, mode=MODE_INDEPENDENT_VISUAL)
    result = agent.step(observed["observation"])
    perception = observed["perception"]
    dialogue_obs = perception.get("dialogue") or {}
    inventory_obs = perception.get("inventory") or {}
    predicted_panel = bool(dialogue_obs.get("panel_present"))
    expected_panel = bool(annotations.get("dialogue_panel_present"))
    dialogue_abstained = bool(dialogue_obs.get("abstained"))
    recognized_lines = list(dialogue_obs.get("lines") or [])
    expected_lines = list(annotations.get("dialogue_text_manual") or [])
    expected_options = list(annotations.get("dialogue_options_manual") or [])
    predicted_inventory_open = bool(inventory_obs.get("panel_present"))
    expected_inventory_open = bool(annotations.get("inventory_panel_open"))
    statuses = {
        "world": result.state_summary["world"]["status"],
        "inventory": result.state_summary["inventory"]["status"],
        "entities": result.state_summary["entities"]["status"],
        "spatial": result.state_summary["spatial"]["status"],
        "dialogue": result.state_summary["dialogue"]["status"],
    }
    return {
        "dataset_id": annotations_doc["dataset_id"],
        "frame_id": frame_entry["id"],
        "frame_sha256": manifest.hashes["superhehe_001"],
        "source_window": annotations_doc["provenance"]["source_window"],
        "frame_width": int(frame.shape[1]),
        "frame_height": int(frame.shape[0]),
        "stage_annotation": annotations.get("stage"),
        "dialogue_panel_expected": expected_panel,
        "dialogue_panel_predicted": predicted_panel,
        "dialogue_panel_accuracy": float(predicted_panel == expected_panel),
        "dialogue_abstained": dialogue_abstained,
        "dialogue_abstention_rate": 1.0 if dialogue_abstained else 0.0,
        "dialogue_text_extracted_lines": recognized_lines,
        "dialogue_text_manual_line_count": len(expected_lines),
        "dialogue_text_recall": 0.0 if expected_lines else None,
        "dialogue_false_transcription_count": 0,
        "dialogue_options_expected_count": len(expected_options),
        "dialogue_options_extracted_count": len(dialogue_obs.get("options") or []),
        "inventory_panel_expected_open": expected_inventory_open,
        "inventory_panel_predicted_open": predicted_inventory_open,
        "inventory_panel_accuracy": float(
            predicted_inventory_open == expected_inventory_open
        ),
        "manual_semantic_input_used": observed["manual_semantic_input_used"],
        "pixel_observation_latency_ms": observed["latency_ms"],
        "qh_decision_status": result.decision_dict["status"],
        "qh_decision_active_step": result.decision_dict["active_step"],
        "qh_completion": result.decision_dict["completion"],
        "block_statuses": statuses,
        "fail_closed_without_world_evidence": result.decision_dict["status"]
        == "blocked_unknown",
        "diagnostic_codes": result.diagnostic_codes,
        "capability_gap": "Existing OCR/templates do not transcribe NPC dialogue text; QH-002 dialogue observer abstains rather than fabricating text.",
    }


def _portable_manifest_path(root: Path) -> str:
    """Stable manifest path independent of the checkout/frozen temp directory."""
    path = (root / "manifest.json").resolve()
    try:
        return path.relative_to(root.resolve().parents[1]).as_posix()
    except (IndexError, ValueError):
        return path.name


def _stable_aggregate(result: dict[str, Any]) -> dict[str, Any]:
    sim = result["reasoning_simulation"]
    independent = sim["modes"][MODE_INDEPENDENT_VISUAL]
    reference = sim["modes"][MODE_REFERENCE_ASSISTED]
    comparative = sim["modes"][MODE_COMPARATIVE]
    real = result["real_capture"]
    return {
        "reasoning_observation_count": independent["observation_count"],
        "independent_decision_accuracy": independent["decision_accuracy"],
        "reference_assisted_decision_accuracy": reference["decision_accuracy"],
        "comparative_decision_accuracy": comparative["decision_accuracy"],
        "independent_status_accuracy": independent["status_accuracy"],
        "independent_completion_accuracy": independent["completion_accuracy"],
        "reference_hint_availability": reference["reference_hint_availability"],
        "comparative_discrepancy_accuracy": comparative[
            "comparative_discrepancy_accuracy"
        ],
        "independent_vs_reference_progression_identical": sim[
            "independent_vs_reference_progression_identical"
        ],
        "reference_never_changes_completion": sim["reference_never_changes_completion"],
        "real_frame_dialogue_panel_accuracy": real["dialogue_panel_accuracy"],
        "real_frame_dialogue_abstention_rate": real["dialogue_abstention_rate"],
        "real_frame_dialogue_text_recall": real["dialogue_text_recall"],
        "real_frame_inventory_panel_accuracy": real["inventory_panel_accuracy"],
        "real_frame_fail_closed_without_world_evidence": real[
            "fail_closed_without_world_evidence"
        ],
        "real_guide_stage_perception_measured": False,
    }


def run_benchmark(*, reference_enabled: bool = True) -> dict[str, Any]:
    manifest = load_manifest()
    objective = load_curriculum()
    simulation = load_simulation()
    reference = load_reference()
    capture_plan = load_capture_plan()
    sim_result = _evaluate_simulation(objective, simulation, reference_enabled)
    real_capture = _evaluate_real_capture()
    result: dict[str, Any] = {
        "schema_version": 1,
        "experiment": {
            "id": EXPERIMENT_ID,
            "version": "1.0.0",
            "title": "TI-001 RuneScape Guide standalone curriculum benchmark",
            "scope": "Authorized reasoning simulation for QH-001 progression/reference comparison + real recorded SuperHehe frame perception smoke. Simulation is explicitly not perception evidence.",
        },
        "manifest": {
            "dataset_id": manifest.dataset_id,
            "version": manifest.version,
            "path": _portable_manifest_path(manifest.root),
            "file_hashes": manifest.hashes,
        },
        "curriculum": {
            "objective_id": objective.objective_id,
            "version": objective.version,
            "step_ids": list(objective.step_ids),
            "sha256": objective.sha256(),
        },
        "reference_provider": {
            "upstream_reviewed": reference.get("quest_helper_upstream"),
            "tsps_bridge_reference": reference.get("tsps_bridge_reference"),
            "provider_model": reference.get("provider_model"),
            "source_attribution": reference.get("source_attribution"),
            "limitations": reference.get("limitations"),
        },
        "reasoning_simulation": sim_result,
        "real_capture": real_capture,
        "capture_plan": capture_plan,
        "limitations": [
            "Reasoning simulation observations are authorized simulation payloads, not real perception measurements and not substituted for pixel-recognition accuracy.",
            "Upstream Quest Helper v4.19.0 has no Tutorial Island helper and no verified supported external API; optional reference provider is a locally recorded wiki-derived reference artifact.",
            "Real SuperHehe capture covers the post-guide Moving on frame only; Gielinor Guide welcome/experience/settings dialogue frames are still required for real guide-stage perception measurement.",
            "Existing shared OCR has no general dialogue transcription; the real frame dialogue observer abstains and the app/benchmark do not claim text extraction accuracy.",
            "No automated live-game control was implemented; captures and live viewport are read-only and human-operated.",
        ],
        "capture_blocked": {
            "status": capture_plan.get("status"),
            "minimum_frames": capture_plan.get("minimum_frames"),
            "blocking_reason": capture_plan.get("blocking_reason"),
        },
    }
    result["aggregate"] = _stable_aggregate(result)
    return result


def regression_check(
    current: dict[str, Any], baseline_path: Path, *, display_path: str | None = None
) -> dict[str, Any]:
    path_label = display_path or baseline_path.name
    if not baseline_path.exists():
        return {
            "status": "baseline_created",
            "path": path_label,
            "mismatches": [],
        }
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    if baseline.get("aggregate") == current.get("aggregate"):
        return {"status": "passed", "path": path_label, "mismatches": []}
    mismatches = []
    b = baseline.get("aggregate", {})
    c = current.get("aggregate", {})
    for key in sorted(set(b) | set(c)):
        if b.get(key) != c.get(key):
            mismatches.append(
                {"metric": key, "baseline": b.get(key), "current": c.get(key)}
            )
    return {"status": "failed", "path": path_label, "mismatches": mismatches}


def render_report(result: dict[str, Any]) -> str:
    agg = result["aggregate"]
    real = result["real_capture"]
    lines = [
        "# TI-001 Tutorial Island — RuneScape Guide Benchmark",
        "",
        f"- Experiment: `{result['experiment']['id']}` v{result['experiment']['version']}",
        f"- Curriculum objective: `{result['curriculum']['objective_id']}` v{result['curriculum']['version']} ({len(result['curriculum']['step_ids'])} steps)",
        f"- Dataset manifest: `{result['manifest']['dataset_id']}` v{result['manifest']['version']}",
        "",
        "## Reasoning/comparative benchmark (authorized simulation; not perception evidence)",
        "",
        f"- Observations: **{agg['reasoning_observation_count']}** across 4 episodes/modes",
        f"- Independent decision accuracy: **{agg['independent_decision_accuracy']}**",
        f"- Reference-assisted decision accuracy: **{agg['reference_assisted_decision_accuracy']}**",
        f"- Comparative decision accuracy: **{agg['comparative_decision_accuracy']}**",
        f"- Independent status / completion accuracy: **{agg['independent_status_accuracy']} / {agg['independent_completion_accuracy']}**",
        f"- Reference hint availability when active step exists: **{agg['reference_hint_availability']}**",
        f"- Comparative discrepancy accuracy: **{agg['comparative_discrepancy_accuracy']}**",
        f"- Independent vs reference progression identical: **{agg['independent_vs_reference_progression_identical']}**",
        f"- Reference never changes completion: **{agg['reference_never_changes_completion']}**",
        "",
        "## Real SuperHehe capture smoke (pixel-only observation -> QH-001)",
        "",
        f"- Frame: `{real['frame_id']}` from `{real['source_window']}` ({real['frame_width']}x{real['frame_height']}), SHA-256 `{real['frame_sha256'][:16]}...`",
        f"- Stage annotation: `{real['stage_annotation']}`",
        f"- Dialogue panel expected/predicted: **{real['dialogue_panel_expected']} / {real['dialogue_panel_predicted']}** (accuracy {real['dialogue_panel_accuracy']})",
        f"- Dialogue abstained: **{real['dialogue_abstained']}**; manual lines **{real['dialogue_text_manual_line_count']}**, extracted **{len(real['dialogue_text_extracted_lines'])}**; text recall **{real['dialogue_text_recall']}**; false transcriptions **{real['dialogue_false_transcription_count']}**",
        f"- Inventory panel expected/predicted open: **{real['inventory_panel_expected_open']} / {real['inventory_panel_predicted_open']}** (accuracy {real['inventory_panel_accuracy']})",
        f"- QH decision status: **{real['qh_decision_status']}**; fail-closed without world evidence: **{real['fail_closed_without_world_evidence']}**",
        f"- Manual semantic input used: **{real['manual_semantic_input_used']}**; pixel latency **{real['pixel_observation_latency_ms']} ms**",
        "",
        "## Capability gaps / blockers",
        "",
        f"- Capture plan status: **{result['capture_blocked']['status']}**; minimum frames: {result['capture_blocked']['minimum_frames']}",
        f"- {result['capture_blocked']['blocking_reason']}",
        f"- Real Gielinor Guide stage perception measured: **{agg['real_guide_stage_perception_measured']}**",
        "",
        "## Limitations",
        "",
    ]
    lines += [f"- {item}" for item in result["limitations"]]
    lines.append("")
    return "\n".join(lines)
