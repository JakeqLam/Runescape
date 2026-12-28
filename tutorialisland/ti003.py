"""TI-003 shared session infrastructure evaluation.

Covers shared session-state detection consistency with WorldObserver, authorized
offline simulation of login/session transitions through the reused OpenCVBot
LoginHandler, client selection, login-identity redaction and the TI-003
dialogue-panel geometry measurement improvement.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from experiments.quest_grounding.contracts import Rect, rect_iou
from experiments.quest_grounding.dialogue import DialogueObserver
from experiments.quest_grounding.world import WorldObserver
from opencvbot.login import LoginError, LoginHandler
from opencvbot.session import (
    GameClient,
    classify_session_state,
    detect_session_state,
    redact_login_identity,
    select_game_client,
)
from tutorialisland.curriculum import (
    load_login_annotations,
    load_login_frame_path,
    load_manifest,
    load_recorded_annotations,
    load_recorded_frame_path,
)

EXPERIMENT_ID = "ti-003-shared-session-infrastructure-v1"
BASELINE_COMMIT = "e38c89d"
WIDTH, HEIGHT, CANVAS = 1038, 503, 765
WHITE = (230, 230, 230)
RED = (20, 20, 200)
YELLOW = (0, 180, 230)


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(float(value), digits)


def _auth_frame(state: str) -> np.ndarray:
    """Authorized simulated canvas fixture for offline session transitions."""
    from opencvbot.session import REGIONS

    image = np.full((HEIGHT, WIDTH, 3), 75, np.uint8)
    image[:, CANVAS:] = (25, 25, 25)
    if state in ("play_now", "disconnected"):
        colour, key = WHITE, "play_button"
    elif state == "lobby":
        colour, key = RED, "lobby_button"
    elif state in ("in_game", "logout_panel"):
        image[:HEIGHT, :CANVAS] = YELLOW
        colour, key = None, None
        if state == "logout_panel":
            x0, x1 = round(0.76 * CANVAS), round(0.94 * CANVAS)
            y0, y1 = round(0.82 * HEIGHT), round(0.91 * HEIGHT)
            image[y0:y1, x0:x1] = RED
            image[y0 + 4 : y0 + 10, x0 + 6 : x0 + 50] = WHITE
    elif state == "login_choice":
        image[:, :CANVAS] = (100, 100, 100)
        # Small yellow header stripe in the Play button region (~2% of region)
        # and a white lobby-button area, matching the real legacy choice screen.
        y0, y1 = round(0.49 * HEIGHT), round(0.51 * HEIGHT)
        x0, x1 = round(0.43 * CANVAS), round(0.53 * CANVAS)
        image[y0:y1, x0:x1] = YELLOW
        fx0, fy0, fx1, fy1 = REGIONS["lobby_button"]
        image[
            round(fy0 * HEIGHT) : round(fy1 * HEIGHT),
            round(fx0 * CANVAS) : round(fx1 * CANVAS),
        ] = WHITE
        colour, key = None, None
    else:
        image[:] = (0, 0, 0)
        colour, key = None, None
    if colour is not None and key is not None:
        fx0, fy0, fx1, fy1 = REGIONS[key]
        x0, x1 = round(fx0 * CANVAS), round(fx1 * CANVAS)
        y0, y1 = round(fy0 * HEIGHT), round(fy1 * HEIGHT)
        image[y0:y1, x0:x1] = colour
    if state == "play_now":
        fx0, fy0, fx1, fy1 = REGIONS["welcome"]
        x0, x1 = round(fx0 * CANVAS), round(fx1 * CANVAS)
        y0, y1 = round(fy0 * HEIGHT), round(fy1 * HEIGHT)
        image[y0:y1, x0:x1] = YELLOW
    return image


class _FakeCapture:
    def __init__(self, states: list[str]) -> None:
        self.states = list(states)
        self.closed = False

    def grab(self) -> np.ndarray:
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return _auth_frame(state)

    def close(self) -> None:
        self.closed = True


class _FakeMouse:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int]] = []

    def click(self, x: int, y: int) -> bool:
        self.clicks.append((int(x), int(y)))
        return True


class _FakeFeed:
    def read(self) -> None:
        return None


def _simulate_login(
    states: list[str],
    *,
    action: str = "login",
) -> dict[str, Any]:
    capture = _FakeCapture(states)
    mouse = _FakeMouse()
    result_summary: dict[str, Any]
    handler = LoginHandler(
        123,
        mouse=mouse,
        feed=_FakeFeed(),
        capture=capture,
        guard=lambda: True,
        focus_fn=lambda _hwnd: True,
        clock=lambda: 0.0,
        sleep=lambda _seconds: None,
    )
    try:
        result = handler.login() if action == "login" else handler.logout(settle_ms=0)
        result_summary = {
            "ok": True,
            "result_ok": bool(result.ok),
            "already_done": bool(result.already_done),
            "final_state": result.final_state,
            "clicks": len(result.clicks),
            "steps": list(result.steps),
            "mouse_clicks": len(mouse.clicks),
        }
    except LoginError as exc:
        result_summary = {
            "ok": True,
            "result_ok": False,
            "error_type": "LoginError",
            "error": str(exc),
            "clicks": 0,
            "mouse_clicks": len(mouse.clicks),
        }
    finally:
        handler.close()
    result_summary["capture_closed"] = capture.closed
    return result_summary


def _evaluate_shared_session() -> dict[str, Any]:
    recorded_ann = load_recorded_annotations()["frames"][0]["annotations"]
    login_ann = load_login_annotations()["frames"][0]["annotations"]
    frame_checks = []
    for frame_id, path, expected in (
        ("superhehe_001", load_recorded_frame_path(), recorded_ann),
        ("superhehe_login_001", load_login_frame_path(), login_ann),
    ):
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"could not read {path}")
        shared = detect_session_state(image)
        world = WorldObserver().observe(image)
        expected_logged_in = bool(expected["logged_in_manual"])
        frame_checks.append(
            {
                "frame_id": frame_id,
                "expected_logged_in": expected_logged_in,
                "shared_state": shared.to_dict(),
                "world_logged_in": world.logged_in,
                "world_visual_state": world.visual_state,
                "shared_world_agreement": bool(
                    shared.logged_in is world.logged_in
                    and shared.effective_state == world.visual_state
                ),
                "shared_logged_in_correct": shared.logged_in is expected_logged_in,
            }
        )

    transitions = {
        "play_now_to_in_game": _simulate_login(
            ["play_now", "connecting", "lobby", "in_game"]
        ),
        "disconnected_recovery": _simulate_login(
            ["disconnected", "play_now", "lobby", "in_game"]
        ),
        "logout_panel_close": _simulate_login(
            ["logout_panel", "in_game"], action="login"
        ),
        "logout_to_play_now": _simulate_login(
            ["in_game", "logout_panel", "play_now"], action="logout"
        ),
        "login_choice_rejected": _simulate_login(["login_choice"]),
    }
    expected_transitions = {
        "play_now_to_in_game": ("in_game", True),
        "disconnected_recovery": ("in_game", True),
        "logout_panel_close": ("in_game", True),
        "logout_to_play_now": ("play_now", True),
        "login_choice_rejected": (None, False),
    }
    transition_passed = 0
    for name, result in transitions.items():
        expected_final, expected_ok = expected_transitions[name]
        if name == "login_choice_rejected":
            passed = bool(
                result.get("ok")
                and result.get("result_ok") is False
                and result.get("error_type") == "LoginError"
            )
        else:
            passed = bool(
                result.get("ok")
                and result.get("result_ok") is expected_ok
                and result.get("final_state") == expected_final
                and result.get("capture_closed") is True
            )
        result["passed"] = passed
        transition_passed += int(passed)

    feed_override = {
        "visual_connecting_feed_lost": classify_session_state(
            "connecting",
            snapshot=type(
                "S", (), {"logged_in": False, "game_state": "CONNECTION_LOST"}
            )(),
        ).effective_state,
        "visual_unknown_feed_logged_in": classify_session_state(
            "unknown",
            snapshot=type("S", (), {"logged_in": True, "game_state": "LOGGED_IN"})(),
        ).effective_state,
    }
    feed_override_passed = (
        feed_override["visual_connecting_feed_lost"] == "disconnected"
        and feed_override["visual_unknown_feed_logged_in"] == "in_game"
    )

    clients = [
        GameClient(111, "RuneLite - Alice", 1001, (0, 0, 800, 600), "Alice"),
        GameClient(222, "RuneLite - Bob", 1002, (900, 0, 800, 600), "Bob"),
    ]
    selection_checks = {
        "by_hwnd": select_game_client(clients, hwnd=222).hwnd == 222,
        "by_pid": select_game_client(clients, pid=1001).hwnd == 111,
        "by_title_hint": select_game_client(clients, title_hint="bob").hwnd == 222,
        "missing_returns_none": select_game_client(clients, pid=9999) is None,
    }
    selection_passed = sum(int(value) for value in selection_checks.values())
    return {
        "real_frames": frame_checks,
        "real_frame_count": len(frame_checks),
        "real_frame_logged_in_accuracy": _round(
            sum(int(item["shared_logged_in_correct"]) for item in frame_checks)
            / max(1, len(frame_checks))
        ),
        "shared_world_agreement_accuracy": _round(
            sum(int(item["shared_world_agreement"]) for item in frame_checks)
            / max(1, len(frame_checks))
        ),
        "authorized_simulated_transitions": transitions,
        "authorized_simulated_transition_count": len(transitions),
        "authorized_simulated_transitions_passed": transition_passed,
        "feed_override_checks": feed_override,
        "feed_override_passed": feed_override_passed,
        "client_selection_checks": selection_checks,
        "client_selection_passed": selection_passed,
        "client_selection_total": len(selection_checks),
    }


def _evaluate_privacy() -> dict[str, Any]:
    login_image = cv2.imread(str(load_login_frame_path()), cv2.IMREAD_COLOR)
    if login_image is None:
        raise RuntimeError("could not read login frame")
    frame = login_image.copy()
    # Authorized simulation: draw a visible name-like strip in the Play Now
    # redaction box and ensure the shared redaction removes it without changing
    # session classification.
    x1 = round(0.45 * 765)
    x2 = round(0.55 * 765)
    y1 = round(0.54 * 503)
    y2 = round(0.57 * 503)
    frame[y1:y2, x1:x2] = (230, 230, 230)
    state = detect_session_state(frame)
    before = frame.copy()
    result = redact_login_identity(frame, state, (0, 0, 765, 503))
    changed_in_region = False
    outside = result.frame.copy()
    for rx1, ry1, rx2, ry2 in result.regions:
        changed_in_region = changed_in_region or bool(
            np.any(result.frame[ry1:ry2, rx1:rx2] != before[ry1:ry2, rx1:rx2])
        )
        outside[ry1:ry2, rx1:rx2] = before[ry1:ry2, rx1:rx2]
    state_after = detect_session_state(result.frame)
    # Ensure nothing outside the actual redaction regions changed.
    outside_unchanged = bool(np.array_equal(outside, before))
    return {
        "redaction_triggered": bool(result.redacted),
        "redaction_reason": result.reason,
        "region_changed": changed_in_region,
        "outside_unchanged": outside_unchanged,
        "state_preserved": state_after.effective_state == state.effective_state,
        "verified": bool(
            result.redacted
            and changed_in_region
            and outside_unchanged
            and state_after.effective_state == state.effective_state
        ),
        "dataset_login_frame_redacted": bool(
            load_login_annotations()["provenance"].get("redacted")
        ),
    }


def _prior_ti002_panel_iou() -> float | None:
    try:
        path = load_manifest().root / "benchmark" / "ti002_baseline.json"
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            value = data.get("aggregate", {}).get("dialogue_panel_mean_bbox_iou")
            return _round(value) if value is not None else None
    except Exception:  # noqa: BLE001 - optional historical comparison
        return None
    return None


def _evaluate_panel_geometry() -> dict[str, Any]:
    recorded_ann = load_recorded_annotations()["frames"][0]["annotations"]
    login_ann = load_login_annotations()["frames"][0]["annotations"]
    recorded = cv2.imread(str(load_recorded_frame_path()), cv2.IMREAD_COLOR)
    login = cv2.imread(str(load_login_frame_path()), cv2.IMREAD_COLOR)
    if recorded is None or login is None:
        raise RuntimeError("could not read recorded frames")
    recorded_dialogue = DialogueObserver().observe(recorded)
    login_dialogue = DialogueObserver().observe(login)
    manual = Rect.from_list(recorded_ann["dialogue_panel_bbox_manual"])
    predicted = recorded_dialogue.panel_rect
    iou = _round(rect_iou(predicted, manual)) if predicted else 0.0
    prior = _prior_ti002_panel_iou()
    return {
        "recorded_panel_present": recorded_dialogue.panel_present,
        "recorded_panel_rect": predicted.to_list() if predicted else None,
        "manual_panel_bbox": recorded_ann["dialogue_panel_bbox_manual"],
        "recorded_bbox_iou": iou,
        "exact_bbox_match": bool(predicted and predicted.to_list() == manual.to_list()),
        "login_panel_absent": bool(
            not login_dialogue.panel_present
            and not bool(login_ann["dialogue_panel_present"])
        ),
        "prior_ti002_panel_iou": prior,
        "fixed_dialogue_ocr_abstained": bool(recorded_dialogue.abstained),
        "improved": bool(
            iou is not None
            and (prior is None or iou >= prior)
            and login_dialogue.panel_present is False
        ),
    }


def run_evaluation() -> dict[str, Any]:
    shared = _evaluate_shared_session()
    privacy = _evaluate_privacy()
    panel = _evaluate_panel_geometry()
    aggregate = {
        "real_session_logged_in_accuracy": shared["real_frame_logged_in_accuracy"],
        "shared_world_agreement_accuracy": shared["shared_world_agreement_accuracy"],
        "authorized_simulated_transitions_passed": shared[
            "authorized_simulated_transitions_passed"
        ],
        "authorized_simulated_transition_count": shared[
            "authorized_simulated_transition_count"
        ],
        "feed_override_passed": bool(shared["feed_override_passed"]),
        "client_selection_passed": shared["client_selection_passed"],
        "client_selection_total": shared["client_selection_total"],
        "login_identity_redaction_verified": bool(privacy["verified"]),
        "panel_bbox_iou": panel["recorded_bbox_iou"],
        "panel_bbox_exact_match": panel["exact_bbox_match"],
        "login_panel_absent": panel["login_panel_absent"],
        "fixed_dialogue_ocr_abstained": panel["fixed_dialogue_ocr_abstained"],
        "real_guide_stage_perception_measured": False,
    }
    return {
        "schema_version": 1,
        "experiment": {
            "id": EXPERIMENT_ID,
            "version": "1.0.0",
            "title": "TI-003 shared session infrastructure and continued evaluation",
            "baseline_commit": BASELINE_COMMIT,
            "scope": (
                "Shared OpenCVBot login/session detection reuse, authorized "
                "offline login-transition simulation, login identity redaction "
                "and real-frame dialogue-panel geometry evaluation. Live "
                "authentication/gameplay remains user-controlled."
            ),
        },
        "shared_session": shared,
        "privacy": privacy,
        "panel_geometry": panel,
        "capture_blocked": {
            "status": "required_missing_real_guide_frames",
            "blocking_reason": (
                "SuperHehe remains at the Play Now login screen; manually "
                "operated real Gielinor Guide welcome/experience/settings "
                "dialogue frames are still unavailable."
            ),
        },
        "limitations": [
            "Session transitions are authorized offline simulations using fake capture/mouse/feed objects; no live clicks were performed.",
            "Real session-state accuracy covers the two bundled SuperHehe frames; additional real login fixtures are exercised in source unit tests.",
            "Fixed-classic Tutorial Island dialogue serif font OCR remains out of scope and abstains; real guide-stage perception remains unmeasured.",
            "Authentication remains user-initiated and manual for Jagex account credentials; the app never enters or stores credentials.",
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
    shared = result["shared_session"]
    privacy = result["privacy"]
    panel = result["panel_geometry"]
    agg = result["aggregate"]
    lines = [
        "# TI-003 Shared Session Infrastructure and Continued Evaluation",
        "",
        f"- Experiment: `{result['experiment']['id']}` v{result['experiment']['version']}",
        f"- Baseline commit: `{result['experiment']['baseline_commit']}`",
        "",
        "## Shared session infrastructure",
        "",
        f"- Shared session-state real-frame logged-in accuracy: **{agg['real_session_logged_in_accuracy']}** ({shared['real_frame_count']} real SuperHehe frames)",
        f"- Shared `opencvbot.session` vs `WorldObserver` agreement: **{agg['shared_world_agreement_accuracy']}**",
        f"- Authorized simulated login/session transitions passed: **{agg['authorized_simulated_transitions_passed']}/{agg['authorized_simulated_transition_count']}**",
        f"- Feed override checks passed: **{agg['feed_override_passed']}**",
        f"- Shared client selection checks passed: **{agg['client_selection_passed']}/{agg['client_selection_total']}**",
        "",
        "## Login capture privacy / redaction",
        "",
        f"- Login identity redaction verified: **{agg['login_identity_redaction_verified']}** (triggered={privacy['redaction_triggered']}, region changed={privacy['region_changed']}, outside unchanged={privacy['outside_unchanged']}, state preserved={privacy['state_preserved']})",
        f"- Bundled login frame marked redacted: **{privacy['dataset_login_frame_redacted']}**",
        "",
        "## Continued perception evaluation",
        "",
        f"- Dialogue panel bbox IoU: **{agg['panel_bbox_iou']}** (TI-002 prior: {panel['prior_ti002_panel_iou']}); exact manual bbox match: **{agg['panel_bbox_exact_match']}**",
        f"- Recorded panel rect: `{panel['recorded_panel_rect']}` vs manual `{panel['manual_panel_bbox']}`",
        f"- Login panel absence verified: **{agg['login_panel_absent']}**",
        f"- Fixed-classic Tutorial Island dialog OCR OOD abstained: **{agg['fixed_dialogue_ocr_abstained']}**",
        f"- Real guide-stage perception measured: **{agg['real_guide_stage_perception_measured']}**",
        "",
        "## Remaining blockers / limitations",
        "",
        f"- Capture status: **{result['capture_blocked']['status']}**",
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
    latest = directory / "ti003_latest.json"
    baseline = directory / "ti003_baseline.json"
    report = directory / "ti003_report.md"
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
