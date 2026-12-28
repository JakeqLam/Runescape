"""Pure, provider-independent contracts for offline quest reasoning.

The module intentionally depends only on the Python standard library. It does not import
capture, input, authentication, network, plugin or game-client code. Upstream WaspQuests
material was read for architectural analysis only; no upstream code is reproduced here.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

SCHEMA_VERSION = 1
BLOCK_STATUSES = ("known", "stale", "unknown", "contradicted")
PROVENANCE_KINDS = ("observed", "derived", "inferred", "unknown")


class ContractError(ValueError):
    """Raised when a contract, predicate or fixture violates its schema."""


def canonical_json(value: Any) -> str:
    """Stable JSON encoding used for hashes and deterministic artifacts."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_json(value: Any) -> str:
    return sha256_text(canonical_json(value))


def sha256_file(path: Any) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now_iso() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


_ITEM_SPACE = re.compile(r"[\s_\-]+")
_ITEM_PUNCT = re.compile(r"[^a-z0-9 ]+")


def canonical_item(name: str) -> str:
    """Canonical item key used in semantic state and declarative predicates."""
    if not isinstance(name, str):
        raise ContractError("item name must be a string")
    text = name.strip().lower().replace("_", " ").replace("-", " ")
    text = _ITEM_PUNCT.sub(" ", text)
    text = _ITEM_SPACE.sub(" ", text).strip()
    return text


def normalize_dialogue_text(text: str, *, ocr_map: bool = True) -> str:
    """Normalize short dialogue/option text for clean-room semantic matching.

    The optional OCR map only covers a few deterministic glyph confusions used by the
    benchmark fixtures (for example ``+`` read instead of ``t``). It is not a general
    OCR model and claims no real-game transcription accuracy.
    """
    if not isinstance(text, str):
        raise ContractError("dialogue text must be a string")
    lowered = text.strip().lower()
    if ocr_map:
        lowered = lowered.replace("+", "t")
    lowered = lowered.replace("_", " ")
    lowered = lowered.replace("'", "")
    lowered = re.sub(r"[^a-z0-9 ]+", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered).strip()
    return lowered


def tokenize_dialogue(text: str, *, ocr_map: bool = True) -> tuple[str, ...]:
    normalized = normalize_dialogue_text(text, ocr_map=ocr_map)
    return tuple(token for token in normalized.split(" ") if token)


def validate_block_status(status: str) -> str:
    if status not in BLOCK_STATUSES:
        raise ContractError(
            f"invalid block status {status!r}; expected one of {BLOCK_STATUSES}"
        )
    return status


@dataclass(frozen=True)
class EvidenceRef:
    """Content/observation reference attached to semantic facts and diagnostics."""

    observation_id: str
    source_kind: str
    source_id: str
    captured_at_ms: int | None = None
    evaluated_at_ms: int | None = None
    sequence: int | None = None
    confidence: float | None = None
    coordinate_space: str | None = None
    redacted: bool = True
    payload_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "observation_id": self.observation_id,
            "source_kind": self.source_kind,
            "source_id": self.source_id,
            "captured_at_ms": self.captured_at_ms,
            "evaluated_at_ms": self.evaluated_at_ms,
            "sequence": self.sequence,
            "confidence": self.confidence,
            "coordinate_space": self.coordinate_space,
            "redacted": self.redacted,
            "payload_sha256": self.payload_sha256,
        }


@dataclass(frozen=True)
class BlockMeta:
    """Evidence, freshness and health metadata for every semantic state block."""

    status: str = "unknown"
    confidence: float | None = None
    sources: tuple[str, ...] = ()
    observed_at_ms: int | None = None
    valid_until_ms: int | None = None
    assumptions: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        validate_block_status(self.status)
        if self.confidence is not None and not (0.0 <= self.confidence <= 1.0):
            raise ContractError("confidence must be within [0, 1]")

    @property
    def usable(self) -> bool:
        return self.status == "known"


@dataclass(frozen=True)
class SemanticFact:
    """A value wrapped with provenance, freshness and confidence metadata."""

    value: Any
    meta: BlockMeta = field(default_factory=BlockMeta)
    provenance: str = "observed"

    def __post_init__(self) -> None:
        if self.provenance not in PROVENANCE_KINDS:
            raise ContractError(f"invalid provenance {self.provenance!r}")


@dataclass(frozen=True)
class WorldState:
    meta: BlockMeta = field(default_factory=BlockMeta)
    logged_in: bool | None = None
    game_state: str | None = None

    def field_value(self, field_name: str) -> tuple[Any, BlockMeta]:
        if field_name == "logged_in":
            return self.logged_in, self.meta
        if field_name == "game_state":
            return self.game_state, self.meta
        raise ContractError(f"unsupported world field {field_name!r}")


@dataclass(frozen=True)
class InventorySlot:
    slot: int
    item: str | None = None
    quantity: int = 0
    flags: tuple[str, ...] = ()
    confidence: float | None = None

    @property
    def occupied(self) -> bool:
        return self.item is not None and self.quantity > 0


@dataclass(frozen=True)
class InventoryState:
    meta: BlockMeta = field(default_factory=BlockMeta)
    container_id: str = "inventory"
    layout_profile: str = "unknown"
    slots: tuple[InventorySlot, ...] = ()
    items: dict[str, int] = field(default_factory=dict)
    capacity: int | None = None
    complete: bool = True
    unknown_slots: tuple[int, ...] = ()

    @property
    def occupied_slots(self) -> int:
        return sum(1 for slot in self.slots if slot.occupied)

    def count(self, item: str) -> int:
        return int(self.items.get(item, 0))


@dataclass(frozen=True)
class EntityState:
    entity_id: str
    name: str
    kind: str = "npc"
    position: tuple[int, int] | None = None
    plane: int | None = None
    actions: tuple[str, ...] = ()
    confidence: float | None = None
    visible: bool = True


@dataclass(frozen=True)
class EntityCollection:
    meta: BlockMeta = field(default_factory=BlockMeta)
    entities: tuple[EntityState, ...] = ()

    def matches(
        self,
        name: str,
        *,
        kind: str | None = None,
        min_confidence: float = 0.6,
    ) -> tuple[EntityState, ...]:
        target = canonical_item(name)
        found: list[EntityState] = []
        for entity in self.entities:
            if not entity.visible:
                continue
            if entity.confidence is not None and entity.confidence < min_confidence:
                continue
            if canonical_item(entity.name) != target:
                continue
            if kind is not None and entity.kind != kind:
                continue
            found.append(entity)
        return tuple(found)


@dataclass(frozen=True)
class SpatialState:
    meta: BlockMeta = field(default_factory=BlockMeta)
    position: tuple[int, int] | None = None
    plane: int | None = None
    region: str | None = None
    reachable: tuple[tuple[int, int], ...] | None = None

    def is_reachable(self, tile: tuple[int, int]) -> bool | None:
        if self.reachable is None:
            return None
        return tile in self.reachable


@dataclass(frozen=True)
class DialogueState:
    meta: BlockMeta = field(default_factory=BlockMeta)
    active: bool = False
    speaker: str | None = None
    lines: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    seen_topics: tuple[str, ...] = ()
    confidence: float | None = None
    abstained: bool = False


@dataclass(frozen=True)
class ActionObservation:
    """Passive observation of a reported action acknowledgement.

    This never drives completion in the verified harness; it exists so diagnostics can show
    when an acknowledgement was observed without an independently verified state change.
    """

    kind: str
    target: str | None = None
    acknowledged: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StateView:
    """Immutable normalized semantic state consumed by pure predicates/objectives."""

    now_ms: int
    observation_id: str
    world: WorldState = field(default_factory=WorldState)
    inventory: InventoryState = field(default_factory=InventoryState)
    entities: EntityCollection = field(default_factory=EntityCollection)
    spatial: SpatialState = field(default_factory=SpatialState)
    dialogue: DialogueState = field(default_factory=DialogueState)
    signals: dict[str, SemanticFact] = field(default_factory=dict)
    action: ActionObservation | None = None
    evidence: tuple[EvidenceRef, ...] = ()

    def with_dialogue_seen_topics(self, seen_topics: tuple[str, ...]) -> StateView:
        merged = tuple(dict.fromkeys((*self.dialogue.seen_topics, *seen_topics)))
        dialogue = DialogueState(
            meta=self.dialogue.meta,
            active=self.dialogue.active,
            speaker=self.dialogue.speaker,
            lines=self.dialogue.lines,
            options=self.dialogue.options,
            topics=self.dialogue.topics,
            seen_topics=merged,
            confidence=self.dialogue.confidence,
            abstained=self.dialogue.abstained,
        )
        return StateView(
            now_ms=self.now_ms,
            observation_id=self.observation_id,
            world=self.world,
            inventory=self.inventory,
            entities=self.entities,
            spatial=self.spatial,
            dialogue=dialogue,
            signals=self.signals,
            action=self.action,
            evidence=self.evidence,
        )


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: str
    message: str
    observation_id: str | None = None
    evidence_ids: tuple[str, ...] = ()
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "observation_id": self.observation_id,
            "evidence_ids": list(self.evidence_ids),
            "details": self.details,
        }


def make_meta(
    status: str,
    *,
    observation_id: str,
    observed_at_ms: int | None,
    valid_until_ms: int | None,
    confidence: float | None = None,
    conflicts: tuple[str, ...] = (),
    assumptions: tuple[str, ...] = (),
) -> BlockMeta:
    return BlockMeta(
        status=status,
        confidence=confidence,
        sources=(observation_id,),
        observed_at_ms=observed_at_ms,
        valid_until_ms=valid_until_ms,
        assumptions=assumptions,
        conflicts=conflicts,
    )
