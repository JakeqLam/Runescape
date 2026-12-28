"""Adapter from QH-002 grounded pixel observations to QH-001 observation payloads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contracts import (
    DialogueObservation,
    EntityObservationSet,
    InventoryObservation,
    ProviderEvidence,
    SpatialObservation,
    WorldObservation,
    observation_envelope,
)


@dataclass(frozen=True)
class GroundedFrameObservation:
    inventory: InventoryObservation | None = None
    dialogue: DialogueObservation | None = None
    entities: EntityObservationSet | None = None
    spatial: SpatialObservation | None = None
    world: WorldObservation | None = None


def _merge_evidence(frame: GroundedFrameObservation) -> dict[str, Any]:
    providers: dict[str, Any] = {}
    for name, observation in (
        ("inventory", frame.inventory),
        ("dialogue", frame.dialogue),
        ("entities", frame.entities),
        ("spatial", frame.spatial),
        ("world", frame.world),
    ):
        evidence: ProviderEvidence | None = getattr(observation, "evidence", None)
        if evidence is not None:
            providers[name] = evidence.to_dict()
    return providers


def build_qh_observation(
    frame: GroundedFrameObservation,
    *,
    observation_id: str,
    sequence: int,
    source_id: str,
    provider_version: str = "qh002-grounding-1.0.0",
    captured_at_ms: int,
    evaluated_at_ms: int | None = None,
    freshness_ttl_ms: int = 5000,
    include_entities_complete: bool = False,
    world: dict[str, Any] | None = None,
    confidence: float = 0.85,
    source_kind: str = "recorded_pixel_frame",
) -> dict[str, Any]:
    """Build a QH-001 observation envelope from pixel-derived observations.

    Semantic blocks are included only when a provider substantiates them.  Partial or
    abstained blocks are omitted so QH-001 marks those blocks ``unknown`` rather than
    turning absence of detection into a negative fact.
    """
    payload: dict[str, Any] = {"confidence": float(confidence)}
    world_payload = (
        world
        if world is not None
        else (frame.world.to_semantic_payload() if frame.world is not None else None)
    )
    if world_payload is not None:
        payload["world"] = world_payload
    if frame.inventory is not None:
        inventory_payload = frame.inventory.to_semantic_payload()
        if inventory_payload is not None:
            payload["inventory"] = inventory_payload
    if frame.dialogue is not None:
        dialogue_payload = frame.dialogue.to_semantic_payload()
        if dialogue_payload is not None:
            payload["dialogue"] = dialogue_payload
    if frame.entities is not None and include_entities_complete:
        entities_payload = frame.entities.to_semantic_payload(
            complete_inventory_of_entities=True
        )
        if entities_payload is not None:
            payload["entities"] = entities_payload
    if frame.spatial is not None:
        spatial_payload = frame.spatial.to_semantic_payload()
        if spatial_payload is not None:
            payload["spatial"] = spatial_payload
    providers = _merge_evidence(frame)
    if providers:
        payload["grounding"] = {"providers": providers}
    evaluated = captured_at_ms if evaluated_at_ms is None else evaluated_at_ms
    return observation_envelope(
        observation_id=observation_id,
        sequence=sequence,
        source_id=source_id,
        provider_version=provider_version,
        payload=payload,
        captured_at_ms=captured_at_ms,
        evaluated_at_ms=evaluated,
        freshness_ttl_ms=freshness_ttl_ms,
        source_kind=source_kind,
    )


def interpret_grounded_observation(
    observation: dict[str, Any],
    *,
    objective=None,
):
    """Run the QH-001 fail-closed interpreter over a grounded observation."""
    from experiments.quest_harness.interpreter import (
        VERIFIED_POLICY,
        interpret_observation,
    )

    topics = objective.dialogue_topics if objective is not None else {}
    return interpret_observation(observation, topics, policy=VERIFIED_POLICY)
