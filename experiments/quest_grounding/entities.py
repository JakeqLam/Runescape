"""Read-only entity observer wrapping the frozen archived POC v0.5 goblin detector."""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path
from time import perf_counter

import numpy as np

from .contracts import (
    EntityObservation,
    EntityObservationSet,
    ProviderEvidence,
    Rect,
    clamp_confidence,
    sha256_frame,
)

PROVIDER_NAME = "poc_frozen_goblin_v0.5"
PROVIDER_VERSION = "qh002-entity-1.0.0"
POC_ROOT = Path(__file__).resolve().parents[2] / "POC"


@lru_cache(maxsize=1)
def _detect_function():
    poc = str(POC_ROOT)
    if poc not in sys.path:
        sys.path.insert(0, poc)
    from backend.app.recognition import detect  # type: ignore

    return detect


def raw_score_to_confidence(raw_score: float) -> float:
    """Fixed monotonic map from detector raw score to [0, 1] for QH contracts.

    This is an uncalibrated relative confidence only; the raw provider score is kept
    alongside it and the mapping is frozen rather than tuned on held-out labels.
    """
    score = max(0.0, float(raw_score))
    return clamp_confidence(score / (score + 10.0))


class FrozenGoblinEntityObserver:
    """Detect goblins only; other NPC/object classes remain explicitly uncovered."""

    def __init__(self, *, detection_floor: float = 0.0) -> None:
        self.detection_floor = float(detection_floor)

    def observe(
        self,
        frame: np.ndarray,
        *,
        captured_at_ms: int | None = None,
        frame_sha256: str | None = None,
    ) -> EntityObservationSet:
        started = perf_counter()
        if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
        detect = _detect_function()
        result = detect(frame, min_confidence=self.detection_floor)
        entities: list[EntityObservation] = []
        for index, detection in enumerate(result.get("detections", [])):
            bbox = Rect.from_list(detection["bbox"])
            raw_score = float(detection.get("confidence", 0.0))
            entities.append(
                EntityObservation(
                    entity_id=f"npc:goblin:{index}",
                    name="goblin",
                    kind="npc",
                    bbox=bbox,
                    confidence=raw_score_to_confidence(raw_score),
                    provider_score=raw_score,
                    source=PROVIDER_NAME,
                    extra={
                        "asset_id": detection.get("asset_id"),
                        "similarity": detection.get("similarity"),
                    },
                )
            )
        evidence = ProviderEvidence(
            provider=PROVIDER_NAME,
            provider_version=PROVIDER_VERSION,
            frame_sha256=frame_sha256 or sha256_frame(frame),
            captured_at_ms=captured_at_ms,
            metadata={
                "detection_floor": self.detection_floor,
                "provider_timings_ms": result.get("timings", {}),
                "coverage_note": "goblin only; no Cook/cow/object class coverage",
            },
        )
        return EntityObservationSet(
            available=True,
            coverage=("goblin",),
            entities=tuple(entities),
            confidence=0.0,  # partial class coverage, not a complete scene inventory
            evidence=evidence,
            latency_ms=(perf_counter() - started) * 1000.0,
            diagnostics=(
                "partial_entity_class_coverage",
                "uncalibrated_confidence_mapping",
            ),
        )
