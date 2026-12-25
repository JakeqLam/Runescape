"""Tests for reading the XP tracker's top-panel 'Gained: N' total."""
from __future__ import annotations

import numpy as np

from backend.app.xp_tracker import TEMPLATE_PATH, _templates, read_xp_gained

WIDTH, HEIGHT, CANVAS = 1038, 503, 765


def _frame_with_digits(text: str, x: int = 855, y: int = 17) -> np.ndarray:
    image = np.full((HEIGHT, WIDTH, 3), 75, np.uint8)
    image[:, CANVAS:] = (30, 30, 30)
    labels, templates = _templates()
    lookup = {label: template for label, template in zip(labels, templates)}
    cursor = x
    for char in text:
        if char == ",":
            image[y + 6:y + 8, cursor:cursor + 1] = (200, 200, 200)
            cursor += 3
            continue
        template = lookup[char]
        cols = np.where(template.any(axis=0))[0]
        trimmed = template[:, :int(cols.max()) + 1]
        patch = image[y:y + trimmed.shape[0], cursor:cursor + trimmed.shape[1]]
        patch[trimmed > 0] = (230, 230, 230)
        cursor += trimmed.shape[1] + 2
    return image


def test_read_xp_gained_digits_0_to_9():
    labels, templates = _templates()
    assert labels == list("0123456789")
    assert templates.shape == (10, 8, 6)
    data = np.load(TEMPLATE_PATH)
    assert len(data["templates"]) == 10
    for text in ("3870", "9047", "1", "1234567890"):
        result = read_xp_gained(_frame_with_digits(text))
        assert result["found"] is True, text
        assert result["value"] == int(text)
        assert result["text"] == text
        assert result["digits"] == len(text)


def test_read_xp_gained_ignores_commas_and_uses_canvas_override():
    image = _frame_with_digits("1,234")
    result = read_xp_gained(image, canvas_width=CANVAS)
    assert result["found"] is True and result["value"] == 1234
    assert result["elapsed_ms"] >= 0


def test_read_xp_gained_absent_on_plain_frame():
    image = np.full((HEIGHT, WIDTH, 3), 75, np.uint8)
    image[:, CANVAS:] = (30, 30, 30)
    result = read_xp_gained(image)
    assert result["found"] is False and result["value"] is None
    assert read_xp_gained(None)["found"] is False
