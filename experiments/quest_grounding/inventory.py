"""Layout-independent inventory panel/slot/occupancy observer.

Geometry is resolved per frame from the inventory panel's own pixel bounds and a
configured grid (columns x rows); slot boxes and semantic states are separate contracts.
The default item classifier deliberately abstains until an authoritative, licensed item
icon catalogue is supplied.
"""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Protocol

import numpy as np

from .contracts import (
    InventoryObservation,
    InventorySlotObservation,
    ProviderEvidence,
    Rect,
    clamp_confidence,
    sha256_frame,
)

PROVIDER_NAME = "inventory_panel_occupancy"
PROVIDER_VERSION = "qh002-inventory-1.0.0"
DEFAULT_BACKGROUND_BGR = (40.0, 53.0, 61.0)
BACKGROUND_DISTANCE = 12.0
FOREGROUND_DISTANCE = 25.0
EMPTY_MAX_FRACTION = 0.09
OCCUPIED_MIN_FRACTION = 0.14
DEFAULT_COLUMNS = 4
DEFAULT_ROWS = 7


class ItemClassifier(Protocol):
    def classify(self, patch: np.ndarray, slot: int) -> tuple[str | None, float]: ...


class NullItemClassifier:
    """Fail-closed identity provider: occupancy is known, item identity abstains."""

    def classify(self, patch: np.ndarray, slot: int) -> tuple[str | None, float]:
        return None, 0.0


@dataclass(frozen=True)
class DetectedPanel:
    rect: Rect
    confidence: float
    background_bgr: tuple[float, float, float]
    diagnostics: tuple[str, ...] = ()


def _longest_run(values: np.ndarray, threshold: float) -> tuple[int, int] | None:
    indices = np.where(values >= threshold)[0]
    if len(indices) == 0:
        return None
    best_start = best_end = int(indices[0])
    start = prev = int(indices[0])
    for index in indices[1:]:
        value = int(index)
        if value != prev + 1:
            if prev - start > best_end - best_start:
                best_start, best_end = start, prev
            start = value
        prev = value
    if prev - start > best_end - best_start:
        best_start, best_end = start, prev
    return best_start, best_end


def detect_inventory_panel(
    frame: np.ndarray,
    *,
    background_bgr: tuple[float, float, float] = DEFAULT_BACKGROUND_BGR,
    background_distance: float = BACKGROUND_DISTANCE,
    columns: int = DEFAULT_COLUMNS,
    rows: int = DEFAULT_ROWS,
) -> DetectedPanel | None:
    """Find the dark-brown inventory panel interior using scale-independent color runs.

    Returns ``None`` when no plausible 4x7-style panel is visible.  The method makes no
    assumption about fixed screen coordinates or UI scale; it searches the bottom-right
    half of the client frame and validates the detected rectangle's size/aspect ratio.
    """
    if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
    if columns <= 0 or rows <= 0:
        raise ValueError("columns and rows must be positive")
    height, width = frame.shape[:2]
    if height < 120 or width < 160:
        return None
    expected = np.asarray(background_bgr, dtype=np.float32)
    distance = np.sqrt(((frame.astype(np.float32) - expected) ** 2).sum(axis=2))
    mask = distance < float(background_distance)
    x0 = int(width * 0.55)
    y0 = int(height * 0.40)
    region = mask[y0:height, x0:width]
    if region.size == 0:
        return None
    row_sums = region.sum(axis=1)
    if row_sums.max() < 30:
        return None
    row_run = _longest_run(row_sums, max(25.0, float(row_sums.max()) * 0.5))
    if row_run is None:
        return None
    y1 = row_run[0] + y0
    y2 = row_run[1] + y0 + 1
    col_sums = mask[y1:y2, x0:width].sum(axis=0)
    if col_sums.max() < 30:
        return None
    col_run = _longest_run(col_sums, max(25.0, float(col_sums.max()) * 0.5))
    if col_run is None:
        return None
    x1 = col_run[0] + x0
    x2 = col_run[1] + x0 + 1
    rect = Rect(x1, y1, x2, y2)
    if rect.width < 60 or rect.height < 90:
        return None
    aspect = rect.width / max(rect.height, 1)
    # Observed 4x7 OSRS panels have interior aspect ~0.72 across 1x and 2x UI scale.
    expected_aspect = (columns / rows) * 1.27
    if not (expected_aspect * 0.65 <= aspect <= expected_aspect * 1.45):
        return None
    interior = frame[y1:y2, x1:x2].astype(np.float32)
    median = np.median(interior.reshape(-1, 3), axis=0)
    mask_fraction = float(mask[y1:y2, x1:x2].mean())
    if mask_fraction < 0.30:
        return None
    aspect_score = max(
        0.0, 1.0 - abs(aspect - expected_aspect) / (expected_aspect * 0.5)
    )
    confidence = clamp_confidence(
        0.5 * min(1.0, mask_fraction / 0.6) + 0.5 * aspect_score
    )
    diagnostics = (
        f"panel_bbox={rect.to_list()}",
        f"background_fraction={mask_fraction:.3f}",
    )
    return DetectedPanel(
        rect=rect,
        confidence=confidence,
        background_bgr=(float(median[0]), float(median[1]), float(median[2])),
        diagnostics=diagnostics,
    )


def slot_boxes_from_panel(
    panel: Rect, *, columns: int = DEFAULT_COLUMNS, rows: int = DEFAULT_ROWS
) -> list[Rect]:
    """Resolve row-major slot boxes from a detected panel rectangle."""
    boxes: list[Rect] = []
    for slot in range(columns * rows):
        row, column = divmod(slot, columns)
        x1 = round(panel.x1 + column * panel.width / columns)
        x2 = round(panel.x1 + (column + 1) * panel.width / columns)
        y1 = round(panel.y1 + row * panel.height / rows)
        y2 = round(panel.y1 + (row + 1) * panel.height / rows)
        boxes.append(Rect(int(x1), int(y1), int(x2), int(y2)))
    return boxes


class InventoryObserver:
    """Read-only inventory slot occupancy and (optional) identity observer."""

    def __init__(
        self,
        *,
        columns: int = DEFAULT_COLUMNS,
        rows: int = DEFAULT_ROWS,
        item_classifier: ItemClassifier | None = None,
        background_bgr: tuple[float, float, float] = DEFAULT_BACKGROUND_BGR,
        background_distance: float = BACKGROUND_DISTANCE,
        foreground_distance: float = FOREGROUND_DISTANCE,
        empty_max_fraction: float = EMPTY_MAX_FRACTION,
        occupied_min_fraction: float = OCCUPIED_MIN_FRACTION,
    ) -> None:
        self.columns = int(columns)
        self.rows = int(rows)
        self.item_classifier = item_classifier or NullItemClassifier()
        self.background_bgr = background_bgr
        self.background_distance = float(background_distance)
        self.foreground_distance = float(foreground_distance)
        self.empty_max_fraction = float(empty_max_fraction)
        self.occupied_min_fraction = float(occupied_min_fraction)

    def observe(
        self,
        frame: np.ndarray,
        *,
        captured_at_ms: int | None = None,
        frame_sha256: str | None = None,
    ) -> InventoryObservation:
        started = perf_counter()
        evidence = ProviderEvidence(
            provider=PROVIDER_NAME,
            provider_version=PROVIDER_VERSION,
            frame_sha256=frame_sha256 or sha256_frame(frame),
            captured_at_ms=captured_at_ms,
            metadata={
                "columns": self.columns,
                "rows": self.rows,
                "method": "panel_color_run_detect_v1",
                "item_classifier": type(self.item_classifier).__name__,
            },
        )
        panel = detect_inventory_panel(
            frame,
            background_bgr=self.background_bgr,
            background_distance=self.background_distance,
            columns=self.columns,
            rows=self.rows,
        )
        if panel is None:
            return InventoryObservation(
                available=False,
                panel_present=False,
                panel_rect=None,
                layout_profile=f"detected_{self.columns}x{self.rows}_not_visible",
                columns=self.columns,
                rows=self.rows,
                confidence=0.0,
                evidence=evidence,
                latency_ms=(perf_counter() - started) * 1000.0,
                diagnostics=("inventory_panel_not_detected",),
            )
        background = np.asarray(panel.background_bgr, dtype=np.float32)
        boxes = slot_boxes_from_panel(panel.rect, columns=self.columns, rows=self.rows)
        slots: list[InventorySlotObservation] = []
        for slot, box in enumerate(boxes):
            margin_x = max(2, round(box.width * 0.08))
            margin_y = max(2, round(box.height * 0.08))
            inner = Rect(
                box.x1 + margin_x,
                box.y1 + margin_y,
                max(box.x1 + margin_x + 1, box.x2 - margin_x),
                max(box.y1 + margin_y + 1, box.y2 - margin_y),
            )
            patch = frame[inner.y1 : inner.y2, inner.x1 : inner.x2].astype(np.float32)
            distances = np.sqrt(((patch - background) ** 2).sum(axis=2))
            foreground = distances > self.foreground_distance
            fraction = float(foreground.mean()) if foreground.size else 0.0
            p95 = float(np.percentile(distances, 95)) if distances.size else 0.0
            mean_distance = float(distances.mean()) if distances.size else 0.0
            metrics = {
                "foreground_fraction": round(fraction, 4),
                "p95_distance": round(p95, 2),
                "mean_distance": round(mean_distance, 2),
            }
            if fraction <= self.empty_max_fraction:
                state = "empty"
                identity_status = "not_applicable"
                confidence = clamp_confidence(
                    1.0 - (fraction / max(self.empty_max_fraction, 1e-6)) * 0.45
                )
                item_name = None
                quantity = 0
                flags: tuple[str, ...] = ()
            elif fraction >= self.occupied_min_fraction:
                confidence = clamp_confidence(
                    0.65 + (fraction - self.occupied_min_fraction) * 1.5
                )
                item_name, identity_confidence = self.item_classifier.classify(
                    patch, slot
                )
                if item_name and identity_confidence >= 0.6:
                    state = "occupied"
                    identity_status = "identified"
                    quantity = 1
                    flags = ()
                    confidence = clamp_confidence(min(confidence, identity_confidence))
                else:
                    state = "occupied"
                    identity_status = "unidentified"
                    quantity = 1
                    flags = ("unidentified",)
            else:
                state = "unknown"
                identity_status = "unknown"
                confidence = 0.3
                item_name = None
                quantity = 0
                flags = ("ambiguous_occupancy",)
            slots.append(
                InventorySlotObservation(
                    slot=slot,
                    bbox=box,
                    state=state,
                    identity_status=identity_status,
                    item_name=item_name,
                    quantity=quantity,
                    confidence=confidence,
                    flags=flags,
                    metrics=metrics,
                )
            )
        layout_profile = (
            f"detected_{self.columns}x{self.rows}_"
            f"{panel.rect.width}x{panel.rect.height}"
        )
        return InventoryObservation(
            available=True,
            panel_present=True,
            panel_rect=panel.rect,
            layout_profile=layout_profile,
            columns=self.columns,
            rows=self.rows,
            slots=tuple(slots),
            confidence=panel.confidence,
            evidence=evidence,
            latency_ms=(perf_counter() - started) * 1000.0,
            diagnostics=panel.diagnostics,
        )
