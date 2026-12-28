"""Provider-independent grounded observation contracts for QH-002.

These contracts sit between read-only pixel providers (inventory, dialogue, entities,
spatial) and the QH-001 semantic observation schema.  Geometry is supplied as resolved
``Rect`` values, never baked into reasoning contracts; every observation record carries
frame/provider provenance, confidence and diagnostics.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from experiments.quest_harness.contracts import canonical_json

CONTRACT_SCHEMA_VERSION = 1
INVENTORY_SLOT_STATES = ("empty", "occupied", "unknown")
IDENTITY_STATUSES = ("not_applicable", "unidentified", "identified", "unknown")


def clamp_confidence(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def sha256_payload(payload: Any) -> str:
    """Canonical JSON payload hash compatible with QH-001 observations."""
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def sha256_frame(frame: Any) -> str:
    """Stable hash of a decoded BGR numpy frame without serializing pixels to disk."""
    digest = hashlib.sha256()
    try:
        digest.update(memoryview(frame.tobytes()))
    except AttributeError:
        digest.update(repr(frame).encode("utf-8"))
    return digest.hexdigest()


def rect_iou(left: Rect, right: Rect) -> float:
    x0 = max(left.x1, right.x1)
    y0 = max(left.y1, right.y1)
    x1 = min(left.x2, right.x2)
    y1 = min(left.y2, right.y2)
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    union = left.area + right.area - inter
    return inter / (union + 1e-9)


@dataclass(frozen=True)
class Rect:
    x1: int
    y1: int
    x2: int
    y2: int

    def __post_init__(self) -> None:
        if self.x2 < self.x1 or self.y2 < self.y1:
            raise ValueError("rect coordinates must be ordered")

    @property
    def width(self) -> int:
        return self.x2 - self.x1

    @property
    def height(self) -> int:
        return self.y2 - self.y1

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)

    @property
    def center(self) -> tuple[int, int]:
        return ((self.x1 + self.x2) // 2, (self.y1 + self.y2) // 2)

    def to_list(self) -> list[int]:
        return [self.x1, self.y1, self.x2, self.y2]

    def to_dict(self) -> dict[str, int]:
        return {"x1": self.x1, "y1": self.y1, "x2": self.x2, "y2": self.y2}

    @classmethod
    def from_list(cls, values: Any) -> Rect:
        if not isinstance(values, (list, tuple)) or len(values) != 4:
            raise ValueError("rect must be [x1, y1, x2, y2]")
        return cls(*(int(v) for v in values))


@dataclass(frozen=True)
class ProviderEvidence:
    provider: str
    provider_version: str
    frame_sha256: str
    coordinate_space: str = "client_px"
    captured_at_ms: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "provider_version": self.provider_version,
            "frame_sha256": self.frame_sha256,
            "coordinate_space": self.coordinate_space,
            "captured_at_ms": self.captured_at_ms,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class WorldObservation:
    """Pixel-only login/world screen classification (fail-closed on unknown)."""

    available: bool
    logged_in: bool | None
    game_state: str | None
    visual_state: str = "unknown"
    confidence: float = 0.0
    evidence: ProviderEvidence | None = None
    latency_ms: float = 0.0
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "confidence", clamp_confidence(self.confidence))

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "logged_in": self.logged_in,
            "game_state": self.game_state,
            "visual_state": self.visual_state,
            "confidence": round(self.confidence, 6),
            "evidence": self.evidence.to_dict() if self.evidence else None,
            "latency_ms": round(self.latency_ms, 3),
            "diagnostics": list(self.diagnostics),
        }

    def to_semantic_payload(self) -> dict[str, Any] | None:
        if not self.available or self.logged_in is None:
            return None
        return {
            "logged_in": bool(self.logged_in),
            "game_state": self.game_state or self.visual_state,
        }


@dataclass(frozen=True)
class InventorySlotObservation:
    slot: int
    bbox: Rect
    state: str
    identity_status: str
    item_name: str | None = None
    quantity: int | None = None
    confidence: float = 0.0
    flags: tuple[str, ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.state not in INVENTORY_SLOT_STATES:
            raise ValueError(f"invalid inventory slot state {self.state!r}")
        if self.identity_status not in IDENTITY_STATUSES:
            raise ValueError(f"invalid identity status {self.identity_status!r}")
        object.__setattr__(self, "confidence", clamp_confidence(self.confidence))

    @property
    def occupied(self) -> bool | None:
        if self.state == "occupied":
            return True
        if self.state == "empty":
            return False
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "slot": self.slot,
            "bbox": self.bbox.to_list(),
            "state": self.state,
            "identity_status": self.identity_status,
            "item_name": self.item_name,
            "quantity": self.quantity,
            "confidence": round(self.confidence, 6),
            "flags": list(self.flags),
            "metrics": self.metrics,
        }

    def to_semantic_slot(self) -> dict[str, Any]:
        """Convert to QH-001 raw inventory slot payload.

        Occupied-but-unidentified or ambiguous slots use an item string that canonicalizes
        to empty, which QH-001 maps to ``unknown_slots`` (fail-closed incomplete state)
        instead of inventing an item identity.
        """
        if self.state == "empty":
            item: str | None = None
            quantity = 0
        elif (
            self.state == "occupied"
            and self.identity_status == "identified"
            and self.item_name
        ):
            item = self.item_name
            quantity = int(self.quantity or 1)
        else:
            item = "___"
            quantity = 1
        return {
            "slot": self.slot,
            "item": item,
            "quantity": quantity,
            "confidence": round(self.confidence, 6),
            "flags": list(self.flags),
        }


@dataclass(frozen=True)
class InventoryObservation:
    available: bool
    panel_present: bool
    panel_rect: Rect | None
    layout_profile: str
    columns: int
    rows: int
    slots: tuple[InventorySlotObservation, ...] = ()
    confidence: float = 0.0
    evidence: ProviderEvidence | None = None
    latency_ms: float = 0.0
    diagnostics: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "panel_present": self.panel_present,
            "panel_rect": self.panel_rect.to_dict() if self.panel_rect else None,
            "layout_profile": self.layout_profile,
            "columns": self.columns,
            "rows": self.rows,
            "slots": [slot.to_dict() for slot in self.slots],
            "confidence": round(self.confidence, 6),
            "evidence": self.evidence.to_dict() if self.evidence else None,
            "latency_ms": round(self.latency_ms, 3),
            "diagnostics": list(self.diagnostics),
        }

    def to_semantic_payload(self) -> dict[str, Any] | None:
        if not (self.available and self.panel_present and self.slots):
            return None
        return {
            "container_id": "inventory",
            "layout_profile": self.layout_profile,
            "capacity": len(self.slots),
            "slots": [slot.to_semantic_slot() for slot in self.slots],
        }


@dataclass(frozen=True)
class DialogueObservation:
    available: bool
    panel_present: bool
    is_dialogue_modal: bool | None
    text_available: bool
    recognized_messages: tuple[str, ...] = ()
    matched_templates: tuple[str, ...] = ()
    lines: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    speaker: str | None = None
    abstained: bool = True
    abstention_reason: str | None = None
    confidence: float = 0.0
    panel_rect: Rect | None = None
    evidence: ProviderEvidence | None = None
    latency_ms: float = 0.0
    diagnostics: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "panel_present": self.panel_present,
            "panel_rect": self.panel_rect.to_dict() if self.panel_rect else None,
            "is_dialogue_modal": self.is_dialogue_modal,
            "text_available": self.text_available,
            "recognized_messages": list(self.recognized_messages),
            "matched_templates": list(self.matched_templates),
            "lines": list(self.lines),
            "options": list(self.options),
            "speaker": self.speaker,
            "abstained": self.abstained,
            "abstention_reason": self.abstention_reason,
            "confidence": round(self.confidence, 6),
            "evidence": self.evidence.to_dict() if self.evidence else None,
            "latency_ms": round(self.latency_ms, 3),
            "diagnostics": list(self.diagnostics),
        }

    def to_semantic_payload(self) -> dict[str, Any] | None:
        if not self.available or self.abstained:
            return None
        return {
            "active": bool(
                self.is_dialogue_modal
                if self.is_dialogue_modal is not None
                else self.lines
            ),
            "speaker": self.speaker,
            "lines": list(self.lines),
            "options": list(self.options),
            "confidence": round(self.confidence, 6),
        }


@dataclass(frozen=True)
class EntityObservation:
    entity_id: str
    name: str
    kind: str
    bbox: Rect | None
    confidence: float
    provider_score: float | None = None
    source: str = "pixel_provider"
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "confidence", clamp_confidence(self.confidence))

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_id": self.entity_id,
            "name": self.name,
            "kind": self.kind,
            "bbox": self.bbox.to_list() if self.bbox else None,
            "confidence": round(self.confidence, 6),
            "provider_score": self.provider_score,
            "source": self.source,
            "extra": self.extra,
        }

    def to_semantic_entity(self, *, index: int) -> dict[str, Any]:
        return {
            "id": self.entity_id or f"{self.kind}:{self.name}:{index}",
            "name": self.name,
            "kind": self.kind,
            "position": None,
            "plane": None,
            "confidence": round(self.confidence, 6),
            "actions": [],
            "visible": True,
        }


@dataclass(frozen=True)
class EntityObservationSet:
    available: bool
    coverage: tuple[str, ...]
    entities: tuple[EntityObservation, ...] = ()
    confidence: float = 0.0
    evidence: ProviderEvidence | None = None
    latency_ms: float = 0.0
    diagnostics: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "coverage": list(self.coverage),
            "entities": [entity.to_dict() for entity in self.entities],
            "confidence": round(self.confidence, 6),
            "evidence": self.evidence.to_dict() if self.evidence else None,
            "latency_ms": round(self.latency_ms, 3),
            "diagnostics": list(self.diagnostics),
        }

    def to_semantic_payload(
        self, *, complete_inventory_of_entities: bool = False
    ) -> list[dict[str, Any]] | None:
        """Return QH-001 entity list only when provider coverage is complete for the frame.

        A goblin-only detector must not assert absence of Cook/cows/objects; omitting the
        entity block leaves QH-001 entity state ``unknown`` (fail-closed).
        """
        if not (self.available and complete_inventory_of_entities):
            return None
        return [
            entity.to_semantic_entity(index=index)
            for index, entity in enumerate(self.entities)
        ]


@dataclass(frozen=True)
class SpatialObservation:
    available: bool
    minimap_present: bool
    layout_name: str
    minimap_geometry: tuple[int, int, int] | None
    npc_dots: tuple[dict[str, Any], ...] = ()
    item_dots: tuple[dict[str, Any], ...] = ()
    world_position: tuple[int, int] | None = None
    plane: int | None = None
    region: str | None = None
    reachable: tuple[tuple[int, int], ...] | None = None
    confidence: float = 0.0
    evidence: ProviderEvidence | None = None
    latency_ms: float = 0.0
    diagnostics: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "minimap_present": self.minimap_present,
            "layout_name": self.layout_name,
            "minimap_geometry": list(self.minimap_geometry)
            if self.minimap_geometry
            else None,
            "npc_dots": list(self.npc_dots),
            "item_dots": list(self.item_dots),
            "world_position": list(self.world_position)
            if self.world_position
            else None,
            "plane": self.plane,
            "region": self.region,
            "reachable": [list(tile) for tile in self.reachable]
            if self.reachable
            else None,
            "confidence": round(self.confidence, 6),
            "evidence": self.evidence.to_dict() if self.evidence else None,
            "latency_ms": round(self.latency_ms, 3),
            "diagnostics": list(self.diagnostics),
        }

    def to_semantic_payload(self) -> dict[str, Any] | None:
        if not self.available:
            return None
        if self.world_position is None or self.plane is None or not self.region:
            return None
        return {
            "position": [int(self.world_position[0]), int(self.world_position[1])],
            "plane": int(self.plane),
            "region": self.region,
            "reachable": (
                [[int(x), int(y)] for x, y in self.reachable]
                if self.reachable is not None
                else None
            ),
        }


def observation_envelope(
    *,
    observation_id: str,
    sequence: int,
    source_id: str,
    provider_version: str,
    payload: dict[str, Any],
    captured_at_ms: int,
    evaluated_at_ms: int,
    freshness_ttl_ms: int = 5000,
    source_kind: str = "recorded_pixel_frame",
    redacted: bool = True,
) -> dict[str, Any]:
    if evaluated_at_ms < captured_at_ms:
        raise ValueError("evaluated_at_ms must not precede captured_at_ms")
    return {
        "observation_id": observation_id,
        "sequence": int(sequence),
        "source_kind": source_kind,
        "source_id": source_id,
        "provider_version": provider_version,
        "payload_kind": "snapshot",
        "captured_at_ms": int(captured_at_ms),
        "evaluated_at_ms": int(evaluated_at_ms),
        "freshness_ttl_ms": int(freshness_ttl_ms),
        "redacted": bool(redacted),
        "payload_sha256": sha256_payload(payload),
        "payload": payload,
    }


def json_dumps(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)
