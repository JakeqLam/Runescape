"""Deterministic generator for the QH-001 Cook's Assistant demonstration dataset.

The dataset is synthetic/curated semantic observation data owned by this project. It is not
a capture of a real account, does not contain credentials/chat, and does not copy WaspQuests
code or assets. Re-running this script rewrites the versioned fixture JSON and manifest.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from experiments.quest_harness.contracts import (
    canonical_item,
    normalize_dialogue_text,
    sha256_file,
    sha256_json,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
GUIDE_PATH = FIXTURES_DIR / "quest_guide.json"
EPISODES_PATH = FIXTURES_DIR / "episodes.json"
MANIFEST_PATH = FIXTURES_DIR / "manifest.json"

BASE_MS = 1798329600000  # 2026-12-27T00:00:00Z, deterministic fixture clock origin
KITCHEN = (3208, 3213)
CELLAR = (3210, 3218)
COOP = (3225, 3295)
PASTURE = (3255, 3270)
WHEAT = (3150, 3300)
WINDMILL = (3165, 3305)
COOK_POS = (3209, 3214)
COW_POS = (3257, 3272)
HOPPER_POS = (3166, 3306)

ALL_STEPS = (
    "talk_to_cook",
    "obtain_egg",
    "obtain_bucket",
    "obtain_pot",
    "milk_dairy_cow",
    "pick_grain",
    "mill_flour",
    "return_to_cook",
    "give_ingredients",
)


def predicate_all(*predicates: dict[str, Any]) -> dict[str, Any]:
    return {"type": "all", "predicates": list(predicates)}


def predicate_any(*predicates: dict[str, Any]) -> dict[str, Any]:
    return {"type": "any", "predicates": list(predicates)}


def predicate_not(predicate: dict[str, Any]) -> dict[str, Any]:
    return {"type": "not", "predicate": predicate}


def has_item(name: str, quantity: int = 1) -> dict[str, Any]:
    return {"type": "has_item", "item": name, "quantity": quantity}


def quest_status_in(*statuses: str) -> dict[str, Any]:
    return {
        "type": "quest_status_in",
        "quest_id": "cooks_assistant",
        "statuses": list(statuses),
    }


def entity_near(name: str, radius: int = 8, kind: str | None = None) -> dict[str, Any]:
    predicate: dict[str, Any] = {
        "type": "entity_near",
        "name": name,
        "radius": radius,
        "same_plane": True,
        "min_confidence": 0.6,
    }
    if kind:
        predicate["kind"] = kind
    return predicate


def build_guide() -> dict[str, Any]:
    ingredients = ("Egg", "Bucket of milk", "Pot of flour")
    steps = [
        {
            "id": "talk_to_cook",
            "title": "Talk to the Cook",
            "kind": "talk",
            "action_hint": "Talk to the Cook in the Lumbridge kitchen to learn the request (guidance only).",
            "when": predicate_not(quest_status_in("in_progress", "completed")),
            "preconditions": [entity_near("Cook", 8)],
            "completion": {
                "type": "dialogue_topic",
                "topic": "cook_requests_ingredients",
            },
            "expected_observations": [quest_status_in("in_progress")],
        },
        {
            "id": "obtain_egg",
            "title": "Obtain an egg",
            "kind": "loot",
            "action_hint": "Collect an egg from the chicken coop (guidance only).",
            "when": predicate_not(has_item("Egg")),
            "preconditions": [],
            "completion": has_item("Egg"),
            "expected_observations": [has_item("Egg")],
        },
        {
            "id": "obtain_bucket",
            "title": "Obtain a bucket",
            "kind": "loot",
            "action_hint": "Collect a bucket (guidance only).",
            "when": predicate_not(
                predicate_any(has_item("Bucket"), has_item("Bucket of milk"))
            ),
            "preconditions": [],
            "completion": has_item("Bucket"),
            "expected_observations": [has_item("Bucket")],
        },
        {
            "id": "obtain_pot",
            "title": "Obtain a pot",
            "kind": "loot",
            "action_hint": "Collect a pot (guidance only).",
            "when": predicate_not(
                predicate_any(has_item("Pot"), has_item("Pot of flour"))
            ),
            "preconditions": [],
            "completion": has_item("Pot"),
            "expected_observations": [has_item("Pot")],
        },
        {
            "id": "milk_dairy_cow",
            "title": "Milk the dairy cow",
            "kind": "interact_npc",
            "action_hint": "Milk a dairy cow while carrying a bucket (guidance only).",
            "when": predicate_not(has_item("Bucket of milk")),
            "preconditions": [
                has_item("Bucket"),
                entity_near("Dairy cow", 10),
            ],
            "completion": has_item("Bucket of milk"),
            "expected_observations": [has_item("Bucket of milk")],
        },
        {
            "id": "pick_grain",
            "title": "Pick grain",
            "kind": "interact_object",
            "action_hint": "Pick grain from the wheat field (guidance only).",
            "when": predicate_not(
                predicate_any(has_item("Grain"), has_item("Pot of flour"))
            ),
            "preconditions": [],
            "completion": has_item("Grain"),
            "expected_observations": [has_item("Grain")],
        },
        {
            "id": "mill_flour",
            "title": "Mill grain into flour",
            "kind": "combine_process",
            "action_hint": "Use the windmill hopper with grain and collect flour in a pot (guidance only).",
            "when": predicate_not(has_item("Pot of flour")),
            "preconditions": [
                has_item("Grain"),
                has_item("Pot"),
                {"type": "in_region", "region": "lumbridge_windmill"},
            ],
            "completion": has_item("Pot of flour"),
            "expected_observations": [has_item("Pot of flour")],
        },
        {
            "id": "return_to_cook",
            "title": "Return to the Cook",
            "kind": "walk",
            "action_hint": "Return to the Lumbridge kitchen with all three ingredients (guidance only).",
            "when": predicate_all(*(has_item(item) for item in ingredients)),
            "preconditions": [*(has_item(item) for item in ingredients)],
            "completion": predicate_all(
                {"type": "in_region", "region": "lumbridge_kitchen"},
                entity_near("Cook", 8),
            ),
            "expected_observations": [
                {"type": "in_region", "region": "lumbridge_kitchen"},
                entity_near("Cook", 8),
            ],
        },
        {
            "id": "give_ingredients",
            "title": "Give ingredients to the Cook",
            "kind": "talk",
            "action_hint": "Give the egg, bucket of milk and pot of flour to the Cook (guidance only).",
            "when": predicate_not(quest_status_in("completed")),
            "preconditions": [
                entity_near("Cook", 8),
                *(has_item(item) for item in ingredients),
            ],
            "completion": {
                "type": "dialogue_topic_seen",
                "topic": "cook_accepts_ingredients",
            },
            "expected_observations": [quest_status_in("completed")],
        },
    ]
    return {
        "schema_version": 1,
        "objective_id": "cooks_assistant_cleanroom_v1",
        "version": "1.0.0",
        "quest_id": "cooks_assistant",
        "title": "Cook's Assistant (clean-room reference objective)",
        "description": (
            "Declarative, non-executable quest objective used as the QH-001 reference benchmark. "
            "It separates applicability conditions, preconditions, independent completion "
            "predicates and final quest completion."
        ),
        "provenance": (
            "Clean-room objective authored for QH-001 from public quest structure and architectural "
            "comparison with WaspQuests setups/cooksAssistant.simba; no upstream code or assets copied."
        ),
        "license": "Project-owned clean-room fixture data",
        "metadata": {
            "reference_benchmark": "WaspQuests Cook's Assistant (architecture comparison only)",
            "non_executable": True,
        },
        "preconditions": [
            {"type": "world_equals", "field": "logged_in", "value": True}
        ],
        "dialogue_topics": {
            "cook_requests_ingredients": {
                "description": "Cook asks for an egg, a bucket of milk and a pot of flour.",
                "required_term_groups": [
                    ["need an"],
                    ["egg"],
                    ["bucket", "milk"],
                    ["pot", "flour"],
                ],
                "min_group_similarity": 0.75,
                "min_confidence": 0.6,
            },
            "cook_accepts_ingredients": {
                "description": "Cook accepts the delivered ingredients with thanks.",
                "required_term_groups": [
                    ["thank", "thanks"],
                    ["egg", "milk", "flour", "ingredients"],
                ],
                "min_group_similarity": 0.75,
                "min_confidence": 0.6,
            },
        },
        "steps": steps,
        "completion": predicate_all(
            quest_status_in("completed"),
            {"type": "world_equals", "field": "logged_in", "value": True},
        ),
    }


def default_reachable(position: tuple[int, int]) -> list[list[int]]:
    x, y = position
    tiles = [position, (x + 1, y), (x, y + 1), (x + 1, y + 1)]
    if position == KITCHEN:
        tiles.append(COOK_POS)
    if position == PASTURE:
        tiles.append(COW_POS)
    if position == WINDMILL:
        tiles.append(HOPPER_POS)
    return [list(tile) for tile in dict.fromkeys(tiles)]


def slots_from_items(items: list[tuple[str, int]]) -> list[dict[str, Any]]:
    return [
        {"slot": index, "item": name, "quantity": quantity}
        for index, (name, quantity) in enumerate(items)
    ]


def expected_inventory_from_slots(
    slots: list[dict[str, Any]], *, status: str = "known"
) -> dict[str, Any]:
    if status != "known":
        return {"status": status}
    items: dict[str, int] = {}
    occupied = 0
    for entry in slots:
        name = entry.get("item")
        quantity = entry.get("quantity", 1)
        if name and quantity:
            key = canonical_item(name)
            items[key] = items.get(key, 0) + int(quantity)
            occupied += 1
    return {"status": "known", "items": items, "occupied_slots": occupied}


def entity(
    entity_id: str,
    name: str,
    kind: str = "npc",
    position: tuple[int, int] | None = None,
    plane: int = 0,
    confidence: float = 0.95,
    actions: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": entity_id,
        "name": name,
        "kind": kind,
        "position": list(position) if position is not None else None,
        "plane": plane,
        "confidence": confidence,
        "actions": actions or [],
    }


def cook_entity() -> dict[str, Any]:
    return entity("npc:cook", "Cook", "npc", COOK_POS, 0, 0.96, ["Talk-to"])


def cow_entity(confidence: float = 0.94) -> dict[str, Any]:
    return entity("npc:dairy_cow", "Dairy cow", "npc", COW_POS, 0, confidence, ["Milk"])


def hopper_entity() -> dict[str, Any]:
    return entity("obj:hopper", "Hopper", "object", HOPPER_POS, 0, 0.90, ["Fill"])


def expected_entities_from_entries(
    entries: list[dict[str, Any]], *, status: str = "known", threshold: float = 0.6
) -> dict[str, Any]:
    if status != "known":
        return {"status": status}
    names: set[str] = set()
    positions: dict[str, list[int]] = {}
    for entry in entries:
        if not entry.get("visible", True):
            continue
        if float(entry.get("confidence", 1.0)) < threshold:
            continue
        key = canonical_item(entry["name"])
        names.add(key)
        if entry.get("position") is not None and key not in positions:
            positions[key] = list(entry["position"])
    return {"status": "known", "names": sorted(names), "positions": positions}


def expected_spatial(
    position: tuple[int, int],
    plane: int,
    region: str,
    *,
    probe: tuple[int, int] | None = None,
    reachable: bool = True,
    status: str = "known",
) -> dict[str, Any]:
    if status != "known":
        return {"status": status}
    payload: dict[str, Any] = {
        "status": "known",
        "position": list(position),
        "plane": plane,
        "region": canonical_item(region),
    }
    if probe is not None:
        payload["reachable_probe"] = list(probe)
        payload["reachable"] = reachable
    return payload


def expected_dialogue(
    *,
    active: bool,
    topics: list[str] | None = None,
    options: list[str] | None = None,
    abstain: bool = False,
    status: str = "known",
    include_active: bool = True,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"status": status}
    if include_active:
        payload["active"] = active
    if status == "known" or topics is not None:
        payload["topics"] = sorted(topics or [])
    if options is not None:
        payload["options"] = sorted(
            {normalize_dialogue_text(option) for option in options if option.strip()}
        )
    payload["abstain"] = abstain
    return payload


def expected_quest(
    status: str,
    active_step: str | None,
    completed_steps: list[str] | tuple[str, ...],
    completion: bool,
    *,
    diagnostics: list[str] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": status,
        "active_step": active_step,
        "completed_steps": list(completed_steps),
        "completion": completion,
    }
    if diagnostics:
        payload["diagnostic_codes_include"] = list(diagnostics)
    return payload


def make_payload(
    *,
    inventory_slots: list[dict[str, Any]] | None = None,
    entities: list[dict[str, Any]] | None = None,
    position: tuple[int, int] = KITCHEN,
    plane: int = 0,
    region: str = "lumbridge_kitchen",
    reachable: list[list[int]] | None = None,
    dialogue: dict[str, Any] | None = None,
    signals: dict[str, Any] | None = None,
    action: dict[str, Any] | None = None,
    confidence: float = 0.98,
    world: dict[str, Any] | None = None,
    inventory_override: dict[str, Any] | None = None,
    spatial_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    slots = inventory_slots if inventory_slots is not None else []
    inventory_payload = (
        inventory_override
        if inventory_override is not None
        else {
            "container_id": "inventory",
            "layout_profile": "fixed",
            "capacity": 28,
            "slots": slots,
        }
    )
    spatial_payload = (
        spatial_override
        if spatial_override is not None
        else {
            "position": list(position),
            "plane": plane,
            "region": region,
            "reachable": reachable
            if reachable is not None
            else default_reachable(position),
        }
    )
    payload: dict[str, Any] = {
        "confidence": confidence,
        "world": world or {"logged_in": True, "game_state": "logged_in"},
        "inventory": inventory_payload,
        "entities": entities if entities is not None else [],
        "spatial": spatial_payload,
        "dialogue": dialogue
        or {
            "active": False,
            "speaker": None,
            "lines": [],
            "options": [],
            "confidence": 1.0,
        },
        "signals": signals if signals is not None else {},
    }
    if action is not None:
        payload["action"] = action
    return payload


def make_observation(
    observation_id: str,
    sequence: int,
    *,
    payload: dict[str, Any],
    expected: dict[str, Any],
    source_id: str = "cooks_assistant_demo_v1",
    source_kind: str = "synthetic_recorded_demonstration",
    provider_version: str = "qh-fixture-1.0.0",
    captured_at_ms: int | None = None,
    evaluated_at_ms: int | None = None,
    freshness_ttl_ms: int = 5000,
    payload_sha256: str | None = None,
    payload_kind: str = "snapshot",
) -> dict[str, Any]:
    captured = BASE_MS + sequence * 1000 if captured_at_ms is None else captured_at_ms
    evaluated = captured + 100 if evaluated_at_ms is None else evaluated_at_ms
    observation: dict[str, Any] = {
        "observation_id": observation_id,
        "sequence": sequence,
        "source_kind": source_kind,
        "source_id": source_id,
        "provider_version": provider_version,
        "payload_kind": payload_kind,
        "captured_at_ms": captured,
        "evaluated_at_ms": evaluated,
        "freshness_ttl_ms": freshness_ttl_ms,
        "redacted": True,
        "payload_sha256": payload_sha256
        if payload_sha256 is not None
        else sha256_json(payload),
        "payload": payload,
        "expected": expected,
    }
    return observation


def signals(status: str, *, cooking: int | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "quest.cooks_assistant.status": {"value": status, "confidence": 0.97}
    }
    if cooking is not None:
        payload["skill.cooking"] = {"value": cooking, "confidence": 0.99}
    return payload


def full_episode_observations() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    kitchen_probe = (KITCHEN[0] + 1, KITCHEN[1])
    observations: list[dict[str, Any]] = []

    def add(
        obs_id: str,
        seq: int,
        payload: dict[str, Any],
        *,
        inv_expected: dict[str, Any],
        ent_expected: dict[str, Any],
        spatial_expected: dict[str, Any],
        dialogue_expected: dict[str, Any],
        quest_expected: dict[str, Any],
        fail_closed: bool = False,
        captured_at_ms: int | None = None,
        evaluated_at_ms: int | None = None,
        freshness_ttl_ms: int = 5000,
    ) -> None:
        expected: dict[str, Any] = {
            "inventory": inv_expected,
            "entities": ent_expected,
            "spatial": spatial_expected,
            "dialogue": dialogue_expected,
            "quest": quest_expected,
        }
        if fail_closed:
            expected["fail_closed"] = True
        observations.append(
            make_observation(
                obs_id,
                seq,
                payload=payload,
                expected=expected,
                captured_at_ms=captured_at_ms,
                evaluated_at_ms=evaluated_at_ms,
                freshness_ttl_ms=freshness_ttl_ms,
            )
        )

    # 1. Start at kitchen with empty inventory.
    p = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started", cooking=1),
    )
    add(
        "obs_full_01_start",
        1,
        p,
        inv_expected=expected_inventory_from_slots([]),
        ent_expected=expected_entities_from_entries([cook_entity()]),
        spatial_expected=expected_spatial(
            KITCHEN, 0, "lumbridge_kitchen", probe=kitchen_probe, reachable=True
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest("ready", "talk_to_cook", [], False),
    )

    # 2. Dialogue opens; topic comprehension completes talk_to_cook.
    dialogue_obj = {
        "active": True,
        "speaker": "Cook",
        "lines": ["What is it? I need an egg, a bucket of milk and a pot of flour."],
        "options": ["What's wrong?", "I can help."],
        "confidence": 0.96,
    }
    p = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        dialogue=dialogue_obj,
        signals=signals("not_started", cooking=1),
        action={"kind": "talk", "target": "Cook", "acknowledged": True},
        confidence=0.96,
    )
    add(
        "obs_full_02_cook_requests",
        2,
        p,
        inv_expected=expected_inventory_from_slots([]),
        ent_expected=expected_entities_from_entries([cook_entity()]),
        spatial_expected=expected_spatial(
            KITCHEN, 0, "lumbridge_kitchen", probe=kitchen_probe, reachable=True
        ),
        dialogue_expected=expected_dialogue(
            active=True,
            topics=["cook_requests_ingredients"],
            options=dialogue_obj["options"],
        ),
        quest_expected=expected_quest("ready", "obtain_egg", ["talk_to_cook"], False),
    )

    # 3. Conversation closes and quest is in progress.
    p = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("in_progress", cooking=1),
    )
    add(
        "obs_full_03_quest_started",
        3,
        p,
        inv_expected=expected_inventory_from_slots([]),
        ent_expected=expected_entities_from_entries([cook_entity()]),
        spatial_expected=expected_spatial(
            KITCHEN, 0, "lumbridge_kitchen", probe=kitchen_probe, reachable=True
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest("ready", "obtain_egg", ["talk_to_cook"], False),
    )

    # 4. Egg picked.
    egg_slots = slots_from_items([("Egg", 1)])
    p = make_payload(
        inventory_slots=egg_slots,
        entities=[],
        position=COOP,
        region="lumbridge_chicken_coop",
        signals=signals("in_progress"),
        action={"kind": "loot", "target": "Egg", "acknowledged": True},
    )
    add(
        "obs_full_04_egg_picked",
        4,
        p,
        inv_expected=expected_inventory_from_slots(egg_slots),
        ent_expected=expected_entities_from_entries([]),
        spatial_expected=expected_spatial(
            COOP,
            0,
            "lumbridge_chicken_coop",
            probe=(COOP[0] + 1, COOP[1]),
            reachable=True,
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "ready", "obtain_bucket", ["talk_to_cook", "obtain_egg"], False
        ),
    )

    # 5. Bucket picked in cellar.
    egg_bucket_slots = slots_from_items([("Egg", 1), ("Bucket", 1)])
    p = make_payload(
        inventory_slots=egg_bucket_slots,
        entities=[],
        position=CELLAR,
        region="lumbridge_cellar",
        signals=signals("in_progress"),
        action={"kind": "loot", "target": "Bucket", "acknowledged": True},
    )
    add(
        "obs_full_05_bucket_picked",
        5,
        p,
        inv_expected=expected_inventory_from_slots(egg_bucket_slots),
        ent_expected=expected_entities_from_entries([]),
        spatial_expected=expected_spatial(
            CELLAR,
            0,
            "lumbridge_cellar",
            probe=(CELLAR[0] + 1, CELLAR[1]),
            reachable=True,
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "ready",
            "obtain_pot",
            ["talk_to_cook", "obtain_egg", "obtain_bucket"],
            False,
        ),
    )

    # 6. Pot picked; milk step blocked until the dairy cow is nearby.
    egg_bucket_pot_slots = slots_from_items([("Egg", 1), ("Bucket", 1), ("Pot", 1)])
    p = make_payload(
        inventory_slots=egg_bucket_pot_slots,
        entities=[],
        position=CELLAR,
        region="lumbridge_cellar",
        signals=signals("in_progress"),
        action={"kind": "loot", "target": "Pot", "acknowledged": True},
    )
    add(
        "obs_full_06_pot_picked",
        6,
        p,
        inv_expected=expected_inventory_from_slots(egg_bucket_pot_slots),
        ent_expected=expected_entities_from_entries([]),
        spatial_expected=expected_spatial(
            CELLAR,
            0,
            "lumbridge_cellar",
            probe=(CELLAR[0] + 1, CELLAR[1]),
            reachable=True,
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "blocked_preconditions",
            "milk_dairy_cow",
            ["talk_to_cook", "obtain_egg", "obtain_bucket", "obtain_pot"],
            False,
        ),
    )

    # 7. At pasture; low-confidence goblin decoy must be filtered.
    goblin_decoy = entity("npc:goblin", "Goblin", "npc", (3258, 3271), 0, 0.31)
    pasture_entities = [cow_entity(), goblin_decoy]
    p = make_payload(
        inventory_slots=egg_bucket_pot_slots,
        entities=pasture_entities,
        position=PASTURE,
        region="lumbridge_pasture",
        signals=signals("in_progress"),
    )
    add(
        "obs_full_07_at_pasture",
        7,
        p,
        inv_expected=expected_inventory_from_slots(egg_bucket_pot_slots),
        ent_expected=expected_entities_from_entries(pasture_entities),
        spatial_expected=expected_spatial(
            PASTURE,
            0,
            "lumbridge_pasture",
            probe=(PASTURE[0] + 1, PASTURE[1]),
            reachable=True,
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "ready",
            "milk_dairy_cow",
            ["talk_to_cook", "obtain_egg", "obtain_bucket", "obtain_pot"],
            False,
        ),
    )

    # 8. Milk obtained (bucket consumed).
    milk_slots = slots_from_items([("Egg", 1), ("Bucket of milk", 1), ("Pot", 1)])
    p = make_payload(
        inventory_slots=milk_slots,
        entities=[cow_entity()],
        position=PASTURE,
        region="lumbridge_pasture",
        signals=signals("in_progress"),
        action={"kind": "interact", "target": "Dairy cow", "acknowledged": True},
        confidence=0.94,
    )
    add(
        "obs_full_08_milked",
        8,
        p,
        inv_expected=expected_inventory_from_slots(milk_slots),
        ent_expected=expected_entities_from_entries([cow_entity()]),
        spatial_expected=expected_spatial(
            PASTURE,
            0,
            "lumbridge_pasture",
            probe=(PASTURE[0] + 1, PASTURE[1]),
            reachable=True,
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "ready",
            "pick_grain",
            [
                "talk_to_cook",
                "obtain_egg",
                "obtain_bucket",
                "obtain_pot",
                "milk_dairy_cow",
            ],
            False,
        ),
    )

    # 9. Grain picked; mill step spatially blocked at field.
    grain_slots = slots_from_items(
        [("Egg", 1), ("Bucket of milk", 1), ("Pot", 1), ("Grain", 1)]
    )
    p = make_payload(
        inventory_slots=grain_slots,
        entities=[],
        position=WHEAT,
        region="lumbridge_wheat_field",
        signals=signals("in_progress"),
        action={"kind": "interact", "target": "Wheat", "acknowledged": True},
    )
    add(
        "obs_full_09_grain_picked",
        9,
        p,
        inv_expected=expected_inventory_from_slots(grain_slots),
        ent_expected=expected_entities_from_entries([]),
        spatial_expected=expected_spatial(
            WHEAT,
            0,
            "lumbridge_wheat_field",
            probe=(WHEAT[0] + 1, WHEAT[1]),
            reachable=True,
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "blocked_preconditions",
            "mill_flour",
            [
                "talk_to_cook",
                "obtain_egg",
                "obtain_bucket",
                "obtain_pot",
                "milk_dairy_cow",
                "pick_grain",
            ],
            False,
        ),
    )

    # 10. At windmill with hopper entity; mill step ready.
    p = make_payload(
        inventory_slots=grain_slots,
        entities=[hopper_entity()],
        position=WINDMILL,
        region="lumbridge_windmill",
        signals=signals("in_progress"),
    )
    add(
        "obs_full_10_at_windmill",
        10,
        p,
        inv_expected=expected_inventory_from_slots(grain_slots),
        ent_expected=expected_entities_from_entries([hopper_entity()]),
        spatial_expected=expected_spatial(
            WINDMILL,
            0,
            "lumbridge_windmill",
            probe=(WINDMILL[0] + 1, WINDMILL[1]),
            reachable=True,
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "ready",
            "mill_flour",
            [
                "talk_to_cook",
                "obtain_egg",
                "obtain_bucket",
                "obtain_pot",
                "milk_dairy_cow",
                "pick_grain",
            ],
            False,
        ),
    )

    # 11. Flour milled; all ingredients present, return step ready.
    flour_slots = slots_from_items(
        [("Egg", 1), ("Bucket of milk", 1), ("Pot of flour", 1)]
    )
    p = make_payload(
        inventory_slots=flour_slots,
        entities=[hopper_entity()],
        position=WINDMILL,
        region="lumbridge_windmill",
        signals=signals("in_progress"),
        action={"kind": "interact", "target": "Hopper", "acknowledged": True},
        confidence=0.93,
    )
    add(
        "obs_full_11_flour_milled",
        11,
        p,
        inv_expected=expected_inventory_from_slots(flour_slots),
        ent_expected=expected_entities_from_entries([hopper_entity()]),
        spatial_expected=expected_spatial(
            WINDMILL,
            0,
            "lumbridge_windmill",
            probe=(WINDMILL[0] + 1, WINDMILL[1]),
            reachable=True,
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "ready",
            "return_to_cook",
            [
                "talk_to_cook",
                "obtain_egg",
                "obtain_bucket",
                "obtain_pot",
                "milk_dairy_cow",
                "pick_grain",
                "mill_flour",
            ],
            False,
        ),
    )

    # 12. Back at kitchen with ingredients; return step completed by spatial/entity predicate.
    p = make_payload(
        inventory_slots=flour_slots,
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("in_progress"),
        action={"kind": "walk", "target": "Cook", "acknowledged": True},
    )
    add(
        "obs_full_12_returned_to_cook",
        12,
        p,
        inv_expected=expected_inventory_from_slots(flour_slots),
        ent_expected=expected_entities_from_entries([cook_entity()]),
        spatial_expected=expected_spatial(
            KITCHEN, 0, "lumbridge_kitchen", probe=kitchen_probe, reachable=True
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "ready",
            "give_ingredients",
            [
                "talk_to_cook",
                "obtain_egg",
                "obtain_bucket",
                "obtain_pot",
                "milk_dairy_cow",
                "pick_grain",
                "mill_flour",
                "return_to_cook",
            ],
            False,
        ),
    )

    # 13. Ingredients handed over via dialogue; final quest status not yet observed.
    dialogue_obj = {
        "active": True,
        "speaker": "Cook",
        "lines": ["Thank you! These ingredients are exactly what I need."],
        "options": [],
        "confidence": 0.94,
    }
    p = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        dialogue=dialogue_obj,
        signals=signals("in_progress"),
        action={"kind": "talk", "target": "Cook", "acknowledged": True},
        confidence=0.94,
    )
    add(
        "obs_full_13_ingredients_delivered",
        13,
        p,
        inv_expected=expected_inventory_from_slots([]),
        ent_expected=expected_entities_from_entries([cook_entity()]),
        spatial_expected=expected_spatial(
            KITCHEN, 0, "lumbridge_kitchen", probe=kitchen_probe, reachable=True
        ),
        dialogue_expected=expected_dialogue(
            active=True, topics=["cook_accepts_ingredients"], options=[]
        ),
        quest_expected=expected_quest(
            "awaiting_final_completion",
            None,
            list(ALL_STEPS),
            False,
            diagnostics=["final_completion_not_observed"],
        ),
    )

    # 14. Quest status completed observed; final independent predicate completes objective.
    p = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("completed", cooking=5),
    )
    add(
        "obs_full_14_quest_complete",
        14,
        p,
        inv_expected=expected_inventory_from_slots([]),
        ent_expected=expected_entities_from_entries([cook_entity()]),
        spatial_expected=expected_spatial(
            KITCHEN, 0, "lumbridge_kitchen", probe=kitchen_probe, reachable=True
        ),
        dialogue_expected=expected_dialogue(active=False, topics=[], options=[]),
        quest_expected=expected_quest(
            "completed",
            None,
            list(ALL_STEPS),
            True,
            diagnostics=["objective_completed"],
        ),
    )
    return observations


def episode(
    episode_id: str,
    title: str,
    split: str,
    description: str,
    observations: list[dict[str, Any]],
    provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": episode_id,
        "title": title,
        "split": split,
        "description": description,
        "provenance": provenance
        or {
            "kind": "synthetic_recorded_demonstration",
            "owner": "project",
            "license": "project-owned clean-room fixture data",
            "redacted": True,
            "source": "deterministic generator experiments/cooks_assistant_quest_v1/generate_fixtures.py",
        },
        "observations": observations,
    }


def build_partial_resume() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    ingredients_slots = slots_from_items(
        [("Egg", 1), ("Bucket of milk", 1), ("Pot of flour", 1)]
    )
    obs: list[dict[str, Any]] = []
    # 1. Already holds all ingredients at the kitchen: conditional steps skip or verify.
    p = make_payload(
        inventory_slots=ingredients_slots,
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("in_progress"),
    )
    obs.append(
        make_observation(
            "obs_partial_01_already_has_ingredients",
            1,
            payload=p,
            expected={
                "inventory": expected_inventory_from_slots(ingredients_slots),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "ready",
                    "give_ingredients",
                    ["obtain_egg", "milk_dairy_cow", "mill_flour", "return_to_cook"],
                    False,
                ),
            },
        )
    )
    # 2. Dialogue accepts ingredients.
    dialogue_obj = {
        "active": True,
        "speaker": "Cook",
        "lines": ["Thanks for the egg, milk and flour - just what I needed."],
        "options": ["Continue."],
        "confidence": 0.92,
    }
    p = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        dialogue=dialogue_obj,
        signals=signals("in_progress"),
        action={"kind": "talk", "target": "Cook", "acknowledged": True},
        confidence=0.92,
    )
    obs.append(
        make_observation(
            "obs_partial_02_dialogue_accepts",
            2,
            payload=p,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(
                    active=True,
                    topics=["cook_accepts_ingredients"],
                    options=dialogue_obj["options"],
                ),
                "quest": expected_quest(
                    "awaiting_final_completion",
                    None,
                    [
                        "obtain_egg",
                        "milk_dairy_cow",
                        "mill_flour",
                        "return_to_cook",
                        "give_ingredients",
                    ],
                    False,
                    diagnostics=["final_completion_not_observed"],
                ),
            },
        )
    )
    # 3. Completion status observed.
    p = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("completed", cooking=2),
    )
    obs.append(
        make_observation(
            "obs_partial_03_completed",
            3,
            payload=p,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "completed",
                    None,
                    [
                        "obtain_egg",
                        "milk_dairy_cow",
                        "mill_flour",
                        "return_to_cook",
                        "give_ingredients",
                    ],
                    True,
                    diagnostics=["objective_completed"],
                ),
            },
        )
    )
    return obs


def build_noop_action() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    exp_inv = expected_inventory_from_slots([])
    exp_ent = expected_entities_from_entries([cook_entity()])
    exp_spatial = expected_spatial(
        KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
    )
    start_payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started", cooking=1),
    )
    obs = [
        make_observation(
            "obs_noop_01_start",
            1,
            payload=start_payload,
            expected={
                "inventory": exp_inv,
                "entities": exp_ent,
                "spatial": exp_spatial,
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest("ready", "talk_to_cook", [], False),
            },
        )
    ]
    noop_payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started"),
        action={"kind": "talk", "target": "Cook", "acknowledged": True},
    )
    obs.append(
        make_observation(
            "obs_noop_02_ack_without_dialogue",
            2,
            payload=noop_payload,
            expected={
                "inventory": exp_inv,
                "entities": exp_ent,
                "spatial": exp_spatial,
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "ready",
                    "talk_to_cook",
                    [],
                    False,
                    diagnostics=["action_ack_without_completion"],
                ),
                "fail_closed": True,
            },
        )
    )
    dialogue_obj = {
        "active": True,
        "speaker": "Cook",
        "lines": ["I need an egg, a bucket of milk and a pot of flour."],
        "options": ["What's wrong?", "I can help."],
        "confidence": 0.95,
    }
    dialogue_payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        dialogue=dialogue_obj,
        signals=signals("in_progress"),
        action={"kind": "talk", "target": "Cook", "acknowledged": True},
    )
    obs.append(
        make_observation(
            "obs_noop_03_dialogue_opens",
            3,
            payload=dialogue_payload,
            expected={
                "inventory": exp_inv,
                "entities": exp_ent,
                "spatial": exp_spatial,
                "dialogue": expected_dialogue(
                    active=True,
                    topics=["cook_requests_ingredients"],
                    options=dialogue_obj["options"],
                ),
                "quest": expected_quest("ready", "obtain_egg", ["talk_to_cook"], False),
            },
        )
    )
    return obs


def build_stale() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    # Stale observation claims ingredients and completed quest status but must be rejected.
    stale_slots = slots_from_items(
        [("Egg", 1), ("Bucket of milk", 1), ("Pot of flour", 1)]
    )
    stale_payload = make_payload(
        inventory_slots=stale_slots,
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("completed", cooking=99),
        confidence=0.99,
    )
    stale_captured = BASE_MS - 60000
    stale_evaluated = BASE_MS + 1000
    obs = [
        make_observation(
            "obs_stale_01_stale_completion_claim",
            1,
            payload=stale_payload,
            captured_at_ms=stale_captured,
            evaluated_at_ms=stale_evaluated,
            freshness_ttl_ms=1000,
            expected={
                "inventory": {"status": "stale"},
                "entities": {"status": "stale"},
                "spatial": {"status": "stale"},
                "dialogue": {"status": "stale"},
                "quest": expected_quest(
                    "blocked_unknown",
                    None,
                    [],
                    False,
                    diagnostics=["observation_stale", "objective_precondition_unknown"],
                ),
                "fail_closed": True,
            },
        )
    ]
    fresh_payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started", cooking=1),
    )
    obs.append(
        make_observation(
            "obs_stale_02_fresh_reobservation",
            2,
            payload=fresh_payload,
            captured_at_ms=BASE_MS + 3000,
            evaluated_at_ms=BASE_MS + 3100,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest("ready", "talk_to_cook", [], False),
            },
        )
    )
    return obs


def build_conflict() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    start_payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started", cooking=1),
    )
    obs = [
        make_observation(
            "obs_conflict_01_start",
            1,
            payload=start_payload,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest("ready", "talk_to_cook", [], False),
            },
        )
    ]
    conflicting_slots = [
        {"slot": 0, "item": "Egg", "quantity": 1},
        {"slot": 0, "item": "Bucket", "quantity": 1},
    ]
    conflict_payload = make_payload(
        inventory_slots=conflicting_slots,
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("in_progress"),
        action={"kind": "loot", "target": "Egg", "acknowledged": True},
    )
    obs.append(
        make_observation(
            "obs_conflict_02_duplicate_slot",
            2,
            payload=conflict_payload,
            expected={
                "inventory": {"status": "contradicted"},
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "blocked_unknown",
                    "obtain_egg",
                    [],
                    False,
                    diagnostics=[
                        "inventory_slot_conflict",
                        "step_condition_unknown",
                        "action_ack_without_completion",
                    ],
                ),
                "fail_closed": True,
            },
        )
    )
    resolved_slots = slots_from_items([("Egg", 1)])
    resolved_payload = make_payload(
        inventory_slots=resolved_slots,
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("in_progress"),
    )
    obs.append(
        make_observation(
            "obs_conflict_03_resolved",
            3,
            payload=resolved_payload,
            expected={
                "inventory": expected_inventory_from_slots(resolved_slots),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "ready", "obtain_bucket", ["obtain_egg"], False
                ),
            },
        )
    )
    return obs


def build_corrupted() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    corrupt_slots = slots_from_items(
        [("Egg", 1), ("Bucket of milk", 1), ("Pot of flour", 1)]
    )
    corrupt_payload = make_payload(
        inventory_slots=corrupt_slots,
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("completed", cooking=10),
    )
    obs = [
        make_observation(
            "obs_corrupt_01_payload_hash_mismatch",
            1,
            payload=corrupt_payload,
            payload_sha256="0" * 64,
            expected={
                "inventory": {"status": "unknown"},
                "entities": {"status": "unknown"},
                "spatial": {"status": "unknown"},
                "dialogue": {"status": "unknown"},
                "quest": expected_quest(
                    "blocked_unknown",
                    None,
                    [],
                    False,
                    diagnostics=[
                        "payload_integrity_mismatch",
                        "objective_precondition_unknown",
                    ],
                ),
                "fail_closed": True,
            },
        )
    ]
    fresh_payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started"),
    )
    obs.append(
        make_observation(
            "obs_corrupt_02_fresh",
            2,
            payload=fresh_payload,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest("ready", "talk_to_cook", [], False),
            },
        )
    )
    return obs


def build_dialogue_variants() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    base_inv = expected_inventory_from_slots([])
    base_ent = expected_entities_from_entries([cook_entity()])
    base_spatial = expected_spatial(
        KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
    )
    # 1. Truncated/ambiguous dialogue: comprehension abstains, action ack does not advance.
    ambiguous_dialogue = {
        "active": True,
        "speaker": "Cook",
        "lines": ["I need..."],
        "options": [],
        "confidence": 0.4,
    }
    ambiguous_payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        dialogue=ambiguous_dialogue,
        signals=signals("not_started"),
        action={"kind": "talk", "target": "Cook", "acknowledged": True},
    )
    obs = [
        make_observation(
            "obs_dialogue_01_abstained",
            1,
            payload=ambiguous_payload,
            expected={
                "inventory": base_inv,
                "entities": base_ent,
                "spatial": base_spatial,
                "dialogue": expected_dialogue(
                    active=True, topics=[], options=[], abstain=True, status="unknown"
                ),
                "quest": expected_quest(
                    "ready",
                    "talk_to_cook",
                    [],
                    False,
                    diagnostics=[
                        "dialogue_comprehension_abstained",
                        "action_ack_without_completion",
                    ],
                ),
                "fail_closed": True,
            },
        )
    ]
    # 2. Noisy OCR-like transcription recovers with deterministic normalization/fuzzy matching.
    noisy_dialogue = {
        "active": True,
        "speaker": "Cook",
        "lines": ["Wha+ is it? I need an egg, a bucke+ of milk and a po+ of flour."],
        "options": ["Wha+'s wrong?", "I can help."],
        "confidence": 0.82,
    }
    noisy_payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        dialogue=noisy_dialogue,
        signals=signals("in_progress"),
        action={"kind": "talk", "target": "Cook", "acknowledged": True},
        confidence=0.82,
    )
    obs.append(
        make_observation(
            "obs_dialogue_02_noisy_ocr",
            2,
            payload=noisy_payload,
            expected={
                "inventory": base_inv,
                "entities": base_ent,
                "spatial": base_spatial,
                "dialogue": expected_dialogue(
                    active=True,
                    topics=["cook_requests_ingredients"],
                    options=noisy_dialogue["options"],
                ),
                "quest": expected_quest("ready", "obtain_egg", ["talk_to_cook"], False),
            },
        )
    )
    return obs


def build_inventory_variants() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    exp_ent = expected_entities_from_entries([cook_entity()])
    exp_spatial = expected_spatial(
        KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
    )
    exp_dialogue = expected_dialogue(active=False, topics=[], options=[])
    obs: list[dict[str, Any]] = []
    slots_1 = [
        {"slot": 0, "item": "Egg", "quantity": 1},
        {"slot": 1, "item": "Bucket_of_milk", "quantity": 1},
        {"slot": 2, "item": "Pot", "quantity": 2},
        {"slot": 3, "item": None, "quantity": 0},
        {"slot": 4, "item": None, "quantity": 0},
    ]
    p1 = make_payload(
        inventory_slots=slots_1,
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started"),
    )
    obs.append(
        make_observation(
            "obs_inv_01_normalization_and_stack",
            1,
            payload=p1,
            expected={
                "inventory": expected_inventory_from_slots(slots_1),
                "entities": exp_ent,
                "spatial": exp_spatial,
                "dialogue": exp_dialogue,
                "quest": expected_quest("ready", "talk_to_cook", [], False),
            },
        )
    )
    slots_2 = [
        {"slot": 0, "item": "Egg", "quantity": 1, "flags": ["noted"]},
        {
            "slot": 1,
            "item": "Pot of flour",
            "quantity": 3,
            "flags": ["noted", "faded"],
        },
    ]
    p2 = make_payload(
        inventory_slots=slots_2,
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started"),
    )
    obs.append(
        make_observation(
            "obs_inv_02_flags_and_quantity",
            2,
            payload=p2,
            expected={
                "inventory": expected_inventory_from_slots(slots_2),
                "entities": exp_ent,
                "spatial": exp_spatial,
                "dialogue": exp_dialogue,
                "quest": expected_quest("ready", "talk_to_cook", [], False),
            },
        )
    )
    return obs


def build_entity_variants() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    empty_inv = expected_inventory_from_slots([])
    obs: list[dict[str, Any]] = []
    decoy = entity("npc:goblin", "Goblin", "npc", (3210, 3215), 0, 0.31)
    entries_1 = [cook_entity(), decoy]
    p1 = make_payload(
        inventory_slots=[],
        entities=entries_1,
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started"),
    )
    obs.append(
        make_observation(
            "obs_entity_01_low_confidence_decoy",
            1,
            payload=p1,
            expected={
                "inventory": empty_inv,
                "entities": expected_entities_from_entries(entries_1),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest("ready", "talk_to_cook", [], False),
            },
        )
    )
    # Name normalization: snake_case name should canonicalize to "dairy cow".
    cow_named = entity(
        "npc:cow_variant", "Dairy_cow", "npc", COW_POS, 0, 0.91, ["Milk"]
    )
    p2 = make_payload(
        inventory_slots=[],
        entities=[cow_named],
        position=PASTURE,
        region="lumbridge_pasture",
        signals=signals("in_progress"),
    )
    # Session has not completed talk_to_cook; at pasture without Cook the talk step is blocked.
    obs.append(
        make_observation(
            "obs_entity_02_name_normalization",
            2,
            payload=p2,
            expected={
                "inventory": empty_inv,
                "entities": {
                    "status": "known",
                    "names": ["dairy cow"],
                    "positions": {"dairy cow": list(COW_POS)},
                },
                "spatial": expected_spatial(
                    PASTURE,
                    0,
                    "lumbridge_pasture",
                    probe=(PASTURE[0] + 1, PASTURE[1]),
                    reachable=True,
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest("ready", "obtain_egg", [], False),
            },
        )
    )
    # Duplicate explicit entity id conflict -> entities contradicted and blocked_unknown.
    conflict_entries = [
        entity("npc:cow", "Dairy cow", "npc", COW_POS, 0, 0.95),
        entity("npc:cow", "Goblin", "npc", (3256, 3271), 0, 0.90),
    ]
    p3 = make_payload(
        inventory_slots=[],
        entities=conflict_entries,
        position=PASTURE,
        region="lumbridge_pasture",
        signals=signals("in_progress"),
    )
    obs.append(
        make_observation(
            "obs_entity_03_id_conflict",
            3,
            payload=p3,
            expected={
                "inventory": empty_inv,
                "entities": {"status": "contradicted"},
                "spatial": expected_spatial(
                    PASTURE,
                    0,
                    "lumbridge_pasture",
                    probe=(PASTURE[0] + 1, PASTURE[1]),
                    reachable=True,
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "ready",
                    "obtain_egg",
                    [],
                    False,
                    diagnostics=["entity_id_conflict"],
                ),
            },
        )
    )
    return obs


def build_spatial_variants() -> list[dict[str, Any]]:
    obs: list[dict[str, Any]] = []
    # 1. Kitchen known/reachable.
    kitchen_reachable = default_reachable(KITCHEN)
    p1 = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("not_started"),
    )
    obs.append(
        make_observation(
            "obs_spatial_01_kitchen_reachable",
            1,
            payload=p1,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN,
                    0,
                    "lumbridge_kitchen",
                    probe=COOK_POS,
                    reachable=True,
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest("ready", "talk_to_cook", [], False),
            },
        )
    )
    # 2. Pasture probe outside reachable tile set.
    pasture_reachable = [[PASTURE[0], PASTURE[1]], [PASTURE[0] + 1, PASTURE[1]]]
    p2 = make_payload(
        inventory_slots=[],
        entities=[cow_entity()],
        position=PASTURE,
        region="lumbridge_pasture",
        reachable=pasture_reachable,
        signals=signals("not_started"),
    )
    obs.append(
        make_observation(
            "obs_spatial_02_pasture_unreachable_probe",
            2,
            payload=p2,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cow_entity()]),
                "spatial": expected_spatial(
                    PASTURE,
                    0,
                    "lumbridge_pasture",
                    probe=(PASTURE[0] + 4, PASTURE[1] + 4),
                    reachable=False,
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "blocked_preconditions", "talk_to_cook", [], False
                ),
            },
        )
    )
    # 3. Upper plane changes region/plane.
    upper_reachable = [[KITCHEN[0], KITCHEN[1]]]
    p3 = make_payload(
        inventory_slots=[],
        entities=[],
        position=KITCHEN,
        plane=1,
        region="lumbridge_castle_upstairs",
        reachable=upper_reachable,
        signals=signals("not_started"),
    )
    obs.append(
        make_observation(
            "obs_spatial_03_upstairs_plane",
            3,
            payload=p3,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([]),
                "spatial": expected_spatial(
                    KITCHEN,
                    1,
                    "lumbridge_castle_upstairs",
                    probe=KITCHEN,
                    reachable=True,
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "blocked_preconditions", "talk_to_cook", [], False
                ),
            },
        )
    )
    # 4. Malformed spatial payload -> spatial unknown and step precondition unknown.
    p4 = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        signals=signals("not_started"),
        spatial_override={
            "position": [KITCHEN[0]],
            "plane": 0,
            "region": "kitchen",
            "reachable": [],
        },
    )
    obs.append(
        make_observation(
            "obs_spatial_04_malformed",
            4,
            payload=p4,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": {"status": "unknown"},
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "blocked_unknown",
                    "talk_to_cook",
                    [],
                    False,
                    diagnostics=["spatial_malformed", "step_precondition_unknown"],
                ),
                "fail_closed": True,
            },
        )
    )
    return obs


def build_external_completion() -> list[dict[str, Any]]:
    kitchen_reachable = default_reachable(KITCHEN)
    probe = (KITCHEN[0] + 1, KITCHEN[1])
    payload = make_payload(
        inventory_slots=[],
        entities=[cook_entity()],
        position=KITCHEN,
        region="lumbridge_kitchen",
        reachable=kitchen_reachable,
        signals=signals("completed", cooking=1),
    )
    return [
        make_observation(
            "obs_external_01_already_complete",
            1,
            payload=payload,
            expected={
                "inventory": expected_inventory_from_slots([]),
                "entities": expected_entities_from_entries([cook_entity()]),
                "spatial": expected_spatial(
                    KITCHEN, 0, "lumbridge_kitchen", probe=probe, reachable=True
                ),
                "dialogue": expected_dialogue(active=False, topics=[], options=[]),
                "quest": expected_quest(
                    "completed",
                    None,
                    [],
                    True,
                    diagnostics=["objective_completed"],
                ),
            },
        )
    ]


def build_episodes() -> list[dict[str, Any]]:
    episodes = [
        episode(
            "cooks_full_from_scratch",
            "Cook's Assistant full progression from an empty inventory",
            "synthetic_dev",
            "Fourteen observations from start to quest completion, including spatial blocking, "
            "low-confidence entity decoy, dialogue topic comprehension and separate final predicate.",
            full_episode_observations(),
        ),
        episode(
            "cooks_partial_inventory_resume",
            "Conditional skips and progression from a partially prepared inventory",
            "synthetic_dev",
            "Player already holds all three ingredients; conditional steps skip or verify while "
            "completion predicates and final quest completion remain independent.",
            build_partial_resume(),
        ),
        episode(
            "cooks_noop_action_ack",
            "Action acknowledgement without state change must not complete a step",
            "synthetic_dev",
            "Reported talk acknowledgement fires while dialogue stays closed; independent "
            "completion predicate rejects false progress, then later dialogue opens correctly.",
            build_noop_action(),
        ),
        episode(
            "cooks_stale_observation",
            "Stale observation claiming quest completion is rejected and recovered on re-observation",
            "synthetic_dev",
            "An old snapshot with all ingredients and completed status exceeds its TTL; all "
            "blocks become stale/unknown and the fresh next observation starts normally.",
            build_stale(),
        ),
        episode(
            "cooks_conflicting_inventory",
            "Duplicate inventory slot conflict blocks progression until a consistent observation",
            "synthetic_dev",
            "Conflicting slots are contradicted rather than merged; an acknowledgement cannot "
            "force progression; the next consistent snapshot resolves the conflict.",
            build_conflict(),
        ),
        episode(
            "cooks_corrupted_payload",
            "Payload hash mismatch blocks interpretation until a valid observation arrives",
            "synthetic_dev",
            "Observation payload_sha256 does not match its canonical payload, causing integrity "
            "failure and fail-closed state; a fresh valid observation recovers.",
            build_corrupted(),
        ),
        episode(
            "cooks_dialogue_comprehension",
            "Dialogue abstention on truncated text and comprehension of OCR-noisy text",
            "synthetic_dev",
            "Ambiguous dialogue abstains without advancing; deterministic normalization and topic "
            "matching recover the request from a noisy transcription.",
            build_dialogue_variants(),
        ),
        episode(
            "inventory_understanding_variants",
            "Inventory normalization, stack quantity, empty slots and item flags",
            "synthetic_dev",
            "Item names with underscores canonicalize; stack quantities accumulate; empty slots and "
            "noted/faded flags remain separate from item identity.",
            build_inventory_variants(),
        ),
        episode(
            "entity_recognition_variants",
            "Entity confidence filtering, name normalization and id conflict detection",
            "synthetic_dev",
            "Low-confidence goblin decoy is excluded, Dairy_cow normalizes to dairy cow, and "
            "duplicate conflicting entity ids are contradicted.",
            build_entity_variants(),
        ),
        episode(
            "spatial_reasoning_variants",
            "Position, plane, region, reachability and malformed spatial state",
            "synthetic_dev",
            "Covers reachable and unreachable probe tiles, plane/region changes and malformed "
            "spatial payload fail-closed behavior.",
            build_spatial_variants(),
        ),
        episode(
            "cooks_external_completion",
            "Independent whole-objective predicate detects already-completed quest",
            "synthetic_dev",
            "Starts with completed quest status and no recorded steps; final completion predicate "
            "completes the objective without fabricating step completion.",
            build_external_completion(),
        ),
    ]
    return episodes


def main() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    guide = build_guide()
    episodes = build_episodes()
    guide_text = json.dumps(guide, indent=2, ensure_ascii=False) + "\n"
    episodes_doc = {
        "schema_version": 1,
        "episode_set_id": "cooks_assistant_recorded_demonstrations_v1",
        "version": "1.0.0",
        "description": (
            "Recorded/curated semantic observation demonstrations for the Cook's Assistant "
            "reference benchmark. Synthetic/curated fixture data owned by this project; no "
            "private captures, credentials, chat logs or upstream code/assets."
        ),
        "episodes": episodes,
    }
    episodes_text = json.dumps(episodes_doc, indent=2, ensure_ascii=False) + "\n"
    GUIDE_PATH.write_text(guide_text, encoding="utf-8", newline="\n")
    EPISODES_PATH.write_text(episodes_text, encoding="utf-8", newline="\n")
    manifest = {
        "schema_version": 1,
        "set_id": "cooks_assistant_recorded_demonstrations_v1",
        "version": "1.0.0",
        "description": (
            "Versioned synthetic/curated Cook's Assistant recorded-demonstration episodes and "
            "declarative objective guide for QH-001."
        ),
        "provenance": (
            "Project-owned deterministic synthetic/curated semantic observation demonstrations; "
            "no private captures, credentials, chat logs or upstream code/assets."
        ),
        "license": "Project-owned clean-room fixture data",
        "files": [
            {
                "id": "quest_guide",
                "kind": "objective_spec",
                "path": GUIDE_PATH.name,
                "sha256": sha256_file(GUIDE_PATH),
            },
            {
                "id": "episodes",
                "kind": "episode_set",
                "path": EPISODES_PATH.name,
                "sha256": sha256_file(EPISODES_PATH),
            },
        ],
        "episodes": [
            {
                "id": item["id"],
                "split": item["split"],
                "observation_count": len(item["observations"]),
            }
            for item in episodes
        ],
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"wrote {GUIDE_PATH.name}, {EPISODES_PATH.name}, {MANIFEST_PATH.name}")


if __name__ == "__main__":
    main()
