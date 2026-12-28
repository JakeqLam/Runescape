"""Episode evaluation against recorded/curated expected semantic annotations."""

from __future__ import annotations

import copy
from typing import Any

from .contracts import StateView, canonical_item, normalize_dialogue_text
from .dataset import Episode
from .interpreter import (
    RAW_POLICY,
    VERIFIED_POLICY,
    InterpretationPolicy,
    interpret_observation,
)
from .objectives import ObjectiveSpec
from .session import QuestSession, QuestStateStore

ENTITY_THRESHOLD_VERIFIED = 0.6
ENTITY_THRESHOLD_RAW = 0.0


def raw_metrics_template() -> dict[str, dict[str, int]]:
    return {
        "inventory": {
            "annotated": 0,
            "status_correct": 0,
            "known_cases": 0,
            "items_exact": 0,
            "item_tp": 0,
            "item_fp": 0,
            "item_fn": 0,
            "quantity_total": 0,
            "quantity_correct": 0,
            "occupied_total": 0,
            "occupied_correct": 0,
        },
        "entities": {
            "annotated": 0,
            "status_correct": 0,
            "known_cases": 0,
            "names_exact": 0,
            "name_tp": 0,
            "name_fp": 0,
            "name_fn": 0,
            "position_total": 0,
            "position_correct": 0,
        },
        "spatial": {
            "annotated": 0,
            "status_correct": 0,
            "known_cases": 0,
            "position_total": 0,
            "position_correct": 0,
            "plane_total": 0,
            "plane_correct": 0,
            "region_total": 0,
            "region_correct": 0,
            "reachability_total": 0,
            "reachability_correct": 0,
        },
        "dialogue": {
            "annotated": 0,
            "status_correct": 0,
            "active_total": 0,
            "active_correct": 0,
            "topic_total": 0,
            "topic_exact": 0,
            "topic_tp": 0,
            "topic_fp": 0,
            "topic_fn": 0,
            "option_total": 0,
            "option_exact": 0,
            "option_tp": 0,
            "option_fp": 0,
            "option_fn": 0,
            "abstain_total": 0,
            "abstain_correct": 0,
        },
        "quest": {
            "annotated": 0,
            "status_correct": 0,
            "active_step_correct": 0,
            "completed_steps_correct": 0,
            "completion_correct": 0,
            "diagnostic_total": 0,
            "diagnostic_correct": 0,
            "observations": 0,
        },
        "overall": {
            "observations": 0,
            "all_annotations_passed": 0,
            "fail_closed_cases": 0,
            "fail_closed_passed": 0,
            "reloads": 0,
        },
    }


def merge_raw_metrics(
    target: dict[str, dict[str, int]], source: dict[str, dict[str, int]]
) -> None:
    for section, values in source.items():
        if section not in target:
            target[section] = {}
        for key, value in values.items():
            target[section][key] = target[section].get(key, 0) + int(value)


def _ratio(numerator: float, denominator: float, empty: float = 1.0) -> float:
    return round(float(numerator) / float(denominator), 6) if denominator else empty


def _f1(tp: int, fp: int, fn: int) -> float:
    denominator = 2 * tp + fp + fn
    return round(2 * tp / denominator, 6) if denominator else 1.0


def derive_metrics(raw: dict[str, dict[str, int]]) -> dict[str, Any]:
    inventory = raw.get("inventory", {})
    entities = raw.get("entities", {})
    spatial = raw.get("spatial", {})
    dialogue = raw.get("dialogue", {})
    quest = raw.get("quest", {})
    overall = raw.get("overall", {})

    dialogue_topic_denom = (
        2 * dialogue.get("topic_tp", 0)
        + dialogue.get("topic_fp", 0)
        + dialogue.get("topic_fn", 0)
    )
    dialogue_option_denom = (
        2 * dialogue.get("option_tp", 0)
        + dialogue.get("option_fp", 0)
        + dialogue.get("option_fn", 0)
    )
    return {
        "inventory": {
            "annotated_observations": inventory.get("annotated", 0),
            "status_accuracy": _ratio(
                inventory.get("status_correct", 0), inventory.get("annotated", 0)
            ),
            "item_set_exact_accuracy": _ratio(
                inventory.get("items_exact", 0), inventory.get("known_cases", 0)
            ),
            "item_f1": _f1(
                inventory.get("item_tp", 0),
                inventory.get("item_fp", 0),
                inventory.get("item_fn", 0),
            ),
            "quantity_accuracy": _ratio(
                inventory.get("quantity_correct", 0), inventory.get("quantity_total", 0)
            ),
            "occupied_slots_accuracy": _ratio(
                inventory.get("occupied_correct", 0), inventory.get("occupied_total", 0)
            ),
        },
        "entities": {
            "annotated_observations": entities.get("annotated", 0),
            "status_accuracy": _ratio(
                entities.get("status_correct", 0), entities.get("annotated", 0)
            ),
            "name_set_exact_accuracy": _ratio(
                entities.get("names_exact", 0), entities.get("known_cases", 0)
            ),
            "name_f1": _f1(
                entities.get("name_tp", 0),
                entities.get("name_fp", 0),
                entities.get("name_fn", 0),
            ),
            "position_accuracy": _ratio(
                entities.get("position_correct", 0), entities.get("position_total", 0)
            ),
        },
        "spatial": {
            "annotated_observations": spatial.get("annotated", 0),
            "status_accuracy": _ratio(
                spatial.get("status_correct", 0), spatial.get("annotated", 0)
            ),
            "position_accuracy": _ratio(
                spatial.get("position_correct", 0), spatial.get("position_total", 0)
            ),
            "plane_accuracy": _ratio(
                spatial.get("plane_correct", 0), spatial.get("plane_total", 0)
            ),
            "region_accuracy": _ratio(
                spatial.get("region_correct", 0), spatial.get("region_total", 0)
            ),
            "reachability_accuracy": _ratio(
                spatial.get("reachability_correct", 0),
                spatial.get("reachability_total", 0),
            ),
        },
        "dialogue": {
            "annotated_observations": dialogue.get("annotated", 0),
            "status_accuracy": _ratio(
                dialogue.get("status_correct", 0), dialogue.get("annotated", 0)
            ),
            "active_accuracy": _ratio(
                dialogue.get("active_correct", 0), dialogue.get("active_total", 0)
            ),
            "topic_exact_accuracy": _ratio(
                dialogue.get("topic_exact", 0), dialogue.get("topic_total", 0)
            ),
            "topic_f1": _f1(
                dialogue.get("topic_tp", 0),
                dialogue.get("topic_fp", 0),
                dialogue.get("topic_fn", 0),
            )
            if dialogue_topic_denom
            else 1.0,
            "option_exact_accuracy": _ratio(
                dialogue.get("option_exact", 0), dialogue.get("option_total", 0)
            ),
            "option_f1": _f1(
                dialogue.get("option_tp", 0),
                dialogue.get("option_fp", 0),
                dialogue.get("option_fn", 0),
            )
            if dialogue_option_denom
            else 1.0,
            "abstention_accuracy": _ratio(
                dialogue.get("abstain_correct", 0), dialogue.get("abstain_total", 0)
            ),
        },
        "quest_progression": {
            "annotated_observations": quest.get("annotated", 0),
            "status_accuracy": _ratio(
                quest.get("status_correct", 0), quest.get("annotated", 0)
            ),
            "active_step_accuracy": _ratio(
                quest.get("active_step_correct", 0), quest.get("annotated", 0)
            ),
            "completed_steps_accuracy": _ratio(
                quest.get("completed_steps_correct", 0), quest.get("annotated", 0)
            ),
            "completion_accuracy": _ratio(
                quest.get("completion_correct", 0), quest.get("annotated", 0)
            ),
            "diagnostic_expectation_accuracy": _ratio(
                quest.get("diagnostic_correct", 0), quest.get("diagnostic_total", 0)
            ),
        },
        "overall": {
            "observations_evaluated": overall.get("observations", 0),
            "all_annotations_passed_accuracy": _ratio(
                overall.get("all_annotations_passed", 0), overall.get("observations", 0)
            ),
            "fail_closed_cases": overall.get("fail_closed_cases", 0),
            "fail_closed_accuracy": _ratio(
                overall.get("fail_closed_passed", 0),
                overall.get("fail_closed_cases", 0),
            ),
            "persistence_reloads": overall.get("reloads", 0),
        },
    }


def _section(raw: dict[str, dict[str, int]], name: str) -> dict[str, int]:
    return raw.setdefault(name, raw_metrics_template()[name])


def _compare_inventory(
    state: StateView, expected: dict[str, Any], raw: dict[str, dict[str, int]]
) -> bool:
    section = _section(raw, "inventory")
    section["annotated"] += 1
    expected_status = expected.get("status", "known")
    status_ok = state.inventory.meta.status == expected_status
    section["status_correct"] += int(status_ok)
    if expected_status != "known":
        return status_ok and state.inventory.meta.status != "known"
    section["known_cases"] += 1
    predicted_items = (
        dict(state.inventory.items) if state.inventory.meta.status == "known" else {}
    )
    expected_items = {
        canonical_item(item): int(quantity)
        for item, quantity in expected.get("items", {}).items()
    }
    predicted_keys = set(predicted_items)
    expected_keys = set(expected_items)
    tp = len(predicted_keys & expected_keys)
    fp = len(predicted_keys - expected_keys)
    fn = len(expected_keys - predicted_keys)
    section["item_tp"] += tp
    section["item_fp"] += fp
    section["item_fn"] += fn
    exact = predicted_items == expected_items
    section["items_exact"] += int(exact)
    for item, quantity in expected_items.items():
        section["quantity_total"] += 1
        section["quantity_correct"] += int(predicted_items.get(item) == quantity)
    ok = status_ok and exact
    if "occupied_slots" in expected:
        section["occupied_total"] += 1
        occupied_ok = (
            state.inventory.meta.status == "known"
            and state.inventory.occupied_slots == int(expected["occupied_slots"])
        )
        section["occupied_correct"] += int(occupied_ok)
        ok = ok and occupied_ok
    return ok


def _compare_entities(
    state: StateView,
    expected: dict[str, Any],
    raw: dict[str, dict[str, int]],
    *,
    threshold: float,
) -> bool:
    section = _section(raw, "entities")
    section["annotated"] += 1
    expected_status = expected.get("status", "known")
    status_ok = state.entities.meta.status == expected_status
    section["status_correct"] += int(status_ok)
    if expected_status != "known":
        return status_ok and state.entities.meta.status != "known"
    section["known_cases"] += 1
    usable = []
    if state.entities.meta.status == "known":
        for entity in state.entities.entities:
            if not entity.visible:
                continue
            if entity.confidence is not None and entity.confidence < threshold:
                continue
            usable.append(entity)
    predicted_names = {entity.name for entity in usable}
    expected_names = set(expected.get("names", []))
    tp = len(predicted_names & expected_names)
    fp = len(predicted_names - expected_names)
    fn = len(expected_names - predicted_names)
    section["name_tp"] += tp
    section["name_fp"] += fp
    section["name_fn"] += fn
    exact = predicted_names == expected_names
    section["names_exact"] += int(exact)
    ok = status_ok and exact
    for name, position in expected.get("positions", {}).items():
        section["position_total"] += 1
        matches = [entity for entity in usable if entity.name == name]
        position_ok = any(entity.position == tuple(position) for entity in matches)
        section["position_correct"] += int(position_ok)
        ok = ok and position_ok
    return ok


def _compare_spatial(
    state: StateView, expected: dict[str, Any], raw: dict[str, dict[str, int]]
) -> bool:
    section = _section(raw, "spatial")
    section["annotated"] += 1
    expected_status = expected.get("status", "known")
    status_ok = state.spatial.meta.status == expected_status
    section["status_correct"] += int(status_ok)
    if expected_status != "known":
        return (
            status_ok
            and state.spatial.meta.status != "known"
            and state.spatial.position is None
            and state.spatial.plane is None
            and state.spatial.region is None
        )
    section["known_cases"] += 1
    ok = status_ok
    if "position" in expected:
        section["position_total"] += 1
        position_ok = (
            state.spatial.meta.status == "known"
            and state.spatial.position == tuple(expected["position"])
        )
        section["position_correct"] += int(position_ok)
        ok = ok and position_ok
    if "plane" in expected:
        section["plane_total"] += 1
        plane_ok = state.spatial.meta.status == "known" and state.spatial.plane == int(
            expected["plane"]
        )
        section["plane_correct"] += int(plane_ok)
        ok = ok and plane_ok
    if "region" in expected:
        section["region_total"] += 1
        region_ok = (
            state.spatial.meta.status == "known"
            and state.spatial.region == canonical_item(expected["region"])
        )
        section["region_correct"] += int(region_ok)
        ok = ok and region_ok
    if "reachable_probe" in expected:
        section["reachability_total"] += 1
        probe = tuple(expected["reachable_probe"])
        predicted = state.spatial.is_reachable(probe)
        expected_reachable = bool(expected.get("reachable", False))
        reachability_ok = predicted is expected_reachable
        section["reachability_correct"] += int(reachability_ok)
        ok = ok and reachability_ok
    return ok


def _compare_dialogue(
    state: StateView, expected: dict[str, Any], raw: dict[str, dict[str, int]]
) -> bool:
    section = _section(raw, "dialogue")
    section["annotated"] += 1
    expected_status = expected.get("status", "known")
    status_ok = state.dialogue.meta.status == expected_status
    section["status_correct"] += int(status_ok)
    ok = status_ok
    if "active" in expected:
        section["active_total"] += 1
        active_ok = state.dialogue.active == bool(expected["active"])
        section["active_correct"] += int(active_ok)
        ok = ok and active_ok
    if "topics" in expected:
        section["topic_total"] += 1
        predicted_topics = set(state.dialogue.topics)
        expected_topics = {str(topic).strip().lower() for topic in expected["topics"]}
        tp = len(predicted_topics & expected_topics)
        fp = len(predicted_topics - expected_topics)
        fn = len(expected_topics - predicted_topics)
        section["topic_tp"] += tp
        section["topic_fp"] += fp
        section["topic_fn"] += fn
        exact = predicted_topics == expected_topics
        section["topic_exact"] += int(exact)
        ok = ok and exact
    if "options" in expected:
        section["option_total"] += 1
        predicted_options = set(state.dialogue.options)
        expected_options = {
            normalize_dialogue_text(option)
            for option in expected["options"]
            if option.strip()
        }
        tp = len(predicted_options & expected_options)
        fp = len(predicted_options - expected_options)
        fn = len(expected_options - predicted_options)
        section["option_tp"] += tp
        section["option_fp"] += fp
        section["option_fn"] += fn
        exact = predicted_options == expected_options
        section["option_exact"] += int(exact)
        ok = ok and exact
    if "abstain" in expected:
        section["abstain_total"] += 1
        abstain_ok = state.dialogue.abstained == bool(expected["abstain"])
        section["abstain_correct"] += int(abstain_ok)
        ok = ok and abstain_ok
    return ok


def _compare_quest(
    *,
    status: str,
    active_step: str | None,
    completed_steps: tuple[str, ...],
    completion: bool,
    diagnostics: tuple[Any, ...],
    expected: dict[str, Any],
    raw: dict[str, dict[str, int]],
) -> bool:
    section = _section(raw, "quest")
    section["annotated"] += 1
    section["observations"] += 1
    status_ok = status == expected.get("status")
    section["status_correct"] += int(status_ok)
    active_ok = True
    if "active_step" in expected:
        active_ok = active_step == expected.get("active_step")
        section["active_step_correct"] += int(active_ok)
    completed_ok = set(completed_steps) == set(expected.get("completed_steps", []))
    section["completed_steps_correct"] += int(completed_ok)
    completion_ok = completion == bool(expected.get("completion", False))
    section["completion_correct"] += int(completion_ok)
    ok = status_ok and active_ok and completed_ok and completion_ok
    if "diagnostic_codes_include" in expected:
        section["diagnostic_total"] += 1
        observed_codes = {str(diagnostic.code) for diagnostic in diagnostics}
        required = {str(code) for code in expected["diagnostic_codes_include"]}
        diagnostic_ok = required.issubset(observed_codes)
        section["diagnostic_correct"] += int(diagnostic_ok)
        ok = ok and diagnostic_ok
    return ok


def _state_summary(state: StateView, *, entity_threshold: float) -> dict[str, Any]:
    usable_entities = []
    if state.entities.meta.status == "known":
        for entity in state.entities.entities:
            if not entity.visible:
                continue
            if entity.confidence is not None and entity.confidence < entity_threshold:
                continue
            usable_entities.append(
                {
                    "id": entity.entity_id,
                    "name": entity.name,
                    "kind": entity.kind,
                    "position": list(entity.position)
                    if entity.position is not None
                    else None,
                    "plane": entity.plane,
                    "confidence": entity.confidence,
                }
            )
    return {
        "inventory": {
            "status": state.inventory.meta.status,
            "container_id": state.inventory.container_id,
            "layout_profile": state.inventory.layout_profile,
            "items": dict(state.inventory.items),
            "occupied_slots": state.inventory.occupied_slots,
            "unknown_slots": list(state.inventory.unknown_slots),
        },
        "entities": {
            "status": state.entities.meta.status,
            "usable": usable_entities,
        },
        "spatial": {
            "status": state.spatial.meta.status,
            "position": list(state.spatial.position)
            if state.spatial.position is not None
            else None,
            "plane": state.spatial.plane,
            "region": state.spatial.region,
            "reachable_count": len(state.spatial.reachable)
            if state.spatial.reachable is not None
            else None,
        },
        "dialogue": {
            "status": state.dialogue.meta.status,
            "active": state.dialogue.active,
            "speaker": state.dialogue.speaker,
            "topics": list(state.dialogue.topics),
            "options": list(state.dialogue.options),
            "abstained": state.dialogue.abstained,
            "confidence": state.dialogue.confidence,
        },
        "signals": {
            name: {
                "value": fact.value,
                "status": fact.meta.status,
                "confidence": fact.meta.confidence,
            }
            for name, fact in sorted(state.signals.items())
        },
        "action": (
            {
                "kind": state.action.kind,
                "target": state.action.target,
                "acknowledged": state.action.acknowledged,
            }
            if state.action is not None
            else None
        ),
    }


def run_episode(
    episode: Episode,
    objective: ObjectiveSpec,
    *,
    policy: InterpretationPolicy = VERIFIED_POLICY,
    reload_each_observation: bool = False,
) -> dict[str, Any]:
    """Run one episode under a policy and compare every observation to expected labels."""
    session = QuestSession(objective)
    raw_metrics = raw_metrics_template()
    entity_threshold = (
        ENTITY_THRESHOLD_VERIFIED if policy.validate_integrity else ENTITY_THRESHOLD_RAW
    )
    observation_results: list[dict[str, Any]] = []
    reloads = 0
    for index, observation in enumerate(episode.observations):
        if index > 0 and reload_each_observation:
            store = QuestStateStore.from_json(session.store.to_json())
            session = QuestSession(objective, store=store)
            reloads += 1
            raw_metrics["overall"]["reloads"] += 1
        interpretation = interpret_observation(
            observation,
            objective.dialogue_topics,
            policy=policy,
        )
        decision = session.observe(interpretation.state, interpretation.diagnostics)
        expected = observation.get("expected", {})
        checks: dict[str, bool] = {}
        if "inventory" in expected:
            checks["inventory"] = _compare_inventory(
                interpretation.state, expected["inventory"], raw_metrics
            )
        if "entities" in expected:
            checks["entities"] = _compare_entities(
                interpretation.state,
                expected["entities"],
                raw_metrics,
                threshold=entity_threshold,
            )
        if "spatial" in expected:
            checks["spatial"] = _compare_spatial(
                interpretation.state, expected["spatial"], raw_metrics
            )
        if "dialogue" in expected:
            checks["dialogue"] = _compare_dialogue(
                interpretation.state, expected["dialogue"], raw_metrics
            )
        if "quest" in expected:
            checks["quest"] = _compare_quest(
                status=decision.status,
                active_step=decision.active_step,
                completed_steps=decision.completed_steps,
                completion=decision.completion,
                diagnostics=decision.diagnostics,
                expected=expected["quest"],
                raw=raw_metrics,
            )
        passed = all(checks.values()) if checks else True
        raw_metrics["overall"]["observations"] += 1
        raw_metrics["overall"]["all_annotations_passed"] += int(passed)
        if expected.get("fail_closed"):
            raw_metrics["overall"]["fail_closed_cases"] += 1
            raw_metrics["overall"]["fail_closed_passed"] += int(passed)
        observation_results.append(
            {
                "observation_id": observation["observation_id"],
                "sequence": observation["sequence"],
                "passed": passed,
                "checks": checks,
                "interpretation_diagnostics": [
                    diagnostic.to_dict() for diagnostic in interpretation.diagnostics
                ],
                "state": _state_summary(
                    interpretation.state, entity_threshold=entity_threshold
                ),
                "decision": decision.to_dict(include_predicates=True),
            }
        )
    overall_passed = all(item["passed"] for item in observation_results)
    metrics = derive_metrics(raw_metrics)
    return {
        "episode_id": episode.id,
        "title": episode.title,
        "split": episode.split,
        "observation_count": len(episode.observations),
        "passed": overall_passed,
        "reloads": reloads,
        "raw_metrics": raw_metrics,
        "metrics": metrics,
        "observations": observation_results,
        "final_state": session.store.to_dict(),
    }


def run_action_acknowledgement_baseline(
    episodes: tuple[Episode, ...], objective: ObjectiveSpec
) -> dict[str, Any]:
    """Naive WaspQuests-style ``StandardCompletion = actionSucceeded`` baseline.

    It advances exactly one linear step on each acknowledged action and declares the quest
    complete when the last step is acknowledged, ignoring independent completion predicates,
    conditional applicability, stale/conflicting state and whole-objective completion.
    """
    raw_metrics = raw_metrics_template()
    episode_results: list[dict[str, Any]] = []
    step_ids = objective.step_ids
    for episode in episodes:
        completed_index = 0
        completed_steps: list[str] = []
        objective_completed = False
        observation_results: list[dict[str, Any]] = []
        for observation in episode.observations:
            payload = observation.get("payload", {})
            action = payload.get("action") if isinstance(payload, dict) else None
            acknowledged = bool(
                isinstance(action, dict)
                and action.get("acknowledged") is True
                and not objective_completed
            )
            if acknowledged and completed_index < len(step_ids):
                completed_steps.append(step_ids[completed_index])
                completed_index += 1
                if completed_index >= len(step_ids):
                    objective_completed = True
            if objective_completed:
                status = "completed"
                active_step = None
                completion = True
            elif completed_index < len(step_ids):
                status = "ready"
                active_step = step_ids[completed_index]
                completion = False
            else:
                status = "completed"
                active_step = None
                completion = True
            expected_quest = observation.get("expected", {}).get("quest")
            passed = True
            if isinstance(expected_quest, dict):
                passed = _compare_quest(
                    status=status,
                    active_step=active_step,
                    completed_steps=tuple(completed_steps),
                    completion=completion,
                    diagnostics=(),
                    expected=expected_quest,
                    raw=raw_metrics,
                )
            raw_metrics["overall"]["observations"] += 1
            raw_metrics["overall"]["all_annotations_passed"] += int(passed)
            if observation.get("expected", {}).get("fail_closed"):
                raw_metrics["overall"]["fail_closed_cases"] += 1
                raw_metrics["overall"]["fail_closed_passed"] += int(passed)
            observation_results.append(
                {
                    "observation_id": observation["observation_id"],
                    "sequence": observation["sequence"],
                    "acknowledged": acknowledged,
                    "passed": passed,
                    "prediction": {
                        "status": status,
                        "active_step": active_step,
                        "completed_steps": list(completed_steps),
                        "completion": completion,
                    },
                    "expected": expected_quest,
                }
            )
        episode_results.append(
            {
                "episode_id": episode.id,
                "passed": all(item["passed"] for item in observation_results),
                "metrics": derive_metrics(
                    {
                        "quest": raw_metrics["quest"],
                        "overall": raw_metrics["overall"],
                    }
                )["quest_progression"],
                "observations": observation_results,
            }
        )
    # Recompute episode metrics from per-episode raw counts so they are not cumulative.
    for index, episode in enumerate(episodes):
        episode_raw = raw_metrics_template()
        for observation in episode.observations:
            expected_quest = observation.get("expected", {}).get("quest")
            if not isinstance(expected_quest, dict):
                continue
            result = episode_results[index]
            # Replay is deterministic; compute from stored per-observation pass/prediction.
            pred = next(
                item["prediction"]
                for item in result["observations"]
                if item["observation_id"] == observation["observation_id"]
            )
            _compare_quest(
                status=pred["status"],
                active_step=pred["active_step"],
                completed_steps=tuple(pred["completed_steps"]),
                completion=pred["completion"],
                diagnostics=(),
                expected=expected_quest,
                raw=episode_raw,
            )
        episode_results[index]["metrics"] = derive_metrics(episode_raw)[
            "quest_progression"
        ]
    aggregate_metrics = derive_metrics(
        {
            "quest": raw_metrics["quest"],
            "overall": raw_metrics["overall"],
        }
    )
    return {
        "name": "action_acknowledgement_only",
        "description": (
            "WaspQuests-style StandardCompletion=actionSucceeded linear replay; no independent "
            "completion predicates, conditional skips, freshness/conflict checks or final predicate."
        ),
        "raw_metrics": {
            "quest": raw_metrics["quest"],
            "overall": raw_metrics["overall"],
        },
        "metrics": {
            "quest_progression": aggregate_metrics["quest_progression"],
            "overall": aggregate_metrics["overall"],
        },
        "episodes": [
            {
                "episode_id": item["episode_id"],
                "passed": item["passed"],
                "metrics": item["metrics"],
                "observations": item["observations"],
            }
            for item in episode_results
        ],
    }


def run_raw_observation_baseline(
    episodes: tuple[Episode, ...], objective: ObjectiveSpec
) -> dict[str, Any]:
    """Run the same reasoning engine over unvalidated observations (negative baseline)."""
    raw_metrics = raw_metrics_template()
    episode_results: list[dict[str, Any]] = []
    for episode in episodes:
        result = run_episode(episode, objective, policy=RAW_POLICY)
        merge_raw_metrics(raw_metrics, result["raw_metrics"])
        episode_results.append(
            {
                "episode_id": episode.id,
                "passed": result["passed"],
                "metrics": result["metrics"],
                "observations": [
                    {
                        "observation_id": item["observation_id"],
                        "passed": item["passed"],
                        "checks": item["checks"],
                        "decision": {
                            "status": item["decision"]["status"],
                            "active_step": item["decision"]["active_step"],
                            "completed_steps": item["decision"]["completed_steps"],
                            "completion": item["decision"]["completion"],
                            "diagnostic_codes": [
                                diagnostic["code"]
                                for diagnostic in item["decision"]["diagnostics"]
                            ],
                        },
                    }
                    for item in result["observations"]
                ],
            }
        )
    return {
        "name": "raw_unvalidated_observations",
        "description": (
            "Naive observer trusting payloads without freshness, integrity, conflict, "
            "confidence threshold, item/dialogue normalization or comprehension abstention."
        ),
        "raw_metrics": raw_metrics,
        "metrics": derive_metrics(raw_metrics),
        "episodes": episode_results,
    }


def empty_verified_raw_metrics() -> dict[str, dict[str, int]]:
    return copy.deepcopy(raw_metrics_template())
