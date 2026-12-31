"""Bot registry: the selectable bots shown on the control panel's main screen."""

from __future__ import annotations

from opencvbot.bots import combat, fishing, questing, travel, woodcutting
from opencvbot.bots.base import (
    NON_MONSTER_WORDS,
    TREE_WORDS,
    BotRunContext,
    BotSpec,
    OptionField,
    Tally,
)

_SPECS: dict[str, BotSpec] = {
    spec.id: spec
    for spec in (
        combat.SPEC,
        woodcutting.SPEC,
        fishing.SPEC,
        travel.SPEC,
        questing.SPEC,
    )
}


def list_specs() -> list[BotSpec]:
    """All bots in display order."""
    return list(_SPECS.values())


def get_spec(bot_id: str) -> BotSpec:
    return _SPECS[bot_id]


__all__ = [
    "NON_MONSTER_WORDS",
    "TREE_WORDS",
    "BotRunContext",
    "BotSpec",
    "OptionField",
    "Tally",
    "get_spec",
    "list_specs",
]
