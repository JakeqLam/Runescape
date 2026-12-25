"""OpenCV image matching for the OSRS goblin bot.

Template library
----------------
Templates live in ``opencvbot/assets/templates`` and are named
``<label>[_<variant>].png``.  The label is the part before the first
underscore, so ``goblin_core_a.png`` belongs to the ``goblin`` label and
``coins_pile.png`` to ``coins``.

Every template of a label is searched with ``cv2.TM_CCOEFF_NORMED``.  Peaks
above the threshold are merged with non-maximum suppression (NMS) so one
physical target yields one :class:`Detection`, no matter how many templates or
scales matched it.

Loot (gold coins)
-----------------
When ``coins_*.png`` templates exist they are matched like any other label.
In addition :func:`find_gold_blobs` offers a colour-based fallback that finds
compact bright-yellow blobs (a fresh pile of coins on the ground).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

DEFAULT_TEMPLATES_DIR = Path(__file__).resolve().parent / "assets" / "templates"

Rect = tuple[int, int, int, int]

#: Default score thresholds, calibrated on real RuneLite frames.
DEFAULT_GOBLIN_THRESHOLD = 0.78
DEFAULT_COINS_THRESHOLD = 0.80

#: Bright gold coin pixels (OpenCV HSV: H 0-179, S/V 0-255).
DEFAULT_GOLD_HSV_LOWER = (17, 130, 185)
DEFAULT_GOLD_HSV_UPPER = (35, 255, 255)

_MAX_PEAKS_PER_TEMPLATE = 32


@dataclass(frozen=True)
class Detection:
    """One matched object in frame coordinates (top-left origin)."""

    label: str
    x: int
    y: int
    w: int
    h: int
    score: float
    source: str = ""

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.h / 2.0

    @property
    def center(self) -> tuple[int, int]:
        return round(self.cx), round(self.cy)

    @property
    def area(self) -> int:
        return self.w * self.h

    @property
    def bbox(self) -> Rect:
        return self.x, self.y, self.x + self.w, self.y + self.h

    def iou(self, other: Detection) -> float:
        ix1 = max(self.x, other.x)
        iy1 = max(self.y, other.y)
        ix2 = min(self.x + self.w, other.x + other.w)
        iy2 = min(self.y + self.h, other.y + other.h)
        inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
        if inter == 0:
            return 0.0
        return inter / float(self.area + other.area - inter)


def template_label(path: Path | str) -> str:
    """``goblin_core_a.png`` -> ``goblin``."""
    stem = Path(path).stem
    return stem.split("_", 1)[0]


def _clamp_region(region: Sequence[int] | None, width: int, height: int) -> Rect:
    if region is None:
        return 0, 0, width, height
    if len(region) != 4:
        raise ValueError("region must be (x1, y1, x2, y2)")
    x1, y1, x2, y2 = (int(v) for v in region)
    x1 = max(0, min(width, x1))
    y1 = max(0, min(height, y1))
    x2 = max(0, min(width, x2))
    y2 = max(0, min(height, y2))
    return x1, y1, x2, y2


def is_excluded(det: Detection, exclude: Iterable[Sequence[int]] | None) -> bool:
    """True when the detection centre falls inside any ``(x1, y1, x2, y2)`` zone."""
    if not exclude:
        return False
    cx, cy = det.center
    for zone in exclude:
        if len(zone) != 4:
            raise ValueError("exclusion zones must be (x1, y1, x2, y2)")
        x1, y1, x2, y2 = (int(v) for v in zone)
        if x1 <= cx < x2 and y1 <= cy < y2:
            return True
    return False


def nms(
    detections: Iterable[Detection],
    iou_threshold: float = 0.3,
    center_factor: float = 0.5,
) -> list[Detection]:
    """Greedy non-maximum suppression.

    Two detections are duplicates when their IoU exceeds ``iou_threshold`` or
    when their centres are closer than ``center_factor`` times the smaller
    box's shortest side (templates of different sizes covering the same NPC).
    """
    ordered = sorted(detections, key=lambda d: d.score, reverse=True)
    kept: list[Detection] = []
    for det in ordered:
        duplicate = False
        for other in kept:
            if det.label != other.label:
                continue
            if det.iou(other) > iou_threshold:
                duplicate = True
                break
            min_side = min(det.w, det.h, other.w, other.h)
            dx = det.cx - other.cx
            dy = det.cy - other.cy
            if dx * dx + dy * dy < (center_factor * min_side) ** 2:
                duplicate = True
                break
        if not duplicate:
            kept.append(det)
    return kept


class TemplateMatcher:
    """Multi-template, multi-scale OpenCV template matching per label."""

    def __init__(
        self,
        templates_dir: Path | str = DEFAULT_TEMPLATES_DIR,
        scales: Sequence[float] = (1.0,),
    ) -> None:
        self.templates_dir = Path(templates_dir)
        if not self.templates_dir.is_dir():
            raise FileNotFoundError(
                f"templates directory not found: {self.templates_dir}"
            )
        if not scales or any(float(s) <= 0 for s in scales):
            raise ValueError("scales must contain positive numbers")
        self.scales = tuple(float(s) for s in scales)
        self.templates: dict[str, list[tuple[str, np.ndarray]]] = {}
        self._scaled_cache: dict[tuple[str, float], np.ndarray] = {}
        self.reload()

    # ------------------------------------------------------------------ loading
    def reload(self) -> None:
        """(Re)read every PNG template from disk, grouped by label."""
        self.templates.clear()
        self._scaled_cache.clear()
        paths = sorted(
            p
            for p in self.templates_dir.iterdir()
            if p.is_file()
            and p.suffix.lower() == ".png"
            and not p.name.startswith(("_", "."))
        )
        for path in paths:
            image = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if image is None:
                raise ValueError(f"could not read template image: {path}")
            self.templates.setdefault(template_label(path), []).append(
                (path.name, image)
            )

    def labels(self) -> list[str]:
        return sorted(self.templates)

    def count(self, label: str | None = None) -> int:
        if label is None:
            return sum(len(items) for items in self.templates.values())
        return len(self.templates.get(label, []))

    # ------------------------------------------------------------------ matching
    def _scaled(self, name: str, template: np.ndarray, scale: float) -> np.ndarray:
        if scale == 1.0:
            return template
        key = (name, scale)
        cached = self._scaled_cache.get(key)
        if cached is None:
            h, w = template.shape[:2]
            size = (max(1, round(w * scale)), max(1, round(h * scale)))
            interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
            cached = cv2.resize(template, size, interpolation=interpolation)
            self._scaled_cache[key] = cached
        return cached

    def find(
        self,
        image: np.ndarray,
        label: str,
        threshold: float = DEFAULT_GOBLIN_THRESHOLD,
        region: Sequence[int] | None = None,
        exclude: Iterable[Sequence[int]] | None = None,
        scales: Sequence[float] | None = None,
    ) -> list[Detection]:
        """Find every instance of ``label`` scoring at least ``threshold``.

        ``region`` optionally restricts the search to ``(x1, y1, x2, y2)``
        (frame coordinates, end-exclusive).  ``exclude`` drops detections whose
        centre lies inside one of the given UI rectangles.  Returned boxes are
        in full-frame coordinates, sorted by descending score.
        """
        if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("image must be a BGR numpy array of shape (h, w, 3)")
        if label not in self.templates:
            raise KeyError(
                f"no templates for label {label!r}; available: {self.labels()}"
            )
        height, width = image.shape[:2]
        x1, y1, x2, y2 = _clamp_region(region, width, height)
        if x2 - x1 <= 0 or y2 - y1 <= 0:
            return []
        roi = image[y1:y2, x1:x2]
        use_scales = tuple(scales) if scales is not None else self.scales
        candidates: list[Detection] = []
        kernel = np.ones((5, 5), np.uint8)

        for name, template in self.templates[label]:
            for scale in use_scales:
                scaled = self._scaled(name, template, float(scale))
                th, tw = scaled.shape[:2]
                if th > roi.shape[0] or tw > roi.shape[1] or th < 2 or tw < 2:
                    continue
                result = cv2.matchTemplate(roi, scaled, cv2.TM_CCOEFF_NORMED)
                result = np.nan_to_num(result, nan=0.0, posinf=0.0, neginf=0.0)
                if float(result.max()) < threshold:
                    continue
                local_max = (result >= threshold) & (
                    result >= cv2.dilate(result, kernel)
                )
                ys, xs = np.where(local_max)
                if ys.size == 0:
                    continue
                if ys.size > _MAX_PEAKS_PER_TEMPLATE:
                    order = np.argsort(-result[ys, xs])[:_MAX_PEAKS_PER_TEMPLATE]
                    ys, xs = ys[order], xs[order]
                for py, px in zip(ys.tolist(), xs.tolist()):
                    det = Detection(
                        label=label,
                        x=x1 + int(px),
                        y=y1 + int(py),
                        w=int(tw),
                        h=int(th),
                        score=float(result[py, px]),
                        source=name,
                    )
                    if not is_excluded(det, exclude):
                        candidates.append(det)

        return nms(candidates)

    def best(
        self,
        image: np.ndarray,
        label: str,
        region: Sequence[int] | None = None,
    ) -> tuple[float, tuple[int, int], str] | None:
        """Best raw correlation for diagnostics (ignores thresholds)."""
        if label not in self.templates:
            raise KeyError(
                f"no templates for label {label!r}; available: {self.labels()}"
            )
        height, width = image.shape[:2]
        x1, y1, x2, y2 = _clamp_region(region, width, height)
        roi = image[y1:y2, x1:x2]
        best: tuple[float, tuple[int, int], str] | None = None
        for name, template in self.templates[label]:
            for scale in self.scales:
                scaled = self._scaled(name, template, scale)
                th, tw = scaled.shape[:2]
                if th > roi.shape[0] or tw > roi.shape[1]:
                    continue
                result = cv2.matchTemplate(roi, scaled, cv2.TM_CCOEFF_NORMED)
                result = np.nan_to_num(result, nan=0.0, posinf=0.0, neginf=0.0)
                _, score, _, loc = cv2.minMaxLoc(result)
                if best is None or score > best[0]:
                    loc_full = (x1 + int(loc[0]), y1 + int(loc[1]))
                    best = (float(score), loc_full, name)
        return best


def find_gold_blobs(
    image: np.ndarray,
    region: Sequence[int] | None = None,
    exclude: Iterable[Sequence[int]] | None = None,
    hsv_lower: Sequence[int] = DEFAULT_GOLD_HSV_LOWER,
    hsv_upper: Sequence[int] = DEFAULT_GOLD_HSV_UPPER,
    min_area: int = 8,
    max_area: int = 2600,
    min_fill: float = 0.35,
) -> list[Detection]:
    """Colour-based fallback for gold coin piles on the ground.

    Finds compact bright-yellow connected blobs, rejects huge regions (UI
    highlights) and thin/wispy shapes (grass, flowers), and reports each blob
    as a ``gold_color`` detection.
    """
    if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("image must be a BGR numpy array of shape (h, w, 3)")
    height, width = image.shape[:2]
    x1, y1, x2, y2 = _clamp_region(region, width, height)
    if x2 - x1 <= 0 or y2 - y1 <= 0:
        return []
    roi = image[y1:y2, x1:x2]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    lower = np.array(hsv_lower, dtype=np.uint8).reshape(1, 3)
    upper = np.array(hsv_upper, dtype=np.uint8).reshape(1, 3)
    mask = cv2.inRange(hsv, lower, upper)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
        mask, connectivity=8
    )
    detections: list[Detection] = []
    for i in range(1, n_labels):
        bx, by, bw, bh, area = (int(v) for v in stats[i])
        if not (min_area <= area <= max_area):
            continue
        if bw < 3 or bh < 2:
            continue
        aspect = bw / float(bh)
        if not (0.45 <= aspect <= 3.2):
            continue
        fill = area / float(bw * bh)
        if fill < min_fill:
            continue
        det = Detection(
            label="gold_color",
            x=x1 + bx,
            y=y1 + by,
            w=bw,
            h=bh,
            score=round(float(fill), 4),
            source="hsv",
        )
        if not is_excluded(det, exclude):
            detections.append(det)
    detections.sort(key=lambda d: d.score, reverse=True)
    return detections


class GoblinVision:
    """High-level detector: goblins via templates, loot via templates + colour."""

    def __init__(
        self,
        templates_dir: Path | str = DEFAULT_TEMPLATES_DIR,
        goblin_threshold: float = DEFAULT_GOBLIN_THRESHOLD,
        coins_threshold: float = DEFAULT_COINS_THRESHOLD,
        scales: Sequence[float] = (1.0,),
        gold_hsv_lower: Sequence[int] = DEFAULT_GOLD_HSV_LOWER,
        gold_hsv_upper: Sequence[int] = DEFAULT_GOLD_HSV_UPPER,
        gold_min_area: int = 8,
        gold_max_area: int = 2600,
        gold_min_fill: float = 0.35,
    ) -> None:
        self.matcher = TemplateMatcher(templates_dir, scales=scales)
        self.goblin_threshold = float(goblin_threshold)
        self.coins_threshold = float(coins_threshold)
        self.gold_hsv_lower = tuple(int(v) for v in gold_hsv_lower)
        self.gold_hsv_upper = tuple(int(v) for v in gold_hsv_upper)
        self.gold_min_area = int(gold_min_area)
        self.gold_max_area = int(gold_max_area)
        self.gold_min_fill = float(gold_min_fill)

    @property
    def has_goblin_templates(self) -> bool:
        return self.matcher.count("goblin") > 0

    @property
    def has_coins_templates(self) -> bool:
        return self.matcher.count("coins") > 0

    def find_goblins(
        self,
        frame: np.ndarray,
        exclude: Iterable[Sequence[int]] | None = None,
        region: Sequence[int] | None = None,
        threshold: float | None = None,
    ) -> list[Detection]:
        """All goblin template matches in ``frame`` (best score first)."""
        if not self.has_goblin_templates:
            raise FileNotFoundError(
                f"no goblin_*.png templates in {self.matcher.templates_dir}; "
                "capture templates with: python -m opencvbot.tools.capture_template"
            )
        return self.matcher.find(
            frame,
            "goblin",
            threshold=self.goblin_threshold if threshold is None else float(threshold),
            region=region,
            exclude=exclude,
        )

    def find_loot(
        self,
        frame: np.ndarray,
        exclude: Iterable[Sequence[int]] | None = None,
        region: Sequence[int] | None = None,
        allow_color_fallback: bool = False,
        threshold: float | None = None,
    ) -> list[Detection]:
        """Gold coin piles as ``coins`` (template) and/or ``gold_color`` detections.

        Template detections (``coins_*.png``) are the primary signal; the
        colour fallback is opt-in because bright yellow flowers, torches and
        golden grass can also form compact yellow blobs.
        """
        detections: list[Detection] = []
        if self.has_coins_templates:
            detections.extend(
                self.matcher.find(
                    frame,
                    "coins",
                    threshold=self.coins_threshold
                    if threshold is None
                    else float(threshold),
                    region=region,
                    exclude=exclude,
                )
            )
        if allow_color_fallback:
            blobs = find_gold_blobs(
                frame,
                region=region,
                exclude=exclude,
                hsv_lower=self.gold_hsv_lower,
                hsv_upper=self.gold_hsv_upper,
                min_area=self.gold_min_area,
                max_area=self.gold_max_area,
                min_fill=self.gold_min_fill,
            )
            for blob in blobs:
                # A colour blob that sits on a template-confirmed pile is a duplicate.
                if any(
                    det.label == "coins"
                    and det.x - 6 <= blob.center[0] <= det.x + det.w + 6
                    and det.y - 6 <= blob.center[1] <= det.y + det.h + 6
                    for det in detections
                ):
                    continue
                detections.append(blob)
        detections.sort(key=lambda d: d.score, reverse=True)
        return detections

    def find_all(
        self,
        frame: np.ndarray,
        exclude: Iterable[Sequence[int]] | None = None,
    ) -> dict[str, list[Detection]]:
        """Convenience wrapper returning goblins and loot for one frame."""
        return {
            "goblins": self.find_goblins(frame, exclude=exclude),
            "loot": self.find_loot(frame, exclude=exclude),
        }


_LABEL_COLORS: dict[str, tuple[int, int, int]] = {
    "goblin": (60, 220, 60),
    "coins": (0, 215, 255),
    "gold_color": (0, 150, 255),
}


def annotate(
    image: np.ndarray,
    detections: Iterable[Detection],
    color: tuple[int, int, int] | None = None,
    thickness: int = 2,
) -> np.ndarray:
    """Return a copy of ``image`` with detection boxes and score labels drawn."""
    out = image.copy()
    for det in detections:
        box_color = color or _LABEL_COLORS.get(det.label, (255, 255, 0))
        p1 = (int(det.x), int(det.y))
        p2 = (int(det.x + det.w - 1), int(det.y + det.h - 1))
        cv2.rectangle(out, p1, p2, box_color, thickness)
        text = f"{det.label} {det.score:.2f}"
        ty = det.y - 5 if det.y >= 14 else det.y + det.h + 13
        tx = max(0, det.x)
        cv2.putText(
            out,
            text,
            (tx, ty),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            (0, 0, 0),
            3,
            cv2.LINE_AA,
        )
        cv2.putText(
            out,
            text,
            (tx, ty),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            box_color,
            1,
            cv2.LINE_AA,
        )
    return out
