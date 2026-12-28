"""Observation-grounded action planning for authorized execution simulation.

The planner emits abstract action intents only; it never performs live game
input.  It is intentionally conservative: unknown/stale/abstained observations
produce observe/wait intents rather than speculative clicks or choices, and a
reported action acknowledgement never counts as completion.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

KNOWN_ACTION_KINDS = (
    "observe",
    "interact_npc",
    "continue_dialogue",
    "select_option",
    "stop",
)


@dataclass(frozen=True)
class ActionIntent:
    kind: str
    target: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    step_id: str | None = None
    live_control_allowed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "target": self.target,
            "parameters": dict(self.parameters),
            "reason": self.reason,
            "step_id": self.step_id,
            "live_control_allowed": self.live_control_allowed,
        }


def plan_next_action(
    result: Any, *, preferred_option: str = "brand new"
) -> ActionIntent:
    """Choose the next safe abstract action from a QH-001 reasoning result."""
    decision = result.decision_dict
    state = result.state_summary
    active_step = decision.get("active_step")
    if decision.get("completion") is True:
        return ActionIntent(
            kind="stop",
            reason="objective completion verified by independent predicates",
            step_id=active_step,
        )
    world = state.get("world") or {}
    if world.get("status") != "known" or world.get("logged_in") is not True:
        return ActionIntent(
            kind="observe",
            reason="world/login state unknown or logged out",
            step_id=active_step,
        )
    if decision.get("status") == "awaiting_final_completion":
        return ActionIntent(
            kind="observe",
            reason="all observed steps verified; waiting for independent completion signal",
            step_id=active_step,
        )
    if active_step is None:
        return ActionIntent(
            kind="observe",
            reason="no verified active step",
            step_id=None,
        )

    dialogue = state.get("dialogue") or {}
    dialogue_known = dialogue.get("status") == "known"
    dialogue_active = bool(dialogue.get("active")) if dialogue_known else False
    dialogue_abstained = bool(dialogue.get("abstained"))
    options = [str(item) for item in dialogue.get("options") or []]
    entities_block = state.get("entities") or {}
    entities_known = entities_block.get("status") == "known"
    guide_present = bool(
        entities_known
        and any(
            str(entity.get("name", "")).strip().lower() == "gielinor guide"
            for entity in entities_block.get("entities") or []
        )
    )

    if active_step == "locate_gielinor_guide":
        if guide_present:
            return ActionIntent(
                kind="interact_npc",
                target="Gielinor Guide",
                parameters={"action": "Talk-to"},
                reason="verified guide entity present",
                step_id=active_step,
            )
        return ActionIntent(
            kind="observe",
            reason="Gielinor Guide not yet verified in observed entities",
            step_id=active_step,
        )

    if active_step == "talk_to_gielinor_guide":
        if (
            dialogue.get("status") != "known"
            or dialogue.get("active")
            or dialogue.get("abstained")
        ):
            return ActionIntent(
                kind="observe",
                reason="dialogue state unknown/active/abstained; do not bypass ordering",
                step_id=active_step,
            )
        if guide_present:
            return ActionIntent(
                kind="interact_npc",
                target="Gielinor Guide",
                parameters={"action": "Talk-to"},
                reason="verified guide entity present and dialogue inactive",
                step_id=active_step,
            )
        return ActionIntent(
            kind="observe",
            reason="guide interaction target not verified",
            step_id=active_step,
        )

    if active_step in {"choose_experience_path", "review_settings_briefing"}:
        if dialogue_known and dialogue_active and not dialogue_abstained:
            if options:
                preferred = next(
                    (
                        option
                        for option in options
                        if preferred_option.lower() in option.lower()
                    ),
                    None,
                )
                if preferred is not None:
                    return ActionIntent(
                        kind="select_option",
                        target=preferred,
                        parameters={"observed_options": list(options)},
                        reason="verified observed option matches configured new-player preference",
                        step_id=active_step,
                    )
                return ActionIntent(
                    kind="observe",
                    reason="no verified observed option matches configured preference",
                    step_id=active_step,
                )
            lines = [str(line) for line in dialogue.get("lines") or []]
            if lines:
                return ActionIntent(
                    kind="continue_dialogue",
                    reason="verified active dialogue lines with no options",
                    step_id=active_step,
                )
        return ActionIntent(
            kind="observe",
            reason="dialogue state unknown, inactive or abstained; fail closed",
            step_id=active_step,
        )

    return ActionIntent(
        kind="observe",
        reason=f"no safe action rule for active step {active_step!r}",
        step_id=active_step,
    )
