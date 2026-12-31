"""Questing step engine and clean-room quest definitions.

The package separates the reusable sequential state machine
(:mod:`opencvbot.questing.engine`), the live Target Lens/mouse adapter
(:mod:`opencvbot.questing.live`) and the data-only quest scripts
(:mod:`opencvbot.questing.definitions`).
"""

from __future__ import annotations

from opencvbot.questing.definitions import (
    ERNEST_THE_CHICKEN,
    QUESTS,
    ROMEO_AND_JULIET,
    TUTORIAL_ISLAND,
    get_quest_definition,
    list_quests,
    quest_choices,
)
from opencvbot.questing.engine import (
    QuestDefinition,
    QuestEngine,
    QuestEnvironment,
    QuestResult,
    QuestStep,
    StepKind,
    step,
)

__all__ = [
    "ERNEST_THE_CHICKEN",
    "QUESTS",
    "ROMEO_AND_JULIET",
    "TUTORIAL_ISLAND",
    "QuestDefinition",
    "QuestEngine",
    "QuestEnvironment",
    "QuestResult",
    "QuestStep",
    "StepKind",
    "get_quest_definition",
    "list_quests",
    "quest_choices",
    "step",
]
