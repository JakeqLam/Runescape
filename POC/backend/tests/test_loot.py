"""Tests for bone sprite detection and Take Bones UpText gate."""
from __future__ import annotations

import cv2
import numpy as np

from backend.app.loot import TEMPLATE_PATH, detect_bones
from backend.app.ocr import read_uptext

WIDTH, HEIGHT, CANVAS = 1038, 503, 765


def _synthetic_bones_frame() -> np.ndarray:
    image = np.full((HEIGHT, WIDTH, 3), 70, np.uint8)
    image[:, CANVAS:] = (30, 30, 30)
    bone = np.load(TEMPLATE_PATH)["bone_shape"]
    patch = image[250:250 + bone.shape[0], 350:350 + bone.shape[1]]
    patch[bone > 0] = (220, 220, 220)
    return image


def test_detect_bones_synthetic_and_blank():
    frame = _synthetic_bones_frame()
    candidates = detect_bones(frame)
    assert candidates and abs(candidates[0]["center"][0] - 356) <= 2
    assert abs(candidates[0]["center"][1] - 257) <= 2
    assert detect_bones(np.full((HEIGHT, WIDTH, 3), 70, np.uint8)) == []
    assert detect_bones(None) == []


def test_take_bones_uptext_template_and_negatives():
    frame = cv2.imread("backend/tests/fixtures/uptext_take_bones.png")
    result = read_uptext(frame)
    assert result["text"] == "Take Bones"
    assert result["take_bones"] is True and result["take_item"] is True
    assert result["loot_item"] == "Bones" and result["recognized"] is True
    attack = read_uptext(cv2.imread("backend/tests/fixtures/uptext_attack.png"))
    assert attack["take_bones"] is False and attack["take_item"] is False
    blank = np.full((70, 420, 3), 70, np.uint8)
    assert read_uptext(blank)["take_item"] is False
