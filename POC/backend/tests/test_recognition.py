"""Offline regression tests for the recognition engine and UpText OCR."""
from __future__ import annotations

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import main as app_main
from backend.app.ocr import read_uptext
from backend.app.recognition import (
    GOOD_IDS,
    _preprocess,
    detect,
    hud_mask,
    patch_features,
    peaks_nms,
)
from backend.app.windows import Bounds


def _terrain_frame(width: int = 900, height: int = 600) -> np.ndarray:
    rng = np.random.default_rng(0)
    base = np.full((height, width, 3), (36, 70, 84), np.int16)
    noisy = (base + rng.integers(-4, 5, base.shape)).clip(0, 255).astype(np.uint8)
    return noisy


def test_reference_assets_loaded_once():
    assert len(GOOD_IDS) == 13
    assert "goblin_0011" not in GOOD_IDS and "goblin_0014" not in GOOD_IDS


def test_feature_vector_is_deterministic():
    frame = _terrain_frame(128, 128)
    img = cv2.imread("assets/goblin/original/goblin_0005.png")
    frame[32:32 + img.shape[0], 32:32 + img.shape[1]] = img
    patch = frame[32:32 + 64, 32:32 + 64]
    a = patch_features(patch)
    b = patch_features(patch.copy())
    assert a.shape == b.shape == (2357,)
    assert np.allclose(a, b)


@pytest.mark.parametrize("aid", ["goblin_0003", "goblin_0005", "goblin_0010"])
def test_synthetic_pasted_goblin_is_detected(aid):
    frame = _terrain_frame()
    img = cv2.imread(f"assets/goblin/original/{aid}.png")
    h, w = img.shape[:2]
    x0, y0 = 450 - w // 2, 300 - h // 2
    frame[y0:y0 + h, x0:x0 + w] = img
    result = detect(frame)
    assert len(result["detections"]) == 1
    det = result["detections"][0]
    cx = (det["bbox"][0] + det["bbox"][2]) / 2
    cy = (det["bbox"][1] + det["bbox"][3]) / 2
    assert abs(cx - 450) <= 20 and abs(cy - 300) <= 20
    assert det["asset_id"].startswith("goblin_")
    assert 0.0 <= det["similarity"] <= 1.0
    assert det["confidence"] > 0
    assert result["timings"]["total_ms"] > 0


def test_blank_terrain_has_no_detections():
    frame = _terrain_frame()
    assert detect(frame)["detections"] == []


def test_hud_mask_excludes_sidebar_and_keeps_viewport():
    mask = hud_mask((1369, 2560, 3))
    assert not mask[600, 2400]
    assert not mask[80, 2100]
    assert not mask[900, 2200]
    assert mask[675, 2170]
    assert not mask[1200, 300]
    assert mask[400, 900]


def test_peaks_nms_respects_allowed_mask():
    dens = np.zeros((120, 120), np.float32)
    dens[30, 30] = 1.0
    dens[80, 80] = 0.8
    allowed = np.ones((120, 120), bool)
    allowed[30, 30] = False
    peaks = peaks_nms(dens, k=10, min_dist=10, allowed=allowed)
    assert peaks == [(80, 80, pytest.approx(0.8))]


def test_preprocess_shapes():
    frame = _terrain_frame(320, 200)
    hsv, like, tex, dens = _preprocess(frame)
    assert hsv.shape == (200, 320, 3)
    assert like.shape == (200, 320)
    assert tex.shape == (200, 320)
    assert dens.shape == (200, 320)


def test_read_uptext_blank_frame():
    result = read_uptext(_terrain_frame(640, 360))
    assert result["text"] == ""
    assert result["recognized"] is False
    assert result["crop"].startswith("data:image/png;base64,")
    assert result["elapsed_ms"] >= 0


def test_capture_endpoint_with_recognition(monkeypatch):
    frame = _terrain_frame()
    img = cv2.imread("assets/goblin/original/goblin_0003.png")
    h, w = img.shape[:2]
    frame[300 - h // 2:300 - h // 2 + h, 450 - w // 2:450 - w // 2 + w] = img
    monkeypatch.setattr(app_main.services, "grab_client_area", lambda *_: (frame, Bounds(100, 50, frame.shape[1], frame.shape[0])))
    monkeypatch.setattr(app_main.services, "cursor_position", lambda: (105, 55))
    client = TestClient(app_main.app, base_url="http://localhost")
    response = client.post("/api/capture", json={"window_id": "123", "pid": 456, "recognize": True})
    assert response.status_code == 200
    payload = response.json()
    assert payload["detection_count"] >= 1
    assert payload["detections"][0]["asset_id"].startswith("goblin_")
    assert payload["cursor"]["x"] == 5 and payload["cursor"]["y"] == 5 and payload["cursor"]["inside"] is True
    assert payload["ocr"]["crop"].startswith("data:image/png;base64,")
    assert payload["recognition_ms"] > 0 and payload["capture_ms"] >= 0


def test_capture_endpoint_without_recognition_unchanged(monkeypatch):
    frame = _terrain_frame(320, 200)
    monkeypatch.setattr(app_main.services, "grab_client_area", lambda *_: (frame, Bounds(0, 0, 320, 200)))
    client = TestClient(app_main.app, base_url="http://localhost")
    response = client.post("/api/capture", json={"window_id": "123", "pid": 456})
    assert response.status_code == 200
    payload = response.json()
    assert "detections" not in payload and "recognition_ms" not in payload
    assert payload["width"] == 320 and payload["height"] == 200
