"""Read-only pixel-font OCR for the OSRS chatbox / dialogue panel.

This module is a clean-room template recogniser built from manually transcribed
real chatbox screenshots.  It deliberately covers only the chatbox pixel font:
the larger serif Tutorial Island dialogue font and stretched UI scales are not
claimed as supported.  Callers must treat abstention/low-confidence results as
unknown rather than negative evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any

import cv2
import numpy as np

DEFAULT_ATLAS_PATH = (
    Path(__file__).resolve().parent / "assets" / "chat_ocr" / "font_atlas_v1.npz"
)
CANVAS_SIZE = 20
CANVAS_OFFSET = 3
MAX_SHIFT = 2
LINE_BASELINE_OFFSET = 9
SPACE_GAP_MIN = 4


@dataclass(frozen=True)
class OcrLine:
    text: str
    baseline_y: int
    bbox: tuple[int, int, int, int]
    confidence: float
    glyph_distances: tuple[int, ...]
    unknown_count: int
    glyph_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "baseline_y": self.baseline_y,
            "bbox": list(self.bbox),
            "confidence": round(self.confidence, 6),
            "glyph_distances": list(self.glyph_distances),
            "unknown_count": self.unknown_count,
            "glyph_count": self.glyph_count,
        }


@dataclass(frozen=True)
class OcrResult:
    lines: tuple[OcrLine, ...]
    text: str
    confidence: float
    abstained: bool
    diagnostics: tuple[str, ...]
    latency_ms: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "lines": [line.to_dict() for line in self.lines],
            "text": self.text,
            "confidence": round(self.confidence, 6),
            "abstained": self.abstained,
            "diagnostics": list(self.diagnostics),
            "latency_ms": round(self.latency_ms, 3),
        }


def pad_glyph(mask: np.ndarray, offset: int = CANVAS_OFFSET) -> np.ndarray:
    canvas = np.zeros((CANVAS_SIZE, CANVAS_SIZE), dtype=np.uint8)
    height, width = mask.shape[:2]
    max_h = CANVAS_SIZE - offset
    max_w = CANVAS_SIZE - offset
    if height > max_h or width > max_w:
        mask = mask[:max_h, :max_w]
        height, width = mask.shape[:2]
    canvas[offset : offset + height, offset : offset + width] = mask
    return canvas


def _parchment_mask(frame: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    return (
        (hsv[..., 0] >= 10)
        & (hsv[..., 0] <= 40)
        & (hsv[..., 1] >= 15)
        & (hsv[..., 1] <= 150)
        & (hsv[..., 2] >= 105)
    )


def detect_panel_rect(
    frame: np.ndarray, *, crop_mode: bool = False
) -> tuple[int, int, int, int] | None:
    """Locate the parchment chatbox/dialogue panel (x1, y1, x2, y2)."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    height, width = frame.shape[:2]
    if height < 80 or width < 120:
        return None
    mask = _parchment_mask(frame)
    search_width = width if crop_mode else int(width * 0.75)
    search_top = 0 if crop_mode else int(height * 0.35)
    if search_width <= 0 or search_top >= height:
        return None
    search = mask[search_top:, :search_width]

    def longest_run(values: np.ndarray, threshold: float) -> tuple[int, int] | None:
        best: tuple[int, int] | None = None
        start: int | None = None
        previous = -1
        for index, value in enumerate(values):
            if value >= threshold:
                if start is None:
                    start = index
                previous = index
            elif start is not None:
                if best is None or previous - start > best[1] - best[0]:
                    best = (start, previous)
                start = None
        if start is not None and (best is None or previous - start > best[1] - best[0]):
            best = (start, previous)
        return best

    row_run = longest_run(search.sum(axis=1), max(12, int(search_width * 0.15)))
    if row_run is None:
        return None
    y1, y2 = row_run
    if y2 - y1 + 1 < max(30, int(height * 0.06)):
        return None
    column_run = longest_run(
        search[y1 : y2 + 1].sum(axis=0),
        max(8, int((y2 - y1 + 1) * 0.15)),
    )
    if column_run is None:
        return None
    x1, x2 = column_run
    if x2 - x1 + 1 < max(100, int(width * 0.25)):
        return None
    return (int(x1), int(y1 + search_top), int(x2 + 1), int(y2 + 1 + search_top))


def _peak_rows(histogram: dict[int, int]) -> list[int]:
    if not histogram:
        return []
    max_count = max(histogram.values())
    min_count = max(2, int(max_count * 0.10))
    candidates = [
        y
        for y, count in histogram.items()
        if count >= min_count
        and all(
            count >= histogram.get(y + delta, 0) for delta in range(-4, 5) if delta != 0
        )
    ]
    selected: list[int] = []
    for y in sorted(candidates, key=lambda row: -histogram[row]):
        if all(abs(y - existing) >= 8 for existing in selected):
            selected.append(y)
    return sorted(selected)


def _line_crop(
    frame: np.ndarray,
    panel_rect: tuple[int, int, int, int],
    baseline: int,
    *,
    dark_threshold: int = 100,
) -> tuple[np.ndarray, int, int, int, int]:
    px1, py1, px2, _py2 = panel_rect
    x1 = max(0, px1 + 2)
    x2 = min(frame.shape[1], px2 - 2)
    y1 = max(py1 + 1, baseline - LINE_BASELINE_OFFSET)
    y2 = min(frame.shape[0], baseline + 1)
    crop = frame[y1:y2, x1:x2]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    return (gray < dark_threshold).astype(np.uint8), x1, y1, x2, y2


def extract_line_glyphs(
    frame: np.ndarray,
    panel_rect: tuple[int, int, int, int],
    *,
    dark_threshold: int = 100,
) -> list[dict[str, Any]]:
    """Detect text lines and column-segment glyph masks inside a panel."""
    px1, py1, px2, py2 = panel_rect
    x1 = max(0, px1 + 2)
    x2 = min(frame.shape[1], px2 - 2)
    region_y1 = max(0, py1 + 1)
    region_y2 = min(frame.shape[0], py2 - 1)
    if x2 - x1 < 20 or region_y2 - region_y1 < 8:
        return []
    gray = cv2.cvtColor(frame[region_y1:region_y2, x1:x2], cv2.COLOR_BGR2GRAY)
    mask = (gray < dark_threshold).astype(np.uint8)
    count, _labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    bottoms: dict[int, int] = {}
    max_border_width = max(40, int((x2 - x1) * 0.75))
    for component in range(1, count):
        x, y, width, height, area = stats[component]
        if area < 1 or width > max_border_width:
            continue
        bottom = int(y + height - 1 + region_y1)
        bottoms[bottom] = bottoms.get(bottom, 0) + 1
    baselines = [baseline for baseline in _peak_rows(bottoms) if baseline <= py2 - 4]
    lines: list[dict[str, Any]] = []
    for baseline in baselines:
        line_mask, lx1, ly1, _lx2, _ly2 = _line_crop(
            frame, panel_rect, baseline, dark_threshold=dark_threshold
        )
        if line_mask.size == 0:
            continue
        columns = line_mask.sum(axis=0)
        segments: list[tuple[int, int]] = []
        start: int | None = None
        previous = -1
        for x, value in enumerate(columns):
            if value > 0:
                if start is None:
                    start = x
                previous = x
            elif start is not None:
                segments.append((start, previous))
                start = None
        if start is not None:
            segments.append((start, previous))
        if not segments:
            continue
        glyphs: list[np.ndarray] = []
        pieces: list[str] = []
        previous_end: int | None = None
        glyph_boxes: list[tuple[int, int, int, int]] = []
        for start_x, end_x in segments:
            patch = line_mask[:, start_x : end_x + 1]
            ys, _xs = np.where(patch)
            if len(ys) == 0 or int(ys.max()) < 1:
                # Single-row panel-border noise at the crop top.
                continue
            if previous_end is not None and start_x - previous_end - 1 >= SPACE_GAP_MIN:
                pieces.append(" ")
            top, bottom = int(ys.min()), int(ys.max())
            tight = patch[top : bottom + 1, :].astype(np.uint8)
            glyphs.append(tight)
            pieces.append("?")
            glyph_boxes.append(
                (
                    lx1 + int(start_x),
                    ly1 + top,
                    lx1 + int(end_x) + 1,
                    ly1 + bottom + 1,
                )
            )
            previous_end = end_x
        if not glyphs:
            continue
        lines.append(
            {
                "baseline_y": int(baseline),
                "bbox": (
                    lx1 + int(min(box[0] for box in glyph_boxes)) - lx1,
                    int(min(box[1] for box in glyph_boxes)),
                    int(max(box[2] for box in glyph_boxes)),
                    int(max(box[3] for box in glyph_boxes)),
                ),
                "glyphs": glyphs,
                "pieces": pieces,
                "pattern": "".join(pieces),
                "glyph_boxes": glyph_boxes,
            }
        )
    return lines


def _shifted_variants(mask: np.ndarray) -> np.ndarray:
    base = pad_glyph(mask)
    variants = []
    for dy in range(-MAX_SHIFT, MAX_SHIFT + 1):
        for dx in range(-MAX_SHIFT, MAX_SHIFT + 1):
            shifted = np.zeros_like(base)
            src_y0 = max(0, -dy)
            src_x0 = max(0, -dx)
            dst_y0 = max(0, dy)
            dst_x0 = max(0, dx)
            height = CANVAS_SIZE - abs(dy)
            width = CANVAS_SIZE - abs(dx)
            shifted[dst_y0 : dst_y0 + height, dst_x0 : dst_x0 + width] = base[
                src_y0 : src_y0 + height, src_x0 : src_x0 + width
            ]
            variants.append(shifted.reshape(-1))
    return np.stack(variants, axis=0)


class ChatOcr:
    """Nearest-template OCR over the bundled real-chatbox glyph atlas."""

    def __init__(
        self,
        atlas_path: Path | str | None = None,
        *,
        max_glyph_distance: int = 10,
        min_line_confidence: float = 0.72,
        max_mean_distance: float = 4.0,
    ) -> None:
        self.atlas_path = Path(atlas_path) if atlas_path else DEFAULT_ATLAS_PATH
        self.max_glyph_distance = int(max_glyph_distance)
        self.min_line_confidence = float(min_line_confidence)
        self.max_mean_distance = float(max_mean_distance)
        self._templates: np.ndarray | None = None
        self._chars: list[str] = []
        self._load_error: str | None = None
        self._load()

    def _load(self) -> None:
        if not self.atlas_path.is_file():
            self._load_error = f"atlas_missing:{self.atlas_path}"
            return
        try:
            data = np.load(self.atlas_path, allow_pickle=False)
            masks = data["masks"].astype(np.uint8)
            chars = [str(value) for value in data["chars"].tolist()]
            if masks.ndim != 3 or masks.shape[1:] != (CANVAS_SIZE, CANVAS_SIZE):
                raise ValueError("unexpected atlas mask shape")
            if len(chars) != masks.shape[0]:
                raise ValueError("atlas chars/masks length mismatch")
            self._templates = masks.reshape(masks.shape[0], -1)
            self._chars = chars
        except Exception as exc:  # noqa: BLE001 - optional OCR must abstain
            self._load_error = f"atlas_load_failed:{type(exc).__name__}:{exc}"
            self._templates = None

    @property
    def available(self) -> bool:
        return self._templates is not None and bool(self._chars)

    @property
    def status(self) -> str:
        if self.available:
            return "available_real_chatbox_atlas"
        return self._load_error or "unavailable"

    def classify_glyph(self, mask: np.ndarray) -> tuple[str, int, float]:
        if not self.available:
            return "?", 999, 0.0
        assert self._templates is not None
        variants = _shifted_variants(mask)
        best_distance = 999
        best_char = "?"
        best_template_area = int(mask.sum())
        for variant in variants:
            differences = np.count_nonzero(
                self._templates != variant.reshape(1, -1), axis=1
            )
            index = int(np.argmin(differences))
            distance = int(differences[index])
            if distance < best_distance:
                best_distance = distance
                best_char = self._chars[index]
                best_template_area = int(self._templates[index].sum())
        union_area = max(1.0, (int(mask.sum()) + best_template_area) / 2.0)
        confidence = max(0.0, 1.0 - best_distance / union_area)
        return best_char, best_distance, confidence

    def recognize_frame(
        self,
        frame: np.ndarray,
        *,
        crop_mode: bool = False,
        panel_rect: tuple[int, int, int, int] | None = None,
        dark_threshold: int = 100,
    ) -> OcrResult:
        started = perf_counter()
        if not self.available:
            return OcrResult(
                lines=(),
                text="",
                confidence=0.0,
                abstained=True,
                diagnostics=(self.status,),
                latency_ms=(perf_counter() - started) * 1000.0,
            )
        rect = panel_rect or detect_panel_rect(frame, crop_mode=crop_mode)
        if rect is None:
            return OcrResult(
                lines=(),
                text="",
                confidence=0.0,
                abstained=True,
                diagnostics=("chatbox_panel_not_detected",),
                latency_ms=(perf_counter() - started) * 1000.0,
            )
        extracted = extract_line_glyphs(frame, rect, dark_threshold=dark_threshold)
        if not extracted:
            return OcrResult(
                lines=(),
                text="",
                confidence=0.0,
                abstained=True,
                diagnostics=("no_text_lines_detected",),
                latency_ms=(perf_counter() - started) * 1000.0,
            )
        output_lines: list[OcrLine] = []
        diagnostics: list[str] = []
        for line in extracted:
            pieces: list[str] = []
            glyph_distances: list[int] = []
            glyph_confidences: list[float] = []
            unknown = 0
            glyph_index = 0
            for piece in line["pieces"]:
                if piece == " ":
                    pieces.append(" ")
                    continue
                glyph = line["glyphs"][glyph_index]
                glyph_index += 1
                char, distance, confidence = self.classify_glyph(glyph)
                if distance > self.max_glyph_distance or char == "?":
                    unknown += 1
                    confidence = 0.0
                pieces.append(char)
                glyph_distances.append(distance)
                glyph_confidences.append(confidence)
            text = "".join(pieces).strip()
            confidence = (
                sum(glyph_confidences) / len(glyph_confidences)
                if glyph_confidences
                else 0.0
            )
            if unknown:
                confidence *= max(0.0, 1.0 - unknown / max(1, len(glyph_distances)))
            bbox = tuple(int(value) for value in line["bbox"])
            output_lines.append(
                OcrLine(
                    text=text,
                    baseline_y=int(line["baseline_y"]),
                    bbox=(bbox[0], bbox[1], bbox[2], bbox[3]),
                    confidence=float(confidence),
                    glyph_distances=tuple(glyph_distances),
                    unknown_count=unknown,
                    glyph_count=len(glyph_distances),
                )
            )
        if not output_lines:
            return OcrResult(
                lines=(),
                text="",
                confidence=0.0,
                abstained=True,
                diagnostics=("no_text_lines_decoded",),
                latency_ms=(perf_counter() - started) * 1000.0,
            )
        total_unknown = sum(line.unknown_count for line in output_lines)
        total_glyphs = sum(line.glyph_count for line in output_lines)
        aggregate_confidence = sum(line.confidence for line in output_lines) / len(
            output_lines
        )
        mean_distance = (
            sum(sum(line.glyph_distances) for line in output_lines) / total_glyphs
            if total_glyphs
            else 999.0
        )
        abstained = bool(
            aggregate_confidence < self.min_line_confidence
            or (total_glyphs and total_unknown / total_glyphs > 0.25)
            or mean_distance > self.max_mean_distance
        )
        diagnostics.append(f"lines={len(output_lines)}")
        diagnostics.append(f"unknown_glyphs={total_unknown}/{total_glyphs}")
        diagnostics.append(f"mean_glyph_distance={mean_distance:.3f}")
        if abstained:
            diagnostics.append("low_confidence_or_unknown_glyphs")
        return OcrResult(
            lines=tuple(output_lines),
            text="\n".join(line.text for line in output_lines if line.text),
            confidence=float(aggregate_confidence),
            abstained=abstained,
            diagnostics=tuple(diagnostics),
            latency_ms=(perf_counter() - started) * 1000.0,
        )
