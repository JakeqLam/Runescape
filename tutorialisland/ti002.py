"""TI-002 evaluation: real-frame world/panel/OCR improvements vs TI-001.

The original TI-001 benchmark in :mod:`tutorialisland.benchmark` is kept
unchanged as the regression baseline.  This evaluation measures the added
world-state observer, dialogue-panel geometry, optional chatbox OCR and the
replayed reasoning decision on the real recorded TI dataset.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from experiments.quest_grounding.contracts import Rect, rect_iou
from experiments.quest_grounding.dialogue import DialogueObserver
from experiments.quest_grounding.world import WorldObserver
from opencvbot.chat_ocr import (
    ChatOcr,
    detect_panel_rect,
    extract_line_glyphs,
    pad_glyph,
)
from tutorialisland.curriculum import (
    load_chat_ocr_calibration,
    load_curriculum,
    load_login_annotations,
    load_login_frame_path,
    load_manifest,
    load_recorded_annotations,
    load_recorded_frame_path,
)
from tutorialisland.observations import observe_pixel_frame
from tutorialisland.reasoning import MODE_INDEPENDENT_VISUAL, TutorialIslandAgent

EXPERIMENT_ID = "ti-002-tutorial-island-evaluation-v1"
BASELINE_COMMIT = "a2f55c2"


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(float(value), digits)


def _ocr_line_groups() -> list[dict[str, Any]]:
    manifest = load_manifest()
    calibration = load_chat_ocr_calibration()
    groups: list[dict[str, Any]] = []
    for frame_entry in calibration.get("frames", []):
        path = manifest.root / frame_entry["path"]
        frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if frame is None:
            raise RuntimeError(f"could not read OCR calibration frame {path}")
        rect = detect_panel_rect(frame, crop_mode=bool(frame_entry.get("crop_mode")))
        if rect is None:
            raise RuntimeError(f"no chatbox panel in {path}")
        extracted = extract_line_glyphs(frame, rect)
        expected_lines = list(frame_entry.get("lines", []))
        if len(extracted) != len(expected_lines):
            raise RuntimeError(
                f"OCR line extraction mismatch for {frame_entry['id']}: "
                f"{len(extracted)} != {len(expected_lines)}"
            )
        for line, expected in zip(extracted, expected_lines, strict=True):
            chars = [char for char in expected if char != " "]
            if len(line["glyphs"]) != len(chars):
                raise RuntimeError(
                    f"OCR glyph count mismatch for {frame_entry['id']} "
                    f"baseline {line['baseline_y']}: {len(line['glyphs'])} != {len(chars)}"
                )
            groups.append(
                {
                    "frame_id": frame_entry["id"],
                    "baseline_y": int(line["baseline_y"]),
                    "expected": expected,
                    "chars": chars,
                    "glyphs": line["glyphs"],
                }
            )
    return groups


def _build_templates(
    pairs: list[tuple[np.ndarray, str]],
) -> tuple[np.ndarray, list[str]]:
    templates: dict[str, list[np.ndarray]] = defaultdict(list)
    for glyph, char in pairs:
        padded = pad_glyph(glyph)
        bucket = templates[char]
        if not any(np.array_equal(padded, existing) for existing in bucket):
            bucket.append(padded)
    masks: list[np.ndarray] = []
    chars: list[str] = []
    for char in sorted(templates):
        for mask in templates[char]:
            masks.append(mask)
            chars.append(char)
    return np.stack(masks).reshape(len(masks), -1), chars


def _ocr_from_templates(masks: np.ndarray, chars: list[str]) -> ChatOcr:
    ocr = ChatOcr()
    ocr._templates = masks
    ocr._chars = chars
    return ocr


def _evaluate_ocr_split(
    train_groups: list[dict[str, Any]],
    test_groups: list[dict[str, Any]],
) -> dict[str, Any]:
    pairs = [
        (glyph, char)
        for group in train_groups
        for glyph, char in zip(group["glyphs"], group["chars"], strict=True)
    ]
    masks, chars = _build_templates(pairs)
    ocr = _ocr_from_templates(masks, chars)
    total = correct = unknown = line_total = line_exact = 0
    for group in test_groups:
        line_total += 1
        line_ok = True
        for glyph, expected in zip(group["glyphs"], group["chars"], strict=True):
            predicted, distance, _confidence = ocr.classify_glyph(glyph)
            if distance > ocr.max_glyph_distance or predicted == "?":
                predicted = "?"
                unknown += 1
                line_ok = False
            total += 1
            correct += int(predicted == expected)
        line_exact += int(line_ok)
    return {
        "glyph_count": total,
        "correct_glyphs": correct,
        "unknown_glyphs": unknown,
        "character_accuracy": _round(correct / max(1, total)),
        "unknown_rate": _round(unknown / max(1, total)),
        "line_count": line_total,
        "exact_lines": line_exact,
        "line_exact_accuracy": _round(line_exact / max(1, line_total)),
    }


def _evaluate_ocr() -> dict[str, Any]:
    groups = _ocr_line_groups()
    no_fail = [group for group in groups if group["frame_id"] == "chat_no_fail"]
    reach = [group for group in groups if group["frame_id"] == "chat_reach_fail"]
    cross_no_to_reach = _evaluate_ocr_split(no_fail, reach)
    cross_reach_to_no = _evaluate_ocr_split(reach, no_fail)
    # Leave-one-line-out over all annotated lines: held-out line glyph
    # instances are excluded from the template library.
    total = correct = unknown = line_total = line_exact = 0
    for held_index, held in enumerate(groups):
        train = [group for index, group in enumerate(groups) if index != held_index]
        result = _evaluate_ocr_split(train, [held])
        total += result["glyph_count"]
        correct += result["correct_glyphs"]
        unknown += result["unknown_glyphs"]
        line_total += 1
        line_exact += result["exact_lines"]
    loo = {
        "glyph_count": total,
        "correct_glyphs": correct,
        "unknown_glyphs": unknown,
        "character_accuracy": _round(correct / max(1, total)),
        "unknown_rate": _round(unknown / max(1, total)),
        "line_count": line_total,
        "exact_lines": line_exact,
        "line_exact_accuracy": _round(line_exact / max(1, line_total)),
    }

    # Bundled atlas calibration-fit accuracy and fixed-font OOD abstention.
    manifest = load_manifest()
    chat_ocr = ChatOcr()
    calibration = load_chat_ocr_calibration()
    fit_frames = []
    for frame_entry in calibration["frames"]:
        frame = cv2.imread(str(manifest.root / frame_entry["path"]), cv2.IMREAD_COLOR)
        result = chat_ocr.recognize_frame(
            frame, crop_mode=bool(frame_entry.get("crop_mode"))
        )
        expected_chars = "".join(frame_entry["lines"]).replace(" ", "")
        predicted_chars = result.text.replace("\n", "").replace(" ", "")
        exact = sum(
            1
            for left, right in zip(expected_chars, predicted_chars, strict=False)
            if left == right
        )
        fit_frames.append(
            {
                "frame_id": frame_entry["id"],
                "abstained": result.abstained,
                "confidence": _round(result.confidence),
                "character_accuracy": _round(exact / max(1, len(expected_chars))),
                "line_count": len(result.lines),
                "diagnostics": list(result.diagnostics),
            }
        )
    # Baseline (no OCR provider) behaviour on the same real chat frames.
    baseline_frames = []
    for frame_entry in calibration["frames"]:
        frame = cv2.imread(str(manifest.root / frame_entry["path"]), cv2.IMREAD_COLOR)
        baseline = DialogueObserver().observe(
            frame, crop_mode=bool(frame_entry.get("crop_mode"))
        )
        baseline_frames.append(
            {
                "frame_id": frame_entry["id"],
                "abstained": baseline.abstained,
                "lines_returned": len(baseline.lines),
                "text_available": baseline.text_available,
            }
        )
    # Fixed-classic Tutorial Island dialogue font must abstain (OOD safety).
    tutorial_frame = cv2.imread(str(load_recorded_frame_path()), cv2.IMREAD_COLOR)
    tutorial_ocr = chat_ocr.recognize_frame(tutorial_frame, crop_mode=False)
    return {
        "baseline_without_ocr": {
            "frames": baseline_frames,
            "character_accuracy": 0.0,
            "abstention_rate": _round(
                sum(int(item["abstained"]) for item in baseline_frames)
                / max(1, len(baseline_frames))
            ),
        },
        "cross_frame_no_fail_to_reach": cross_no_to_reach,
        "cross_frame_reach_to_no_fail": cross_reach_to_no,
        "leave_one_line_out": loo,
        "bundled_atlas_fit_not_held_out": {
            "frames": fit_frames,
            "note": "Calibration-fit check only; held-out accuracy is reported above.",
        },
        "fixed_classic_tutorial_font_ood": {
            "abstained": tutorial_ocr.abstained,
            "confidence": _round(tutorial_ocr.confidence),
            "lines_returned": len(tutorial_ocr.lines),
            "diagnostics": list(tutorial_ocr.diagnostics),
            "interpretation": (
                "The chatbox font atlas does not cover the larger fixed-classic "
                "Tutorial Island dialogue serif font; the OCR abstains safely."
            ),
        },
        "status": "real_chatbox_ocr_measured_with_fixed_font_gap",
    }


def _evaluate_world_and_panel() -> dict[str, Any]:
    recorded_annotations = load_recorded_annotations()
    recorded_frame = recorded_annotations["frames"][0]
    recorded_expected = recorded_frame["annotations"]
    recorded_path = load_recorded_frame_path()
    login_annotations = load_login_annotations()
    login_frame = login_annotations["frames"][0]
    login_expected = login_frame["annotations"]
    login_path = load_login_frame_path()

    world_frames = []
    panel_frames = []
    for frame_id, path, expected in (
        ("superhehe_001", recorded_path, recorded_expected),
        ("superhehe_login_001", login_path, login_expected),
    ):
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read real frame {path}")
        world = WorldObserver().observe(image)
        expected_logged_in = bool(expected["logged_in_manual"])
        world_ok = bool(world.available and world.logged_in is expected_logged_in)
        world_frames.append(
            {
                "frame_id": frame_id,
                "expected_logged_in": expected_logged_in,
                "predicted_logged_in": world.logged_in,
                "predicted_visual_state": world.visual_state,
                "predicted_game_state": world.game_state,
                "available": world.available,
                "correct": world_ok,
                "confidence": _round(world.confidence),
                "diagnostics": list(world.diagnostics),
            }
        )
        dialogue = DialogueObserver(ocr=ChatOcr()).observe(image)
        expected_panel = bool(expected["dialogue_panel_present"])
        panel_ok = dialogue.panel_present is expected_panel
        iou = None
        if expected_panel and "dialogue_panel_bbox_manual" in expected:
            manual = Rect.from_list(expected["dialogue_panel_bbox_manual"])
            predicted = dialogue.panel_rect
            iou = _round(rect_iou(predicted, manual)) if predicted else 0.0
        panel_frames.append(
            {
                "frame_id": frame_id,
                "expected_panel_present": expected_panel,
                "predicted_panel_present": dialogue.panel_present,
                "correct": panel_ok,
                "predicted_panel_rect": dialogue.panel_rect.to_list()
                if dialogue.panel_rect
                else None,
                "manual_panel_bbox": expected.get("dialogue_panel_bbox_manual"),
                "panel_bbox_iou": iou,
                "dialogue_abstained": dialogue.abstained,
                "dialogue_lines_returned": len(dialogue.lines),
                "diagnostics": list(dialogue.diagnostics),
            }
        )
    world_accuracy = sum(int(item["correct"]) for item in world_frames) / len(
        world_frames
    )
    panel_accuracy = sum(int(item["correct"]) for item in panel_frames) / len(
        panel_frames
    )
    bbox_ious = [
        item["panel_bbox_iou"]
        for item in panel_frames
        if item["panel_bbox_iou"] is not None
    ]
    return {
        "world": {
            "frames": world_frames,
            "frame_count": len(world_frames),
            "accuracy": _round(world_accuracy),
            "false_logged_in_claims": sum(
                1
                for item in world_frames
                if item["expected_logged_in"] is False
                and item["predicted_logged_in"] is True
            ),
        },
        "dialogue_panel": {
            "frames": panel_frames,
            "frame_count": len(panel_frames),
            "presence_accuracy": _round(panel_accuracy),
            "mean_bbox_iou": _round(sum(bbox_ious) / max(1, len(bbox_ious))),
            "measured_bbox_count": len(bbox_ious),
        },
    }


def _replay_reasoning() -> dict[str, Any]:
    objective = load_curriculum()

    def _run(path: Path, *, include_world: bool) -> dict[str, Any]:
        frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if frame is None:
            raise RuntimeError(f"could not read frame {path}")
        observed = observe_pixel_frame(
            frame,
            observation_id=f"ti002_{path.stem}",
            sequence=1,
            source_id="ti002_recorded_frame",
            captured_at_ms=1798500000000,
            include_world=include_world,
        )
        agent = TutorialIslandAgent(objective, mode=MODE_INDEPENDENT_VISUAL)
        result = agent.step(observed["observation"])
        perception = observed["perception"]
        return {
            "decision_status": result.decision_dict["status"],
            "active_step": result.decision_dict["active_step"],
            "completed_steps": list(result.decision_dict["completed_steps"]),
            "completion": bool(result.decision_dict["completion"]),
            "block_statuses": {
                "world": result.state_summary["world"]["status"],
                "inventory": result.state_summary["inventory"]["status"],
                "entities": result.state_summary["entities"]["status"],
                "spatial": result.state_summary["spatial"]["status"],
                "dialogue": result.state_summary["dialogue"]["status"],
            },
            "world_perception": perception.get("world"),
            "dialogue_panel_present": bool(
                (perception.get("dialogue") or {}).get("panel_present")
            ),
            "dialogue_lines": list(
                (perception.get("dialogue") or {}).get("lines") or []
            ),
            "diagnostic_codes": result.diagnostic_codes,
        }

    recorded_path = load_recorded_frame_path()
    login_path = load_login_frame_path()
    recorded_before = _run(recorded_path, include_world=False)
    recorded_after = _run(recorded_path, include_world=True)
    login_before = _run(login_path, include_world=False)
    login_after = _run(login_path, include_world=True)
    return {
        "recorded_superhehe_001": {
            "before_ti001": recorded_before,
            "after_ti002": recorded_after,
            "world_status_known_before": recorded_before["block_statuses"]["world"]
            == "known",
            "world_status_known_after": recorded_after["block_statuses"]["world"]
            == "known",
            "completion_preserved_fail_closed": not bool(recorded_after["completion"]),
        },
        "recorded_superhehe_login_001": {
            "before_ti001": login_before,
            "after_ti002": login_after,
        },
    }


def run_evaluation() -> dict[str, Any]:
    world_panel = _evaluate_world_and_panel()
    ocr = _evaluate_ocr()
    replay = _replay_reasoning()
    recorded_after = replay["recorded_superhehe_001"]["after_ti002"]
    recorded_before = replay["recorded_superhehe_001"]["before_ti001"]
    fixed = ocr["fixed_classic_tutorial_font_ood"]
    loo = ocr["leave_one_line_out"]
    aggregate = {
        "world_real_frame_accuracy": world_panel["world"]["accuracy"],
        "world_false_logged_in_claims": world_panel["world"]["false_logged_in_claims"],
        "dialogue_panel_presence_accuracy": world_panel["dialogue_panel"][
            "presence_accuracy"
        ],
        "dialogue_panel_mean_bbox_iou": world_panel["dialogue_panel"]["mean_bbox_iou"],
        "ocr_baseline_character_accuracy": ocr["baseline_without_ocr"][
            "character_accuracy"
        ],
        "ocr_baseline_abstention_rate": ocr["baseline_without_ocr"]["abstention_rate"],
        "ocr_heldout_loo_character_accuracy": loo["character_accuracy"],
        "ocr_heldout_loo_line_exact_accuracy": loo["line_exact_accuracy"],
        "ocr_cross_frame_no_fail_to_reach_accuracy": ocr[
            "cross_frame_no_fail_to_reach"
        ]["character_accuracy"],
        "ocr_cross_frame_reach_to_no_fail_accuracy": ocr[
            "cross_frame_reach_to_no_fail"
        ]["character_accuracy"],
        "ocr_fixed_tutorial_font_abstained": bool(fixed["abstained"]),
        "real_frame_world_known_before": replay["recorded_superhehe_001"][
            "world_status_known_before"
        ],
        "real_frame_world_known_after": replay["recorded_superhehe_001"][
            "world_status_known_after"
        ],
        "real_frame_decision_status_before": recorded_before["decision_status"],
        "real_frame_decision_status_after": recorded_after["decision_status"],
        "real_frame_active_step_after": recorded_after["active_step"],
        "real_frame_completion_before": recorded_before["completion"],
        "real_frame_completion_after": recorded_after["completion"],
        "real_frame_completion_fail_closed": replay["recorded_superhehe_001"][
            "completion_preserved_fail_closed"
        ],
        "real_guide_stage_perception_measured": False,
    }
    return {
        "schema_version": 1,
        "experiment": {
            "id": EXPERIMENT_ID,
            "version": "1.0.0",
            "title": "TI-002 Tutorial Island perception and reasoning evaluation",
            "baseline_commit": BASELINE_COMMIT,
            "baseline_note": (
                "TI-002 compared against TI-001 commit a2f55c2; TI-001 "
                "benchmark/regression artifacts remain frozen and unchanged."
            ),
            "scope": (
                "Real recorded SuperHehe frames, real OSRS chatbox OCR calibration "
                "frames, and replayed QH-001 decisions. No automated live-game control."
            ),
        },
        "world_and_panel": world_panel,
        "dialogue_ocr": ocr,
        "reasoning_replay": replay,
        "capture_blocked": {
            "status": "required_missing_real_guide_frames",
            "blocking_reason": (
                "SuperHehe is at the login screen and no manually operated real "
                "Gielinor Guide welcome/experience/settings dialogue frames are "
                "available; no synthetic perception evidence was substituted."
            ),
        },
        "limitations": [
            "Real world-state accuracy covers two bundled SuperHehe frames (one in-game logout panel and one login screen); additional real login fixtures are covered by unit tests, not this bundle.",
            "Chatbox OCR is measured on real resumable-level chatbox fixtures; the fixed-classic Tutorial Island dialogue serif font is out-of-distribution and the OCR abstains rather than claiming recognition.",
            "The OCR held-out metrics are character-level on real chatbox lines; word/option semantics and Gielinor Guide dialogue topics remain unmeasured until real guide frames exist.",
            "The SuperHehe Moving-on frame advances only to QH-001 ready/locate_gielinor_guide with world known; entity/dialogue evidence is still unknown so objective completion remains false.",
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
    world = result["world_and_panel"]["world"]
    ocr = result["dialogue_ocr"]
    replay = result["reasoning_replay"]["recorded_superhehe_001"]
    lines = [
        "# TI-002 Tutorial Island Evaluation",
        "",
        f"- Experiment: `{result['experiment']['id']}` v{result['experiment']['version']}",
        f"- Baseline: TI-001 commit `{result['experiment']['baseline_commit']}`",
        "",
        "## Real frame world state and dialogue panel",
        "",
        f"- World-frame accuracy: **{agg['world_real_frame_accuracy']}** ({world['frame_count']} real SuperHehe frames); false logged-in claims: **{agg['world_false_logged_in_claims']}**",
        f"- Dialogue panel presence accuracy: **{agg['dialogue_panel_presence_accuracy']}**; mean bbox IoU: **{agg['dialogue_panel_mean_bbox_iou']}**",
        "",
        "## Dialogue chatbox OCR",
        "",
        f"- Baseline (no OCR provider): character accuracy **{agg['ocr_baseline_character_accuracy']}**, abstention rate **{agg['ocr_baseline_abstention_rate']}**",
        f"- Held-out leave-one-line-out char accuracy: **{agg['ocr_heldout_loo_character_accuracy']}**, line-exact accuracy **{agg['ocr_heldout_loo_line_exact_accuracy']}** ({ocr['leave_one_line_out']['exact_lines']}/{ocr['leave_one_line_out']['line_count']} lines, {ocr['leave_one_line_out']['correct_glyphs']}/{ocr['leave_one_line_out']['glyph_count']} glyphs, {ocr['leave_one_line_out']['unknown_glyphs']} unknown)",
        f"- Cross-frame no_fail -> reach: **{agg['ocr_cross_frame_no_fail_to_reach_accuracy']}** char accuracy",
        f"- Cross-frame reach -> no_fail: **{agg['ocr_cross_frame_reach_to_no_fail_accuracy']}** char accuracy",
        f"- Fixed-classic Tutorial Island dialogue font OOD: abstained **{agg['ocr_fixed_tutorial_font_abstained']}** (confidence {ocr['fixed_classic_tutorial_font_ood']['confidence']})",
        "",
        "## Replayed real SuperHehe episode",
        "",
        f"- Before TI-001: world block `{replay['before_ti001']['block_statuses']['world']}`, decision **{replay['before_ti001']['decision_status']}**, completion **{replay['before_ti001']['completion']}**",
        f"- After TI-002: world block `{replay['after_ti002']['block_statuses']['world']}`, decision **{replay['after_ti002']['decision_status']}**, active step **{replay['after_ti002']['active_step']}**, completion **{replay['after_ti002']['completion']}**",
        f"- Fail-closed completion preserved: **{replay['completion_preserved_fail_closed']}**",
        "",
        "## Remaining blockers / limitations",
        "",
        f"- Capture plan: **{result['capture_blocked']['status']}**",
        f"- {result['capture_blocked']['blocking_reason']}",
    ]
    lines += [f"- {item}" for item in result["limitations"]]
    lines.append("")
    return "\n".join(lines)


def results_dir(output_dir: Path | str | None = None) -> Path:
    from tutorialisland.run import results_dir as _results_dir

    return _results_dir(output_dir)


def run_and_write(*, output_dir: Path | str | None = None) -> dict[str, Any]:
    directory = results_dir(output_dir)
    latest = directory / "ti002_latest.json"
    baseline = directory / "ti002_baseline.json"
    report = directory / "ti002_report.md"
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
