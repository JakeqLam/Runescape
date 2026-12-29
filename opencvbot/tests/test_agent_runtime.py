"""Tests for the minimal general-purpose agent runtime tool interface."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.agent_runtime import (
    AgentToolbox,
    LiveEnvironment,
    ObjectiveSession,
    ReferenceLibrary,
    build_guide_simulation_environment,
    guide_demo_policy,
    observation_from_recording,
    run_observe_reason_act_verify_cycle,
)
from experiments.quest_harness.objectives import load_objective

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "experiments" / "agent_runtime" / "fixtures"


def _objective():
    return load_objective(
        REPO_ROOT
        / "experiments"
        / "tutorial_island"
        / "curriculum"
        / "runescape_guide_v1.json"
    )


def test_agent_runtime_complete_observe_reason_act_verify_cycle():
    objective = _objective()
    environment = build_guide_simulation_environment()
    toolbox = AgentToolbox(environment, ReferenceLibrary())

    cycle = run_observe_reason_act_verify_cycle(
        toolbox,
        objective,
        policy=guide_demo_policy,
        reference_query="Gielinor Guide settings experience welcome",
    )

    assert cycle.completed is True
    assert cycle.environment == "authorized_simulation"
    assert cycle.final_verification.verified is True
    assert cycle.final_verification.status == "true"
    assert len(cycle.observations) == 5
    assert [action.kind for action in cycle.actions] == [
        "interact_npc",
        "continue_dialogue",
        "select_option",
        "observe",
    ]
    assert cycle.actions[0].target == "Gielinor Guide"
    assert "brand new" in (cycle.actions[2].target or "").lower()
    assert all(action.live_control_allowed is False for action in cycle.actions)
    assert all(
        evaluation.allowed
        and evaluation.executed
        and evaluation.advanced
        and evaluation.acknowledged
        for evaluation in cycle.action_evaluations
    )
    assert cycle.action_evaluations[-1].previous_observation_id == (
        "sim_full_04_settings"
    )
    assert (
        cycle.action_evaluations[-1].next_observation_id == "sim_full_05_final_signal"
    )

    verification_trace = [event for event in cycle.trace if event["phase"] == "verify"]
    assert [event["verified"] for event in verification_trace] == [
        False,
        False,
        False,
        False,
        True,
    ]
    phases = [event["phase"] for event in cycle.trace]
    assert phases[:4] == ["observe", "reference", "reason", "verify"]
    assert "act" in phases and "observe" in phases
    assert any(hit.record_id == "talk_to_gielinor_guide" for hit in cycle.references)
    assert all(hit.text for hit in cycle.references)
    payload = cycle.to_dict()
    assert payload["final_verification"]["verified"] is True
    assert len(payload["action_evaluations"]) == 4


def test_agent_runtime_action_acknowledgement_is_not_independent_completion():
    objective = _objective()
    environment = build_guide_simulation_environment()
    toolbox = AgentToolbox(environment, ReferenceLibrary())
    session = ObjectiveSession(objective)

    observation = toolbox.observe()
    outcome = toolbox.interpret_objectives(session, observation)
    action = guide_demo_policy(outcome, observation)
    evaluation = toolbox.evaluate_action(action)
    assert evaluation.allowed and evaluation.executed and evaluation.advanced
    assert evaluation.acknowledged is True
    # The acknowledgement was on the previous state; re-observing and
    # verifying must still report incomplete until the completion predicate is true.
    assert toolbox.verify_outcome(session, observation).verified is False
    next_observation = toolbox.observe()
    next_outcome = toolbox.interpret_objectives(session, next_observation)
    assert next_outcome.decision_dict["completion"] is False
    assert toolbox.verify_outcome(session, next_observation).verified is False


def test_agent_runtime_rejects_invalid_simulation_and_live_actions():
    environment = build_guide_simulation_environment()
    rejected = environment.act({"kind": "select_option", "target": "wrong option"})
    assert rejected.allowed is False
    assert rejected.executed is False
    assert rejected.advanced is False
    assert rejected.acknowledged is False
    assert "rejected" in rejected.reason
    assert environment.index == 0

    live = LiveEnvironment(title_hint="SuperHehe")
    live_eval = live.act({"kind": "interact_npc", "target": "Gielinor Guide"})
    assert live_eval.allowed is False
    assert live_eval.executed is False
    assert live_eval.advanced is False
    assert "live control is disabled" in live_eval.reason


def test_agent_runtime_recorded_live_bundle_observation_and_reference(tmp_path):
    observation = observation_from_recording(
        FIXTURES / "live_superhehe_001.png",
        FIXTURES / "live_superhehe_001.feed.json",
    )
    assert observation.source == "recorded_live_observation"
    summary = observation.environment["summary"]
    assert summary["logged_in"] is True
    assert summary["session_state"] == "in_game"
    assert summary["player_world"] == [3095, 3108]
    assert summary["player_plane"] == 0
    assert summary["reachable_object_count"] >= 1
    nearest = summary["nearest_reachable_interactable"]
    assert nearest is not None
    assert nearest["name"] == "Door"
    assert nearest["world"] == [3098, 3107]
    assert nearest["actions"] == ["Open"]
    assert nearest["reachable"] is True
    signals = observation.signals
    assert signals["env.feed.available"] is True
    assert signals["env.player.world_x"] == 3095
    assert signals["env.player.world_y"] == 3108
    assert signals["env.objects.nearest.name"] == "Door"
    assert signals["env.objects.nearest.action"] == "Open"
    assert observation.payload["world"]["logged_in"] is True
    assert observation.payload["spatial"]["position"] == [3095, 3108]
    assert observation.payload["spatial"]["region"] == "live_world"
    providers = observation.payload["grounding"]["providers"]
    assert set(providers) == {"capture_session", "target_feed"}
    assert observation.envelope["payload_sha256"]

    stale = json.loads(
        (FIXTURES / "live_superhehe_001.feed.json").read_text(encoding="utf-8")
    )
    stale["age_at_capture_s"] = 999.0
    stale_path = tmp_path / "stale.feed.json"
    stale_path.write_text(json.dumps(stale), encoding="utf-8")
    stale_observation = observation_from_recording(
        FIXTURES / "live_superhehe_001.png", stale_path
    )
    assert stale_observation.environment["feed"]["available"] is False
    assert stale_observation.environment["summary"]["player_world"] is None
    assert stale_observation.signals["env.feed.available"] is False
    assert "env.objects.nearest.name" not in stale_observation.signals

    hits = ReferenceLibrary().search("Gielinor Guide settings menu experience")
    assert hits
    assert all(hit.text and hit.source for hit in hits)
    empty = ReferenceLibrary([("missing", tmp_path / "missing.json")])
    assert empty.search("Gielinor Guide") == []
