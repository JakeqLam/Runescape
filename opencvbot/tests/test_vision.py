"""Tests for opencvbot.vision (template matching, NMS, loot blobs, annotation)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from opencvbot.vision import (
    DEFAULT_TEMPLATES_DIR,
    Detection,
    GoblinVision,
    TemplateMatcher,
    annotate,
    find_gold_blobs,
    nms,
    template_label,
)

FIXTURE_DIR = Path(__file__).parent / "fixtures"
PLAYER_AREA_FIXTURE = FIXTURE_DIR / "g060_player_area.jpg"


# --------------------------------------------------------------------------- helpers
def _noise(width: int, height: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(20, 235, (height, width, 3), dtype=np.uint8)


def _background(width: int = 640, height: int = 480, seed: int = 123) -> np.ndarray:
    rng = np.random.default_rng(seed)
    small = rng.integers(
        45, 115, (max(1, height // 16), max(1, width // 16), 3), dtype=np.uint8
    )
    return cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)


def _write_templates(directory: Path, items: dict[str, np.ndarray]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name, image in items.items():
        assert cv2.imwrite(str(directory / name), image)
    return directory


def _green_background(width: int = 480, height: int = 320) -> np.ndarray:
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[:] = (60, 120, 60)  # dark green (BGR)
    return image


# --------------------------------------------------------------------------- tests
def test_template_label_uses_prefix_before_first_underscore() -> None:
    assert template_label("goblin_core_a.png") == "goblin"
    assert template_label(Path("coins_pile.png")) == "coins"
    assert template_label("goblin.png") == "goblin"


def test_matcher_finds_each_pasted_instance_once(tmp_path: Path) -> None:
    pattern_a = _noise(24, 30, seed=1)
    pattern_b = _noise(26, 28, seed=2)
    templates = _write_templates(
        tmp_path / "templates", {"thing_a.png": pattern_a, "thing_b.png": pattern_b}
    )
    image = _background()
    placements = [(50, 60, pattern_a), (300, 200, pattern_a), (450, 80, pattern_b)]
    for x, y, pattern in placements:
        h, w = pattern.shape[:2]
        image[y : y + h, x : x + w] = pattern

    matcher = TemplateMatcher(templates)
    assert matcher.labels() == ["thing"]
    assert matcher.count("thing") == 2

    detections = matcher.find(image, "thing", threshold=0.85)
    assert len(detections) == 3
    for (exp_x, exp_y, pattern), det in zip(
        placements, sorted(detections, key=lambda d: (d.x, d.y))
    ):
        assert abs(det.x - exp_x) <= 1
        assert abs(det.y - exp_y) <= 1
        assert (det.w, det.h) == (pattern.shape[1], pattern.shape[0])
        assert det.score > 0.99
        assert det.label == "thing"
    # sorted by score descending and one detection per pasted target (NMS)
    assert [d.score for d in detections] == sorted(
        (d.score for d in detections), reverse=True
    )
    assert len({(d.x, d.y) for d in detections}) == 3


def test_matcher_returns_nothing_for_background_only_or_impossible_threshold(
    tmp_path: Path,
) -> None:
    pattern = _noise(24, 30, seed=3)
    templates = _write_templates(tmp_path / "templates", {"thing_a.png": pattern})
    matcher = TemplateMatcher(templates)

    assert matcher.find(_background(), "thing", threshold=0.85) == []

    image = _background()
    image[100:130, 100:124] = pattern
    assert matcher.find(image, "thing", threshold=1.0001) == []


def test_matcher_unknown_label_lists_available_labels(tmp_path: Path) -> None:
    templates = _write_templates(
        tmp_path / "templates", {"goblin_x.png": _noise(10, 10, 4)}
    )
    matcher = TemplateMatcher(templates)
    with pytest.raises(KeyError, match="goblin"):
        matcher.find(_background(), "coins")
    with pytest.raises(KeyError):
        matcher.best(_background(), "coins")


def test_matcher_region_and_exclude(tmp_path: Path) -> None:
    pattern = _noise(24, 30, seed=5)
    templates = _write_templates(tmp_path / "templates", {"thing_a.png": pattern})
    matcher = TemplateMatcher(templates)
    image = _background()
    image[60:90, 50:74] = pattern
    image[200:230, 300:324] = pattern

    assert len(matcher.find(image, "thing", threshold=0.85)) == 2

    inside = matcher.find(image, "thing", threshold=0.85, region=(250, 150, 400, 300))
    assert len(inside) == 1
    assert (inside[0].x, inside[0].y) == (300, 200)
    assert matcher.find(image, "thing", threshold=0.85, region=(0, 0, 40, 40)) == []

    # exclusion around the second target only
    without_second = matcher.find(
        image, "thing", threshold=0.85, exclude=[(280, 180, 350, 260)]
    )
    assert [(d.x, d.y) for d in without_second] == [(50, 60)]
    # exclusion not covering any centre leaves both
    assert (
        len(
            matcher.find(image, "thing", threshold=0.85, exclude=[(500, 400, 600, 470)])
        )
        == 2
    )
    # region plus exclusion
    assert (
        matcher.find(
            image,
            "thing",
            threshold=0.85,
            region=(250, 150, 400, 300),
            exclude=[(280, 180, 350, 260)],
        )
        == []
    )


def test_matcher_multi_scale(tmp_path: Path) -> None:
    pattern = _noise(30, 34, seed=6)
    scaled = cv2.resize(pattern, (24, 27), interpolation=cv2.INTER_AREA)
    templates = _write_templates(tmp_path / "templates", {"thing_a.png": pattern})
    matcher = TemplateMatcher(templates, scales=(1.0, 0.8))
    image = _background()
    image[100:134, 100:130] = pattern
    image[100:127, 350:374] = scaled

    detections = matcher.find(image, "thing", threshold=0.8)
    assert len(detections) == 2
    xs = sorted(d.x for d in detections)
    assert abs(xs[0] - 100) <= 2
    assert abs(xs[1] - 350) <= 2
    assert all(d.score > 0.95 for d in detections)


def test_matcher_ignores_templates_larger_than_region(tmp_path: Path) -> None:
    pattern = _noise(40, 40, seed=7)
    templates = _write_templates(tmp_path / "templates", {"thing_a.png": pattern})
    matcher = TemplateMatcher(templates)
    image = _background(30, 30)  # smaller than the 40x40 template
    assert matcher.find(image, "thing", threshold=0.5) == []
    assert matcher.best(image, "thing") is None


def test_matcher_rejects_bad_inputs(tmp_path: Path) -> None:
    templates = _write_templates(
        tmp_path / "templates", {"thing_a.png": _noise(10, 10, 8)}
    )
    matcher = TemplateMatcher(templates)
    with pytest.raises(ValueError):
        matcher.find(np.zeros((10, 10), dtype=np.uint8), "thing")
    with pytest.raises(ValueError):
        TemplateMatcher(templates, scales=(1.0, 0.0))
    with pytest.raises(FileNotFoundError):
        TemplateMatcher(tmp_path / "does_not_exist")


def test_nms_suppresses_near_duplicates_but_keeps_distinct_boxes() -> None:
    a = Detection("goblin", 100, 100, 30, 40, 0.91, "a")
    b = Detection("goblin", 102, 101, 31, 41, 0.88, "b")  # overlaps a heavily
    c = Detection("goblin", 300, 100, 30, 40, 0.80, "c")
    other = Detection("coins", 101, 101, 30, 40, 0.99, "coins")  # different label
    kept = nms([a, b, c, other])
    assert a in kept and c in kept and other in kept
    assert b not in kept
    assert len(kept) == 3
    assert kept[0] is other  # highest score first


def test_find_gold_blobs_detects_compact_gold_and_rejects_noise() -> None:
    image = _green_background()
    # A pile of coins: bright yellow/gold ellipse with dark outline-ish shading.
    cv2.ellipse(image, (200, 150), (9, 6), 0, 0, 360, (40, 200, 250), -1)
    # Distractors: bright white blob (low saturation), large gold rectangle
    # (too big), thin gold line and grass-coloured specks (too dark).
    cv2.circle(image, (80, 80), 9, (245, 245, 245), -1)
    cv2.rectangle(image, (320, 40), (400, 100), (40, 200, 250), -1)
    cv2.line(image, (20, 250), (90, 250), (40, 200, 250), 2)
    for x in range(380, 460, 9):
        cv2.line(image, (x, 230), (x + 3, 248), (50, 140, 130), 2)

    blobs = find_gold_blobs(image)
    assert len(blobs) == 1
    blob = blobs[0]
    assert blob.label == "gold_color"
    assert blob.source == "hsv"
    assert 185 <= blob.center[0] <= 215 and 138 <= blob.center[1] <= 162
    assert 0.35 <= blob.score <= 1.0

    assert find_gold_blobs(image, region=(0, 0, 150, 120)) == []
    assert find_gold_blobs(image, exclude=[(180, 130, 230, 175)]) == []
    assert find_gold_blobs(_green_background()) == []


def test_annotate_returns_modified_copy() -> None:
    image = _background(200, 150)
    det = Detection("goblin", 20, 30, 40, 50, 0.93, "goblin_x.png")
    annotated = annotate(image, [det])
    assert annotated.shape == image.shape
    assert annotated is not image
    assert not np.array_equal(annotated, image)
    # Original must be untouched.
    assert np.array_equal(image, _background(200, 150))
    # Annotating zero detections is an exact copy.
    assert np.array_equal(annotate(image, []), image)


def test_goblin_vision_finds_real_goblins_in_captured_frame() -> None:
    assert PLAYER_AREA_FIXTURE.is_file(), "test fixture missing"
    frame = cv2.imread(str(PLAYER_AREA_FIXTURE), cv2.IMREAD_COLOR)
    assert frame is not None and frame.shape == (330, 420, 3)

    vision = GoblinVision(templates_dir=DEFAULT_TEMPLATES_DIR)
    assert vision.has_goblin_templates
    goblins = vision.find_goblins(frame)
    assert len(goblins) >= 4
    assert all(d.label == "goblin" and d.score >= 0.78 for d in goblins)
    # The upper-body core "goblin_core_b" was captured at fixture coordinates (191, 30).
    assert any(
        abs(d.center[0] - 208) <= 20 and abs(d.center[1] - 46) <= 20 for d in goblins
    )

    # Everything can be excluded by a frame-sized exclusion zone.
    assert vision.find_goblins(frame, exclude=[(0, 0, 420, 330)]) == []

    result = vision.find_all(frame)
    assert set(result) == {"goblins", "loot"}
    assert len(result["goblins"]) == len(goblins)
    assert all(d.label in ("coins", "gold_color") for d in result["loot"])


def test_find_loot_color_fallback_is_opt_in() -> None:
    vision = GoblinVision(templates_dir=DEFAULT_TEMPLATES_DIR)
    image = _green_background(300, 200)
    cv2.ellipse(image, (150, 100), (9, 6), 0, 0, 360, (40, 200, 250), -1)
    assert vision.find_loot(image) == []
    loot = vision.find_loot(image, allow_color_fallback=True)
    assert len(loot) == 1
    assert loot[0].label == "gold_color"


def test_goblin_vision_without_goblin_templates_raises(tmp_path: Path) -> None:
    (tmp_path / "templates").mkdir()
    vision = GoblinVision(templates_dir=tmp_path / "templates")
    assert not vision.has_goblin_templates
    with pytest.raises(FileNotFoundError):
        vision.find_goblins(_background(100, 100))
