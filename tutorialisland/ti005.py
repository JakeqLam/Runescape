"""TI-005 real Tutorial Island session evidence evaluation.

Evaluates the shared session/world observer and observation->QH-001 reasoning
chain on real live SuperHehe captures collected read-only during a user-operated
Tutorial Island session.  The new live frame used to identify the fixed-classic
in-game session-classification gap is separated from the fresh post-fix live
frame held out from threshold design.  Authorized simulation remains the only
setting for autonomous action execution tests; no live input is performed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2

from experiments.quest_grounding.world import WorldObserver
from opencvbot.session import (
    _auth_state_from_features,
    classify_session_state,
    detect_session_state,
    screen_features,
)
from tutorialisland.curriculum import load_curriculum, load_manifest
from tutorialisland.execution import plan_next_action
from tutorialisland.observations import observe_pixel_frame
from tutorialisland.reasoning import MODE_INDEPENDENT_VISUAL, TutorialIslandAgent
from tutorialisland.ti004 import _evaluate_execution_simulation

EXPERIMENT_ID = "ti-005-real-tutorial-island-evidence-v1"
BASELINE_COMMIT = "1a0b0ea"
IN_GAME_STATES = frozenset({"in_game", "logout_panel"})


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(float(value), digits)


def _load_annotations(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["frames"][0]["annotations"]


def _legacy_detect_session_state(image):
    """Reproduce the pre-TI-005 visual decision by ignoring warm_fraction."""
    features = screen_features(image)
    legacy_features = dict(features)
    legacy_features["warm_fraction"] = 0.0
    visual = _auth_state_from_features(legacy_features)
    return classify_session_state(
        visual,
        canvas_width=int(features["canvas_width"]),
        mean_brightness=float(features["mean_brightness"]),
    )


def _real_frame_specs() -> list[dict[str, Any]]:
    manifest = load_manifest()

    def _ann(file_id: str) -> dict[str, Any]:
        return _load_annotations(manifest.files[file_id])

    specs: list[dict[str, Any]] = [
        {
            "frame_id": "superhehe_001",
            "path": manifest.files["superhehe_001"],
            "expected_logged_in": True,
            "expected_states": sorted(IN_GAME_STATES),
            "evaluation_role": "existing_recorded_real_ti_frame",
            "annotations": _ann("superhehe_001.annotations"),
        },
        {
            "frame_id": "superhehe_002",
            "path": manifest.files["superhehe_002"],
            "expected_logged_in": True,
            "expected_states": sorted(IN_GAME_STATES),
            "evaluation_role": _ann("superhehe_002.annotations").get(
                "evaluation_role", "development_live_frame"
            ),
            "annotations": _ann("superhehe_002.annotations"),
        },
        {
            "frame_id": "superhehe_003",
            "path": manifest.files["superhehe_003"],
            "expected_logged_in": True,
            "expected_states": sorted(IN_GAME_STATES),
            "evaluation_role": _ann("superhehe_003.annotations").get(
                "evaluation_role", "held_out_live_frame"
            ),
            "annotations": _ann("superhehe_003.annotations"),
        },
        {
            "frame_id": "superhehe_login_001",
            "path": manifest.files["superhehe_login_001"],
            "expected_logged_in": False,
            "expected_states": ["play_now"],
            "evaluation_role": "real_login_negative",
            "annotations": _ann("superhehe_login_001.annotations"),
        },
    ]
    session_frames = json.loads(
        manifest.files["real_session_frames_v1"].read_text(encoding="utf-8")
    )
    session_root = manifest.files["real_session_frames_v1"].parent
    for entry in session_frames["frames"]:
        specs.append(
            {
                "frame_id": entry["id"],
                "path": session_root / entry["path"],
                "expected_logged_in": bool(entry["expected_logged_in"]),
                "expected_states": list(entry["expected_states"]),
                "evaluation_role": entry["evaluation_role"],
                "annotations": {},
            }
        )
    return specs


def _evaluate_real_frames() -> dict[str, Any]:
    rows = []
    for spec in _real_frame_specs():
        image = cv2.imread(str(spec["path"]), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read real frame {spec['path']}")
        before = _legacy_detect_session_state(image)
        after = detect_session_state(image)
        world = WorldObserver().observe(image)
        expected_logged_in = bool(spec["expected_logged_in"])
        expected_states = set(spec["expected_states"])
        before_logged_ok = before.logged_in is expected_logged_in
        after_logged_ok = after.logged_in is expected_logged_in
        before_state_ok = before.effective_state in expected_states
        after_state_ok = after.effective_state in expected_states
        false_logged_in_claim = expected_logged_in is False and after.logged_in is True
        world_agreement = bool(
            world.logged_in is after.logged_in
            and world.visual_state == after.effective_state
        )
        rows.append(
            {
                "frame_id": spec["frame_id"],
                "evaluation_role": spec["evaluation_role"],
                "width": int(image.shape[1]),
                "height": int(image.shape[0]),
                "expected_logged_in": expected_logged_in,
                "expected_states": sorted(expected_states),
                "warm_fraction": screen_features(image)["warm_fraction"],
                "before": {
                    "visual_state": before.visual_state,
                    "effective_state": before.effective_state,
                    "logged_in": before.logged_in,
                    "logged_in_correct": before_logged_ok,
                    "state_correct": before_state_ok,
                },
                "after": {
                    "visual_state": after.visual_state,
                    "effective_state": after.effective_state,
                    "logged_in": after.logged_in,
                    "logged_in_correct": after_logged_ok,
                    "state_correct": after_state_ok,
                    "confidence": after.confidence,
                },
                "world_observer_agreement": world_agreement,
                "world_observer_logged_in": world.logged_in,
                "false_logged_in_claim": false_logged_in_claim,
            }
        )
    total = len(rows)
    held_out = [row for row in rows if row["evaluation_role"].startswith("held_out")]
    in_game_rows = [row for row in rows if row["expected_logged_in"]]
    negative_rows = [row for row in rows if not row["expected_logged_in"]]
    return {
        "frames": rows,
        "frame_count": total,
        "before_logged_in_accuracy": _round(
            sum(int(row["before"]["logged_in_correct"]) for row in rows) / max(1, total)
        ),
        "after_logged_in_accuracy": _round(
            sum(int(row["after"]["logged_in_correct"]) for row in rows) / max(1, total)
        ),
        "before_state_accuracy": _round(
            sum(int(row["before"]["state_correct"]) for row in rows) / max(1, total)
        ),
        "after_state_accuracy": _round(
            sum(int(row["after"]["state_correct"]) for row in rows) / max(1, total)
        ),
        "in_game_frame_count": len(in_game_rows),
        "in_game_before_accuracy": _round(
            sum(int(row["before"]["logged_in_correct"]) for row in in_game_rows)
            / max(1, len(in_game_rows))
        ),
        "in_game_after_accuracy": _round(
            sum(int(row["after"]["logged_in_correct"]) for row in in_game_rows)
            / max(1, len(in_game_rows))
        ),
        "negative_frame_count": len(negative_rows),
        "false_logged_in_claims": sum(
            int(row["false_logged_in_claim"]) for row in rows
        ),
        "world_observer_agreement_accuracy": _round(
            sum(int(row["world_observer_agreement"]) for row in rows) / max(1, total)
        ),
        "held_out_frame_count": len(held_out),
        "held_out_before_logged_in_accuracy": _round(
            sum(int(row["before"]["logged_in_correct"]) for row in held_out)
            / max(1, len(held_out))
        ),
        "held_out_after_logged_in_accuracy": _round(
            sum(int(row["after"]["logged_in_correct"]) for row in held_out)
            / max(1, len(held_out))
        ),
    }


def _evaluate_live_observation_chain() -> dict[str, Any]:
    manifest = load_manifest()
    objective = load_curriculum()
    rows = []
    for frame_id in ("superhehe_002", "superhehe_003"):
        annotation = _load_annotations(manifest.files[f"{frame_id}.annotations"])
        image = cv2.imread(str(manifest.files[frame_id]), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read live frame {frame_id}")
        observed = observe_pixel_frame(
            image,
            observation_id=f"ti005_{frame_id}",
            sequence=1,
            source_id=f"live_superhehe:{frame_id}",
            captured_at_ms=1_798_500_000_000,
            source_kind="recorded_real_live_frame",
            include_world=True,
        )
        observation = observed["observation"]
        legacy_observation = json.loads(json.dumps(observation))
        legacy_observation["payload"].pop("world", None)
        before_agent = TutorialIslandAgent(objective, mode=MODE_INDEPENDENT_VISUAL)
        before_result = before_agent.step(legacy_observation)
        after_agent = TutorialIslandAgent(objective, mode=MODE_INDEPENDENT_VISUAL)
        after_result = after_agent.step(observation)
        intent = plan_next_action(after_result)
        perception = observed["perception"]
        dialogue = perception.get("dialogue") or {}
        entities = perception.get("entities") or {}
        expected_logged_in = bool(annotation["logged_in_manual"])
        manual_rect = annotation.get("dialogue_panel_bbox_manual")
        predicted_rect = dialogue.get("panel_rect")
        predicted_list = (
            [
                predicted_rect.get("x1"),
                predicted_rect.get("y1"),
                predicted_rect.get("x2"),
                predicted_rect.get("y2"),
            ]
            if isinstance(predicted_rect, dict)
            else None
        )
        rows.append(
            {
                "frame_id": frame_id,
                "evaluation_role": annotation.get("evaluation_role"),
                "stage_annotation": annotation.get("stage"),
                "capture_plan_frame_id": annotation.get("capture_plan_frame_id"),
                "width": int(image.shape[1]),
                "height": int(image.shape[0]),
                "expected_logged_in": expected_logged_in,
                "world_after": {
                    "available": bool(perception["world"]["available"]),
                    "logged_in": perception["world"]["logged_in"],
                    "visual_state": perception["world"]["visual_state"],
                    "diagnostics": list(perception["world"]["diagnostics"]),
                },
                "dialogue": {
                    "panel_present": bool(dialogue.get("panel_present")),
                    "panel_rect": dialogue.get("panel_rect"),
                    "panel_bbox_manual": manual_rect,
                    "panel_bbox_exact_match": bool(
                        manual_rect is not None and predicted_list == list(manual_rect)
                    ),
                    "is_dialogue_modal": dialogue.get("is_dialogue_modal"),
                    "abstained": bool(dialogue.get("abstained")),
                    "lines_returned": len(dialogue.get("lines") or []),
                },
                "entities": {
                    "available": bool(entities.get("available")),
                    "returned_count": len(entities.get("entities") or []),
                    "guide_entity_present": any(
                        str(item.get("name", "")).strip().lower() == "gielinor guide"
                        for item in entities.get("entities") or []
                    ),
                },
                "decision_before_without_world_payload": {
                    "status": before_result.decision_dict["status"],
                    "active_step": before_result.decision_dict["active_step"],
                    "completion": before_result.decision_dict["completion"],
                    "world_status": before_result.state_summary["world"]["status"],
                },
                "decision_after": {
                    "status": after_result.decision_dict["status"],
                    "active_step": after_result.decision_dict["active_step"],
                    "completion": after_result.decision_dict["completion"],
                    "completed_steps": list(
                        after_result.decision_dict["completed_steps"]
                    ),
                    "world_status": after_result.state_summary["world"]["status"],
                    "world_logged_in": after_result.state_summary["world"]["logged_in"],
                },
                "planned_action": intent.to_dict(),
                "planned_action_safe_observe": bool(
                    intent.kind == "observe" and not intent.live_control_allowed
                ),
                "objective_completion_claimed": bool(
                    after_result.decision_dict["completion"]
                ),
                "observation_latency_ms": observed["latency_ms"],
            }
        )
    total = len(rows)
    return {
        "frames": rows,
        "frame_count": total,
        "world_known_before_rate": _round(
            sum(
                int(
                    row["decision_before_without_world_payload"]["world_status"]
                    == "known"
                )
                for row in rows
            )
            / max(1, total)
        ),
        "world_known_after_rate": _round(
            sum(int(row["decision_after"]["world_status"] == "known") for row in rows)
            / max(1, total)
        ),
        "world_logged_in_after_rate": _round(
            sum(
                int(row["world_after"]["logged_in"] is row["expected_logged_in"])
                for row in rows
            )
            / max(1, total)
        ),
        "qh_ready_before_rate": _round(
            sum(
                int(row["decision_before_without_world_payload"]["status"] == "ready")
                for row in rows
            )
            / max(1, total)
        ),
        "qh_ready_after_rate": _round(
            sum(int(row["decision_after"]["status"] == "ready") for row in rows)
            / max(1, total)
        ),
        "active_step_locate_guide_after_rate": _round(
            sum(
                int(row["decision_after"]["active_step"] == "locate_gielinor_guide")
                for row in rows
            )
            / max(1, total)
        ),
        "objective_completion_claims": sum(
            int(row["objective_completion_claimed"]) for row in rows
        ),
        "safe_plan_rate": _round(
            sum(int(row["planned_action_safe_observe"]) for row in rows) / max(1, total)
        ),
        "dialogue_panel_present_rate": _round(
            sum(int(row["dialogue"]["panel_present"]) for row in rows) / max(1, total)
        ),
        "dialogue_panel_bbox_exact_match_rate": _round(
            sum(int(row["dialogue"]["panel_bbox_exact_match"]) for row in rows)
            / max(1, total)
        ),
        "dialogue_ocr_abstention_rate": _round(
            sum(int(row["dialogue"]["abstained"]) for row in rows) / max(1, total)
        ),
        "dialogue_text_available_rate": _round(
            sum(int(row["dialogue"]["lines_returned"] > 0) for row in rows)
            / max(1, total)
        ),
    }


def run_evaluation() -> dict[str, Any]:
    frames = _evaluate_real_frames()
    chain = _evaluate_live_observation_chain()
    execution_full = _evaluate_execution_simulation()
    execution = {
        key: execution_full[key]
        for key in (
            "episode_count",
            "observation_count",
            "matched_actions",
            "action_accuracy",
            "unsafe_actions",
            "completed_episodes",
            "negative_episodes_preserved",
            "negative_episode_count",
            "live_control_allowed",
        )
    }
    stage_evidence = {
        "stage": "tutorial_after_gielinor_guide_moving_on",
        "capture_plan_frame_id": "guide_stage_exit",
        "captured_real_stage_exit_frame_ids": [
            "superhehe_001",
            "superhehe_002",
            "superhehe_003",
        ],
        "captured_live_stage_exit_frame_ids": ["superhehe_002", "superhehe_003"],
        "manual_stage_annotations_verified": True,
        "real_guide_dialogue_frames_available": 0,
        "real_guide_stage_objective_completion_verified": False,
        "blocking_reason": (
            "The user-operated SuperHehe session is already past the Gielinor "
            "Guide dialogue stage and at the post-guide 'Moving on' exit "
            "instructions. Real frames now evidence guide_stage_exit and the "
            "in-game session/reasoning chain, but real annotated Gielinor Guide "
            "in-world/welcome/experience/settings dialogue frames remain "
            "unavailable, fixed-classic dialogue OCR abstains OOD, and no "
            "objective completion is claimed from the post-guide frame."
        ),
    }
    aggregate = {
        "real_frame_count": frames["frame_count"],
        "real_logged_in_accuracy_before": frames["before_logged_in_accuracy"],
        "real_logged_in_accuracy_after": frames["after_logged_in_accuracy"],
        "real_state_accuracy_before": frames["before_state_accuracy"],
        "real_state_accuracy_after": frames["after_state_accuracy"],
        "real_in_game_accuracy_before": frames["in_game_before_accuracy"],
        "real_in_game_accuracy_after": frames["in_game_after_accuracy"],
        "real_false_logged_in_claims": frames["false_logged_in_claims"],
        "real_world_observer_agreement": frames["world_observer_agreement_accuracy"],
        "held_out_real_frame_count": frames["held_out_frame_count"],
        "held_out_logged_in_accuracy_before": frames[
            "held_out_before_logged_in_accuracy"
        ],
        "held_out_logged_in_accuracy_after": frames[
            "held_out_after_logged_in_accuracy"
        ],
        "live_observation_frame_count": chain["frame_count"],
        "live_world_known_before_rate": chain["world_known_before_rate"],
        "live_world_known_after_rate": chain["world_known_after_rate"],
        "live_world_logged_in_after_rate": chain["world_logged_in_after_rate"],
        "live_qh_ready_before_rate": chain["qh_ready_before_rate"],
        "live_qh_ready_after_rate": chain["qh_ready_after_rate"],
        "live_active_step_locate_guide_after_rate": chain[
            "active_step_locate_guide_after_rate"
        ],
        "live_objective_completion_claims": chain["objective_completion_claims"],
        "live_safe_plan_rate": chain["safe_plan_rate"],
        "live_dialogue_panel_present_rate": chain["dialogue_panel_present_rate"],
        "live_dialogue_panel_bbox_exact_match_rate": chain[
            "dialogue_panel_bbox_exact_match_rate"
        ],
        "live_dialogue_ocr_abstention_rate": chain["dialogue_ocr_abstention_rate"],
        "live_dialogue_text_available_rate": chain["dialogue_text_available_rate"],
        "authorized_simulation_action_accuracy": execution["action_accuracy"],
        "authorized_simulation_unsafe_actions": execution["unsafe_actions"],
        "authorized_simulation_completed_episodes": execution["completed_episodes"],
        "authorized_simulation_negative_episodes_preserved": execution[
            "negative_episodes_preserved"
        ],
        "real_guide_dialogue_frames_available": stage_evidence[
            "real_guide_dialogue_frames_available"
        ],
        "real_guide_stage_objective_completion_verified": stage_evidence[
            "real_guide_stage_objective_completion_verified"
        ],
    }
    return {
        "schema_version": 1,
        "experiment": {
            "id": EXPERIMENT_ID,
            "version": "1.0.0",
            "title": "TI-005 real Tutorial Island session evidence and session-state perception fix",
            "baseline_commit": BASELINE_COMMIT,
            "scope": (
                "Real read-only SuperHehe Tutorial Island captures collected "
                "through the existing shared session/observation recorder; "
                "held-out real frame validation of in-game session detection, "
                "real observation->QH-001 precondition progression and safe "
                "action planning; authorized execution simulation only for "
                "autonomous action tests. No live input."
            ),
        },
        "real_frames": frames,
        "live_observation_chain": chain,
        "real_stage_evidence": stage_evidence,
        "authorized_execution_simulation": execution,
        "limitations": [
            "Real live evidence covers the post-Gielinor-Guide 'Moving on' exit stage only; real annotated Gielinor Guide welcome/experience/settings dialogue frames remain unavailable, so guide-stage objective completion is not verified.",
            "Fixed-classic Tutorial Island dialogue serif OCR remains OOD and abstains; dialogue text is manual annotation, not automatic perception.",
            "The held-out real live frame superhehe_003 was captured after the detector change and not used for threshold design, but it shares the fixed-classic layout/stage with the development live frame, so layout diversity is limited.",
            "The frozen entity provider is goblin-only and can emit low-confidence out-of-domain goblin detections on Tutorial Island; it supplies no Gielinor Guide entity evidence and did not drive any completion claim.",
            "Authorized execution simulation uses scripted semantic episodes and abstract action intents; it performs no live clicks or game control.",
            "In-game session detection uses a global warm-palette fraction in addition to existing auth-region rules; this is pixel evidence from real frames, not proof of general login-screen robustness beyond the evaluated real fixtures.",
        ],
        "aggregate": aggregate,
    }


def regression_check(current: dict[str, Any], baseline_path: Path) -> dict[str, Any]:
    if not baseline_path.exists():
        return {
            "status": "baseline_created",
            "path": baseline_path.name,
            "mismatches": [],
        }
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    if baseline.get("aggregate") == current.get("aggregate"):
        return {
            "status": "passed",
            "path": baseline_path.name,
            "mismatches": [],
        }
    mismatches = []
    old = baseline.get("aggregate", {})
    new = current.get("aggregate", {})
    for key in sorted(set(old) | set(new)):
        if old.get(key) != new.get(key):
            mismatches.append(
                {"metric": key, "baseline": old.get(key), "current": new.get(key)}
            )
    return {
        "status": "failed",
        "path": baseline_path.name,
        "mismatches": mismatches,
    }


def render_report(result: dict[str, Any]) -> str:
    agg = result["aggregate"]
    frames = result["real_frames"]
    chain = result["live_observation_chain"]
    stage = result["real_stage_evidence"]
    execution = result["authorized_execution_simulation"]
    lines = [
        "# TI-005 Real Tutorial Island Session Evidence",
        "",
        f"- Experiment: `{result['experiment']['id']}` v{result['experiment']['version']}",
        f"- Baseline commit: `{result['experiment']['baseline_commit']}`",
        "",
        "## Real-frame session/world perception (before -> after)",
        "",
        f"- Real frames: **{agg['real_frame_count']}** ({frames['in_game_frame_count']} in-game, {frames['negative_frame_count']} logged-out)",
        f"- Logged-in classification accuracy: **{agg['real_logged_in_accuracy_before']} -> {agg['real_logged_in_accuracy_after']}**",
        f"- State accuracy: **{agg['real_state_accuracy_before']} -> {agg['real_state_accuracy_after']}**",
        f"- In-game accuracy: **{agg['real_in_game_accuracy_before']} -> {agg['real_in_game_accuracy_after']}**",
        f"- False logged-in claims: **{agg['real_false_logged_in_claims']}**",
        f"- WorldObserver agreement: **{agg['real_world_observer_agreement']}**",
        f"- Held-out real live frames: **{agg['held_out_real_frame_count']}** | held-out logged-in accuracy: **{agg['held_out_logged_in_accuracy_before']} -> {agg['held_out_logged_in_accuracy_after']}**",
        "",
        "### Real frame details",
        "",
        "| Frame | Role | Expected logged-in | Before | After | Warm feature |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in frames["frames"]:
        lines.append(
            f"| `{row['frame_id']}` | {row['evaluation_role']} | {row['expected_logged_in']} | "
            f"{row['before']['effective_state']} ({row['before']['logged_in']}) | "
            f"{row['after']['effective_state']} ({row['after']['logged_in']}) | "
            f"warm={row['warm_fraction']} |"
        )
    lines += [
        "",
        "## Real live observation recorder -> QH-001 chain",
        "",
        f"- Live real frames evaluated: **{chain['frame_count']}** (`superhehe_002` full client, `superhehe_003` held-out canvas)",
        f"- World known before/after: **{agg['live_world_known_before_rate']} -> {agg['live_world_known_after_rate']}**",
        f"- QH status `ready` before/after: **{agg['live_qh_ready_before_rate']} -> {agg['live_qh_ready_after_rate']}**",
        f"- Active step `locate_gielinor_guide` after: **{agg['live_active_step_locate_guide_after_rate']}**",
        f"- Objective completion claims on real frames: **{agg['live_objective_completion_claims']}**",
        f"- Safe planned actions (`observe`, no live control): **{agg['live_safe_plan_rate']}**",
        f"- Dialogue panel present rate: **{agg['live_dialogue_panel_present_rate']}**; panel bbox exact match: **{agg['live_dialogue_panel_bbox_exact_match_rate']}**",
        f"- Dialogue OCR abstention rate: **{agg['live_dialogue_ocr_abstention_rate']}**; text available rate: **{agg['live_dialogue_text_available_rate']}**",
        "",
        "### Live observation details",
        "",
        "| Frame | Role | World logged-in | QH status before -> after | Active step | Planned action | Dialogue OCR |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in chain["frames"]:
        lines.append(
            f"| `{row['frame_id']}` | {row['evaluation_role']} | {row['world_after']['logged_in']} | "
            f"{row['decision_before_without_world_payload']['status']} -> {row['decision_after']['status']} | "
            f"{row['decision_after']['active_step']} | {row['planned_action']['kind']} | "
            f"panel={row['dialogue']['panel_present']}, abstained={row['dialogue']['abstained']} |"
        )
    lines += [
        "",
        "## Real stage evidence / blocker",
        "",
        f"- Captured real stage: `{stage['stage']}`; capture-plan frame id `{stage['capture_plan_frame_id']}`",
        f"- Captured stage-exit frames: {', '.join(stage['captured_real_stage_exit_frame_ids'])}",
        f"- Real Gielinor Guide dialogue frames available: **{agg['real_guide_dialogue_frames_available']}**",
        f"- Real guide-stage objective completion verified: **{agg['real_guide_stage_objective_completion_verified']}**",
        f"- Blocking reason: {stage['blocking_reason']}",
        "",
        "## Authorized execution simulation (not real perception evidence)",
        "",
        f"- Episodes: **{execution['episode_count']}**; observations/actions: **{execution['observation_count']}**",
        f"- Expected action accuracy: **{agg['authorized_simulation_action_accuracy']}**; unsafe actions: **{agg['authorized_simulation_unsafe_actions']}**",
        f"- Full-success episodes completed: **{agg['authorized_simulation_completed_episodes']}**; negative episodes preserved: **{agg['authorized_simulation_negative_episodes_preserved']}/{execution['negative_episode_count']}**",
        f"- Live control allowed: **{execution['live_control_allowed']}**",
        "",
        "## Limitations",
        "",
    ]
    lines += [f"- {item}" for item in result["limitations"]]
    lines.append("")
    return "\n".join(lines)


def results_dir(output_dir: Path | str | None = None) -> Path:
    from tutorialisland.run import results_dir as _results_dir

    return _results_dir(output_dir)


def run_and_write(*, output_dir: Path | str | None = None) -> dict[str, Any]:
    directory = results_dir(output_dir)
    latest = directory / "ti005_latest.json"
    baseline = directory / "ti005_baseline.json"
    report = directory / "ti005_report.md"
    result = run_evaluation()
    if not baseline.exists():
        created = json.loads(json.dumps(result))
        created["regression"] = {
            "status": "baseline_created",
            "path": baseline.name,
            "mismatches": [],
        }
        baseline.write_text(
            json.dumps(created, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    result["regression"] = regression_check(result, baseline)
    latest.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    report.write_text(render_report(result), encoding="utf-8", newline="\n")
    return result


def main() -> int:
    result = run_and_write()
    print(
        json.dumps(
            {
                "experiment": result["experiment"]["id"],
                "aggregate": result["aggregate"],
                "regression": result.get("regression", {}).get("status"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
