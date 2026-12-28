"""QH-002 grounded observation contracts and read-only pixel observers."""

from __future__ import annotations

from .adapter import build_qh_observation
from .contracts import (
    DialogueObservation,
    EntityObservation,
    EntityObservationSet,
    InventoryObservation,
    InventorySlotObservation,
    ProviderEvidence,
    Rect,
    SpatialObservation,
    WorldObservation,
    clamp_confidence,
    sha256_frame,
    sha256_payload,
)
from .dialogue import DialogueObserver
from .entities import FrozenGoblinEntityObserver
from .inventory import InventoryObserver, detect_inventory_panel
from .spatial import SpatialObserver
from .world import WorldObserver

__all__ = [
    "DialogueObservation",
    "DialogueObserver",
    "EntityObservation",
    "EntityObservationSet",
    "FrozenGoblinEntityObserver",
    "InventoryObservation",
    "InventoryObserver",
    "InventorySlotObservation",
    "ProviderEvidence",
    "Rect",
    "SpatialObservation",
    "SpatialObserver",
    "WorldObservation",
    "WorldObserver",
    "build_qh_observation",
    "clamp_confidence",
    "detect_inventory_panel",
    "sha256_frame",
    "sha256_payload",
]
