"""Declarative, three-valued predicates over immutable StateView values.

Predicate evaluation is fail-closed: ``unknown`` is never treated as satisfied. Every
result carries the observation evidence ids that support it, plus child diagnostics for
composite predicates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .contracts import (
    BlockMeta,
    ContractError,
    SemanticFact,
    StateView,
    canonical_item,
    normalize_dialogue_text,
)

PREDICATE_TYPES = (
    "always",
    "never",
    "all",
    "any",
    "not",
    "has_item",
    "world_equals",
    "signal_equals",
    "signal_at_least",
    "signal_in",
    "quest_status_in",
    "skill_at_least",
    "entity_present",
    "entity_near",
    "in_region",
    "at_position",
    "plane_is",
    "tile_reachable",
    "dialogue_active",
    "dialogue_topic",
    "dialogue_topic_seen",
    "dialogue_option_contains",
)

TRUTH_VALUES = ("true", "false", "unknown")


class PredicateError(ContractError):
    """Raised when a declarative predicate is malformed or unsupported."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PredicateError(message)


def validate_predicate(spec: Any, path: str = "predicate") -> None:
    """Validate a JSON-serializable predicate specification."""
    _require(isinstance(spec, dict), f"{path}: predicate must be an object")
    kind = spec.get("type")
    _require(kind in PREDICATE_TYPES, f"{path}: unknown predicate type {kind!r}")
    if kind == "always" or kind == "never":
        return
    if kind in {"all", "any"}:
        children = spec.get("predicates")
        _require(
            isinstance(children, list) and len(children) > 0,
            f"{path}: {kind} requires a non-empty predicates list",
        )
        for index, child in enumerate(children):
            validate_predicate(child, f"{path}.predicates[{index}]")
        return
    if kind == "not":
        _require("predicate" in spec, f"{path}: not requires predicate")
        validate_predicate(spec["predicate"], f"{path}.predicate")
        return
    if kind == "has_item":
        _require(
            isinstance(spec.get("item"), str) and spec["item"].strip(),
            f"{path}: has_item requires non-empty item",
        )
        quantity = spec.get("quantity", 1)
        _require(
            isinstance(quantity, int)
            and not isinstance(quantity, bool)
            and quantity >= 0,
            f"{path}: has_item quantity must be a non-negative integer",
        )
        return
    if kind == "world_equals":
        _require(
            spec.get("field") in {"logged_in", "game_state"},
            f"{path}: world_equals field must be logged_in or game_state",
        )
        _require("value" in spec, f"{path}: world_equals requires value")
        return
    if kind == "signal_equals":
        _require(
            isinstance(spec.get("name"), str) and spec["name"].strip(),
            f"{path}: signal_equals requires non-empty name",
        )
        _require("value" in spec, f"{path}: signal_equals requires value")
        return
    if kind == "signal_at_least":
        _require(
            isinstance(spec.get("name"), str) and spec["name"].strip(),
            f"{path}: signal_at_least requires non-empty name",
        )
        value = spec.get("value")
        _require(
            isinstance(value, (int, float)) and not isinstance(value, bool),
            f"{path}: signal_at_least value must be numeric",
        )
        return
    if kind == "signal_in":
        _require(
            isinstance(spec.get("name"), str) and spec["name"].strip(),
            f"{path}: signal_in requires non-empty name",
        )
        values = spec.get("values")
        _require(
            isinstance(values, list) and values,
            f"{path}: signal_in requires values list",
        )
        return
    if kind == "quest_status_in":
        _require(
            isinstance(spec.get("quest_id"), str) and spec["quest_id"].strip(),
            f"{path}: quest_status_in requires non-empty quest_id",
        )
        statuses = spec.get("statuses")
        _require(
            isinstance(statuses, list)
            and statuses
            and all(isinstance(status, str) and status.strip() for status in statuses),
            f"{path}: quest_status_in requires non-empty statuses list",
        )
        return
    if kind == "skill_at_least":
        _require(
            isinstance(spec.get("skill"), str) and spec["skill"].strip(),
            f"{path}: skill_at_least requires non-empty skill",
        )
        level = spec.get("level")
        _require(
            isinstance(level, int) and not isinstance(level, bool) and level >= 0,
            f"{path}: skill_at_least level must be a non-negative integer",
        )
        return
    if kind in {"entity_present", "entity_near"}:
        _require(
            isinstance(spec.get("name"), str) and spec["name"].strip(),
            f"{path}: {kind} requires non-empty name",
        )
        if "kind" in spec:
            _require(
                isinstance(spec["kind"], str) and spec["kind"].strip(),
                f"{path}: {kind} kind must be a non-empty string",
            )
        threshold = spec.get("min_confidence", 0.6)
        _require(
            isinstance(threshold, (int, float))
            and not isinstance(threshold, bool)
            and 0.0 <= float(threshold) <= 1.0,
            f"{path}: min_confidence must be within [0, 1]",
        )
        if kind == "entity_near":
            radius = spec.get("radius", 8)
            _require(
                isinstance(radius, (int, float))
                and not isinstance(radius, bool)
                and radius >= 0,
                f"{path}: entity_near radius must be non-negative",
            )
            if "same_plane" in spec:
                _require(
                    isinstance(spec["same_plane"], bool),
                    f"{path}: entity_near same_plane must be boolean",
                )
        return
    if kind == "in_region":
        _require(
            isinstance(spec.get("region"), str) and spec["region"].strip(),
            f"{path}: in_region requires non-empty region",
        )
        return
    if kind == "at_position":
        for axis in ("x", "y"):
            value = spec.get(axis)
            _require(
                isinstance(value, int) and not isinstance(value, bool),
                f"{path}: at_position {axis} must be an integer",
            )
        radius = spec.get("radius", 0)
        _require(
            isinstance(radius, (int, float))
            and not isinstance(radius, bool)
            and radius >= 0,
            f"{path}: at_position radius must be non-negative",
        )
        if "plane" in spec:
            _require(
                isinstance(spec["plane"], int) and not isinstance(spec["plane"], bool),
                f"{path}: at_position plane must be an integer",
            )
        return
    if kind == "plane_is":
        _require(
            isinstance(spec.get("plane"), int) and not isinstance(spec["plane"], bool),
            f"{path}: plane_is requires integer plane",
        )
        return
    if kind == "tile_reachable":
        for axis in ("x", "y"):
            value = spec.get(axis)
            _require(
                isinstance(value, int) and not isinstance(value, bool),
                f"{path}: tile_reachable {axis} must be an integer",
            )
        return
    if kind == "dialogue_active":
        if "active" in spec:
            _require(
                isinstance(spec["active"], bool),
                f"{path}: dialogue_active active must be boolean",
            )
        return
    if kind in {"dialogue_topic", "dialogue_topic_seen"}:
        _require(
            isinstance(spec.get("topic"), str) and spec["topic"].strip(),
            f"{path}: {kind} requires non-empty topic",
        )
        return
    if kind == "dialogue_option_contains":
        _require(
            isinstance(spec.get("text"), str) and spec["text"].strip(),
            f"{path}: dialogue_option_contains requires non-empty text",
        )
        return


@dataclass(frozen=True)
class PredicateResult:
    predicate_type: str
    status: str
    detail: str
    evidence_ids: tuple[str, ...] = ()
    children: tuple[PredicateResult, ...] = ()
    spec: dict[str, Any] = field(default_factory=dict)

    @property
    def satisfied(self) -> bool:
        return self.status == "true"

    @property
    def false(self) -> bool:
        return self.status == "false"

    @property
    def unknown(self) -> bool:
        return self.status == "unknown"

    def to_dict(self, *, include_spec: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": self.predicate_type,
            "status": self.status,
            "detail": self.detail,
            "evidence_ids": list(self.evidence_ids),
        }
        if include_spec and self.spec:
            payload["spec"] = self.spec
        if self.children:
            payload["children"] = [
                child.to_dict(include_spec=include_spec) for child in self.children
            ]
        return payload


def _status_from_meta(meta: BlockMeta, label: str) -> tuple[str, str] | None:
    if meta.status == "known":
        return None
    reason = f"{label} state is {meta.status}"
    if meta.conflicts:
        reason += f" ({'; '.join(meta.conflicts)})"
    return "unknown", reason


def _union_evidence(results: list[PredicateResult]) -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for result in results:
        for evidence_id in result.evidence_ids:
            seen[evidence_id] = None
    return tuple(seen)


def _meta_evidence(meta: BlockMeta) -> tuple[str, ...]:
    return tuple(meta.sources)


def _make(
    kind: str,
    status: str,
    detail: str,
    *,
    evidence_ids: tuple[str, ...] = (),
    children: tuple[PredicateResult, ...] = (),
    spec: dict[str, Any] | None = None,
) -> PredicateResult:
    if status not in TRUTH_VALUES:
        raise PredicateError(f"invalid predicate status {status!r}")
    return PredicateResult(
        predicate_type=kind,
        status=status,
        detail=detail,
        evidence_ids=evidence_ids,
        children=children,
        spec=spec or {},
    )


def _chebyshev(a: tuple[int, int], b: tuple[int, int]) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _signal_fact(state: StateView, name: str) -> SemanticFact | None:
    return state.signals.get(name.strip().lower())


def _quest_status_signal(quest_id: str) -> str:
    return f"quest.{quest_id.strip().lower()}.status"


def _values_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return float(left) == float(right)
    if isinstance(left, str) and isinstance(right, str):
        return left.strip().lower() == right.strip().lower()
    return left == right


def evaluate_predicate(spec: dict[str, Any], state: StateView) -> PredicateResult:
    """Evaluate a declarative predicate with three-valued logic and evidence."""
    validate_predicate(spec)
    kind = spec["type"]
    if kind == "always":
        return _make(kind, "true", "constant true", spec=spec)
    if kind == "never":
        return _make(kind, "false", "constant false", spec=spec)
    if kind in {"all", "any"}:
        children = tuple(
            evaluate_predicate(child, state) for child in spec["predicates"]
        )
        if kind == "all":
            false_children = [child for child in children if child.status == "false"]
            unknown_children = [
                child for child in children if child.status == "unknown"
            ]
            if false_children:
                return _make(
                    kind,
                    "false",
                    f"{len(false_children)} of {len(children)} predicates are false",
                    evidence_ids=_union_evidence(list(children)),
                    children=children,
                    spec=spec,
                )
            if unknown_children:
                return _make(
                    kind,
                    "unknown",
                    f"{len(unknown_children)} of {len(children)} predicates are unknown",
                    evidence_ids=_union_evidence(list(children)),
                    children=children,
                    spec=spec,
                )
            return _make(
                kind,
                "true",
                f"all {len(children)} predicates are true",
                evidence_ids=_union_evidence(list(children)),
                children=children,
                spec=spec,
            )
        true_children = [child for child in children if child.status == "true"]
        unknown_children = [child for child in children if child.status == "unknown"]
        if true_children:
            return _make(
                kind,
                "true",
                f"{len(true_children)} of {len(children)} predicates are true",
                evidence_ids=_union_evidence(list(children)),
                children=children,
                spec=spec,
            )
        if unknown_children:
            return _make(
                kind,
                "unknown",
                f"{len(unknown_children)} of {len(children)} predicates are unknown",
                evidence_ids=_union_evidence(list(children)),
                children=children,
                spec=spec,
            )
        return _make(
            kind,
            "false",
            f"none of {len(children)} predicates are true",
            evidence_ids=_union_evidence(list(children)),
            children=children,
            spec=spec,
        )
    if kind == "not":
        child = evaluate_predicate(spec["predicate"], state)
        if child.status == "unknown":
            status, detail = "unknown", f"negation of unknown: {child.detail}"
        elif child.status == "true":
            status, detail = "false", f"negation of true: {child.detail}"
        else:
            status, detail = "true", f"negation of false: {child.detail}"
        return _make(
            kind,
            status,
            detail,
            evidence_ids=child.evidence_ids,
            children=(child,),
            spec=spec,
        )
    if kind == "has_item":
        inventory = state.inventory
        evidence = _meta_evidence(inventory.meta)
        blocked = _status_from_meta(inventory.meta, "inventory")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        item = canonical_item(spec["item"])
        quantity = int(spec.get("quantity", 1))
        count = inventory.count(item)
        if count >= quantity:
            return _make(
                kind,
                "true",
                f"inventory has {count} x {item} (need {quantity})",
                evidence_ids=evidence,
                spec=spec,
            )
        if not inventory.complete or inventory.unknown_slots:
            return _make(
                kind,
                "unknown",
                f"inventory has {count} x {item} (need {quantity}) but {len(inventory.unknown_slots)} slots are unreadable",
                evidence_ids=evidence,
                spec=spec,
            )
        return _make(
            kind,
            "false",
            f"inventory has {count} x {item} (need {quantity})",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind == "world_equals":
        value, meta = state.world.field_value(spec["field"])
        evidence = _meta_evidence(meta)
        blocked = _status_from_meta(meta, "world")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        if value is None:
            return _make(
                kind,
                "unknown",
                f"world field {spec['field']} is missing",
                evidence_ids=evidence,
                spec=spec,
            )
        matched = _values_equal(value, spec["value"])
        return _make(
            kind,
            "true" if matched else "false",
            f"world.{spec['field']}={value!r} (expected {spec['value']!r})",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind in {"signal_equals", "signal_at_least", "signal_in"}:
        name = spec["name"].strip().lower()
        fact = _signal_fact(state, name)
        if fact is None:
            return _make(kind, "unknown", f"signal {name} was not observed", spec=spec)
        evidence = _meta_evidence(fact.meta)
        blocked = _status_from_meta(fact.meta, f"signal {name}")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        value = fact.value
        if kind == "signal_equals":
            matched = _values_equal(value, spec["value"])
            detail = f"signal {name}={value!r} (expected {spec['value']!r})"
        elif kind == "signal_at_least":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return _make(
                    kind,
                    "unknown",
                    f"signal {name} is not numeric: {value!r}",
                    evidence_ids=evidence,
                    spec=spec,
                )
            matched = float(value) >= float(spec["value"])
            detail = f"signal {name}={value!r} (need >= {spec['value']!r})"
        else:
            matched = any(
                _values_equal(value, candidate) for candidate in spec["values"]
            )
            detail = f"signal {name}={value!r} (expected one of {spec['values']!r})"
        return _make(
            kind,
            "true" if matched else "false",
            detail,
            evidence_ids=evidence,
            spec=spec,
        )
    if kind == "quest_status_in":
        signal_name = _quest_status_signal(spec["quest_id"])
        fact = _signal_fact(state, signal_name)
        if fact is None:
            return _make(
                kind,
                "unknown",
                f"quest status signal {signal_name} was not observed",
                spec=spec,
            )
        evidence = _meta_evidence(fact.meta)
        blocked = _status_from_meta(fact.meta, f"signal {signal_name}")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        statuses = [str(status).strip().lower() for status in spec["statuses"]]
        value = str(fact.value).strip().lower()
        matched = value in statuses
        return _make(
            kind,
            "true" if matched else "false",
            f"quest {spec['quest_id']} status={value!r} (expected one of {statuses!r})",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind == "skill_at_least":
        name = f"skill.{spec['skill'].strip().lower()}"
        fact = _signal_fact(state, name)
        if fact is None:
            return _make(
                kind, "unknown", f"skill signal {name} was not observed", spec=spec
            )
        evidence = _meta_evidence(fact.meta)
        blocked = _status_from_meta(fact.meta, f"signal {name}")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        value = fact.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return _make(
                kind,
                "unknown",
                f"skill {spec['skill']} value is not numeric: {value!r}",
                evidence_ids=evidence,
                spec=spec,
            )
        matched = float(value) >= float(spec["level"])
        return _make(
            kind,
            "true" if matched else "false",
            f"skill {spec['skill']}={value!r} (need >= {spec['level']!r})",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind in {"entity_present", "entity_near"}:
        collection = state.entities
        evidence = _meta_evidence(collection.meta)
        blocked = _status_from_meta(collection.meta, "entities")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        name = spec["name"]
        entity_kind = spec.get("kind")
        threshold = float(spec.get("min_confidence", 0.6))
        credible = list(
            collection.matches(
                name,
                kind=entity_kind,
                min_confidence=threshold,
            )
        )
        if kind == "entity_present":
            if credible:
                return _make(
                    kind,
                    "true",
                    f"entity {name!r} present ({len(credible)} credible match(es))",
                    evidence_ids=evidence,
                    spec=spec,
                )
            weak = [
                entity
                for entity in collection.entities
                if entity.visible
                and canonical_item(entity.name) == canonical_item(name)
                and (entity_kind is None or entity.kind == entity_kind)
                and (entity.confidence is None or entity.confidence < threshold)
            ]
            if weak:
                return _make(
                    kind,
                    "unknown",
                    f"entity {name!r} has only low-confidence match(es) below {threshold}",
                    evidence_ids=evidence,
                    spec=spec,
                )
            return _make(
                kind,
                "false",
                f"entity {name!r} not present",
                evidence_ids=evidence,
                spec=spec,
            )
        spatial = state.spatial
        spatial_blocked = _status_from_meta(spatial.meta, "spatial")
        if spatial_blocked:
            return _make(
                kind,
                "unknown",
                spatial_blocked[1],
                evidence_ids=_union_evidence(
                    [PredicateResult(kind, "unknown", "", evidence)]
                ),
                spec=spec,
            )
        if spatial.position is None:
            return _make(
                kind,
                "unknown",
                "player position is unknown",
                evidence_ids=evidence,
                spec=spec,
            )
        radius = float(spec.get("radius", 8))
        same_plane = bool(spec.get("same_plane", True))
        if same_plane and spatial.plane is None:
            return _make(
                kind,
                "unknown",
                "player plane is unknown",
                evidence_ids=evidence,
                spec=spec,
            )

        def in_range(entity: Any) -> bool | None:
            if entity.position is None:
                return None
            if same_plane:
                if entity.plane is None:
                    return None
                if entity.plane != spatial.plane:
                    return False
            return _chebyshev(entity.position, spatial.position) <= radius

        near = []
        ambiguous = False
        for entity in credible:
            value = in_range(entity)
            if value is True:
                near.append(entity)
            elif value is None:
                ambiguous = True
        if near:
            return _make(
                kind,
                "true",
                f"{len(near)} credible {name!r} entity(ies) within radius {radius:g}",
                evidence_ids=evidence,
                spec=spec,
            )
        low_confidence_matches = [
            entity
            for entity in collection.entities
            if entity.visible
            and canonical_item(entity.name) == canonical_item(name)
            and (entity_kind is None or entity.kind == entity_kind)
            and (entity.confidence is None or entity.confidence < threshold)
        ]
        if (
            any(in_range(entity) is not False for entity in low_confidence_matches)
            or ambiguous
        ):
            return _make(
                kind,
                "unknown",
                f"entity {name!r} proximity could not be verified",
                evidence_ids=evidence,
                spec=spec,
            )
        return _make(
            kind,
            "false",
            f"no credible {name!r} entity within radius {radius:g}",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind in {"in_region", "at_position", "plane_is", "tile_reachable"}:
        spatial = state.spatial
        evidence = _meta_evidence(spatial.meta)
        blocked = _status_from_meta(spatial.meta, "spatial")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        if kind == "in_region":
            if spatial.region is None:
                return _make(
                    kind,
                    "unknown",
                    "spatial region is unknown",
                    evidence_ids=evidence,
                    spec=spec,
                )
            matched = canonical_item(spatial.region) == canonical_item(spec["region"])
            return _make(
                kind,
                "true" if matched else "false",
                f"region={spatial.region!r} (expected {spec['region']!r})",
                evidence_ids=evidence,
                spec=spec,
            )
        if kind == "plane_is":
            if spatial.plane is None:
                return _make(
                    kind,
                    "unknown",
                    "spatial plane is unknown",
                    evidence_ids=evidence,
                    spec=spec,
                )
            matched = spatial.plane == int(spec["plane"])
            return _make(
                kind,
                "true" if matched else "false",
                f"plane={spatial.plane} (expected {spec['plane']})",
                evidence_ids=evidence,
                spec=spec,
            )
        if kind == "at_position":
            if spatial.position is None:
                return _make(
                    kind,
                    "unknown",
                    "player position is unknown",
                    evidence_ids=evidence,
                    spec=spec,
                )
            if "plane" in spec:
                if spatial.plane is None:
                    return _make(
                        kind,
                        "unknown",
                        "spatial plane is unknown",
                        evidence_ids=evidence,
                        spec=spec,
                    )
                if spatial.plane != int(spec["plane"]):
                    return _make(
                        kind,
                        "false",
                        f"plane={spatial.plane} (expected {spec['plane']})",
                        evidence_ids=evidence,
                        spec=spec,
                    )
            distance = _chebyshev(spatial.position, (int(spec["x"]), int(spec["y"])))
            matched = distance <= float(spec.get("radius", 0))
            return _make(
                kind,
                "true" if matched else "false",
                f"position={spatial.position} is {distance} tile(s) from ({spec['x']},{spec['y']})",
                evidence_ids=evidence,
                spec=spec,
            )
        target = (int(spec["x"]), int(spec["y"]))
        reachable = spatial.is_reachable(target)
        if reachable is None:
            return _make(
                kind,
                "unknown",
                "reachable tile set was not observed",
                evidence_ids=evidence,
                spec=spec,
            )
        return _make(
            kind,
            "true" if reachable else "false",
            f"tile {target} is {'reachable' if reachable else 'not reachable'} from {spatial.position}",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind == "dialogue_active":
        dialogue = state.dialogue
        evidence = _meta_evidence(dialogue.meta)
        blocked = _status_from_meta(dialogue.meta, "dialogue")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        expected = bool(spec.get("active", True))
        matched = dialogue.active == expected
        return _make(
            kind,
            "true" if matched else "false",
            f"dialogue active={dialogue.active} (expected {expected})",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind == "dialogue_topic":
        dialogue = state.dialogue
        evidence = _meta_evidence(dialogue.meta)
        blocked = _status_from_meta(dialogue.meta, "dialogue")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        topic = spec["topic"].strip().lower()
        matched = topic in dialogue.topics
        return _make(
            kind,
            "true" if matched else "false",
            f"dialogue topic {topic!r} {'recognized' if matched else 'not recognized'}",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind == "dialogue_topic_seen":
        dialogue = state.dialogue
        topic = spec["topic"].strip().lower()
        evidence = _meta_evidence(dialogue.meta)
        if topic in dialogue.seen_topics:
            return _make(
                kind,
                "true",
                f"dialogue topic {topic!r} was observed previously or now",
                evidence_ids=evidence,
                spec=spec,
            )
        blocked = _status_from_meta(dialogue.meta, "dialogue")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        return _make(
            kind,
            "false",
            f"dialogue topic {topic!r} has not been observed",
            evidence_ids=evidence,
            spec=spec,
        )
    if kind == "dialogue_option_contains":
        dialogue = state.dialogue
        evidence = _meta_evidence(dialogue.meta)
        blocked = _status_from_meta(dialogue.meta, "dialogue")
        if blocked:
            return _make(kind, "unknown", blocked[1], evidence_ids=evidence, spec=spec)
        needle = normalize_dialogue_text(spec["text"])
        matched = any(needle in option for option in dialogue.options)
        return _make(
            kind,
            "true" if matched else "false",
            f"dialogue option containing {needle!r} {'available' if matched else 'not available'}",
            evidence_ids=evidence,
            spec=spec,
        )
    raise PredicateError(f"unhandled predicate type {kind!r}")
