"""Vision detection of Target Lens overlay boxes (the box with a + inside).

Target Lens draws enemy target boxes in cyan (orange when the NPC is targeting
the player) with a small crosshair (+) at the box centre.  The combat bot can
locate targets directly from the captured viewport instead of moving the mouse
around to probe scenery: find coloured hollow rectangles with a crosshair in
the middle and click the crosshair centre.

Only visual data from the captured frame is used here.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import cv2
import numpy as np

from opencvbot.candidates import in_zones


@dataclass(frozen=True)
class LensBox:
    """One detected Target Lens enemy box in client-frame coordinates."""

    x: int
    y: int
    width: int
    height: int
    center_x: int  # the + inside the box
    center_y: int
    color: str  # "cyan" (enemy) or "orange" (enemy targeting you)

    @property
    def area(self) -> int:
        return self.width * self.height


def _enemy_masks(frame: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    # Target Lens enemy colours: cyan RGB(0,235,255), orange RGB(255,120,60)
    # with alpha ~200 blended over the scene.  Hue stays stable; saturation and
    # value are generous to survive any background.
    cyan = cv2.inRange(hsv, (78, 75, 115), (103, 255, 255))
    orange = cv2.inRange(hsv, (2, 95, 150), (17, 255, 255))
    return cyan, orange


def _perimeter_coverage(mask: np.ndarray, x: int, y: int, w: int, h: int) -> float:
    if w < 4 or h < 4:
        return 0.0
    # Sample a 2-pixel band around each edge (overlay strokes are ~1.4 px and
    # may be anti-aliased).
    frame_h, frame_w = mask.shape[:2]
    top = mask[y : min(frame_h, y + 2), x : x + w]
    bottom = mask[max(0, y + h - 2) : y + h, x : x + w]
    left = mask[y : y + h, x : min(frame_w, x + 2)]
    right = mask[y : y + h, max(0, x + w - 2) : x + w]
    filled = (
        np.count_nonzero(top)
        + np.count_nonzero(bottom)
        + np.count_nonzero(left)
        + np.count_nonzero(right)
    )
    total = 2 * (w + h) * 2
    return float(filled) / float(max(1, total))


def _has_crosshair(mask: np.ndarray, cx: int, cy: int) -> bool:
    frame_h, frame_w = mask.shape[:2]
    x0, x1 = max(0, cx - 5), min(frame_w, cx + 6)
    y0, y1 = max(0, cy - 5), min(frame_h, cy + 6)
    if x1 <= x0 or y1 <= y0:
        return False
    patch = mask[y0:y1, x0:x1]
    if int(np.count_nonzero(patch)) < 6:
        return False
    # The box centre from contour rounding can differ from the drawn + centre
    # by a pixel; accept any row/column in the 11x11 patch forming both arms.
    row_best = int(np.max(np.count_nonzero(patch, axis=1)))
    col_best = int(np.max(np.count_nonzero(patch, axis=0)))
    return row_best >= 4 and col_best >= 4 and row_best + col_best >= 10


def _detect_in_mask(
    mask: np.ndarray,
    color: str,
    exclude: Iterable[Sequence[int]] | None,
) -> list[LensBox]:
    contours, _hierarchy = cv2.findContours(
        mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )
    boxes: list[LensBox] = []
    height, width = mask.shape[:2]
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w < 10 or h < 10 or w > 220 or h > 220:
            continue
        if w * h < 150:
            continue
        aspect = w / float(max(1, h))
        if aspect < 0.15 or aspect > 6.0:
            continue
        # The contour of the thin rectangle outline must look like a frame,
        # not a filled blob or random scenery.
        if _perimeter_coverage(mask, x, y, w, h) < 0.42:
            continue
        cx = round(x + w / 2.0)
        cy = round(y + h / 2.0)
        if not (0 <= cx < width and 0 <= cy < height):
            continue
        if not _has_crosshair(mask, cx, cy):
            continue
        if in_zones(cx, cy, exclude):
            continue
        # Filter more solid shapes: the box interior should be mostly empty.
        inner = mask[y + 3 : max(y + 4, y + h - 3), x + 3 : max(x + 4, x + w - 3)]
        if inner.size:
            inner_fill = float(np.count_nonzero(inner)) / float(inner.size)
            if inner_fill > 0.45:
                continue
        boxes.append(
            LensBox(
                x=x,
                y=y,
                width=w,
                height=h,
                center_x=cx,
                center_y=cy,
                color=color,
            )
        )
    return boxes


def detect_enemy_boxes(
    frame: np.ndarray,
    *,
    exclude: Iterable[Sequence[int]] | None = None,
    max_boxes: int = 48,
) -> list[LensBox]:
    """Find Target Lens enemy boxes (cyan/orange boxes with a + inside)."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    cyan_mask, orange_mask = _enemy_masks(frame)
    boxes = _detect_in_mask(cyan_mask, "cyan", exclude)
    boxes.extend(_detect_in_mask(orange_mask, "orange", exclude))
    # Deduplicate contours describing the same box (inner/outer border).
    boxes.sort(key=lambda box: box.area, reverse=True)
    kept: list[LensBox] = []
    for box in boxes:
        if any(
            math.hypot(box.center_x - other.center_x, box.center_y - other.center_y)
            < 6.0
            for other in kept
        ):
            continue
        kept.append(box)
        if len(kept) >= max_boxes:
            break
    return kept
