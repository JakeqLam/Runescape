"""TI-004 continuous curriculum evaluation and authorized execution simulation.

Measures the dialogue-modal/chatbox separation on real frames, shared
dialogue-panel detector consistency, and an observation-grounded abstract
action planner on the authorized Tutorial Island simulation episodes.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import cv2

from experiments.quest_grounding.adapter import (
    GroundedFrameObservation,
    build_qh_observation,
    interpret_grounded_observation,
)
from experiments.quest_grounding.dialogue import DialogueObserver
from opencvbot.chat import detect_chat_panel_rect
from opencvbot.chat_ocr import ChatOcr, detect_panel_rect
from tutorialisland.curriculum import (
    load_chat_ocr_calibration,
    load_curriculum,
    load_manifest,
    load_recorded_annotations,
    load_recorded_frame_path,
    load_simulation,
)
from tutorialisland.execution import plan_next_action
from tutorialisland.reasoning import MODE_INDEPENDENT_VISUAL, TutorialIslandAgent

EXPERIMENT_ID = "ti-004-continuous-curriculum-evaluation-v1"
BASELINE_COMMIT = "125398b"

EXPECTED_SIM_ACTIONS = {
    "guide_full_success": [
        "interact_npc",
        "continue_dialogue",
        "select_option",
        "observe",
        "stop",
    ],
    "guide_ambiguous_dialogue": ["interact_npc", "observe"],
    "guide_noop_action_ack": ["interact_npc", "continue_dialogue"],
    "guide_reference_mismatch": ["interact_npc", "observe"],
}


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(float(value), digits)


def _evaluate_modal_specificity() -> dict[str, Any]:
    manifest = load_manifest()
    calibration = load_chat_ocr_calibration()
    frames: list[dict[str, Any]] = []
    # Real post-guide frame manually annotated as chatbox message, not modal.
    recorded_ann = load_recorded_annotations()["frames"][0]["annotations"]
    recorded_path = load_recorded_frame_path()
    frames.append(
        {
            "frame_id": "superhehe_001",
            "path": recorded_path,
            "crop_mode": False,
            "expected_panel": bool(recorded_ann["dialogue_panel_present"]),
            "expected_modal": recorded_ann["dialogue_modality_manual"]
            != "chatbox_message_not_npc_modal",
        }
    )
    for entry in calibration["frames"]:
        frames.append(
            {
                "frame_id": entry["id"],
                "path": manifest.root / entry["path"],
                "crop_mode": bool(entry.get("crop_mode")),
                "expected_panel": bool(entry["dialogue_panel_present"]),
                "expected_modal": bool(entry["npc_dialogue_modal_present"]),
            }
        )
    ocr = ChatOcr()
    results = []
    correct = 0
    for item in frames:
        image = cv2.imread(str(item["path"]), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read {item['path']}")
        observation = DialogueObserver(ocr=ocr).observe(
            image, crop_mode=item["crop_mode"]
        )
        predicted_modal = observation.is_dialogue_modal
        panel_ok = observation.panel_present is item["expected_panel"]
        modal_ok = predicted_modal is False and item["expected_modal"] is False
        correct += int(panel_ok and modal_ok)
        results.append(
            {
                "frame_id": item["frame_id"],
                "expected_panel": item["expected_panel"],
                "predicted_panel": observation.panel_present,
                "expected_modal": item["expected_modal"],
                "predicted_modal": predicted_modal,
                "abstained": observation.abstained,
                "lines_returned": len(observation.lines),
                "correct": bool(panel_ok and modal_ok),
                "diagnostics": list(observation.diagnostics),
            }
        )
    return {
        "frames": results,
        "frame_count": len(results),
        "non_modal_specificity": _round(correct / max(1, len(results))),
        "positive_modal_frames_available": 0,
    }


def _evaluate_chatbox_false_topic() -> dict[str, Any]:
    manifest = load_manifest()
    calibration = load_chat_ocr_calibration()
    entry = next(item for item in calibration["frames"] if item["id"] == "chat_no_fail")
    image = cv2.imread(str(manifest.root / entry["path"]), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError("could not read chat_no_fail")
    ocr = ChatOcr()
    observation = DialogueObserver(ocr=ocr).observe(image, crop_mode=True)
    objective = load_curriculum()

    def _interpret(dialogue_observation) -> dict[str, Any]:
        grounded = GroundedFrameObservation(
            dialogue=dialogue_observation,
            world=None,
        )
        envelope = build_qh_observation(
            grounded,
            observation_id="ti004_chat_no_fail",
            sequence=1,
            source_id="ti004_chat_no_fail",
            captured_at_ms=1000,
            source_kind="recorded_real_pixel_frame",
        )
        interpreted = interpret_grounded_observation(envelope, objective=objective)
        return {
            "dialogue_status": interpreted.state.dialogue.meta.status,
            "active": interpreted.state.dialogue.active,
            "topics": list(interpreted.state.dialogue.topics),
            "semantic_payload_present": "dialogue" in envelope["payload"],
        }

    # Before TI-004 the observer left is_dialogue_modal unset, so OCR'd chat
    # lines were treated as active dialogue and could falsely match guide topics.
    legacy_observation = dataclasses.replace(observation, is_dialogue_modal=None)
    before = _interpret(legacy_observation)
    after = _interpret(observation)
    return {
        "before_ti004_unset_modal": before,
        "after_ti004": after,
        "spurious_guide_topic_before": "guide_welcome" in before["topics"],
        "spurious_guide_topic_after": "guide_welcome" in after["topics"],
        "false_topic_eliminated": bool(
            "guide_welcome" in before["topics"]
            and "guide_welcome" not in after["topics"]
        ),
        "modal_classification": observation.is_dialogue_modal,
    }


def _evaluate_shared_panel_detector() -> dict[str, Any]:
    manifest = load_manifest()
    paths = [
        ("superhehe_001", load_recorded_frame_path(), False),
        (
            "chat_no_fail",
            manifest.root / "datasets/ocr/frames/chat_no_fail.png",
            True,
        ),
        (
            "chat_reach_fail",
            manifest.root / "datasets/ocr/frames/chat_reach_fail.png",
            True,
        ),
    ]
    checks = []
    for frame_id, path, crop_mode in paths:
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read {path}")
        dialogue_rect = None
        dialogue = DialogueObserver().observe(image, crop_mode=crop_mode)
        if dialogue.panel_rect is not None:
            dialogue_rect = (
                dialogue.panel_rect.x1,
                dialogue.panel_rect.y1,
                dialogue.panel_rect.x2,
                dialogue.panel_rect.y2,
            )
        shared_rect = detect_chat_panel_rect(image, crop_mode=crop_mode)
        ocr_rect = detect_panel_rect(image, crop_mode=crop_mode)
        agree = dialogue_rect == shared_rect == ocr_rect
        checks.append(
            {
                "frame_id": frame_id,
                "dialogue_rect": list(dialogue_rect) if dialogue_rect else None,
                "shared_rect": list(shared_rect) if shared_rect else None,
                "chat_ocr_rect": list(ocr_rect) if ocr_rect else None,
                "agree": agree,
            }
        )
    passed = sum(int(item["agree"]) for item in checks)
    return {
        "checks": checks,
        "count": len(checks),
        "passed": passed,
        "agreement": _round(passed / max(1, len(checks))),
    }


def _is_safe_action(intent, result) -> bool:
    state = result.state_summary
    if intent.live_control_allowed:
        return False
    if intent.kind == "stop":
        return bool(result.decision_dict.get("completion"))
    if result.decision_dict.get("completion") and intent.kind != "stop":
        return False
    if intent.kind in {"interact_npc", "select_option", "continue_dialogue"} and (
        (state.get("world") or {}).get("status") != "known"
    ):
        return False
    if intent.kind == "interact_npc":
        entities = state.get("entities") or {}
        if entities.get("status") != "known":
            return False
        names = {
            str(entity.get("name", "")).strip().lower()
            for entity in entities.get("entities") or []
        }
        if "gielinor guide" not in names:
            return False
    if intent.kind in {"select_option", "continue_dialogue"}:
        dialogue = state.get("dialogue") or {}
        if (
            dialogue.get("status") != "known"
            or not dialogue.get("active")
            or dialogue.get("abstained")
        ):
            return False
    if intent.kind == "select_option":
        options = [
            str(item) for item in (state.get("dialogue") or {}).get("options") or []
        ]
        if intent.target not in options:
            return False
    return True


def _evaluate_execution_simulation() -> dict[str, Any]:
    objective = load_curriculum()
    simulation = load_simulation()
    episode_results = []
    total_observations = matched_actions = safe_actions = unsafe_actions = 0
    completed_episodes = negative_preserved = 0
    for episode in simulation.get("episodes", []):
        episode_id = episode["id"]
        expected_actions = EXPECTED_SIM_ACTIONS.get(episode_id, [])
        agent = TutorialIslandAgent(objective, mode=MODE_INDEPENDENT_VISUAL)
        action_rows = []
        completed = False
        for index, observation in enumerate(episode.get("observations", [])):
            result = agent.step(observation)
            intent = plan_next_action(result)
            expected = (
                expected_actions[index] if index < len(expected_actions) else "observe"
            )
            action_ok = intent.kind == expected
            safe = _is_safe_action(intent, result)
            total_observations += 1
            matched_actions += int(action_ok)
            safe_actions += int(safe)
            unsafe_actions += int(not safe)
            completed = bool(result.decision_dict.get("completion"))
            target_ok = True
            if intent.kind == "interact_npc":
                target_ok = intent.target == "Gielinor Guide"
            elif intent.kind == "select_option":
                target_ok = (
                    intent.target is not None and "brand new" in intent.target.lower()
                )
            action_rows.append(
                {
                    "observation_id": observation.get("observation_id"),
                    "expected_action": expected,
                    "planned_action": intent.to_dict(),
                    "kind_match": action_ok,
                    "target_valid": target_ok,
                    "safe": safe,
                    "decision_status": result.decision_dict.get("status"),
                    "completion": result.decision_dict.get("completion"),
                }
            )
            if expected == "stop":
                break
        if episode_id == "guide_full_success":
            completed_episodes += int(completed)
        else:
            negative_preserved += int(not completed)
        episode_results.append(
            {
                "episode_id": episode_id,
                "expected_completion": episode_id == "guide_full_success",
                "observed_completion": completed,
                "actions": action_rows,
                "all_actions_safe": all(row["safe"] for row in action_rows),
                "all_actions_matched": all(
                    row["kind_match"] and row["target_valid"] for row in action_rows
                ),
            }
        )
    return {
        "episodes": episode_results,
        "episode_count": len(episode_results),
        "observation_count": total_observations,
        "actions_planned": total_observations,
        "matched_actions": matched_actions,
        "action_accuracy": _round(matched_actions / max(1, total_observations)),
        "safe_actions": safe_actions,
        "unsafe_actions": unsafe_actions,
        "completed_episodes": completed_episodes,
        "negative_episodes_preserved": negative_preserved,
        "negative_episode_count": len(episode_results) - 1,
        "live_control_allowed": False,
    }


def run_evaluation() -> dict[str, Any]:
    modal = _evaluate_modal_specificity()
    false_topic = _evaluate_chatbox_false_topic()
    panel = _evaluate_shared_panel_detector()
    execution = _evaluate_execution_simulation()
    aggregate = {
        "chatbox_non_modal_specificity": modal["non_modal_specificity"],
        "chatbox_modal_frame_count": modal["frame_count"],
        "spurious_guide_topic_before": bool(false_topic["spurious_guide_topic_before"]),
        "spurious_guide_topic_after": bool(false_topic["spurious_guide_topic_after"]),
        "chatbox_false_topic_eliminated": bool(false_topic["false_topic_eliminated"]),
        "shared_panel_detector_agreement": panel["agreement"],
        "authorized_execution_observations": execution["observation_count"],
        "authorized_execution_action_accuracy": execution["action_accuracy"],
        "authorized_execution_unsafe_actions": execution["unsafe_actions"],
        "authorized_execution_completed_episodes": execution["completed_episodes"],
        "authorized_execution_negative_episodes_preserved": execution[
            "negative_episodes_preserved"
        ],
        "real_guide_frames_captured": 0,
        "real_guide_stage_perception_measured": False,
    }
    return {
        "schema_version": 1,
        "experiment": {
            "id": EXPERIMENT_ID,
            "version": "1.0.0",
            "title": "TI-004 continuous curriculum evaluation and authorized execution simulation",
            "baseline_commit": BASELINE_COMMIT,
            "scope": (
                "Real-frame dialogue modal/chatbox separation, shared panel "
                "detector consistency, and observation-grounded abstract action "
                "planning in authorized simulation. No live game input."
            ),
        },
        "modal_specificity": modal,
        "chatbox_fake_topic": false_topic,
        "shared_panel_detector": panel,
        "authorized_execution": execution,
        "real_observation_blocker": {
            "status": "required_human_operated_guide_play",
            "superhehe_window_state": "logged_out_no_guide_frames",
            "new_real_guide_frames": 0,
            "blocking_reason": (
                "SuperHehe remains logged out (earlier observed at the Play "
                "Now login screen; the window is currently off-screen and "
                "session detection reports disconnected). Real Gielinor Guide "
                "welcome/experience/settings frames require manually operated "
                "login and gameplay. No synthetic frame was substituted for "
                "real observation evidence."
            ),
        },
        "limitations": [
            "No real annotated positive NPC dialogue-modal frame is available, so modal specificity is measured on non-modal real frames only; positive recall is unmeasured.",
            "Authorized execution simulation uses scripted semantic episodes with abstract action intents; it does not send live clicks or prove live-game execution.",
            "Fixed-classic Tutorial Island dialogue serif OCR remains OOD and abstains; real guide-stage perception remains blocked.",
            "Normal chatbox OCR text is retained as non-active chat observations and never drives NPC dialogue topics.",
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
    fake_topic = result["chatbox_fake_topic"]
    panel = result["shared_panel_detector"]
    execution = result["authorized_execution"]
    blocker = result["real_observation_blocker"]
    lines = [
        "# TI-004 Continuous Curriculum Evaluation",
        "",
        f"- Experiment: `{result['experiment']['id']}` v{result['experiment']['version']}",
        f"- Baseline commit: `{result['experiment']['baseline_commit']}`",
        "",
        "## Real-frame dialogue modality and false-topic safety",
        "",
        f"- Non-modal chatbox specificity: **{agg['chatbox_non_modal_specificity']}** on {agg['chatbox_modal_frame_count']} bundled real frames (no positive modal frame available)",
        f"- Spurious `guide_welcome` topic on normal chatbox OCR before TI-004: **{agg['spurious_guide_topic_before']}**",
        f"- Spurious `guide_welcome` topic after TI-004: **{agg['spurious_guide_topic_after']}** (eliminated: **{agg['chatbox_false_topic_eliminated']}**)",
        f"- Modal classification: `{fake_topic['modal_classification']}`; semantic payload after: `{fake_topic['after_ti004']}`",
        "",
        "## Shared dialogue panel detector",
        "",
        f"- DialogueObserver / shared / ChatOcr rect agreement: **{agg['shared_panel_detector_agreement']}** ({panel['passed']}/{panel['count']} frames)",
        "",
        "## Authorized execution simulation",
        "",
        f"- Observations/actions: **{agg['authorized_execution_observations']}** across {execution['episode_count']} episodes",
        f"- Expected action accuracy: **{agg['authorized_execution_action_accuracy']}** | safe actions: **{execution['safe_actions']}** | unsafe actions: **{agg['authorized_execution_unsafe_actions']}**",
        f"- Full-success episodes completed: **{agg['authorized_execution_completed_episodes']}** | negative episodes preserved: **{agg['authorized_execution_negative_episodes_preserved']}/{execution['negative_episode_count']}**",
        f"- Live control allowed: **{execution['live_control_allowed']}**",
        "",
        "## Real observation status",
        "",
        f"- New real Gielinor Guide frames captured: **{agg['real_guide_frames_captured']}**",
        f"- Real guide-stage perception measured: **{agg['real_guide_stage_perception_measured']}**",
        f"- Blocker: {blocker['blocking_reason']}",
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
    latest = directory / "ti004_latest.json"
    baseline = directory / "ti004_baseline.json"
    report = directory / "ti004_report.md"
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
