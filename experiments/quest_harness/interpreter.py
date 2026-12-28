"""Observation validation and normalization into StateView semantic state.

Two policies are provided:
- ``VERIFIED_POLICY``: fail-closed validation of freshness, payload integrity, conflicts,
  confidence thresholds and dialogue comprehension abstention.
- ``RAW_POLICY``: deliberately naive policy used only as a documented negative baseline to
  measure what happens when observations are trusted without those guards.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contracts import (
    ActionObservation,
    BlockMeta,
    ContractError,
    DialogueState,
    EntityCollection,
    EntityState,
    EvidenceRef,
    InventorySlot,
    InventoryState,
    SemanticFact,
    SpatialState,
    StateView,
    WorldState,
    canonical_item,
    make_meta,
    sha256_json,
)
from .dialogue import DialogueTopicSpec, interpret_dialogue


@dataclass(frozen=True)
class InterpretationPolicy:
    name: str
    validate_freshness: bool = True
    validate_integrity: bool = True
    detect_conflicts: bool = True
    normalize_items: bool = True
    dialogue_fuzzy: bool = True
    dialogue_ocr_map: bool = True
    dialogue_abstain_blocks: bool = True


VERIFIED_POLICY = InterpretationPolicy(name="verified_fail_closed")
RAW_POLICY = InterpretationPolicy(
    name="raw_unvalidated",
    validate_freshness=False,
    validate_integrity=False,
    detect_conflicts=False,
    normalize_items=False,
    dialogue_fuzzy=False,
    dialogue_ocr_map=False,
    dialogue_abstain_blocks=False,
)


@dataclass(frozen=True)
class InterpretationResult:
    state: StateView
    diagnostics: tuple[Any, ...] = ()
    abstained: bool = False


def _meta(
    status: str,
    observation_id: str,
    observed_at_ms: int,
    valid_until_ms: int,
    *,
    confidence: float | None = None,
    conflicts: tuple[str, ...] = (),
) -> BlockMeta:
    return make_meta(
        status,
        observation_id=observation_id,
        observed_at_ms=observed_at_ms,
        valid_until_ms=valid_until_ms,
        confidence=confidence,
        conflicts=conflicts,
    )


def _diagnostic(
    code: str,
    message: str,
    observation_id: str,
    *,
    severity: str = "error",
    details: dict | None = None,
):
    from .contracts import Diagnostic

    return Diagnostic(
        code=code,
        severity=severity,
        message=message,
        observation_id=observation_id,
        evidence_ids=(observation_id,),
        details=details or {},
    )


def _parse_world(payload: dict[str, Any]) -> tuple[bool | None, str | None, list[str]]:
    raw = payload.get("world")
    if not isinstance(raw, dict):
        raise ContractError("world payload missing or not an object")
    logged_in = raw.get("logged_in")
    game_state = raw.get("game_state")
    errors: list[str] = []
    if logged_in is not None and not isinstance(logged_in, bool):
        errors.append("logged_in must be boolean or null")
        logged_in = None
    if game_state is not None and not isinstance(game_state, str):
        errors.append("game_state must be string or null")
        game_state = None
    return logged_in, game_state, errors


def _parse_inventory(
    payload: dict[str, Any],
    *,
    policy: InterpretationPolicy,
    confidence: float,
) -> tuple[
    dict[str, Any] | None, dict[str, Any], list[tuple[str, str, dict[str, Any]]]
]:
    raw = payload.get("inventory")
    if not isinstance(raw, dict):
        return (
            None,
            {},
            [("inventory_malformed", "inventory payload missing or not an object", {})],
        )
    slots_raw = raw.get("slots")
    if not isinstance(slots_raw, list):
        return None, {}, [("inventory_malformed", "inventory slots must be a list", {})]
    container_id = raw.get("container_id", "inventory")
    layout_profile = raw.get("layout_profile", "unknown")
    capacity = raw.get("capacity")
    if capacity is not None and (
        isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 0
    ):
        capacity = None
    conflicts: list[str] = []
    seen_slots: set[int] = set()
    slots: list[InventorySlot] = []
    items: dict[str, int] = {}
    unknown_slots: list[int] = []
    for index, entry in enumerate(slots_raw):
        if not isinstance(entry, dict):
            return (
                None,
                {},
                [("inventory_malformed", f"slot entry {index} is not an object", {})],
            )
        slot_index = entry.get("slot")
        if (
            isinstance(slot_index, bool)
            or not isinstance(slot_index, int)
            or slot_index < 0
        ):
            return (
                None,
                {},
                [
                    (
                        "inventory_malformed",
                        f"slot entry {index} has invalid slot index",
                        {},
                    )
                ],
            )
        if slot_index in seen_slots and policy.detect_conflicts:
            conflicts.append(f"duplicate slot {slot_index}")
        seen_slots.add(slot_index)
        raw_item = entry.get("item")
        if raw_item is None or (isinstance(raw_item, str) and not raw_item.strip()):
            slots.append(InventorySlot(slot=slot_index, item=None, quantity=0))
            continue
        if not isinstance(raw_item, str):
            return (
                None,
                {},
                [
                    (
                        "inventory_malformed",
                        f"slot {slot_index} item must be a string or null",
                        {},
                    )
                ],
            )
        if policy.normalize_items:
            item_name = canonical_item(raw_item)
        else:
            item_name = raw_item.strip().lower()
        quantity = entry.get("quantity", 1)
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
            if policy.detect_conflicts:
                conflicts.append(f"invalid quantity in slot {slot_index}")
                quantity = 0
            else:
                quantity = (
                    max(1, int(quantity))
                    if isinstance(quantity, (int, float))
                    and not isinstance(quantity, bool)
                    else 1
                )
        if quantity == 0:
            slots.append(InventorySlot(slot=slot_index, item=None, quantity=0))
            continue
        if not item_name:
            unknown_slots.append(slot_index)
            slots.append(InventorySlot(slot=slot_index, item=None, quantity=0))
            continue
        raw_flags = entry.get("flags", [])
        flags = (
            tuple(str(flag) for flag in raw_flags)
            if isinstance(raw_flags, list)
            else ()
        )
        slot_conf = entry.get("confidence", confidence)
        if isinstance(slot_conf, bool) or not isinstance(slot_conf, (int, float)):
            slot_conf = confidence
        slot_conf = max(0.0, min(1.0, float(slot_conf)))
        slots.append(
            InventorySlot(
                slot=slot_index,
                item=item_name,
                quantity=quantity,
                flags=flags,
                confidence=slot_conf,
            )
        )
        items[item_name] = items.get(item_name, 0) + quantity
    if conflicts and policy.detect_conflicts:
        return (
            {
                "container_id": str(container_id),
                "layout_profile": str(layout_profile),
                "slots": tuple(slots),
                "items": items,
                "capacity": capacity,
                "complete": False,
                "unknown_slots": tuple(unknown_slots),
                "status": "contradicted",
                "conflicts": tuple(conflicts),
            },
            {"conflicts": tuple(conflicts), "confidence": confidence},
            [
                (
                    "inventory_slot_conflict",
                    "; ".join(conflicts),
                    {"conflicts": conflicts},
                )
            ],
        )
    return (
        {
            "container_id": str(container_id),
            "layout_profile": str(layout_profile),
            "slots": tuple(slots),
            "items": items,
            "capacity": capacity,
            "complete": not unknown_slots,
            "unknown_slots": tuple(unknown_slots),
            "status": "known",
            "conflicts": (),
        },
        {"confidence": confidence},
        [],
    )


def _parse_entities(
    payload: dict[str, Any],
    *,
    policy: InterpretationPolicy,
    confidence: float,
) -> tuple[
    dict[str, Any] | None, dict[str, Any], list[tuple[str, str, dict[str, Any]]]
]:
    raw = payload.get("entities")
    if not isinstance(raw, list):
        return (
            None,
            {},
            [("entities_malformed", "entities payload missing or not a list", {})],
        )
    entities: list[EntityState] = []
    seen_ids: set[str] = set()
    conflicts: list[str] = []
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict):
            return (
                None,
                {},
                [("entities_malformed", f"entity {index} is not an object", {})],
            )
        raw_name = entry.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            return (
                None,
                {},
                [("entities_malformed", f"entity {index} has invalid name", {})],
            )
        name = (
            canonical_item(raw_name)
            if policy.normalize_items
            else raw_name.strip().lower()
        )
        kind = entry.get("kind", "npc")
        if not isinstance(kind, str) or not kind.strip():
            return (
                None,
                {},
                [("entities_malformed", f"entity {index} has invalid kind", {})],
            )
        entity_id = entry.get("id")
        if not isinstance(entity_id, str) or not entity_id.strip():
            entity_id = f"{kind.strip().lower()}:{name}:{index}"
        if entity_id in seen_ids and policy.detect_conflicts:
            conflicts.append(f"duplicate entity id {entity_id}")
        seen_ids.add(entity_id)
        position_raw = entry.get("position")
        position: tuple[int, int] | None
        if position_raw is None:
            position = None
        elif (
            isinstance(position_raw, list)
            and len(position_raw) == 2
            and all(
                isinstance(value, int) and not isinstance(value, bool)
                for value in position_raw
            )
        ):
            position = (int(position_raw[0]), int(position_raw[1]))
        else:
            return (
                None,
                {},
                [
                    (
                        "entities_malformed",
                        f"entity {entity_id} has invalid position",
                        {},
                    )
                ],
            )
        plane = entry.get("plane")
        if plane is not None and (
            isinstance(plane, bool) or not isinstance(plane, int)
        ):
            return (
                None,
                {},
                [("entities_malformed", f"entity {entity_id} has invalid plane", {})],
            )
        entity_confidence = entry.get("confidence", confidence)
        if isinstance(entity_confidence, bool) or not isinstance(
            entity_confidence, (int, float)
        ):
            return (
                None,
                {},
                [
                    (
                        "entities_malformed",
                        f"entity {entity_id} has invalid confidence",
                        {},
                    )
                ],
            )
        if not 0.0 <= float(entity_confidence) <= 1.0:
            return (
                None,
                {},
                [
                    (
                        "entities_malformed",
                        f"entity {entity_id} confidence outside [0,1]",
                        {},
                    )
                ],
            )
        raw_actions = entry.get("actions", [])
        actions = (
            tuple(str(action) for action in raw_actions)
            if isinstance(raw_actions, list)
            else ()
        )
        visible = entry.get("visible", True)
        if not isinstance(visible, bool):
            visible = True
        entities.append(
            EntityState(
                entity_id=entity_id.strip(),
                name=name,
                kind=kind.strip().lower(),
                position=position,
                plane=plane,
                actions=actions,
                confidence=float(entity_confidence),
                visible=visible,
            )
        )
    if conflicts and policy.detect_conflicts:
        return (
            {
                "entities": tuple(entities),
                "status": "contradicted",
                "conflicts": tuple(conflicts),
                "confidence": confidence,
            },
            {"conflicts": tuple(conflicts), "confidence": confidence},
            [("entity_id_conflict", "; ".join(conflicts), {"conflicts": conflicts})],
        )
    return (
        {
            "entities": tuple(entities),
            "status": "known",
            "conflicts": (),
            "confidence": confidence,
        },
        {"confidence": confidence},
        [],
    )


def _parse_spatial(
    payload: dict[str, Any],
    *,
    policy: InterpretationPolicy,
    confidence: float,
) -> tuple[dict[str, Any] | None, list[tuple[str, str, dict[str, Any]]]]:
    raw = payload.get("spatial")
    if not isinstance(raw, dict):
        return None, [
            ("spatial_malformed", "spatial payload missing or not an object", {})
        ]
    position_raw = raw.get("position")
    if not isinstance(position_raw, list) or len(position_raw) != 2:
        return None, [("spatial_malformed", "spatial position must be [x, y]", {})]
    if not all(
        isinstance(value, int) and not isinstance(value, bool) for value in position_raw
    ):
        return None, [
            ("spatial_malformed", "spatial position coordinates must be integers", {})
        ]
    plane = raw.get("plane")
    if isinstance(plane, bool) or not isinstance(plane, int):
        return None, [("spatial_malformed", "spatial plane must be an integer", {})]
    region_raw = raw.get("region")
    if not isinstance(region_raw, str) or not region_raw.strip():
        return None, [
            ("spatial_malformed", "spatial region must be a non-empty string", {})
        ]
    region = (
        canonical_item(region_raw)
        if policy.normalize_items
        else region_raw.strip().lower()
    )
    reachable_raw = raw.get("reachable")
    reachable: tuple[tuple[int, int], ...] | None = None
    diagnostics: list[tuple[str, str, dict[str, Any]]] = []
    if reachable_raw is not None:
        if not isinstance(reachable_raw, list):
            diagnostics.append(
                ("spatial_reachable_malformed", "reachable must be a list of tiles", {})
            )
        else:
            tiles: list[tuple[int, int]] = []
            valid = True
            for tile in reachable_raw:
                if (
                    not isinstance(tile, list)
                    or len(tile) != 2
                    or not all(
                        isinstance(value, int) and not isinstance(value, bool)
                        for value in tile
                    )
                ):
                    valid = False
                    break
                tiles.append((int(tile[0]), int(tile[1])))
            if valid:
                reachable = tuple(tiles)
            else:
                diagnostics.append(
                    (
                        "spatial_reachable_malformed",
                        "reachable contains invalid tile",
                        {},
                    )
                )
    return (
        {
            "position": (int(position_raw[0]), int(position_raw[1])),
            "plane": int(plane),
            "region": region,
            "reachable": reachable,
            "confidence": confidence,
        },
        diagnostics,
    )


def _parse_signals(
    payload: dict[str, Any], *, confidence: float
) -> tuple[dict[str, SemanticFact], list[tuple[str, str, dict[str, Any]]]]:
    raw = payload.get("signals", {})
    if not isinstance(raw, dict):
        return {}, [("signals_malformed", "signals payload must be an object", {})]
    facts: dict[str, SemanticFact] = {}
    diagnostics: list[tuple[str, str, dict[str, Any]]] = []
    for raw_name, raw_value in raw.items():
        name = str(raw_name).strip().lower()
        if not name:
            continue
        value = raw_value
        signal_conf = confidence
        if isinstance(raw_value, dict):
            value = raw_value.get("value")
            candidate_conf = raw_value.get("confidence", confidence)
            if (
                isinstance(candidate_conf, (int, float))
                and not isinstance(candidate_conf, bool)
                and 0.0 <= float(candidate_conf) <= 1.0
            ):
                signal_conf = float(candidate_conf)
        if value is None or isinstance(value, (dict, list)):
            diagnostics.append(
                ("signal_malformed", f"signal {name} has unsupported value", {})
            )
            facts[name] = SemanticFact(
                value=value,
                meta=BlockMeta(status="unknown", confidence=None),
                provenance="observed",
            )
            continue
        facts[name] = SemanticFact(
            value=value,
            meta=BlockMeta(status="known", confidence=signal_conf),
            provenance="observed",
        )
    return facts, diagnostics


def _parse_action(payload: dict[str, Any]) -> ActionObservation | None:
    raw = payload.get("action")
    if not isinstance(raw, dict):
        return None
    kind = raw.get("kind")
    if not isinstance(kind, str) or not kind.strip():
        return None
    target = raw.get("target")
    if target is not None and not isinstance(target, str):
        target = str(target)
    acknowledged = raw.get("acknowledged", False)
    if not isinstance(acknowledged, bool):
        acknowledged = bool(acknowledged)
    extra = {
        key: value
        for key, value in raw.items()
        if key not in {"kind", "target", "acknowledged"}
    }
    return ActionObservation(
        kind=kind.strip(),
        target=target,
        acknowledged=acknowledged,
        metadata=extra,
    )


def _base_state(
    *,
    observation_id: str,
    now_ms: int,
    status: str,
    sources: tuple[str, ...],
    observed_at_ms: int,
    valid_until_ms: int,
    confidence: float | None,
    conflicts: tuple[str, ...],
    signals: dict[str, SemanticFact] | None = None,
    action: ActionObservation | None = None,
    evidence: tuple[EvidenceRef, ...] = (),
) -> StateView:
    meta = BlockMeta(
        status=status,
        confidence=confidence,
        sources=sources,
        observed_at_ms=observed_at_ms,
        valid_until_ms=valid_until_ms,
        conflicts=conflicts,
    )
    return StateView(
        now_ms=now_ms,
        observation_id=observation_id,
        world=WorldState(meta=meta),
        inventory=InventoryState(meta=meta),
        entities=EntityCollection(meta=meta),
        spatial=SpatialState(meta=meta),
        dialogue=DialogueState(meta=meta),
        signals=signals or {},
        action=action,
        evidence=evidence,
    )


def interpret_observation(
    observation: dict[str, Any],
    topic_specs: dict[str, DialogueTopicSpec],
    *,
    policy: InterpretationPolicy = VERIFIED_POLICY,
    now_ms: int | None = None,
) -> InterpretationResult:
    """Validate and interpret one observation record into a StateView."""
    observation_id = str(observation.get("observation_id", "")).strip()
    if not observation_id:
        raise ContractError("observation requires non-empty observation_id")
    payload = observation.get("payload")
    if not isinstance(payload, dict):
        payload = {}
    captured_at_ms = int(observation.get("captured_at_ms", 0))
    evaluated_at_ms = (
        int(now_ms)
        if now_ms is not None
        else int(observation.get("evaluated_at_ms", captured_at_ms + 100))
    )
    freshness_ttl_ms = int(observation.get("freshness_ttl_ms", 5000))
    valid_until_ms = captured_at_ms + freshness_ttl_ms
    evidence = EvidenceRef(
        observation_id=observation_id,
        source_kind=str(observation.get("source_kind", "unknown")),
        source_id=str(observation.get("source_id", "unknown")),
        captured_at_ms=captured_at_ms,
        evaluated_at_ms=evaluated_at_ms,
        sequence=observation.get("sequence"),
        confidence=observation.get("confidence"),
        coordinate_space="world_tile",
        redacted=bool(observation.get("redacted", True)),
        payload_sha256=str(observation.get("payload_sha256", "")) or None,
    )
    diagnostics: list[Any] = []
    source = (observation_id,)

    # Integrity and freshness gates precede semantic extraction.
    if policy.validate_integrity:
        expected_hash = observation.get("payload_sha256")
        if isinstance(expected_hash, str) and expected_hash:
            actual_hash = sha256_json(payload)
            if actual_hash != expected_hash:
                diagnostics.append(
                    _diagnostic(
                        "payload_integrity_mismatch",
                        "observation payload hash does not match payload_sha256",
                        observation_id,
                        details={"expected": expected_hash, "actual": actual_hash},
                    )
                )
                state = _base_state(
                    observation_id=observation_id,
                    now_ms=evaluated_at_ms,
                    status="unknown",
                    sources=source,
                    observed_at_ms=captured_at_ms,
                    valid_until_ms=valid_until_ms,
                    confidence=None,
                    conflicts=("payload_integrity_mismatch",),
                    evidence=(evidence,),
                )
                return InterpretationResult(state=state, diagnostics=tuple(diagnostics))
        elif policy.name == "verified_fail_closed":
            diagnostics.append(
                _diagnostic(
                    "payload_hash_missing",
                    "observation has no payload_sha256; integrity was not substantiated",
                    observation_id,
                    severity="warning",
                )
            )

    if policy.validate_freshness:
        age_ms = evaluated_at_ms - captured_at_ms
        if age_ms < 0:
            diagnostics.append(
                _diagnostic(
                    "observation_future_timestamp",
                    "observation timestamp is later than evaluation time",
                    observation_id,
                    details={"age_ms": age_ms},
                )
            )
            state = _base_state(
                observation_id=observation_id,
                now_ms=evaluated_at_ms,
                status="unknown",
                sources=source,
                observed_at_ms=captured_at_ms,
                valid_until_ms=valid_until_ms,
                confidence=None,
                conflicts=("observation_future_timestamp",),
                evidence=(evidence,),
            )
            return InterpretationResult(state=state, diagnostics=tuple(diagnostics))
        if age_ms > freshness_ttl_ms:
            diagnostics.append(
                _diagnostic(
                    "observation_stale",
                    f"observation age {age_ms} ms exceeds freshness TTL {freshness_ttl_ms} ms",
                    observation_id,
                    details={"age_ms": age_ms, "freshness_ttl_ms": freshness_ttl_ms},
                )
            )
            raw_signals, _ = _parse_signals(payload, confidence=0.0)
            stale_signals = {
                name: SemanticFact(
                    value=fact.value,
                    meta=BlockMeta(
                        status="stale",
                        confidence=None,
                        sources=source,
                        observed_at_ms=captured_at_ms,
                        valid_until_ms=valid_until_ms,
                    ),
                    provenance="observed",
                )
                for name, fact in raw_signals.items()
            }
            state = _base_state(
                observation_id=observation_id,
                now_ms=evaluated_at_ms,
                status="stale",
                sources=source,
                observed_at_ms=captured_at_ms,
                valid_until_ms=valid_until_ms,
                confidence=None,
                conflicts=("observation_stale",),
                signals=stale_signals,
                action=_parse_action(payload),
                evidence=(evidence,),
            )
            return InterpretationResult(state=state, diagnostics=tuple(diagnostics))

    root_confidence_raw = payload.get("confidence", 1.0)
    if (
        isinstance(root_confidence_raw, bool)
        or not isinstance(root_confidence_raw, (int, float))
        or not 0.0 <= float(root_confidence_raw) <= 1.0
    ):
        diagnostics.append(
            _diagnostic(
                "payload_confidence_invalid",
                "payload confidence must be numeric within [0, 1]",
                observation_id,
            )
        )
        state = _base_state(
            observation_id=observation_id,
            now_ms=evaluated_at_ms,
            status="unknown",
            sources=source,
            observed_at_ms=captured_at_ms,
            valid_until_ms=valid_until_ms,
            confidence=None,
            conflicts=("payload_confidence_invalid",),
            action=_parse_action(payload),
            evidence=(evidence,),
        )
        return InterpretationResult(state=state, diagnostics=tuple(diagnostics))
    root_confidence = float(root_confidence_raw)

    # World
    try:
        logged_in, game_state, world_errors = _parse_world(payload)
        if world_errors:
            world_meta = _meta(
                "unknown",
                observation_id,
                captured_at_ms,
                valid_until_ms,
                confidence=None,
                conflicts=tuple(world_errors),
            )
            diagnostics.extend(
                _diagnostic("world_malformed", message, observation_id)
                for message in world_errors
            )
        else:
            world_meta = _meta(
                "known",
                observation_id,
                captured_at_ms,
                valid_until_ms,
                confidence=root_confidence,
            )
        world_state = WorldState(
            meta=world_meta, logged_in=logged_in, game_state=game_state
        )
    except ContractError as exc:
        world_state = WorldState(
            meta=_meta(
                "unknown",
                observation_id,
                captured_at_ms,
                valid_until_ms,
                conflicts=(str(exc),),
            )
        )
        logged_in = game_state = None
        diagnostics.append(_diagnostic("world_malformed", str(exc), observation_id))

    # Inventory
    inventory_data, _, inventory_issues = _parse_inventory(
        payload, policy=policy, confidence=root_confidence
    )
    if inventory_data is None:
        inv_meta = _meta("unknown", observation_id, captured_at_ms, valid_until_ms)
        inventory_state = InventoryState(meta=inv_meta)
    else:
        inv_meta = _meta(
            inventory_data["status"],
            observation_id,
            captured_at_ms,
            valid_until_ms,
            confidence=inventory_data.get("confidence", root_confidence),
            conflicts=inventory_data.get("conflicts", ()),
        )
        inventory_state = InventoryState(
            meta=inv_meta,
            container_id=inventory_data["container_id"],
            layout_profile=inventory_data["layout_profile"],
            slots=inventory_data["slots"],
            items=inventory_data["items"],
            capacity=inventory_data["capacity"],
            complete=inventory_data["complete"],
            unknown_slots=inventory_data["unknown_slots"],
        )
    if (
        not inventory_state.complete
        and not inventory_state.unknown_slots
        and inventory_data is not None
    ):
        pass
    for code, message, details in inventory_issues:
        diagnostics.append(_diagnostic(code, message, observation_id, details=details))
    if inventory_state.unknown_slots:
        diagnostics.append(
            _diagnostic(
                "inventory_slot_unreadable",
                f"{len(inventory_state.unknown_slots)} inventory slot(s) could not be read",
                observation_id,
                severity="warning",
                details={"slots": list(inventory_state.unknown_slots)},
            )
        )

    # Entities
    entities_data, _, entity_issues = _parse_entities(
        payload, policy=policy, confidence=root_confidence
    )
    if entities_data is None:
        entities_state = EntityCollection(
            meta=_meta("unknown", observation_id, captured_at_ms, valid_until_ms)
        )
    else:
        entities_state = EntityCollection(
            meta=_meta(
                entities_data["status"],
                observation_id,
                captured_at_ms,
                valid_until_ms,
                confidence=entities_data.get("confidence", root_confidence),
                conflicts=entities_data.get("conflicts", ()),
            ),
            entities=entities_data["entities"],
        )
    for code, message, details in entity_issues:
        diagnostics.append(_diagnostic(code, message, observation_id, details=details))

    # Spatial
    spatial_data, spatial_issues = _parse_spatial(
        payload, policy=policy, confidence=root_confidence
    )
    if spatial_data is None:
        spatial_state = SpatialState(
            meta=_meta("unknown", observation_id, captured_at_ms, valid_until_ms)
        )
    else:
        spatial_state = SpatialState(
            meta=_meta(
                "known",
                observation_id,
                captured_at_ms,
                valid_until_ms,
                confidence=spatial_data["confidence"],
            ),
            position=spatial_data["position"],
            plane=spatial_data["plane"],
            region=spatial_data["region"],
            reachable=spatial_data["reachable"],
        )
    for code, message, details in spatial_issues:
        diagnostics.append(_diagnostic(code, message, observation_id, details=details))

    # Dialogue
    dialogue_raw = payload.get("dialogue")
    abstained = False
    if not isinstance(dialogue_raw, dict):
        dialogue_state = DialogueState(
            meta=_meta("unknown", observation_id, captured_at_ms, valid_until_ms)
        )
        diagnostics.append(
            _diagnostic(
                "dialogue_malformed",
                "dialogue payload missing or not an object",
                observation_id,
            )
        )
    else:
        try:
            dialogue_state, abstained, best_partial, _ = interpret_dialogue(
                dialogue_raw,
                topic_specs,
                observation_id=observation_id,
                confidence=root_confidence,
                fuzzy=policy.dialogue_fuzzy,
                ocr_map=policy.dialogue_ocr_map,
                abstain_blocks=policy.dialogue_abstain_blocks,
            )
            if abstained:
                dialogue_meta = _meta(
                    "unknown",
                    observation_id,
                    captured_at_ms,
                    valid_until_ms,
                    confidence=dialogue_state.confidence,
                    conflicts=("dialogue_comprehension_abstained",),
                )
                diagnostics.append(
                    _diagnostic(
                        "dialogue_comprehension_abstained",
                        "active dialogue text did not match any known topic at the required confidence",
                        observation_id,
                        severity="warning",
                        details={"best_partial_score": round(best_partial, 6)},
                    )
                )
            elif dialogue_state.active:
                dialogue_meta = _meta(
                    "known",
                    observation_id,
                    captured_at_ms,
                    valid_until_ms,
                    confidence=dialogue_state.confidence,
                )
            else:
                dialogue_meta = _meta(
                    "known",
                    observation_id,
                    captured_at_ms,
                    valid_until_ms,
                    confidence=root_confidence,
                )
            dialogue_state = DialogueState(
                meta=dialogue_meta,
                active=dialogue_state.active,
                speaker=dialogue_state.speaker,
                lines=dialogue_state.lines,
                options=dialogue_state.options,
                topics=dialogue_state.topics,
                seen_topics=dialogue_state.seen_topics,
                confidence=dialogue_state.confidence,
                abstained=abstained,
            )
        except ContractError as exc:
            dialogue_state = DialogueState(
                meta=_meta(
                    "unknown",
                    observation_id,
                    captured_at_ms,
                    valid_until_ms,
                    conflicts=(str(exc),),
                )
            )
            diagnostics.append(
                _diagnostic("dialogue_malformed", str(exc), observation_id)
            )

    # Signals
    signals, signal_issues = _parse_signals(payload, confidence=root_confidence)
    for code, message, details in signal_issues:
        diagnostics.append(_diagnostic(code, message, observation_id, details=details))

    state = StateView(
        now_ms=evaluated_at_ms,
        observation_id=observation_id,
        world=world_state,
        inventory=inventory_state,
        entities=entities_state,
        spatial=spatial_state,
        dialogue=dialogue_state,
        signals=signals,
        action=_parse_action(payload),
        evidence=(evidence,),
    )
    return InterpretationResult(
        state=state, diagnostics=tuple(diagnostics), abstained=abstained
    )
