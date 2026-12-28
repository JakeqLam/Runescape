"""Conditional progression engine and persistent quest session state."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .contracts import ContractError, Diagnostic, StateView
from .objectives import ObjectiveSpec
from .predicates import PredicateResult, evaluate_predicate

STORE_SCHEMA_VERSION = 1
HISTORY_LIMIT = 100


class SessionError(ContractError):
    """Raised for malformed persistent state or session/objective mismatches."""


@dataclass(frozen=True)
class StepRecord:
    completed_at_ms: int
    observation_id: str
    evidence_ids: tuple[str, ...]
    predicate_type: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "completed_at_ms": self.completed_at_ms,
            "observation_id": self.observation_id,
            "evidence_ids": list(self.evidence_ids),
            "predicate_type": self.predicate_type,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> StepRecord:
        if not isinstance(raw, dict):
            raise SessionError("step record must be an object")
        required = ("completed_at_ms", "observation_id", "predicate_type", "detail")
        for key in required:
            if key not in raw:
                raise SessionError(f"step record missing {key}")
        evidence = raw.get("evidence_ids", [])
        if not isinstance(evidence, list) or not all(
            isinstance(item, str) for item in evidence
        ):
            raise SessionError("step record evidence_ids must be list of strings")
        return cls(
            completed_at_ms=int(raw["completed_at_ms"]),
            observation_id=str(raw["observation_id"]),
            evidence_ids=tuple(evidence),
            predicate_type=str(raw["predicate_type"]),
            detail=str(raw["detail"]),
        )


@dataclass
class QuestStateStore:
    objective_id: str
    objective_version: str
    quest_id: str
    schema_version: int = STORE_SCHEMA_VERSION
    completed_steps: dict[str, StepRecord] = field(default_factory=dict)
    skipped_steps: dict[str, StepRecord] = field(default_factory=dict)
    attempts: dict[str, int] = field(default_factory=dict)
    dialogue_topics: list[str] = field(default_factory=list)
    objective_completed: bool = False
    completion_record: StepRecord | None = None
    last_status: str = "new"
    revision: int = 0
    created_at_ms: int = 0
    updated_at_ms: int = 0
    last_observation_id: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "objective_id": self.objective_id,
            "objective_version": self.objective_version,
            "quest_id": self.quest_id,
            "completed_steps": {
                step_id: record.to_dict()
                for step_id, record in self.completed_steps.items()
            },
            "skipped_steps": {
                step_id: record.to_dict()
                for step_id, record in self.skipped_steps.items()
            },
            "attempts": dict(self.attempts),
            "dialogue_topics": list(self.dialogue_topics),
            "objective_completed": self.objective_completed,
            "completion_record": (
                self.completion_record.to_dict()
                if self.completion_record is not None
                else None
            ),
            "last_status": self.last_status,
            "revision": self.revision,
            "created_at_ms": self.created_at_ms,
            "updated_at_ms": self.updated_at_ms,
            "last_observation_id": self.last_observation_id,
            "history": list(self.history),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> QuestStateStore:
        if not isinstance(raw, dict):
            raise SessionError("persistent state root must be an object")
        if raw.get("schema_version") != STORE_SCHEMA_VERSION:
            raise SessionError(
                f"unsupported state schema_version {raw.get('schema_version')!r}"
            )
        for key in ("objective_id", "objective_version", "quest_id"):
            if not isinstance(raw.get(key), str) or not raw[key].strip():
                raise SessionError(f"persistent state requires non-empty {key}")
        completed_raw = raw.get("completed_steps", {})
        if not isinstance(completed_raw, dict):
            raise SessionError("completed_steps must be an object")
        completed_steps = {
            str(step_id): StepRecord.from_dict(record)
            for step_id, record in completed_raw.items()
        }
        skipped_raw = raw.get("skipped_steps", {})
        if not isinstance(skipped_raw, dict):
            raise SessionError("skipped_steps must be an object")
        skipped_steps = {
            str(step_id): StepRecord.from_dict(record)
            for step_id, record in skipped_raw.items()
        }
        attempts_raw = raw.get("attempts", {})
        if not isinstance(attempts_raw, dict):
            raise SessionError("attempts must be an object")
        attempts = {str(key): int(value) for key, value in attempts_raw.items()}
        topics_raw = raw.get("dialogue_topics", [])
        if not isinstance(topics_raw, list) or not all(
            isinstance(item, str) for item in topics_raw
        ):
            raise SessionError("dialogue_topics must be a list of strings")
        completion_raw = raw.get("completion_record")
        history_raw = raw.get("history", [])
        if not isinstance(history_raw, list):
            raise SessionError("history must be a list")
        return cls(
            objective_id=raw["objective_id"],
            objective_version=raw["objective_version"],
            quest_id=raw["quest_id"],
            schema_version=STORE_SCHEMA_VERSION,
            completed_steps=completed_steps,
            skipped_steps=skipped_steps,
            attempts=attempts,
            dialogue_topics=list(dict.fromkeys(topics_raw)),
            objective_completed=bool(raw.get("objective_completed", False)),
            completion_record=(
                StepRecord.from_dict(completion_raw)
                if completion_raw is not None
                else None
            ),
            last_status=str(raw.get("last_status", "new")),
            revision=int(raw.get("revision", 0)),
            created_at_ms=int(raw.get("created_at_ms", 0)),
            updated_at_ms=int(raw.get("updated_at_ms", 0)),
            last_observation_id=raw.get("last_observation_id"),
            history=history_raw[-HISTORY_LIMIT:],
        )

    def to_json(self) -> str:
        return (
            json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)
            + "\n"
        )

    @classmethod
    def from_json(cls, text: str) -> QuestStateStore:
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SessionError(f"invalid persistent state JSON: {exc}") from exc
        return cls.from_dict(raw)

    def save(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(self.to_json(), encoding="utf-8", newline="\n")
        os.replace(temporary, target)
        return target

    @classmethod
    def load(cls, path: str | Path) -> QuestStateStore:
        target = Path(path)
        if not target.is_file():
            raise SessionError(f"missing persistent state file {target}")
        return cls.from_json(target.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Decision:
    objective_id: str
    quest_id: str
    observation_id: str
    status: str
    completion: bool
    active_step: str | None
    active_step_title: str | None
    next_action_hint: str | None
    completed_steps: tuple[str, ...]
    skipped_steps: tuple[str, ...]
    steps_completed_now: tuple[str, ...]
    completion_result: PredicateResult | None
    diagnostics: tuple[Diagnostic, ...]
    evidence_ids: tuple[str, ...]
    revision: int
    timestamp_ms: int
    objective_precondition_results: tuple[PredicateResult, ...] = ()

    def to_dict(self, *, include_predicates: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "objective_id": self.objective_id,
            "quest_id": self.quest_id,
            "observation_id": self.observation_id,
            "status": self.status,
            "completion": self.completion,
            "active_step": self.active_step,
            "active_step_title": self.active_step_title,
            "next_action_hint": self.next_action_hint,
            "completed_steps": list(self.completed_steps),
            "skipped_steps": list(self.skipped_steps),
            "steps_completed_now": list(self.steps_completed_now),
            "diagnostics": [diagnostic.to_dict() for diagnostic in self.diagnostics],
            "evidence_ids": list(self.evidence_ids),
            "revision": self.revision,
            "timestamp_ms": self.timestamp_ms,
        }
        if include_predicates:
            payload["completion_result"] = (
                self.completion_result.to_dict()
                if self.completion_result is not None
                else None
            )
            payload["objective_precondition_results"] = [
                result.to_dict() for result in self.objective_precondition_results
            ]
        return payload


def _decision_diagnostic(
    code: str,
    severity: str,
    message: str,
    *,
    state: StateView,
    details: dict[str, Any] | None = None,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=severity,
        message=message,
        observation_id=state.observation_id,
        evidence_ids=(state.observation_id,),
        details=details or {},
    )


def _evidence_union(*groups: Any) -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for group in groups:
        if group is None:
            continue
        if isinstance(group, str):
            seen[group] = None
            continue
        for item in group:
            if item:
                seen[str(item)] = None
    return tuple(seen)


class QuestSession:
    """Pure reasoning/evaluation session; never performs actions or live control."""

    def __init__(
        self,
        objective: ObjectiveSpec,
        store: QuestStateStore | None = None,
        *,
        state_path: str | Path | None = None,
    ) -> None:
        self.objective = objective
        if store is not None:
            self.store = store
        elif state_path is not None and Path(state_path).exists():
            self.store = QuestStateStore.load(state_path)
        else:
            self.store = QuestStateStore(
                objective_id=objective.objective_id,
                objective_version=objective.version,
                quest_id=objective.quest_id,
            )
        self._validate_store()
        self.state_path = Path(state_path) if state_path is not None else None

    def _validate_store(self) -> None:
        if self.store.objective_id != self.objective.objective_id:
            raise SessionError(
                f"persistent state objective_id {self.store.objective_id!r} does not match "
                f"{self.objective.objective_id!r}"
            )
        if self.store.objective_version != self.objective.version:
            raise SessionError(
                f"persistent state objective_version {self.store.objective_version!r} does not match "
                f"{self.objective.version!r}"
            )
        unknown_steps = (
            set(self.store.completed_steps) | set(self.store.skipped_steps)
        ) - set(self.objective.step_ids)
        if unknown_steps:
            raise SessionError(
                f"persistent state references unknown step ids: {sorted(unknown_steps)}"
            )

    def observe(
        self, state: StateView, observation_diagnostics: tuple[Diagnostic, ...] = ()
    ) -> Decision:
        """Evaluate one normalized state against objective contracts and persist progress."""
        store = self.store
        if store.revision == 0 and store.created_at_ms == 0:
            store.created_at_ms = state.now_ms
        merge_topics = tuple(
            dict.fromkeys((*store.dialogue_topics, *state.dialogue.topics))
        )
        state = state.with_dialogue_seen_topics(merge_topics)
        diagnostics: list[Diagnostic] = list(observation_diagnostics)
        steps_completed_now: list[str] = []
        skipped_steps: list[str] = []
        active_step_id: str | None = None
        active_step_title: str | None = None
        next_action_hint: str | None = None
        completion = False

        # Objective completion is monotonic once verified by its independent predicate.
        if store.objective_completed:
            completion = True
            final_result = None
            if store.completion_record is not None:
                final_result = PredicateResult(
                    predicate_type=store.completion_record.predicate_type,
                    status="true",
                    detail=store.completion_record.detail,
                    evidence_ids=store.completion_record.evidence_ids,
                    spec={},
                )
            decision = self._finalize_decision(
                state=state,
                status="completed",
                completion=True,
                active_step=None,
                active_step_title=None,
                next_action_hint=None,
                completed_steps_last=tuple(steps_completed_now),
                skipped_steps=tuple(skipped_steps),
                completion_result=final_result,
                diagnostics=diagnostics,
                objective_precondition_results=(),
            )
            return decision

        # Objective-level preconditions gate all reasoning.
        precondition_results = tuple(
            evaluate_predicate(predicate, state)
            for predicate in self.objective.preconditions
        )
        false_preconditions = [
            result for result in precondition_results if result.false
        ]
        unknown_preconditions = [
            result for result in precondition_results if result.unknown
        ]
        if false_preconditions or unknown_preconditions:
            status = (
                "blocked_preconditions" if false_preconditions else "blocked_unknown"
            )
            code = (
                "objective_precondition_false"
                if false_preconditions
                else "objective_precondition_unknown"
            )
            diagnostics.append(
                _decision_diagnostic(
                    code,
                    "error",
                    f"{len(false_preconditions)} objective precondition(s) false and "
                    f"{len(unknown_preconditions)} unknown",
                    state=state,
                    details={
                        "predicates": [
                            result.to_dict() for result in precondition_results
                        ]
                    },
                )
            )
            return self._finalize_decision(
                state=state,
                status=status,
                completion=False,
                active_step=None,
                active_step_title=None,
                next_action_hint=None,
                completed_steps_last=tuple(steps_completed_now),
                skipped_steps=tuple(skipped_steps),
                completion_result=None,
                diagnostics=diagnostics,
                objective_precondition_results=precondition_results,
            )

        final_result = evaluate_predicate(self.objective.completion, state)
        if final_result.satisfied:
            completion = True
            store.objective_completed = True
            store.completion_record = StepRecord(
                completed_at_ms=state.now_ms,
                observation_id=state.observation_id,
                evidence_ids=final_result.evidence_ids,
                predicate_type=final_result.predicate_type,
                detail=final_result.detail,
            )
            diagnostics.append(
                _decision_diagnostic(
                    "objective_completed",
                    "info",
                    f"objective {self.objective.objective_id} completed by independent predicate",
                    state=state,
                    details={"predicate": final_result.to_dict()},
                )
            )
            return self._finalize_decision(
                state=state,
                status="completed",
                completion=True,
                active_step=None,
                active_step_title=None,
                next_action_hint=None,
                completed_steps_last=tuple(steps_completed_now),
                skipped_steps=tuple(skipped_steps),
                completion_result=final_result,
                diagnostics=diagnostics,
                objective_precondition_results=precondition_results,
            )

        step_loop_exhausted = True
        for step in self.objective.steps:
            if step.id in store.completed_steps or step.id in store.skipped_steps:
                continue
            completion_result = evaluate_predicate(step.completion, state)
            if completion_result.satisfied:
                store.completed_steps[step.id] = StepRecord(
                    completed_at_ms=state.now_ms,
                    observation_id=state.observation_id,
                    evidence_ids=completion_result.evidence_ids,
                    predicate_type=completion_result.predicate_type,
                    detail=completion_result.detail,
                )
                steps_completed_now.append(step.id)
                diagnostics.append(
                    _decision_diagnostic(
                        "step_completed",
                        "info",
                        f"step {step.id} completed by independent predicate",
                        state=state,
                        details={
                            "step_id": step.id,
                            "predicate": completion_result.to_dict(),
                        },
                    )
                )
                continue

            if step.when is not None:
                when_result = evaluate_predicate(step.when, state)
                if when_result.false:
                    if step.id not in store.skipped_steps:
                        store.skipped_steps[step.id] = StepRecord(
                            completed_at_ms=state.now_ms,
                            observation_id=state.observation_id,
                            evidence_ids=when_result.evidence_ids,
                            predicate_type=when_result.predicate_type,
                            detail=f"skipped by false applicability condition: {when_result.detail}",
                        )
                    skipped_steps.append(step.id)
                    diagnostics.append(
                        _decision_diagnostic(
                            "step_skipped_by_condition",
                            "info",
                            f"step {step.id} applicability condition is false",
                            state=state,
                            details={
                                "step_id": step.id,
                                "predicate": when_result.to_dict(),
                            },
                        )
                    )
                    continue
                if when_result.unknown:
                    active_step_id = step.id
                    active_step_title = step.title
                    step_loop_exhausted = False
                    diagnostics.append(
                        _decision_diagnostic(
                            "step_condition_unknown",
                            "warning",
                            f"step {step.id} applicability condition is unknown",
                            state=state,
                            details={
                                "step_id": step.id,
                                "predicate": when_result.to_dict(),
                            },
                        )
                    )
                    break

            precondition_results_step = tuple(
                evaluate_predicate(predicate, state) for predicate in step.preconditions
            )
            false_step = [
                result for result in precondition_results_step if result.false
            ]
            unknown_step = [
                result for result in precondition_results_step if result.unknown
            ]
            if false_step or unknown_step:
                active_step_id = step.id
                active_step_title = step.title
                step_loop_exhausted = False
                code = (
                    "step_precondition_false"
                    if false_step
                    else "step_precondition_unknown"
                )
                diagnostics.append(
                    _decision_diagnostic(
                        code,
                        "warning" if false_step else "error",
                        f"step {step.id} has {len(false_step)} false and "
                        f"{len(unknown_step)} unknown precondition(s)",
                        state=state,
                        details={
                            "step_id": step.id,
                            "predicates": [
                                result.to_dict() for result in precondition_results_step
                            ],
                        },
                    )
                )
                break

            active_step_id = step.id
            active_step_title = step.title
            next_action_hint = step.action_hint
            step_loop_exhausted = False
            break

        if step_loop_exhausted:
            # All steps are completed or conditionally skipped; final premise still governs.
            if final_result.unknown:
                status = "blocked_unknown"
                diagnostics.append(
                    _decision_diagnostic(
                        "final_completion_unknown",
                        "error",
                        "all steps are complete/skipped but final completion predicate is unknown",
                        state=state,
                        details={"predicate": final_result.to_dict()},
                    )
                )
            else:
                status = "awaiting_final_completion"
                diagnostics.append(
                    _decision_diagnostic(
                        "final_completion_not_observed",
                        "warning",
                        "all steps are complete/skipped but final completion predicate is false",
                        state=state,
                        details={"predicate": final_result.to_dict()},
                    )
                )
        else:
            # Determine status for the stopped step from emitted diagnostics.
            if any(
                diagnostic.code
                in {"step_condition_unknown", "step_precondition_unknown"}
                for diagnostic in diagnostics
            ):
                status = "blocked_unknown"
            elif any(
                diagnostic.code == "step_precondition_false"
                for diagnostic in diagnostics
            ):
                status = "blocked_preconditions"
                next_action_hint = None
            else:
                status = "ready"

        # A reported action acknowledgement is informational only; never completion.
        if (
            state.action is not None
            and state.action.acknowledged
            and not steps_completed_now
        ):
            attempt_step = active_step_id or store.last_observation_id
            if active_step_id is not None:
                store.attempts[active_step_id] = (
                    store.attempts.get(active_step_id, 0) + 1
                )
                attempt_count = store.attempts[active_step_id]
            else:
                attempt_count = 0
            diagnostics.append(
                _decision_diagnostic(
                    "action_ack_without_completion",
                    "warning",
                    "reported action acknowledgement was not treated as completion",
                    state=state,
                    details={
                        "action_kind": state.action.kind,
                        "target": state.action.target,
                        "active_step": active_step_id,
                        "attempt_count": attempt_count,
                        "attempt_step": attempt_step,
                    },
                )
            )

        return self._finalize_decision(
            state=state,
            status=status,
            completion=completion,
            active_step=active_step_id,
            active_step_title=active_step_title,
            next_action_hint=next_action_hint,
            completed_steps_last=tuple(steps_completed_now),
            skipped_steps=tuple(skipped_steps),
            completion_result=final_result,
            diagnostics=diagnostics,
            objective_precondition_results=precondition_results,
        )

    def _finalize_decision(
        self,
        *,
        state: StateView,
        status: str,
        completion: bool,
        active_step: str | None,
        active_step_title: str | None,
        next_action_hint: str | None,
        completed_steps_last: tuple[str, ...],
        skipped_steps: tuple[str, ...],
        completion_result: PredicateResult | None,
        diagnostics: list[Diagnostic],
        objective_precondition_results: tuple[PredicateResult, ...],
    ) -> Decision:
        store = self.store
        store.revision += 1
        store.updated_at_ms = state.now_ms
        store.last_observation_id = state.observation_id
        store.last_status = status
        store.dialogue_topics = list(
            dict.fromkeys((*store.dialogue_topics, *state.dialogue.seen_topics))
        )
        ordered_completed = tuple(
            step_id
            for step_id in self.objective.step_ids
            if step_id in store.completed_steps
        )
        evidence_ids = _evidence_union(
            [state.observation_id],
            *(diagnostic.evidence_ids for diagnostic in diagnostics),
            *(result.evidence_ids for result in objective_precondition_results),
            completion_result.evidence_ids if completion_result is not None else (),
        )
        decision = Decision(
            objective_id=self.objective.objective_id,
            quest_id=self.objective.quest_id,
            observation_id=state.observation_id,
            status=status,
            completion=completion,
            active_step=active_step,
            active_step_title=active_step_title,
            next_action_hint=next_action_hint,
            completed_steps=ordered_completed,
            skipped_steps=skipped_steps,
            steps_completed_now=completed_steps_last,
            completion_result=completion_result,
            diagnostics=tuple(diagnostics),
            evidence_ids=evidence_ids,
            revision=store.revision,
            timestamp_ms=state.now_ms,
            objective_precondition_results=objective_precondition_results,
        )
        store.history.append(
            {
                "revision": decision.revision,
                "timestamp_ms": decision.timestamp_ms,
                "observation_id": decision.observation_id,
                "status": decision.status,
                "completion": decision.completion,
                "active_step": decision.active_step,
                "steps_completed_now": list(decision.steps_completed_now),
                "skipped_steps": list(decision.skipped_steps),
                "diagnostic_codes": [
                    diagnostic.code for diagnostic in decision.diagnostics
                ],
            }
        )
        store.history = store.history[-HISTORY_LIMIT:]
        if self.state_path is not None:
            store.save(self.state_path)
        return decision
