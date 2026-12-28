"""Independent Tutorial Island reasoning with explicit reference/observation boundaries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from experiments.quest_harness.interpreter import (
    VERIFIED_POLICY,
    InterpretationResult,
    interpret_observation,
)
from experiments.quest_harness.objectives import ObjectiveSpec
from experiments.quest_harness.predicates import evaluate_predicate
from experiments.quest_harness.session import Decision, QuestSession

from .reference import OptionalReferenceProvider

MODE_REFERENCE_ASSISTED = "reference_assisted"
MODE_INDEPENDENT_VISUAL = "independent_visual"
MODE_COMPARATIVE = "comparative"
MODES = (MODE_INDEPENDENT_VISUAL, MODE_REFERENCE_ASSISTED, MODE_COMPARATIVE)
MODE_LABELS = {
    MODE_INDEPENDENT_VISUAL: "Independent visual reasoning",
    MODE_REFERENCE_ASSISTED: "Reference-assisted reasoning",
    MODE_COMPARATIVE: "Comparative evaluation",
}


def _block_summary(meta, **extra: Any) -> dict[str, Any]:
    return {
        "status": meta.status,
        "confidence": meta.confidence,
        "sources": list(meta.sources),
        "observed_at_ms": meta.observed_at_ms,
        "valid_until_ms": meta.valid_until_ms,
        "assumptions": list(meta.assumptions),
        "conflicts": list(meta.conflicts),
        **extra,
    }


def summarize_state(state) -> dict[str, Any]:
    return {
        "observation_id": state.observation_id,
        "now_ms": state.now_ms,
        "evidence": [evidence.to_dict() for evidence in state.evidence],
        "world": _block_summary(
            state.world.meta,
            logged_in=state.world.logged_in,
            game_state=state.world.game_state,
        ),
        "inventory": _block_summary(
            state.inventory.meta,
            container_id=state.inventory.container_id,
            layout_profile=state.inventory.layout_profile,
            capacity=state.inventory.capacity,
            complete=state.inventory.complete,
            items=dict(state.inventory.items),
            occupied_slots=state.inventory.occupied_slots,
            unknown_slots=list(state.inventory.unknown_slots),
            slots=[
                {
                    "slot": slot.slot,
                    "item": slot.item,
                    "quantity": slot.quantity,
                    "confidence": slot.confidence,
                    "flags": list(slot.flags),
                }
                for slot in state.inventory.slots
            ],
        ),
        "entities": _block_summary(
            state.entities.meta,
            entities=[
                {
                    "id": entity.entity_id,
                    "name": entity.name,
                    "kind": entity.kind,
                    "position": list(entity.position) if entity.position else None,
                    "confidence": entity.confidence,
                }
                for entity in state.entities.entities
            ],
        ),
        "spatial": _block_summary(
            state.spatial.meta,
            position=list(state.spatial.position) if state.spatial.position else None,
            plane=state.spatial.plane,
            region=state.spatial.region,
        ),
        "dialogue": _block_summary(
            state.dialogue.meta,
            active=state.dialogue.active,
            speaker=state.dialogue.speaker,
            lines=list(state.dialogue.lines),
            options=list(state.dialogue.options),
            topics=list(state.dialogue.topics),
            seen_topics=list(state.dialogue.seen_topics),
            abstained=state.dialogue.abstained,
        ),
        "signals": {
            name: {
                "value": fact.value,
                "status": fact.meta.status,
                "confidence": fact.meta.confidence,
            }
            for name, fact in state.signals.items()
        },
    }


@dataclass
class AgentReasoningResult:
    observation_id: str
    mode: str
    interpretation: InterpretationResult
    decision: Decision
    state_summary: dict[str, Any]
    reference: dict[str, Any]
    discrepancies: list[dict[str, Any]]
    decision_dict: dict[str, Any]
    labels: dict[str, str]

    @property
    def diagnostic_codes(self) -> list[str]:
        return sorted(
            {
                diagnostic.code
                for diagnostic in (
                    *self.interpretation.diagnostics,
                    *self.decision.diagnostics,
                )
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "observation_id": self.observation_id,
            "mode": self.mode,
            "state": self.state_summary,
            "reference": self.reference,
            "discrepancies": self.discrepancies,
            "decision": self.decision_dict,
            "diagnostic_codes": self.diagnostic_codes,
            "labels": self.labels,
        }


class TutorialIslandAgent:
    """QH-001 session adapter; reference guidance never determines completion."""

    def __init__(
        self,
        objective: ObjectiveSpec,
        *,
        mode: str = MODE_INDEPENDENT_VISUAL,
        reference_provider: OptionalReferenceProvider | None = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}")
        self.objective = objective
        self.mode = mode
        self.reference_provider = reference_provider
        self.session = QuestSession(objective)

    def reset(self) -> None:
        self.session = QuestSession(self.objective)

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}")
        self.mode = mode

    def _reference_section(
        self,
        state,
        active_step: str | None,
        mode: str,
        steps_completed_now: tuple[str, ...] = (),
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        provider = self.reference_provider
        provider_info = (
            provider.status_dict()
            if provider is not None
            else {
                "available": False,
                "status": "no_provider_configured",
                "name": "none",
                "mandatory_dependency": False,
            }
        )
        if mode == MODE_INDEPENDENT_VISUAL:
            return {
                "mode": mode,
                "guidance_used": False,
                "provider": {**provider_info, "available": False},
                "guidance": None,
                "note": "Reference guidance intentionally hidden in independent visual mode.",
            }, []
        guidance = (
            provider.guidance_for(active_step)
            if provider is not None and provider.available
            else None
        )
        reference = {
            "mode": mode,
            "guidance_used": guidance is not None,
            "provider": provider_info,
            "active_step": active_step,
            "guidance": guidance.to_dict() if guidance is not None else None,
        }
        discrepancies: list[dict[str, Any]] = []
        if (
            mode == MODE_COMPARATIVE
            and guidance is not None
            and guidance.expected_observation is not None
        ):
            result = evaluate_predicate(guidance.expected_observation, state)
            if result.status == "true":
                kind = "reference_aligned_with_observation"
            elif result.status == "unknown":
                kind = "reference_unconfirmed_by_observation"
            elif (
                isinstance(guidance.expected_observation, dict)
                and str(guidance.expected_observation.get("type", "")).startswith(
                    "dialogue_"
                )
                and (not state.dialogue.active or bool(steps_completed_now))
            ):
                # A newly active next step after observed progress, or inactive dialogue,
                # has not yet had a chance to show its reference evidence.
                kind = "reference_unconfirmed_by_observation"
            else:
                kind = "reference_contradicted_by_observation"
            discrepancies.append(
                {
                    "kind": kind,
                    "step_id": guidance.step_id,
                    "guidance": guidance.guidance,
                    "reference_expected": guidance.expected_observation,
                    "observed_predicate_status": result.status,
                    "observed_detail": result.detail,
                    "evidence_ids": list(result.evidence_ids),
                    "reference_source": guidance.source,
                    "reference_confidence": guidance.confidence,
                }
            )
        return reference, discrepancies

    def step(
        self, observation: dict[str, Any], *, mode: str | None = None
    ) -> AgentReasoningResult:
        effective_mode = mode or self.mode
        if effective_mode != self.mode:
            self.set_mode(effective_mode)
        interpretation = interpret_observation(
            observation, self.objective.dialogue_topics, policy=VERIFIED_POLICY
        )
        decision = self.session.observe(
            interpretation.state, interpretation.diagnostics
        )
        decision_dict = decision.to_dict()
        reference, discrepancies = self._reference_section(
            interpretation.state,
            decision.active_step,
            effective_mode,
            decision.steps_completed_now,
        )
        labels = {
            "reference": "REFERENCE_GUIDANCE (not completion evidence)",
            "observed": "DIRECT_OBSERVATION (QH-002/QH-001 semantic state)",
            "inferred": "AGENT_INFERENCE (QH-001 decision over independent predicates)",
            "completion_rule": "QH-001 independent completion predicates only; reference never drives completion",
        }
        return AgentReasoningResult(
            observation_id=str(observation.get("observation_id", "")),
            mode=effective_mode,
            interpretation=interpretation,
            decision=decision,
            state_summary=summarize_state(interpretation.state),
            reference=reference,
            discrepancies=discrepancies,
            decision_dict=decision_dict,
            labels=labels,
        )
