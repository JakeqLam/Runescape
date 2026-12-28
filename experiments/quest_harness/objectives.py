"""Typed, declarative quest objective specifications.

An objective is data, not executable automation: declared prerequisites, an ordered list of
steps with optional applicability conditions, independent completion predicates, expected
observations and a separate whole-objective completion predicate. No step contains clicks,
key presses, client calls or input code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .contracts import ContractError, sha256_json
from .dialogue import DialogueTopicSpec, load_topic_specs
from .predicates import PredicateError, validate_predicate

OBJECTIVE_SCHEMA_VERSION = 1


class ObjectiveError(ContractError):
    """Raised when a quest objective guide violates its declarative contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ObjectiveError(message)


def _validate_predicate_list(raw: Any, path: str) -> tuple[dict[str, Any], ...]:
    if not isinstance(raw, list):
        raise ObjectiveError(f"{path} must be a list of predicates")
    predicates: list[dict[str, Any]] = []
    for index, predicate in enumerate(raw):
        try:
            validate_predicate(predicate, f"{path}[{index}]")
        except PredicateError as exc:
            raise ObjectiveError(str(exc)) from exc
        predicates.append(predicate)
    return tuple(predicates)


@dataclass(frozen=True)
class StepSpec:
    id: str
    title: str
    kind: str
    action_hint: str
    completion: dict[str, Any]
    preconditions: tuple[dict[str, Any], ...] = ()
    when: dict[str, Any] | None = None
    expected_observations: tuple[dict[str, Any], ...] = ()
    repeatable: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "kind": self.kind,
            "action_hint": self.action_hint,
            "preconditions": list(self.preconditions),
            "completion": self.completion,
            "expected_observations": list(self.expected_observations),
            "repeatable": self.repeatable,
            "metadata": self.metadata,
        }
        if self.when is not None:
            payload["when"] = self.when
        return payload


@dataclass(frozen=True)
class ObjectiveSpec:
    objective_id: str
    version: str
    quest_id: str
    title: str
    description: str
    provenance: str
    license: str
    preconditions: tuple[dict[str, Any], ...]
    steps: tuple[StepSpec, ...]
    completion: dict[str, Any]
    dialogue_topics: dict[str, DialogueTopicSpec] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def step_ids(self) -> tuple[str, ...]:
        return tuple(step.id for step in self.steps)

    def get_step(self, step_id: str) -> StepSpec:
        for step in self.steps:
            if step.id == step_id:
                return step
        raise ObjectiveError(f"unknown step id {step_id!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": OBJECTIVE_SCHEMA_VERSION,
            "objective_id": self.objective_id,
            "version": self.version,
            "quest_id": self.quest_id,
            "title": self.title,
            "description": self.description,
            "provenance": self.provenance,
            "license": self.license,
            "preconditions": list(self.preconditions),
            "dialogue_topics": {
                key: spec.to_dict()
                for key, spec in sorted(self.dialogue_topics.items())
            },
            "steps": [step.to_dict() for step in self.steps],
            "completion": self.completion,
            "metadata": self.metadata,
        }

    def sha256(self) -> str:
        return sha256_json(self.to_dict())

    def pretty_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"


def parse_objective(raw: Any) -> ObjectiveSpec:
    _require(isinstance(raw, dict), "objective root must be an object")
    _require(
        raw.get("schema_version") == OBJECTIVE_SCHEMA_VERSION,
        f"unsupported objective schema_version {raw.get('schema_version')!r}",
    )
    for key in (
        "objective_id",
        "version",
        "quest_id",
        "title",
        "description",
        "provenance",
        "license",
    ):
        _require(
            isinstance(raw.get(key), str) and raw[key].strip(),
            f"objective requires non-empty {key}",
        )
    preconditions = _validate_predicate_list(
        raw.get("preconditions", []), "preconditions"
    )
    completion = raw.get("completion")
    _require(isinstance(completion, dict), "objective requires completion predicate")
    try:
        validate_predicate(completion, "completion")
    except PredicateError as exc:
        raise ObjectiveError(str(exc)) from exc
    try:
        dialogue_topics = load_topic_specs(raw.get("dialogue_topics"))
    except ContractError as exc:
        raise ObjectiveError(str(exc)) from exc
    raw_steps = raw.get("steps")
    _require(
        isinstance(raw_steps, list) and raw_steps, "objective requires non-empty steps"
    )
    steps: list[StepSpec] = []
    seen_step_ids: set[str] = set()
    for index, raw_step in enumerate(raw_steps):
        path = f"steps[{index}]"
        _require(isinstance(raw_step, dict), f"{path} must be an object")
        for key in ("id", "title", "kind", "action_hint"):
            _require(
                isinstance(raw_step.get(key), str) and raw_step[key].strip(),
                f"{path} requires non-empty {key}",
            )
        step_id = raw_step["id"].strip()
        _require(step_id not in seen_step_ids, f"{path}: duplicate step id {step_id!r}")
        seen_step_ids.add(step_id)
        if "completion" not in raw_step:
            raise ObjectiveError(
                f"{path}: step {step_id!r} requires completion predicate"
            )
        try:
            validate_predicate(raw_step["completion"], f"{path}.completion")
        except PredicateError as exc:
            raise ObjectiveError(str(exc)) from exc
        step_preconditions = _validate_predicate_list(
            raw_step.get("preconditions", []), f"{path}.preconditions"
        )
        when = raw_step.get("when")
        if when is not None:
            try:
                validate_predicate(when, f"{path}.when")
            except PredicateError as exc:
                raise ObjectiveError(str(exc)) from exc
        expected = _validate_predicate_list(
            raw_step.get("expected_observations", []), f"{path}.expected_observations"
        )
        repeatable = raw_step.get("repeatable", True)
        _require(isinstance(repeatable, bool), f"{path}.repeatable must be boolean")
        metadata = raw_step.get("metadata", {})
        _require(isinstance(metadata, dict), f"{path}.metadata must be an object")
        steps.append(
            StepSpec(
                id=step_id,
                title=raw_step["title"].strip(),
                kind=raw_step["kind"].strip(),
                action_hint=raw_step["action_hint"].strip(),
                preconditions=step_preconditions,
                completion=raw_step["completion"],
                when=when,
                expected_observations=expected,
                repeatable=repeatable,
                metadata=metadata,
            )
        )
    metadata = raw.get("metadata", {})
    _require(isinstance(metadata, dict), "objective metadata must be an object")
    return ObjectiveSpec(
        objective_id=raw["objective_id"].strip(),
        version=str(raw["version"]).strip(),
        quest_id=raw["quest_id"].strip().lower(),
        title=raw["title"].strip(),
        description=raw["description"].strip(),
        provenance=raw["provenance"].strip(),
        license=raw["license"].strip(),
        preconditions=preconditions,
        steps=tuple(steps),
        completion=completion,
        dialogue_topics=dialogue_topics,
        metadata=metadata,
    )


def load_objective(path: str | Path) -> ObjectiveSpec:
    objective_path = Path(path)
    _require(objective_path.is_file(), f"missing objective file {objective_path}")
    try:
        raw = json.loads(objective_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ObjectiveError(
            f"invalid objective JSON in {objective_path}: {exc}"
        ) from exc
    return parse_objective(raw)


def dump_objective(objective: ObjectiveSpec) -> str:
    return objective.pretty_json()
