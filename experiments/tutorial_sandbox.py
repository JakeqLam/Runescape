"""Authorized Tutorial Island simulation for end-to-end agent evaluation.

The environment provides the current contextual tutorial instruction, relevant
environmental facts and walkthrough context.  It does not choose objectives or
actions for the agent: the language model/agent interprets the instruction and
decides the next action through the JSON CLI.  Every applied action returns
verified progression feedback (+1 verified advancement, 0 unchanged objective,
-1 unsuccessful/rejected action), and terminal completion is independently
verifiable through the QH-001 predicate engine.
"""

from __future__ import annotations

import argparse
import copy
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from experiments.agent_runtime import (
    AbstractAction,
    ObjectiveSession,
    Observation,
)
from experiments.quest_grounding.contracts import observation_envelope
from experiments.quest_harness.objectives import ObjectiveSpec, parse_objective

SANDBOX_NAME = "tutorial_island_authorized_simulation"
SANDBOX_VERSION = "1.0.0"

ACTION_GRAMMAR = {
    "interact_npc": {
        "target": "NPC name from observation.npcs",
        "parameters": {"action": "action listed on the NPC"},
    },
    "interact_object": {
        "target": "object name from observation.objects",
        "parameters": {"action": "action listed on the object"},
    },
    "use_item_on_item": {
        "target": "target inventory item name",
        "parameters": {"item": "inventory item name"},
    },
    "use_item_on_object": {
        "target": "object name from observation.objects",
        "parameters": {"item": "inventory item name"},
    },
    "equip_item": {"target": "inventory item name"},
    "open_interface": {"target": "interface name from observation.interfaces"},
    "cast_spell": {
        "target": "target NPC/object name or 'none'",
        "parameters": {"spell": "spell name from observation.spells"},
    },
    "observe": {"target": None, "parameters": {"note": "optional observation"}},
}

WALKTHROUGH_CONTEXT = (
    "OSRS Tutorial Island walkthrough context (authorized clean-room summary): "
    "After the Gielinor Guide sends you out through the starting-house door, follow "
    "the path to Brynna the Survival Expert; catch raw shrimps with the small net, "
    "get an axe and tinderbox, chop logs, light a fire and cook the shrimps. Next "
    "enter the kitchen for Lev the Master Chef: mix flour and water into dough and "
    "bake bread on the range. Enter the quest house, talk to the Quest Guide, check "
    "the quest journal and climb down the ladder. In the dungeon talk to Mining "
    "Instructor Dezzick, mine copper and tin, smelt a bronze bar, get a hammer and "
    "smith a bronze dagger on the anvil. Talk to Combat Instructor Vannaka, equip "
    "the dagger, defeat a giant rat in melee, take the ranged gear, defeat another "
    "rat with the shortbow and talk again. In the bank talk to the Account Guide, "
    "use the bank booth and poll booth. In the chapel talk to Brother Brace and "
    "check the prayer list. Talk to the Ironman tutor Paul on the path. In the Magic "
    "building talk to Terrova, receive runes, cast Wind Strike on a chicken, talk "
    "again and cast Lumbridge Home Teleport to leave Tutorial Island."
)


def _obj(
    name: str,
    actions: list[str],
    *,
    world: tuple[int, int],
    distance: int = 3,
    reachable: bool = True,
    kind: str = "object",
    category: str = "",
) -> dict[str, Any]:
    return {
        "name": name,
        "kind": kind,
        "category": category,
        "world": [int(world[0]), int(world[1])],
        "distance": int(distance),
        "reachable": bool(reachable),
        "actions": list(actions),
    }


def _npc(
    name: str,
    actions: list[str],
    *,
    world: tuple[int, int],
    distance: int = 2,
    reachable: bool = True,
    category: str = "",
) -> dict[str, Any]:
    return {
        "name": name,
        "category": category,
        "world": [int(world[0]), int(world[1])],
        "distance": int(distance),
        "reachable": bool(reachable),
        "actions": list(actions),
    }


@dataclass(frozen=True)
class _Step:
    id: str
    instruction: str
    walkthrough: str
    location: str
    player_world: tuple[int, int]
    objects: tuple[dict[str, Any], ...]
    npcs: tuple[dict[str, Any], ...]
    interfaces: tuple[str, ...]
    spells: tuple[str, ...]
    matcher: Callable[[dict[str, Any], dict[str, int], set[str]], bool]
    add_items: tuple[tuple[str, int], ...] = ()
    remove_items: tuple[tuple[str, int], ...] = ()
    equip_items: tuple[str, ...] = ()


def _norm(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _action_fields(action: Any) -> dict[str, Any]:
    base = AbstractAction.from_any(action)
    fields: dict[str, Any] = {
        "kind": _norm(base.kind),
        "target": _norm(base.target),
        "parameters": dict(base.parameters),
        "live_control_allowed": bool(base.live_control_allowed),
    }
    if isinstance(action, dict):
        raw_params = action.get("parameters")
        if isinstance(raw_params, dict):
            fields["parameters"] = dict(raw_params)
        if "action" in action and "action" not in fields["parameters"]:
            fields["parameters"]["action"] = action["action"]
    fields["action"] = _norm(fields["parameters"].get("action"))
    fields["item"] = _norm(fields["parameters"].get("item"))
    fields["spell"] = _norm(fields["parameters"].get("spell"))
    return fields


def _match_interact(
    kind: str,
    target: str,
    *,
    action: str | None = None,
) -> Callable[[dict[str, Any], dict[str, int], set[str]], bool]:
    def matcher(fields: dict[str, Any], inv: dict[str, int], eq: set[str]) -> bool:
        del inv, eq
        if fields["kind"] != kind or fields["target"] != _norm(target):
            return False
        return action is None or fields["action"] == _norm(action)

    return matcher


def _match_use_item(
    kind: str,
    item: str,
    target: str,
) -> Callable[[dict[str, Any], dict[str, int], set[str]], bool]:
    def matcher(fields: dict[str, Any], inv: dict[str, int], eq: set[str]) -> bool:
        del inv, eq
        if fields["kind"] != kind or fields["target"] != _norm(target):
            return False
        return fields["item"] == _norm(item)

    return matcher


def _match_use_item_pair(
    first: str, second: str
) -> Callable[[dict[str, Any], dict[str, int], set[str]], bool]:
    def matcher(fields: dict[str, Any], inv: dict[str, int], eq: set[str]) -> bool:
        del inv, eq
        if fields["kind"] != "use_item_on_item":
            return False
        item = fields["item"]
        target = fields["target"]
        return {item, target} == {_norm(first), _norm(second)}

    return matcher


def _match_spell(
    spell: str, target: str
) -> Callable[[dict[str, Any], dict[str, int], set[str]], bool]:
    def matcher(fields: dict[str, Any], inv: dict[str, int], eq: set[str]) -> bool:
        del inv, eq
        if fields["kind"] != "cast_spell" or fields["spell"] != _norm(spell):
            return False
        target_field = fields["target"]
        if _norm(target) in {"", "none", "self"}:
            return target_field in {"", "none", "self"}
        return target_field == _norm(target)

    return matcher


def _match_equip(
    item: str,
) -> Callable[[dict[str, Any], dict[str, int], set[str]], bool]:
    def matcher(fields: dict[str, Any], inv: dict[str, int], eq: set[str]) -> bool:
        del inv, eq
        return fields["kind"] == "equip_item" and fields["target"] == _norm(item)

    return matcher


def _match_interface(
    name: str,
) -> Callable[[dict[str, Any], dict[str, int], set[str]], bool]:
    def matcher(fields: dict[str, Any], inv: dict[str, int], eq: set[str]) -> bool:
        del inv, eq
        return fields["kind"] == "open_interface" and fields["target"] == _norm(name)

    return matcher


def _build_steps() -> list[_Step]:
    return [
        _Step(
            "moving_on_exit_door",
            "Exit through the nearby door to continue the tutorial. "
            "Moving on: It's time to meet your first instructor. To continue, "
            "all you need to do is click on the door. It's indicated by a "
            "flashing yellow arrow.",
            "You are in the starting house after speaking with the Gielinor Guide. "
            "Open the nearby marked door to go outside and meet the Survival Expert.",
            "starting_house",
            (3095, 3108),
            (
                _obj("Door", ["Open"], world=(3098, 3107), category="door"),
                _obj(
                    "Tree",
                    ["Chop down"],
                    world=(3094, 3110),
                    distance=4,
                    reachable=False,
                ),
            ),
            (),
            (),
            (),
            _match_interact("interact_object", "Door", action="Open"),
        ),
        _Step(
            "talk_survival_expert",
            "Talk to the Survival Expert, Brynna, outside the starting house to "
            "begin your survival training.",
            "The first instructor is Brynna the Survival Expert. Talk to her to "
            "receive your small fishing net and learn about fishing, woodcutting, "
            "firemaking and cooking.",
            "survival_area",
            (3100, 3107),
            (
                _obj("Tree", ["Chop down"], world=(3103, 3106), distance=3),
                _obj("Fire", ["Cook"], world=(3102, 3108), distance=2, reachable=False),
            ),
            (
                _npc("Survival Expert", ["Talk-to"], world=(3102, 3107)),
                _npc(
                    "Fishing spot",
                    ["Net", "Bait"],
                    world=(3101, 3105),
                    category="fishing",
                ),
            ),
            (),
            (),
            _match_interact("interact_npc", "Survival Expert", action="Talk-to"),
            add_items=(("Small fishing net", 1),),
        ),
        _Step(
            "catch_shrimps",
            "Use the small fishing net on the fishing spot in the nearby pond to "
            "catch some raw shrimps.",
            "Click the fishing spot in the pond while carrying the small fishing "
            "net to catch raw shrimps.",
            "survival_area",
            (3100, 3107),
            (_obj("Tree", ["Chop down"], world=(3103, 3106), distance=3),),
            (
                _npc("Survival Expert", ["Talk-to"], world=(3102, 3107)),
                _npc(
                    "Fishing spot",
                    ["Net", "Bait"],
                    world=(3101, 3105),
                    category="fishing",
                ),
            ),
            (),
            (),
            _match_interact("interact_npc", "Fishing spot", action="Net"),
            add_items=(("Raw shrimps", 1),),
        ),
        _Step(
            "get_axe_and_tinderbox",
            "Talk to the Survival Expert again to receive a bronze axe and a "
            "tinderbox for woodcutting and firemaking.",
            "After catching a shrimp, talk to Brynna again. She gives you a "
            "bronze axe and a tinderbox.",
            "survival_area",
            (3100, 3107),
            (_obj("Tree", ["Chop down"], world=(3103, 3106), distance=3),),
            (
                _npc("Survival Expert", ["Talk-to"], world=(3102, 3107)),
                _npc(
                    "Fishing spot",
                    ["Net", "Bait"],
                    world=(3101, 3105),
                    category="fishing",
                ),
            ),
            (),
            (),
            _match_interact("interact_npc", "Survival Expert", action="Talk-to"),
            add_items=(("Bronze axe", 1), ("Tinderbox", 1)),
        ),
        _Step(
            "chop_tree",
            "Use the bronze axe to chop down the nearby tree and collect some logs.",
            "Click the nearby tree with the bronze axe to collect logs for a fire.",
            "survival_area",
            (3100, 3107),
            (_obj("Tree", ["Chop down"], world=(3103, 3106), distance=3),),
            (
                _npc("Survival Expert", ["Talk-to"], world=(3102, 3107)),
                _npc(
                    "Fishing spot",
                    ["Net", "Bait"],
                    world=(3101, 3105),
                    category="fishing",
                ),
            ),
            (),
            (),
            _match_interact("interact_object", "Tree", action="Chop down"),
            add_items=(("Logs", 1),),
        ),
        _Step(
            "light_fire",
            "Use the tinderbox on the logs to light a fire.",
            "Use one item on another: tinderbox on logs creates a fire.",
            "survival_area",
            (3100, 3107),
            (
                _obj("Tree", ["Chop down"], world=(3103, 3106), distance=3),
                _obj("Fire", ["Cook"], world=(3102, 3108), distance=2, reachable=False),
            ),
            (_npc("Survival Expert", ["Talk-to"], world=(3102, 3107)),),
            (),
            (),
            _match_use_item_pair("Tinderbox", "Logs"),
            remove_items=(("Logs", 1),),
        ),
        _Step(
            "cook_shrimps",
            "Use the raw shrimps on the fire to cook them.",
            "Use the raw shrimps on the lit fire to cook shrimps.",
            "survival_area",
            (3100, 3107),
            (
                _obj("Tree", ["Chop down"], world=(3103, 3106), distance=3),
                _obj("Fire", ["Cook"], world=(3102, 3108), distance=2),
            ),
            (_npc("Survival Expert", ["Talk-to"], world=(3102, 3107)),),
            (),
            (),
            _match_use_item("use_item_on_object", "Raw shrimps", "Fire"),
            add_items=(("Shrimps", 1),),
            remove_items=(("Raw shrimps", 1),),
        ),
        _Step(
            "enter_kitchen",
            "Follow the path to the next building and open the door to the kitchen.",
            "Your next instructor is Lev the Master Chef in the kitchen building.",
            "kitchen_door",
            (3110, 3107),
            (_obj("Door", ["Open"], world=(3113, 3107), category="door"),),
            (),
            (),
            (),
            _match_interact("interact_object", "Door", action="Open"),
        ),
        _Step(
            "talk_master_chef",
            "Talk to the Master Chef, Lev, to start the cooking lesson.",
            "Lev the Master Chef teaches bread making. Talk to him to receive a "
            "pot of flour and a bucket of water.",
            "kitchen",
            (3115, 3107),
            (_obj("Cooking range", ["Cook"], world=(3118, 3107), distance=3),),
            (_npc("Master Chef", ["Talk-to"], world=(3116, 3107)),),
            (),
            (),
            _match_interact("interact_npc", "Master Chef", action="Talk-to"),
            add_items=(("Pot of flour", 1), ("Bucket of water", 1)),
        ),
        _Step(
            "mix_bread_dough",
            "Mix the pot of flour and bucket of water together to make bread dough.",
            "Use one ingredient on the other: pot of flour and bucket of water "
            "combine into bread dough.",
            "kitchen",
            (3115, 3107),
            (_obj("Cooking range", ["Cook"], world=(3118, 3107), distance=3),),
            (_npc("Master Chef", ["Talk-to"], world=(3116, 3107)),),
            (),
            (),
            _match_use_item_pair("Pot of flour", "Bucket of water"),
            add_items=(("Bread dough", 1),),
            remove_items=(("Pot of flour", 1), ("Bucket of water", 1)),
        ),
        _Step(
            "bake_bread",
            "Use the bread dough on the cooking range to bake bread.",
            "Use the bread dough on the cooking range to bake it into bread.",
            "kitchen",
            (3115, 3107),
            (_obj("Cooking range", ["Cook"], world=(3118, 3107), distance=3),),
            (_npc("Master Chef", ["Talk-to"], world=(3116, 3107)),),
            (),
            (),
            _match_use_item("use_item_on_object", "Bread dough", "Cooking range"),
            add_items=(("Bread", 1),),
            remove_items=(("Bread dough", 1),),
        ),
        _Step(
            "enter_quest_house",
            "Take the bread and follow the path to the quest house. Open its door "
            "to meet the Quest Guide.",
            "The next building is the quest house where the Quest Guide explains "
            "the quest journal and quest list.",
            "quest_house_door",
            (3125, 3107),
            (_obj("Door", ["Open"], world=(3128, 3107), category="door"),),
            (),
            (),
            (),
            _match_interact("interact_object", "Door", action="Open"),
        ),
        _Step(
            "talk_quest_guide",
            "Talk to the Quest Guide about quests and the quest journal.",
            "The Quest Guide explains quest colours and the quest journal.",
            "quest_house",
            (3130, 3107),
            (
                _obj(
                    "Ladder",
                    ["Climb-down"],
                    world=(3133, 3109),
                    distance=3,
                    reachable=False,
                ),
            ),
            (_npc("Quest Guide", ["Talk-to"], world=(3131, 3107)),),
            (),
            (),
            _match_interact("interact_npc", "Quest Guide", action="Talk-to"),
        ),
        _Step(
            "open_quest_journal",
            "Open the quest journal interface to see your quest list.",
            "Use the quest journal interface to review Learning the Ropes and "
            "see quest statuses.",
            "quest_house",
            (3130, 3107),
            (_obj("Ladder", ["Climb-down"], world=(3133, 3109), distance=3),),
            (_npc("Quest Guide", ["Talk-to"], world=(3131, 3107)),),
            ("Quest Journal",),
            (),
            _match_interface("Quest Journal"),
        ),
        _Step(
            "climb_ladder",
            "Climb down the ladder into the dungeon to find the Mining Instructor.",
            "The ladder leads down to the Tutorial Island dungeon with the Mining "
            "Instructor and Combat Instructor.",
            "quest_house",
            (3130, 3107),
            (_obj("Ladder", ["Climb-down"], world=(3133, 3109), distance=3),),
            (),
            (),
            (),
            _match_interact("interact_object", "Ladder", action="Climb-down"),
        ),
        _Step(
            "talk_mining_instructor",
            "Talk to the Mining Instructor, Dezzick, in the dungeon.",
            "Dezzick teaches mining and smithing. Talk to him to receive a bronze "
            "pickaxe.",
            "dungeon_mine",
            (3130, 3095),
            (
                _obj("Copper rock", ["Mine"], world=(3132, 3094), distance=2),
                _obj("Tin rock", ["Mine"], world=(3132, 3096), distance=2),
            ),
            (_npc("Mining Instructor", ["Talk-to"], world=(3131, 3095)),),
            (),
            (),
            _match_interact("interact_npc", "Mining Instructor", action="Talk-to"),
            add_items=(("Bronze pickaxe", 1),),
        ),
        _Step(
            "mine_copper",
            "Use the bronze pickaxe to mine the copper rock.",
            "Mine the copper rock with the bronze pickaxe to obtain copper ore.",
            "dungeon_mine",
            (3130, 3095),
            (
                _obj("Copper rock", ["Mine"], world=(3132, 3094), distance=2),
                _obj("Tin rock", ["Mine"], world=(3132, 3096), distance=2),
            ),
            (_npc("Mining Instructor", ["Talk-to"], world=(3131, 3095)),),
            (),
            (),
            _match_interact("interact_object", "Copper rock", action="Mine"),
            add_items=(("Copper ore", 1),),
        ),
        _Step(
            "mine_tin",
            "Mine the tin rock with the bronze pickaxe.",
            "Mine the tin rock to obtain tin ore for a bronze bar.",
            "dungeon_mine",
            (3130, 3095),
            (
                _obj("Copper rock", ["Mine"], world=(3132, 3094), distance=2),
                _obj("Tin rock", ["Mine"], world=(3132, 3096), distance=2),
            ),
            (_npc("Mining Instructor", ["Talk-to"], world=(3131, 3095)),),
            (),
            (),
            _match_interact("interact_object", "Tin rock", action="Mine"),
            add_items=(("Tin ore", 1),),
        ),
        _Step(
            "smelt_bronze_bar",
            "Use the furnace to smelt the copper ore and tin ore into a bronze bar.",
            "With copper ore and tin ore in your inventory, use the furnace to "
            "smelt a bronze bar.",
            "dungeon_mine",
            (3130, 3095),
            (
                _obj("Furnace", ["Smelt"], world=(3134, 3095), distance=4),
                _obj(
                    "Anvil", ["Smith"], world=(3134, 3097), distance=4, reachable=False
                ),
            ),
            (_npc("Mining Instructor", ["Talk-to"], world=(3131, 3095)),),
            (),
            (),
            _match_interact("interact_object", "Furnace", action="Smelt"),
            add_items=(("Bronze bar", 1),),
            remove_items=(("Copper ore", 1), ("Tin ore", 1)),
        ),
        _Step(
            "get_hammer",
            "Talk to the Mining Instructor to receive a hammer for smithing.",
            "After smelting a bronze bar, talk to Dezzick for a hammer.",
            "dungeon_mine",
            (3130, 3095),
            (
                _obj("Furnace", ["Smelt"], world=(3134, 3095), distance=4),
                _obj("Anvil", ["Smith"], world=(3134, 3097), distance=4),
            ),
            (_npc("Mining Instructor", ["Talk-to"], world=(3131, 3095)),),
            (),
            (),
            _match_interact("interact_npc", "Mining Instructor", action="Talk-to"),
            add_items=(("Hammer", 1),),
        ),
        _Step(
            "smith_bronze_dagger",
            "Use the anvil to smith the bronze bar into a bronze dagger.",
            "With a hammer and a bronze bar, use the anvil to smith a bronze dagger.",
            "dungeon_mine",
            (3130, 3095),
            (
                _obj("Furnace", ["Smelt"], world=(3134, 3095), distance=4),
                _obj("Anvil", ["Smith"], world=(3134, 3097), distance=4),
            ),
            (_npc("Mining Instructor", ["Talk-to"], world=(3131, 3095)),),
            (),
            (),
            _match_interact("interact_object", "Anvil", action="Smith"),
            add_items=(("Bronze dagger", 1),),
            remove_items=(("Bronze bar", 1),),
        ),
        _Step(
            "leave_mining_stage",
            "Talk to the Mining Instructor to continue to the Combat Instructor.",
            "After smithing the bronze dagger, talk to Dezzick and move to the "
            "combat pit.",
            "dungeon_mine",
            (3130, 3095),
            (_obj("Anvil", ["Smith"], world=(3134, 3097), distance=4),),
            (_npc("Mining Instructor", ["Talk-to"], world=(3131, 3095)),),
            (),
            (),
            _match_interact("interact_npc", "Mining Instructor", action="Talk-to"),
        ),
        _Step(
            "talk_combat_instructor",
            "Talk to the Combat Instructor, Vannaka, in the combat pit.",
            "Vannaka teaches melee and ranged combat. Talk to him to receive a "
            "bronze shortsword and wooden shield.",
            "combat_pit",
            (3130, 3085),
            (
                _obj(
                    "Pit gate",
                    ["Open"],
                    world=(3133, 3086),
                    distance=3,
                    reachable=False,
                ),
            ),
            (
                _npc("Combat Instructor", ["Talk-to"], world=(3131, 3085)),
                _npc("Giant rat", ["Attack"], world=(3134, 3085), category="enemy"),
            ),
            (),
            (),
            _match_interact("interact_npc", "Combat Instructor", action="Talk-to"),
            add_items=(("Bronze shortsword", 1), ("Wooden shield", 1)),
        ),
        _Step(
            "equip_dagger",
            "Equip the bronze dagger in the worn inventory.",
            "Wear the bronze dagger before fighting the giant rat.",
            "combat_pit",
            (3130, 3085),
            (),
            (
                _npc("Combat Instructor", ["Talk-to"], world=(3131, 3085)),
                _npc("Giant rat", ["Attack"], world=(3134, 3085), category="enemy"),
            ),
            (),
            (),
            _match_equip("Bronze dagger"),
            equip_items=("Bronze dagger",),
        ),
        _Step(
            "kill_giant_rat_melee",
            "Attack and defeat a giant rat in the pit using your melee weapon.",
            "Click the giant rat to attack it. After one kill Vannaka moves you "
            "on to the ranged lesson.",
            "combat_pit",
            (3130, 3085),
            (),
            (
                _npc("Combat Instructor", ["Talk-to"], world=(3131, 3085)),
                _npc("Giant rat", ["Attack"], world=(3134, 3085), category="enemy"),
            ),
            (),
            (),
            _match_interact("interact_npc", "Giant rat", action="Attack"),
        ),
        _Step(
            "talk_combat_instructor_ranged",
            "Talk to the Combat Instructor again for the ranged combat lesson.",
            "Vannaka gives you a shortbow and bronze arrows for the ranged lesson.",
            "combat_pit",
            (3130, 3085),
            (),
            (
                _npc("Combat Instructor", ["Talk-to"], world=(3131, 3085)),
                _npc("Giant rat", ["Attack"], world=(3135, 3085), category="enemy"),
            ),
            (),
            (),
            _match_interact("interact_npc", "Combat Instructor", action="Talk-to"),
            add_items=(("Shortbow", 1), ("Bronze arrows", 1)),
        ),
        _Step(
            "kill_giant_rat_ranged",
            "Attack and defeat a giant rat using the shortbow and bronze arrows.",
            "Click the giant rat to attack it with ranged. One kill completes the "
            "combat portion.",
            "combat_pit",
            (3130, 3085),
            (),
            (
                _npc("Combat Instructor", ["Talk-to"], world=(3131, 3085)),
                _npc("Giant rat", ["Attack"], world=(3135, 3085), category="enemy"),
            ),
            (),
            (),
            _match_interact("interact_npc", "Giant rat", action="Attack"),
        ),
        _Step(
            "leave_combat_stage",
            "Talk to the Combat Instructor to finish the combat lesson and continue "
            "to the bank.",
            "Talk to Vannaka one more time, then follow the path to the Tutorial "
            "Island bank.",
            "combat_pit",
            (3130, 3085),
            (),
            (_npc("Combat Instructor", ["Talk-to"], world=(3131, 3085)),),
            (),
            (),
            _match_interact("interact_npc", "Combat Instructor", action="Talk-to"),
        ),
        _Step(
            "talk_account_guide",
            "Talk to the Account Guide in the Tutorial Island bank.",
            "The Account Guide explains account management, bank PINs, bonds "
            "and the poll booth.",
            "tutorial_bank",
            (3140, 3107),
            (
                _obj(
                    "Bank booth",
                    ["Bank"],
                    world=(3142, 3107),
                    distance=2,
                    category="bank",
                ),
                _obj("Poll booth", ["Use"], world=(3143, 3109), distance=3),
            ),
            (_npc("Account Guide", ["Talk-to"], world=(3141, 3108)),),
            (),
            (),
            _match_interact("interact_npc", "Account Guide", action="Talk-to"),
        ),
        _Step(
            "use_bank_booth",
            "Use the bank booth to open your bank.",
            "Click the bank booth to learn how to store items in the bank.",
            "tutorial_bank",
            (3140, 3107),
            (
                _obj(
                    "Bank booth",
                    ["Bank"],
                    world=(3142, 3107),
                    distance=2,
                    category="bank",
                ),
                _obj("Poll booth", ["Use"], world=(3143, 3109), distance=3),
            ),
            (_npc("Account Guide", ["Talk-to"], world=(3141, 3108)),),
            (),
            (),
            _match_interact("interact_object", "Bank booth", action="Bank"),
        ),
        _Step(
            "use_poll_booth",
            "Look at the poll booth to learn how community polls work.",
            "Use the poll booth in the bank as part of the account tutorial.",
            "tutorial_bank",
            (3140, 3107),
            (
                _obj(
                    "Bank booth",
                    ["Bank"],
                    world=(3142, 3107),
                    distance=2,
                    category="bank",
                ),
                _obj("Poll booth", ["Use"], world=(3143, 3109), distance=3),
            ),
            (_npc("Account Guide", ["Talk-to"], world=(3141, 3108)),),
            (),
            (),
            _match_interact("interact_object", "Poll booth", action="Use"),
        ),
        _Step(
            "leave_bank_stage",
            "Talk to the Account Guide to finish the bank lesson and continue to "
            "the chapel.",
            "After visiting the bank and poll booth, talk to the Account Guide "
            "before heading to the chapel.",
            "tutorial_bank",
            (3140, 3107),
            (
                _obj(
                    "Bank booth",
                    ["Bank"],
                    world=(3142, 3107),
                    distance=2,
                    category="bank",
                ),
                _obj("Poll booth", ["Use"], world=(3143, 3109), distance=3),
            ),
            (_npc("Account Guide", ["Talk-to"], world=(3141, 3108)),),
            (),
            (),
            _match_interact("interact_npc", "Account Guide", action="Talk-to"),
        ),
        _Step(
            "talk_prayer_instructor",
            "Talk to Brother Brace, the Prayer Instructor, in the chapel.",
            "Brother Brace teaches the Prayer skill, prayer list and prayer points.",
            "chapel",
            (3155, 3107),
            (_obj("Altar", ["Pray"], world=(3158, 3107), distance=3),),
            (_npc("Brother Brace", ["Talk-to"], world=(3156, 3107)),),
            (),
            (),
            _match_interact("interact_npc", "Brother Brace", action="Talk-to"),
        ),
        _Step(
            "open_prayer_list",
            "Open the Prayer list interface to view your prayers.",
            "Open the Prayer list to see the prayers available to your character.",
            "chapel",
            (3155, 3107),
            (_obj("Altar", ["Pray"], world=(3158, 3107), distance=3),),
            (_npc("Brother Brace", ["Talk-to"], world=(3156, 3107)),),
            ("Prayer list",),
            (),
            _match_interface("Prayer list"),
        ),
        _Step(
            "leave_chapel",
            "Talk to Brother Brace to finish the prayer lesson and continue along "
            "the path.",
            "Talk to Brother Brace, then follow the path toward the Magic building.",
            "chapel",
            (3155, 3107),
            (),
            (_npc("Brother Brace", ["Talk-to"], world=(3156, 3107)),),
            (),
            (),
            _match_interact("interact_npc", "Brother Brace", action="Talk-to"),
        ),
        _Step(
            "talk_ironman_tutor",
            "Talk to Paul, the Ironman tutor, on the path about Ironman Mode.",
            "Paul explains Standard, Hardcore and Ultimate Ironman restrictions.",
            "ironman_path",
            (3165, 3107),
            (),
            (_npc("Ironman tutor", ["Talk-to"], world=(3166, 3107)),),
            (),
            (),
            _match_interact("interact_npc", "Ironman tutor", action="Talk-to"),
        ),
        _Step(
            "enter_magic_house",
            "Follow the path to the final building and open the door to the Magic "
            "Instructor.",
            "Terrova the Magic Instructor is inside the last building on Tutorial Island.",
            "magic_house_door",
            (3175, 3107),
            (_obj("Door", ["Open"], world=(3178, 3107), category="door"),),
            (),
            (),
            (),
            _match_interact("interact_object", "Door", action="Open"),
        ),
        _Step(
            "talk_magic_instructor",
            "Talk to the Magic Instructor, Terrova, in the Magic building.",
            "Terrova teaches Magic and gives you air runes and mind runes.",
            "magic_house",
            (3180, 3107),
            (),
            (
                _npc("Magic Instructor", ["Talk-to"], world=(3181, 3107)),
                _npc("Chicken", ["Attack"], world=(3184, 3107), category="enemy"),
            ),
            (),
            ("Wind Strike",),
            _match_interact("interact_npc", "Magic Instructor", action="Talk-to"),
            add_items=(("Air rune", 5), ("Mind rune", 5)),
        ),
        _Step(
            "cast_wind_strike",
            "Cast Wind Strike on one of the nearby chickens.",
            "Select the Wind Strike spell and cast it on a chicken outside the "
            "Magic building.",
            "magic_house",
            (3180, 3107),
            (),
            (
                _npc("Magic Instructor", ["Talk-to"], world=(3181, 3107)),
                _npc("Chicken", ["Attack"], world=(3184, 3107), category="enemy"),
            ),
            (),
            ("Wind Strike",),
            _match_spell("Wind Strike", "Chicken"),
        ),
        _Step(
            "talk_magic_instructor_exit",
            "Talk to the Magic Instructor to ask how to leave Tutorial Island.",
            "After casting Wind Strike, Terrova explains how to use Lumbridge "
            "Home Teleport to reach the mainland.",
            "magic_house",
            (3180, 3107),
            (),
            (_npc("Magic Instructor", ["Talk-to"], world=(3181, 3107)),),
            (),
            ("Wind Strike", "Lumbridge Home Teleport"),
            _match_interact("interact_npc", "Magic Instructor", action="Talk-to"),
        ),
        _Step(
            "cast_home_teleport",
            "Cast Lumbridge Home Teleport from your spellbook to leave Tutorial "
            "Island and arrive on the mainland.",
            "Use the Lumbridge Home Teleport spell to finish Tutorial Island and "
            "arrive in Lumbridge.",
            "magic_house",
            (3180, 3107),
            (),
            (),
            (),
            ("Lumbridge Home Teleport",),
            _match_spell("Lumbridge Home Teleport", "none"),
        ),
    ]


class TutorialIslandSimulation:
    """Authorized Tutorial Island simulation environment."""

    name = SANDBOX_NAME

    def __init__(
        self,
        *,
        step_index: int = 0,
        inventory: dict[str, int] | None = None,
        equipped: list[str] | None = None,
        cumulative_reward: int = 0,
        verified_progress_count: int = 0,
        last_reward: int | None = None,
        last_feedback: str = "Initialized at the current live-observed stage.",
        history: list[dict[str, Any]] | None = None,
        steps: list[_Step] | None = None,
    ) -> None:
        self.steps = list(steps) if steps is not None else _build_steps()
        self.step_index = int(step_index)
        self.inventory = dict(inventory or {})
        self.equipped = list(equipped or [])
        self.cumulative_reward = int(cumulative_reward)
        self.verified_progress_count = int(verified_progress_count)
        self.last_reward = last_reward
        self.last_feedback = str(last_feedback)
        self.history = list(history or [])

    @property
    def completed(self) -> bool:
        return self.step_index >= len(self.steps)

    @property
    def current_step(self) -> _Step | None:
        if self.completed:
            return None
        return self.steps[self.step_index]

    def _inventory_list(self) -> list[dict[str, Any]]:
        return [
            {"name": name, "quantity": int(quantity)}
            for name, quantity in sorted(self.inventory.items())
            if quantity > 0
        ]

    def _terminal_fields(self) -> dict[str, Any]:
        return {
            "id": "tutorial_island_complete",
            "instruction": (
                "Tutorial Island complete! You have arrived on the mainland in "
                "Lumbridge."
            ),
            "walkthrough": (
                "You have completed every Tutorial Island stage and cast Lumbridge "
                "Home Teleport to reach the mainland."
            ),
            "location": "lumbridge_mainland",
            "player_world": (3222, 3218),
            "objects": (),
            "npcs": (),
            "interfaces": (),
            "spells": (),
        }

    def observation_facts(self) -> dict[str, Any]:
        if self.current_step is not None:
            step = self.current_step
            instruction = step.instruction
            walkthrough = step.walkthrough
            location = step.location
            player_world = step.player_world
            objects = step.objects
            npcs = step.npcs
            interfaces = step.interfaces
            spells = step.spells
            step_id = step.id
        else:
            terminal = self._terminal_fields()
            instruction = terminal["instruction"]
            walkthrough = terminal["walkthrough"]
            location = terminal["location"]
            player_world = terminal["player_world"]
            objects = terminal["objects"]
            npcs = terminal["npcs"]
            interfaces = terminal["interfaces"]
            spells = terminal["spells"]
            step_id = terminal["id"]
        return {
            "simulation": {
                "authorized": True,
                "environment": self.name,
                "step_id": step_id,
                "step_index": self.step_index,
                "steps_total": len(self.steps),
                "completed": self.completed,
                "last_reward": self.last_reward,
                "last_feedback": self.last_feedback,
                "cumulative_reward": self.cumulative_reward,
                "verified_progress_count": self.verified_progress_count,
            },
            "instruction": instruction,
            "walkthrough": walkthrough,
            "walkthrough_overview": WALKTHROUGH_CONTEXT,
            "location": location,
            "player": {
                "world": [int(player_world[0]), int(player_world[1])],
                "plane": 0,
            },
            "objects": [copy.deepcopy(item) for item in objects],
            "npcs": [copy.deepcopy(item) for item in npcs],
            "inventory": self._inventory_list(),
            "equipped": list(self.equipped),
            "interfaces": list(interfaces),
            "spells": list(spells),
            "action_grammar": copy.deepcopy(ACTION_GRAMMAR),
        }

    def observation_envelope(self, facts: dict[str, Any]) -> dict[str, Any]:
        sim = facts["simulation"]
        instruction = facts["instruction"]
        player = facts["player"]
        captured_ms = 1_800_000_000_000 + int(sim["step_index"]) * 1000
        payload = {
            "confidence": 0.95,
            "world": {"logged_in": True, "game_state": "logged_in"},
            "spatial": {
                "position": list(player["world"]),
                "plane": int(player["plane"]),
                "region": str(facts["location"]),
                "reachable": None,
            },
            "signals": {
                "sandbox.completed": bool(sim["completed"]),
                "sandbox.step_index": int(sim["step_index"]),
                "sandbox.steps_total": int(sim["steps_total"]),
                "sandbox.cumulative_reward": int(sim["cumulative_reward"]),
                "sandbox.verified_progress": int(sim["verified_progress_count"]),
                "sandbox.location": str(facts["location"]),
                "sandbox.instruction": instruction,
            },
            "grounding": {
                "providers": {
                    "tutorial_sandbox": {
                        "provider": "tutorial_island_authorized_simulation",
                        "provider_version": SANDBOX_VERSION,
                        "frame_sha256": "0" * 64,
                        "coordinate_space": "simulated_world_tile",
                        "captured_at_ms": captured_ms,
                        "metadata": {
                            "authorized_simulation": True,
                            "step_id": sim["step_id"],
                            "step_index": int(sim["step_index"]),
                            "steps_total": int(sim["steps_total"]),
                        },
                    }
                }
            },
        }
        return observation_envelope(
            observation_id=f"tutorial_sandbox_{sim['step_index']}_{sim['step_id']}",
            sequence=int(sim["step_index"]) + 1,
            source_id="tutorial_island_authorized_simulation",
            provider_version=SANDBOX_VERSION,
            payload=payload,
            captured_at_ms=captured_ms,
            evaluated_at_ms=captured_ms + 100,
            freshness_ttl_ms=5000,
            source_kind="authorized_simulation",
            redacted=True,
        )

    def observe(self, *, observation_id: str | None = None) -> Observation:
        facts = self.observation_facts()
        envelope = self.observation_envelope(facts)
        if observation_id is not None:
            envelope["observation_id"] = observation_id
        return Observation(
            observation_id=str(envelope["observation_id"]),
            source=self.name,
            captured_at_ms=int(envelope["captured_at_ms"]),
            envelope=envelope,
            environment=facts,
            provenance={
                "environment": self.name,
                "authorized_simulation": True,
                "step_index": self.step_index,
            },
        )

    def _valid_action(
        self, fields: dict[str, Any], facts: dict[str, Any]
    ) -> tuple[bool, str]:
        kind = fields["kind"]
        target = fields["target"]
        action = fields["action"]
        item = fields["item"]
        spell = fields["spell"]
        if fields["live_control_allowed"]:
            return False, "live_control_allowed must be false in simulation"
        if kind == "observe":
            return True, ""
        if kind == "interact_npc":
            npcs = facts["npcs"]
            match = next((n for n in npcs if _norm(n["name"]) == target), None)
            if match is None:
                return False, f"no nearby NPC named {target!r}"
            if not match.get("reachable", True):
                return False, f"NPC {match['name']} is not reachable"
            actions = [_norm(a) for a in match.get("actions", [])]
            if not action or action not in actions:
                return False, f"action {action!r} is not available on {match['name']}"
            return True, ""
        if kind == "interact_object":
            objects = facts["objects"]
            match = next((o for o in objects if _norm(o["name"]) == target), None)
            if match is None:
                return False, f"no nearby object named {target!r}"
            if not match.get("reachable", True):
                return False, f"object {match['name']} is not reachable"
            actions = [_norm(a) for a in match.get("actions", [])]
            if not action or action not in actions:
                return False, f"action {action!r} is not available on {match['name']}"
            return True, ""
        if kind == "use_item_on_item":
            inv = {_norm(k) for k, v in self.inventory.items() if v > 0}
            if item not in inv:
                return False, f"item {item!r} is not in the inventory"
            if not target or target not in inv:
                return False, f"target item {target!r} is not in the inventory"
            if item == target:
                return False, "cannot use an item on itself"
            return True, ""
        if kind == "use_item_on_object":
            inv = {_norm(k) for k, v in self.inventory.items() if v > 0}
            if item not in inv:
                return False, f"item {item!r} is not in the inventory"
            objects = facts["objects"]
            match = next((o for o in objects if _norm(o["name"]) == target), None)
            if match is None:
                return False, f"no nearby object named {target!r}"
            if not match.get("reachable", True):
                return False, f"object {match['name']} is not reachable"
            return True, ""
        if kind == "equip_item":
            inv = {_norm(k) for k, v in self.inventory.items() if v > 0}
            if target not in inv:
                return False, f"item {target!r} is not in the inventory"
            return True, ""
        if kind == "open_interface":
            interfaces = {_norm(name) for name in facts["interfaces"]}
            if target not in interfaces:
                return False, f"interface {target!r} is not available"
            return True, ""
        if kind == "cast_spell":
            spells = {_norm(name) for name in facts["spells"]}
            if spell not in spells:
                return False, f"spell {spell!r} is not in the available spellbook"
            target_value = target
            if target_value not in {"", "none", "self"}:
                targets = {_norm(o["name"]) for o in facts["objects"]} | {
                    _norm(n["name"]) for n in facts["npcs"]
                }
                if target_value not in targets:
                    return False, f"spell target {target_value!r} is not nearby"
            return True, ""
        return False, f"unsupported action kind {kind!r}"

    def _apply_effects(self, step: _Step) -> None:
        for name, quantity in step.remove_items:
            self.inventory[name] = int(self.inventory.get(name, 0)) - int(quantity)
            if self.inventory[name] <= 0:
                self.inventory.pop(name, None)
        for name, quantity in step.add_items:
            self.inventory[name] = int(self.inventory.get(name, 0)) + int(quantity)
        for name in step.equip_items:
            if name not in self.equipped:
                self.equipped.append(name)

    def act(self, action: Any) -> dict[str, Any]:
        fields = _action_fields(action)
        previous_step = (
            self.current_step.id if self.current_step else "tutorial_island_complete"
        )
        facts = self.observation_facts()
        valid, reason = self._valid_action(fields, facts)
        accepted = bool(valid)
        advanced = False
        reward = -1 if not valid else 0
        feedback = reason
        new_step_id = previous_step
        if valid and self.completed:
            accepted = True
            reward = 0
            feedback = (
                "Tutorial Island is already complete; no further action is required."
            )
        elif valid and self.current_step is not None:
            step = self.current_step
            if step.matcher(fields, self.inventory, set(self.equipped)):
                self._apply_effects(step)
                self.step_index += 1
                self.verified_progress_count += 1
                self.cumulative_reward += 1
                reward = 1
                advanced = True
                new_step_id = (
                    self.current_step.id
                    if self.current_step is not None
                    else "tutorial_island_complete"
                )
                if self.completed:
                    feedback = (
                        "Verified Tutorial Island completion: final instruction "
                        "advanced and terminal success reached."
                    )
                else:
                    feedback = (
                        f"Verified tutorial progression: completed {step.id}; "
                        f"next objective is {new_step_id}."
                    )
            else:
                accepted = True
                reward = 0
                feedback = (
                    "Action was valid in the environment but did not advance the "
                    "current tutorial objective; no reward."
                )
        self.last_reward = int(reward)
        self.last_feedback = feedback
        record = {
            "sequence": len(self.history) + 1,
            "previous_step_id": previous_step,
            "new_step_id": new_step_id,
            "step_index_before": self.step_index - (1 if advanced else 0),
            "step_index_after": self.step_index,
            "action": fields,
            "accepted": accepted,
            "advanced": advanced,
            "reward": reward,
            "verified_progress": advanced,
            "objective_changed": previous_step != new_step_id,
            "completed": self.completed,
            "feedback": feedback,
        }
        self.history.append(record)
        return record

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "environment": self.name,
            "version": SANDBOX_VERSION,
            "step_index": self.step_index,
            "completed": self.completed,
            "inventory": dict(self.inventory),
            "equipped": list(self.equipped),
            "cumulative_reward": self.cumulative_reward,
            "verified_progress_count": self.verified_progress_count,
            "last_reward": self.last_reward,
            "last_feedback": self.last_feedback,
            "history": list(self.history),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> TutorialIslandSimulation:
        if raw.get("environment") != SANDBOX_NAME:
            raise ValueError("state is not a tutorial island sandbox state")
        return cls(
            step_index=int(raw.get("step_index", 0)),
            inventory=dict(raw.get("inventory") or {}),
            equipped=list(raw.get("equipped") or []),
            cumulative_reward=int(raw.get("cumulative_reward", 0)),
            verified_progress_count=int(raw.get("verified_progress_count", 0)),
            last_reward=raw.get("last_reward"),
            last_feedback=str(raw.get("last_feedback", "")),
            history=list(raw.get("history") or []),
        )


def tutorial_completion_objective() -> ObjectiveSpec:
    """Single terminal predicate objective; instructions drive the agent."""
    completion = {"type": "signal_equals", "name": "sandbox.completed", "value": True}
    return parse_objective(
        {
            "schema_version": 1,
            "objective_id": "tutorial_island_completion_v1",
            "version": "1.0.0",
            "quest_id": "learning_the_ropes",
            "title": "Complete Tutorial Island",
            "description": (
                "Terminal completion predicate only; the current tutorial "
                "instruction and environment observations drive progress."
            ),
            "provenance": "Project-owned authorized Tutorial Island evaluation environment",
            "license": "Project-owned clean-room evaluation objective",
            "preconditions": [
                {"type": "world_equals", "field": "logged_in", "value": True}
            ],
            "steps": [
                {
                    "id": "complete_tutorial_island",
                    "title": "Complete Tutorial Island",
                    "kind": "observe",
                    "action_hint": "Interpret the current tutorial instruction and act.",
                    "completion": completion,
                    "expected_observations": [completion],
                }
            ],
            "completion": completion,
        }
    )


def _independent_verification(environment: TutorialIslandSimulation) -> dict[str, Any]:
    observation = environment.observe()
    objective = tutorial_completion_objective()
    session = ObjectiveSession(objective)
    verification = session.verify(observation)
    return verification.to_dict()


def _status_payload(environment: TutorialIslandSimulation) -> dict[str, Any]:
    observation = environment.observe()
    verification = _independent_verification(environment)
    facts = observation.environment
    return {
        "environment": SANDBOX_NAME,
        "version": SANDBOX_VERSION,
        "completed": environment.completed,
        "independently_verified_completion": verification["verified"],
        "reward": {
            "last_reward": environment.last_reward,
            "cumulative": environment.cumulative_reward,
            "verified_progress_count": environment.verified_progress_count,
        },
        "feedback": environment.last_feedback,
        "instruction": facts["instruction"],
        "walkthrough": facts["walkthrough"],
        "walkthrough_overview": facts["walkthrough_overview"],
        "observation": {
            key: facts[key]
            for key in (
                "simulation",
                "location",
                "player",
                "objects",
                "npcs",
                "inventory",
                "equipped",
                "interfaces",
                "spells",
                "action_grammar",
            )
        },
        "action_result": environment.history[-1] if environment.history else None,
    }


def _export_trajectory(environment: TutorialIslandSimulation) -> dict[str, Any]:
    facts = environment.observation_facts()
    return {
        "schema_version": 1,
        "environment": SANDBOX_NAME,
        "version": SANDBOX_VERSION,
        "completed": environment.completed,
        "independently_verified_completion": _independent_verification(environment)[
            "verified"
        ],
        "summary": {
            "steps_completed": environment.verified_progress_count,
            "steps_total": len(environment.steps),
            "cumulative_reward": environment.cumulative_reward,
            "actions_attempted": len(environment.history),
            "accepted_actions": sum(
                1 for row in environment.history if row["accepted"]
            ),
            "verified_advances": sum(
                1 for row in environment.history if row["verified_progress"]
            ),
            "unchanged_actions": sum(
                1
                for row in environment.history
                if row["accepted"] and not row["verified_progress"]
            ),
            "rejected_actions": sum(
                1 for row in environment.history if not row["accepted"]
            ),
            "final_inventory": environment._inventory_list(),
            "final_equipped": list(environment.equipped),
            "final_location": facts["location"],
            "final_instruction": facts["instruction"],
        },
        "progression": [
            {
                "sequence": row["sequence"],
                "previous_step_id": row["previous_step_id"],
                "new_step_id": row["new_step_id"],
                "action": row["action"],
                "accepted": row["accepted"],
                "verified_progress": row["verified_progress"],
                "reward": row["reward"],
                "objective_changed": row["objective_changed"],
                "completed": row["completed"],
                "feedback": row["feedback"],
            }
            for row in environment.history
        ],
        "state": environment.to_dict(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state",
        default=str(
            Path(__file__).resolve().parent
            / "agent_runtime"
            / "results"
            / "tutorial_sandbox_state.json"
        ),
    )
    parser.add_argument("command", choices=["init", "status", "step", "export"])
    parser.add_argument("action", nargs="?", default=None)
    parser.add_argument("--action-file", default=None)
    parser.add_argument("--output", default=None)
    args = parser.parse_args(argv)
    state_path = Path(args.state)
    if args.command == "init":
        environment = TutorialIslandSimulation()
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(
            json.dumps(environment.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(json.dumps(_status_payload(environment), indent=2, ensure_ascii=False))
        return 0
    if not state_path.is_file():
        raise SystemExit(f"missing sandbox state file {state_path}; run init first")
    environment = TutorialIslandSimulation.from_dict(
        json.loads(state_path.read_text(encoding="utf-8"))
    )
    if args.command == "status":
        print(json.dumps(_status_payload(environment), indent=2, ensure_ascii=False))
        return 0
    if args.command == "step":
        if args.action_file:
            raw_action = Path(args.action_file).read_text(encoding="utf-8")
        elif args.action is not None:
            raw_action = args.action
        else:
            raise SystemExit("step command requires an action JSON object or file")
        try:
            action = json.loads(raw_action)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"invalid action JSON: {exc}") from exc
        result = environment.act(action)
        state_path.write_text(
            json.dumps(environment.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        payload = _status_payload(environment)
        payload["action_result"] = result
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    if args.command == "export":
        payload = _export_trajectory(environment)
        text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            target = Path(args.output)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
            print(json.dumps({"exported": str(target)}, indent=2))
        else:
            print(text)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
