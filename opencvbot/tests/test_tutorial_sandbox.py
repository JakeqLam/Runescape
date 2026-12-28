"""Tests for the authorized Tutorial Island completion environment."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.agent_runtime import ObjectiveSession, observation_from_recording
from experiments.tutorial_sandbox import (
    SANDBOX_NAME,
    TutorialIslandSimulation,
    tutorial_completion_objective,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = (
    REPO_ROOT
    / "experiments"
    / "agent_runtime"
    / "results"
    / "tutorial_island_completion_v1.json"
)
FIXTURES = REPO_ROOT / "experiments" / "agent_runtime" / "fixtures"


def test_tutorial_sandbox_reward_feedback_and_independent_terminal_verification():
    environment = TutorialIslandSimulation()
    assert environment.name == SANDBOX_NAME
    assert environment.completed is False
    assert environment.observation_facts()["instruction"].startswith(
        "Exit through the nearby door"
    )
    session = ObjectiveSession(tutorial_completion_objective())
    assert session.verify(environment.observe()).verified is False

    rejected = environment.act(
        {
            "kind": "interact_object",
            "target": "Tree",
            "parameters": {"action": "Chop down"},
        }
    )
    assert rejected["accepted"] is False
    assert rejected["advanced"] is False
    assert rejected["reward"] == -1
    assert environment.step_index == 0

    unchanged = environment.act({"kind": "observe"})
    assert unchanged["accepted"] is True
    assert unchanged["advanced"] is False
    assert unchanged["reward"] == 0
    assert environment.step_index == 0
    assert environment.cumulative_reward == 0

    progressed = environment.act(
        {
            "kind": "interact_object",
            "target": "Door",
            "parameters": {"action": "Open"},
        }
    )
    assert progressed["accepted"] is True
    assert progressed["advanced"] is True
    assert progressed["reward"] == 1
    assert progressed["objective_changed"] is True
    assert environment.step_index == 1
    assert environment.verified_progress_count == 1
    assert environment.cumulative_reward == 1
    assert environment.observation_facts()["instruction"].startswith(
        "Talk to the Survival Expert"
    )
    assert session.verify(environment.observe()).verified is False

    terminal = TutorialIslandSimulation(
        step_index=len(environment.steps) - 1,
        cumulative_reward=40,
        verified_progress_count=40,
    )
    final_observation = terminal.observe()
    assert "Lumbridge Home Teleport" in final_observation.environment["spells"]
    final_step = terminal.act(
        {
            "kind": "cast_spell",
            "target": "none",
            "parameters": {"spell": "Lumbridge Home Teleport"},
        }
    )
    assert final_step["accepted"] is True
    assert final_step["advanced"] is True
    assert final_step["reward"] == 1
    assert final_step["completed"] is True
    assert terminal.completed is True
    assert terminal.cumulative_reward == 41
    assert terminal.observation_facts()["location"] == "lumbridge_mainland"
    assert session.verify(terminal.observe()).verified is True


def test_committed_tutorial_island_completion_trajectory_is_verified():
    data = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
    assert data["environment"] == SANDBOX_NAME
    assert data["completed"] is True
    assert data["independently_verified_completion"] is True
    summary = data["summary"]
    assert summary["steps_completed"] == summary["steps_total"] == 41
    assert summary["cumulative_reward"] == 41
    assert summary["actions_attempted"] == 41
    assert summary["accepted_actions"] == 41
    assert summary["verified_advances"] == 41
    assert summary["unchanged_actions"] == 0
    assert summary["rejected_actions"] == 0
    assert summary["final_location"] == "lumbridge_mainland"
    assert summary["final_instruction"].startswith("Tutorial Island complete")
    progression = data["progression"]
    assert len(progression) == 41
    assert all(row["accepted"] and row["verified_progress"] for row in progression)
    assert all(row["reward"] == 1 for row in progression)
    assert all(row["objective_changed"] for row in progression)
    assert progression[-1]["completed"] is True


def test_live_recorded_observation_matches_sandbox_environment_entry_state():
    live = observation_from_recording(
        FIXTURES / "live_superhehe_001.png",
        FIXTURES / "live_superhehe_001.feed.json",
    )
    sandbox = TutorialIslandSimulation().observe()
    live_summary = live.environment["summary"]
    sandbox_facts = sandbox.environment
    assert live_summary["logged_in"] is True
    assert (
        live_summary["player_world"] == sandbox_facts["player"]["world"] == [3095, 3108]
    )
    nearest = live_summary["nearest_reachable_interactable"]
    assert nearest["name"] == "Door"
    assert nearest["world"] == [3098, 3107]
    assert nearest["actions"] == ["Open"]
    sandbox_doors = [
        item
        for item in sandbox_facts["objects"]
        if item["name"] == "Door" and item.get("reachable") is True
    ]
    assert len(sandbox_doors) == 1
    assert sandbox_doors[0]["world"] == [3098, 3107]
    assert sandbox_doors[0]["actions"] == ["Open"]
    assert "Exit through the nearby door" in sandbox_facts["instruction"]
