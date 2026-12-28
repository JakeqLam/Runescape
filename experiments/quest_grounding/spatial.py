"""Read-only minimap/layout spatial observer.

Minimap dots and UI layout can be observed from pixels, but world tile/plane/region
cannot be asserted without a recorded world-state provider (for example a RuneLite
snapshot/feed).  The observer therefore leaves world semantics ``None`` and QH-001
spatial state fails closed to ``unknown``.
"""

from __future__ import annotations

from time import perf_counter

import numpy as np

from opencvbot.layout import minimap_geometry, resolve_layout
from opencvbot.minimap import detect_item_dots, detect_npc_dots

from .contracts import (
    ProviderEvidence,
    SpatialObservation,
    clamp_confidence,
    sha256_frame,
)

PROVIDER_NAME = "opencvbot_minimap_layout"
PROVIDER_VERSION = "qh002-spatial-1.0.0"


def _dot_dict(dot) -> dict:
    return {
        "x": int(dot.x),
        "y": int(dot.y),
        "dx": int(dot.dx),
        "dy": int(dot.dy),
        "area": int(dot.area),
        "distance": round(float(dot.distance), 3),
        "bearing_deg": round(float(dot.bearing_deg), 3),
    }


class SpatialObserver:
    """Observe minimap geometry and NPC/item dots; world position stays unclaimed."""

    def observe(
        self,
        frame: np.ndarray,
        *,
        layout: str = "auto",
        captured_at_ms: int | None = None,
        frame_sha256: str | None = None,
    ) -> SpatialObservation:
        started = perf_counter()
        if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("frame must be a BGR numpy array of shape (h, w, 3)")
        height, width = frame.shape[:2]
        resolved = resolve_layout(width, height, layout)
        try:
            geometry = minimap_geometry(width, height, resolved.name)
            npc_dots = tuple(
                _dot_dict(dot) for dot in detect_npc_dots(frame, resolved.name)
            )
            item_dots = tuple(
                _dot_dict(dot) for dot in detect_item_dots(frame, resolved.name)
            )
            minimap_present = True
        except Exception:  # noqa: BLE001 - invalid geometry falls back to no minimap claim
            geometry = None
            npc_dots = ()
            item_dots = ()
            minimap_present = False
        evidence = ProviderEvidence(
            provider=PROVIDER_NAME,
            provider_version=PROVIDER_VERSION,
            frame_sha256=frame_sha256 or sha256_frame(frame),
            captured_at_ms=captured_at_ms,
            metadata={
                "layout": resolved.name,
                "minimap_geometry": list(geometry) if geometry else None,
                "world_state_source": "unavailable",
            },
        )
        diagnostics = (
            "world_position_plane_region_not_observed_from_pixels",
            "minimap_dot_ground_truth_not_annotated",
        )
        return SpatialObservation(
            available=bool(minimap_present),
            minimap_present=bool(minimap_present),
            layout_name=resolved.name,
            minimap_geometry=geometry,
            npc_dots=npc_dots,
            item_dots=item_dots,
            world_position=None,
            plane=None,
            region=None,
            reachable=None,
            confidence=clamp_confidence(0.5 if minimap_present else 0.0),
            evidence=evidence,
            latency_ms=(perf_counter() - started) * 1000.0,
            diagnostics=diagnostics,
        )
