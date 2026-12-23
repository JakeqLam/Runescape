"""Tests for the XP tracker watcher and inactive click-loop behaviour."""
from __future__ import annotations

import time
import types

import cv2
import numpy as np
from fastapi.testclient import TestClient

from backend.app.input import ClickLoopRunner, InputManager, LoopDecision
from backend.app.windows import Bounds
from backend.app.xp_watch import detect_xp


def _frame_with_xp(include_digits: bool) -> np.ndarray:
    tpl = cv2.imread("backend/app/xp_template.png")
    canvas = np.full((600, 900, 3), (50, 85, 80), np.uint8)
    canvas[250:250 + tpl.shape[0], 300:300 + tpl.shape[1]] = tpl
    if include_digits:
        x0 = 300 + tpl.shape[1] + 20
        cv2.putText(canvas, "4", (x0, 250 + 46), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (240, 240, 240), 2, cv2.LINE_AA)
    return canvas


def test_detect_xp_panel_with_and_without_digits():
    without = detect_xp(_frame_with_xp(False))
    assert without["found"] is True and without["xp_visible"] is False and without["digits_pixels"] == 0
    with_digits = detect_xp(_frame_with_xp(True))
    assert with_digits["found"] is True and with_digits["xp_visible"] is True
    assert with_digits["digits_pixels"] >= 40
    assert with_digits["bbox"][:2] == [300, 250]


def test_detect_xp_absent_on_plain_frame():
    canvas = np.full((600, 900, 3), (50, 85, 80), np.uint8)
    result = detect_xp(canvas)
    assert result["found"] is False and result["xp_visible"] is False


def test_click_loop_becomes_inactive_on_xp_signal():
    runner = ClickLoopRunner()
    clicks = []
    runner.start(cooldown_ms=50, max_clicks=None, poll_ms=10,
                 pick_fn=lambda: LoopDecision.inactive("XP visible in XP tracker - script inactive"),
                 click_fn=lambda t: clicks.append(t) or {"sent": True})
    deadline = time.time() + 2
    while time.time() < deadline and not runner.status().inactive:
        time.sleep(0.01)
    status = runner.status()
    assert status.inactive is True
    assert "XP" in (status.inactive_reason or "")
    assert status.clicks == 0 and clicks == []
    assert status.running is True  # sleeping/inactive, not clicking
    final = runner.stop()
    assert final["running"] is False


def test_api_goblin_loop_inactive_when_xp_box_visible(monkeypatch):
    from backend.app import main as app_main

    frame = np.full((300, 400, 3), (36, 70, 84), np.uint8)
    img = cv2.imread("assets/goblin/original/goblin_0003.png")
    h, w = img.shape[:2]
    frame[150 - h // 2:150 - h // 2 + h, 200 - w // 2:200 - w // 2 + w] = img
    monkeypatch.setattr(app_main.services, "grab_client_area", lambda *_: (frame, Bounds(100, 50, 400, 300)))
    monkeypatch.setattr(app_main.services, "windows", lambda: types.SimpleNamespace(
        resolve=lambda *_: Bounds(100, 50, 400, 300), title=lambda *_: "Vision Test Window"))
    monkeypatch.setattr(app_main.services, "detect_xp", lambda image: {
        "found": True, "xp_visible": True, "score": 0.99, "digits_pixels": 120,
        "bbox": [10, 10, 290, 80], "elapsed_ms": 1.0})
    monkeypatch.setattr(app_main.services, "input", InputManager())
    monkeypatch.setattr(app_main.services, "runner", ClickLoopRunner())
    monkeypatch.setattr(app_main.services, "xp_state", {})
    client = TestClient(app_main.app, base_url="http://localhost")
    client.post("/api/input/config", json={"dry_run": False, "armed": False})
    client.post("/api/input/config", json={"armed": True})
    response = client.post("/api/input/goblin/start", json={
        "window_id": "123", "pid": 456, "min_confidence": 0.0, "cooldown_ms": 10,
        "poll_ms": 10,
    })
    assert response.status_code == 200
    deadline = time.time() + 3
    while time.time() < deadline:
        status = client.get("/api/input/goblin/status").json()["runner"]
        if status["inactive"]:
            break
        time.sleep(0.02)
    data = client.get("/api/input/goblin/status").json()
    assert data["runner"]["inactive"] is True
    assert data["runner"]["clicks"] == 0 and data["runner"]["plans"] == 0
    assert data["xp"]["xp_visible"] is True
    client.post("/api/input/stop")
