"""Tests for UpText gate, auto-resume and anchor fallback in the goblin click service."""
from __future__ import annotations

import random
import threading
import time

import cv2
import numpy as np

from backend.app.input import ClickLoopRunner, InputManager, LoopDecision
from backend.app.interaction import (
    GoblinClickService,
    GoblinLoopParams,
    is_attack_uptext,
)
from backend.app.ocr import read_uptext
from backend.app.services import AppServices


class FakeWindows:
    def resolve(self, window_id, pid):
        from backend.app.coordinates import Bounds
        return Bounds(0, 0, 800, 600)

    def title(self, window_id):
        return "Test"


def _service():
    svc = AppServices()
    svc.windows = lambda: FakeWindows()
    svc.input = InputManager()
    svc.runner = ClickLoopRunner()
    svc.xp_state = {}
    svc.goblin = GoblinClickService(svc)
    return svc


class RecordingInput:
    def __init__(self, backend: str = "window") -> None:
        self.lock = threading.RLock()
        self.dry_run = False
        self.armed = True
        self.backend = backend
        self.calls: list[tuple[str, str | None]] = []

    def perform(self, operation, **kwargs):
        self.calls.append((operation, kwargs.get("backend_override")))
        return {"ok": True, "sent": True, "dry_run": False}

    def release_all(self):
        return None

    def state(self):
        return {"armed": self.armed, "dry_run": self.dry_run, "backend": self.backend, "log": []}


def test_goblin_gate_uses_desktop_hover_with_window_click_backend():
    svc = _service()
    frame = np.full((600, 800, 3), (40, 70, 80), np.uint8)
    svc.grab_client_area = lambda *_: (frame, svc.windows().resolve("1", 1))
    svc.detect = lambda image, min_confidence=0.0: {
        "detections": [{"bbox": [375, 275, 425, 325], "center": [400, 300], "asset_id": "goblin_0003",
                        "similarity": 0.5, "confidence": 25.0}], "timings": {}}
    svc.detect_xp = lambda image: {"found": False, "xp_visible": False, "score": 0.0,
                                   "digits_pixels": 0, "bbox": None}
    svc.read_uptext = lambda image: {"attack_goblin": True, "text": "Attack Goblin", "confidence": 1.0}
    recording = RecordingInput("window")
    svc.input = recording
    params = GoblinLoopParams(window_id="1", pid=1, cooldown_ms=20, poll_ms=10, max_clicks=1,
                              require_uptext=True, auto_resume=False)
    svc.goblin.start(params)
    deadline = time.time() + 2
    while time.time() < deadline and svc.runner.status().running:
        time.sleep(0.01)
    assert recording.calls == [("hover", "desktop"), ("move", "desktop"), ("click", None)]
    status = svc.runner.status()
    assert status.clicks == 1 and status.attempts == 1
    svc.goblin.stop()


class GateRecordingInput(RecordingInput):
    def __init__(self, true_desktop: tuple[float, float]) -> None:
        super().__init__("window")
        self.true_desktop = true_desktop
        self.gate_ok = False
        self.detail: list[tuple[str, dict]] = []

    def perform(self, operation, **kwargs):
        self.detail.append((operation, dict(kwargs)))
        if operation == "hover":
            desktop = kwargs.get("desktop")
            self.gate_ok = bool(desktop and abs(desktop[0] - self.true_desktop[0]) <= 1
                                and abs(desktop[1] - self.true_desktop[1]) <= 1)
        else:
            self.gate_ok = False
        return super().perform(operation, **kwargs)


def test_goblin_gate_cycles_candidates_past_false_positive():
    svc = _service()
    frame = np.full((600, 800, 3), (40, 70, 80), np.uint8)
    svc.grab_client_area = lambda *_: (frame, svc.windows().resolve("1", 1))
    svc.detect = lambda image, min_confidence=0.0: {
        "detections": [
            {"bbox": [75, 75, 175, 175], "center": [125, 125], "asset_id": "goblin_0003",
             "similarity": 0.1, "confidence": 30.0},
            {"bbox": [350, 250, 450, 350], "center": [400, 300], "asset_id": "goblin_0005",
             "similarity": 0.2, "confidence": 10.0},
        ], "timings": {}}
    svc.detect_xp = lambda image: {"found": False, "xp_visible": False, "score": 0.0,
                                   "digits_pixels": 0, "bbox": None}
    recording = GateRecordingInput((400.0, 300.0))
    svc.input = recording
    svc.read_uptext = lambda image: {
        "attack_goblin": recording.gate_ok,
        "text": "Attack Goblin" if recording.gate_ok else "Walk here",
        "confidence": 1.0 if recording.gate_ok else 0.0,
    }
    params = GoblinLoopParams(window_id="1", pid=1, cooldown_ms=20, poll_ms=10, max_clicks=1,
                              require_uptext=True, max_gate_attempts=2, auto_resume=False)
    svc.goblin.start(params)
    deadline = time.time() + 2
    while time.time() < deadline and svc.runner.status().running:
        time.sleep(0.01)
    status = svc.runner.status()
    assert status.clicks == 1 and status.attempts == 1
    assert [(op, kw.get("desktop")) for op, kw in recording.detail] == [
        ("hover", (125.0, 125.0)), ("hover", (400.0, 300.0)),
        ("move", (400.0, 300.0)), ("click", (400.0, 300.0))]
    assert all(kw.get("backend_override") == ("desktop" if op in ("hover", "move") else None)
               for op, kw in recording.detail)
    assert svc.goblin.last_gate["ok"] is True
    assert svc.goblin.last_gate["attempts"] == 2 and svc.goblin.last_gate["max_attempts"] == 2
    svc.goblin.stop()


def test_human_like_break_pauses_loop_and_records_feed():
    svc = _service()
    svc.goblin = GoblinClickService(svc, rng=random.Random(1))
    frame = np.full((600, 800, 3), (40, 70, 80), np.uint8)
    svc.grab_client_area = lambda *_: (frame, svc.windows().resolve("1", 1))
    svc.detect_xp = lambda image: {"found": False, "xp_visible": False, "score": 0.0,
                                   "digits_pixels": 0, "bbox": None}
    svc.detect = lambda image, min_confidence=0.0: {"detections": [], "timings": {}}
    svc.read_xp_total = lambda image: {"found": False}
    params = GoblinLoopParams(
        window_id="1", pid=1, cooldown_ms=20, poll_ms=5, require_uptext=False,
        auto_resume=False, breaks_enabled=True, break_min_interval_ms=5,
        break_max_interval_ms=5, break_min_duration_ms=180, break_max_duration_ms=180)
    svc.goblin.start(params)
    deadline = time.time() + 1
    while time.time() < deadline and not svc.goblin.session_state()["break_active"]:
        time.sleep(0.005)
    assert svc.goblin.session_state()["break_active"] is True
    assert svc.goblin._break_gate(params) is True
    deadline = time.time() + 2
    while time.time() < deadline and svc.goblin.session_state()["breaks_taken"] < 1:
        time.sleep(0.005)
    deadline = time.time() + 1
    while time.time() < deadline:
        types = [event["type"] for event in svc.goblin.session_state()["feed"]]
        if "break_end" in types:
            break
        time.sleep(0.01)
    svc.goblin.stop()
    session = svc.goblin.session_state()
    types = [event["type"] for event in session["feed"]]
    assert "break_start" in types and "break_end" in types
    assert session["breaks_taken"] >= 1
    assert session["break_active"] is False


def test_kill_then_loot_bones_flow():
    svc = _service()
    frame = np.full((600, 800, 3), (40, 70, 80), np.uint8)
    svc.grab_client_area = lambda *_: (frame, svc.windows().resolve("1", 1))
    svc.detect = lambda image, min_confidence=0.0: {"detections": [], "timings": {}}
    svc.detect_xp = lambda image: {"found": False, "xp_visible": False, "score": 0.0,
                                   "digits_pixels": 0, "bbox": None}
    values = iter([1000, 1026])
    svc.read_xp_total = lambda image: {"found": True, "value": next(values, 1026), "text": ""}
    svc.detect_bones = lambda image: [{"bbox": [100, 100, 112, 114], "center": [106, 107], "score": 1.0}]
    recording = GateRecordingInput((106.0, 107.0))
    svc.input = recording
    svc.read_uptext = lambda image: {
        "take_item": recording.gate_ok, "take_bones": recording.gate_ok,
        "loot_item": "Bones" if recording.gate_ok else None,
        "text": "Take Bones" if recording.gate_ok else "", "attack_goblin": False,
    }
    params = GoblinLoopParams(
        window_id="1", pid=1, cooldown_ms=20, poll_ms=10, require_uptext=False,
        auto_resume=False, breaks_enabled=False, loot_bones=True,
        loot_timeout_ms=1000, loot_max_candidates=3)
    svc.goblin.start(params)
    deadline = time.time() + 2
    while time.time() < deadline and svc.goblin.session_state()["looted_bones"] < 1:
        time.sleep(0.01)
    svc.goblin.stop()
    session = svc.goblin.session_state()
    assert session["looted_bones"] == 1
    assert session["kills"] == 1 and session["xp_gained"] == 26
    types = [event["type"] for event in session["feed"]]
    assert "kill" in types and "loot" in types
    assert any(event["type"] == "loot" and event["message"] == "Looted Bones"
               for event in session["feed"])
    assert [(op, kw.get("desktop"), kw.get("backend_override")) for op, kw in recording.detail] == [
        ("hover", (106.0, 107.0), "desktop"), ("click", (106.0, 107.0), None)]


def test_combat_hold_waits_quiet_period_between_attacks():
    svc = _service()
    frame = np.full((600, 800, 3), (40, 70, 80), np.uint8)
    svc.grab_client_area = lambda *_: (frame, svc.windows().resolve("1", 1))
    svc.detect = lambda image, min_confidence=0.0: {
        "detections": [{"bbox": [375, 275, 425, 325], "center": [400, 300],
                        "asset_id": "goblin_0003", "similarity": 0.5, "confidence": 25.0}],
        "timings": {}}
    svc.detect_xp = lambda image: {"found": False, "xp_visible": False, "score": 0.0,
                                   "digits_pixels": 0, "bbox": None}
    svc.read_xp_total = lambda image: {"found": True, "value": 1000, "text": "1000"}
    svc.input = RecordingInput("desktop")
    params = GoblinLoopParams(
        window_id="1", pid=1, cooldown_ms=10, poll_ms=5, max_clicks=2, require_uptext=False,
        auto_resume=False, breaks_enabled=False, loot_bones=False, combat_quiet_ms=140)
    svc.goblin.start(params)
    deadline = time.time() + 1
    while time.time() < deadline and svc.runner.status().clicks < 1:
        time.sleep(0.005)
    first = time.monotonic()
    assert svc.runner.status().clicks == 1
    time.sleep(0.05)
    assert svc.runner.status().clicks == 1  # held during combat quiet period
    deadline = time.time() + 2
    while time.time() < deadline and svc.runner.status().clicks < 2:
        time.sleep(0.005)
    second = time.monotonic()
    assert svc.runner.status().clicks == 2
    assert second - first >= 0.10
    svc.goblin.stop()


def test_attack_uptext_template_detection():
    frame = cv2.imread("backend/tests/fixtures/uptext_attack.png")
    result = read_uptext(frame)
    assert result["attack_goblin"] is True
    assert result["attack_match"]["template"] == "standard"
    assert result["text"] == "Attack Goblin"
    assert is_attack_uptext(result) is True


def test_attack_uptext_large_client_scale_detection():
    frame = cv2.imread("backend/tests/fixtures/uptext_attack_large.png")
    result = read_uptext(frame)
    assert result["attack_goblin"] is True
    assert result["attack_match"]["template"] == "large"
    assert result["text"] == "Attack Goblin"


def test_attack_uptext_helper_text_fallback():
    assert is_attack_uptext({"attack_goblin": True}) is True
    assert is_attack_uptext({"text": "Attack Goblin (level-2)"}) is True
    assert is_attack_uptext({"text": "Walk here"}) is False


def test_click_loop_resumes_after_inactive():
    runner = ClickLoopRunner()
    clicks = []
    gate = {"resume": False}
    state = {"first": True}

    def pick_fn():
        if state["first"]:
            state["first"] = False
            return LoopDecision.inactive("XP visible")
        return LoopDecision.click({"id": 1})

    runner.start(cooldown_ms=20, max_clicks=1, poll_ms=10, pick_fn=pick_fn,
                 click_fn=lambda t: clicks.append(t) or {"sent": True},
                 resume_fn=lambda: gate["resume"])
    deadline = time.time() + 1
    while time.time() < deadline and not runner.status().inactive:
        time.sleep(0.01)
    assert runner.status().inactive is True and clicks == []
    gate["resume"] = True
    deadline = time.time() + 2
    while time.time() < deadline and len(clicks) < 1:
        time.sleep(0.01)
    assert len(clicks) == 1
    runner.stop()


def test_goblin_uptext_gate_blocks_until_attack_text(monkeypatch):
    svc = _service()
    frame = np.full((600, 800, 3), (40, 70, 80), np.uint8)
    img = cv2.imread("assets/goblin/original/goblin_0003.png")
    h, w = img.shape[:2]
    frame[300 - h // 2:300 - h // 2 + h, 400 - w // 2:400 - w // 2 + w] = img
    svc.grab_client_area = lambda *_: (frame, svc.windows().resolve("1", 1))
    svc.detect = lambda image, min_confidence=0.0: {
        "detections": [{"bbox": [375, 275, 425, 325], "center": [400, 300], "asset_id": "goblin_0003",
                        "similarity": 0.5, "confidence": 25.0}], "timings": {}}
    svc.detect_xp = lambda image: {"found": False, "xp_visible": False, "score": 0.0, "digits_pixels": 0, "bbox": None}
    gate = {"attack": False, "text": ""}
    svc.read_uptext = lambda image: {"attack_goblin": gate["attack"], "text": gate["text"], "confidence": 1.0 if gate["attack"] else 0.0}
    svc.input.dry_run = True
    params = GoblinLoopParams(window_id="1", pid=1, cooldown_ms=20, poll_ms=10, max_clicks=1,
                             require_uptext=True, auto_resume=False)
    svc.goblin.start(params)
    time.sleep(0.25)
    st = svc.runner.status()
    assert st.plans == 0 and st.clicks == 0
    assert svc.goblin.last_gate is not None and svc.goblin.last_gate["ok"] is False
    gate.update({"attack": True, "text": "Attack Goblin"})
    deadline = time.time() + 2
    while time.time() < deadline and svc.runner.status().plans < 1:
        time.sleep(0.01)
    assert svc.runner.status().plans == 1
    assert svc.goblin.last_gate["ok"] is True
    svc.goblin.stop()
