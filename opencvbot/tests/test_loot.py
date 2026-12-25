"""Tests for the loot database and the combat bot helper logic."""

from __future__ import annotations

from pathlib import Path

from opencvbot.bot import filter_reachable_candidates
from opencvbot.candidates import Candidate
from opencvbot.loot import (
    LOOT_MODE_LABELS,
    LOOT_MODES,
    loot_for_monster,
    loot_hover_words,
    monster_key,
    monster_loot_names,
    normalize_item_name,
    parse_loot_items,
    select_loot,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_loot_database_has_osrs_wiki_drops_for_lumbridge_monsters() -> None:
    goblin = loot_for_monster("goblin")
    names = [item.item for item in goblin]
    assert "Bones" in names and "Coins" in names
    assert "Clue scroll (beginner)" in names
    bones = next(item for item in goblin if item.item == "Bones")
    assert bones.category == "bones" and bones.hover_word == "bones"
    assert bones.rarity == "Always"
    coins = next(item for item in goblin if item.item == "Coins")
    assert coins.category == "coins" and coins.hover_word == "coins"
    assert "15" in coins.quantity
    assert len(goblin) >= 20
    chicken_names = monster_loot_names("chicken")
    assert "Bones" in chicken_names and "Feather" in chicken_names
    assert loot_for_monster("not_a_real_monster") == []
    assert monster_key("Giant Rat") == "giant_rat"
    hover_words = loot_hover_words()
    assert {"coins", "bones", "feather"} <= hover_words


def test_loot_modes_and_hover_word_availability() -> None:
    assert LOOT_MODES["coins"] == ("coins",)
    assert "bones" not in LOOT_MODES["valuable"]
    assert "bones" in LOOT_MODES["all"]
    assert set(LOOT_MODE_LABELS.values()) == set(LOOT_MODES)

    pickable, missing = select_loot("goblin", "valuable", ["goblin", "coins"])
    assert [item.item for item in pickable] == ["Coins"]
    assert all(item.category != "bones" for item in missing)
    assert len(missing) >= 5

    pickable, missing = select_loot("goblin", "coins", [])
    assert pickable == []
    assert [item.item for item in missing] == ["Coins"]

    pickable, missing = select_loot("goblin", "all", ["bones", "coins"])
    assert {"Bones", "Coins"} <= {item.item for item in pickable}

    pickable, _missing = select_loot("goblin", "all", ["bones"])
    assert [item.item for item in pickable] == ["Bones"]


def test_parse_loot_items_comma_separated():
    assert parse_loot_items(" Coins, Bones, , coins, Iron dagger ") == (
        "Coins",
        "Bones",
        "Iron dagger",
    )
    assert parse_loot_items("") == ()
    assert parse_loot_items("  ,  ") == ()
    assert normalize_item_name("  Iron   Dagger ") == "iron dagger"


def test_filter_reachable_candidates_limits_distance_blacklist_and_keeps_order() -> (
    None
):
    width, height = 1307, 667
    cands = [
        Candidate(653, 600, 5.0, "motion"),  # ~266 px below centre, but most plausible
        Candidate(653, 520, 5.0, "motion"),  # closer to centre
        Candidate(653, 650, 5.0, "motion"),  # ~316 px -> outside 300
        Candidate(100, 100, 5.0, "color"),  # far -> outside
    ]
    kept = filter_reachable_candidates(cands, width, height, 300.0)
    # The generator's plausibility order (motion before colour etc.) is kept;
    # the filter must not re-sort by distance.
    assert [(c.x, c.y) for c in kept] == [(653, 600), (653, 520)]
    blocked = filter_reachable_candidates(
        cands, width, height, 300.0, blacklist=[(653, 600)]
    )
    assert [(c.x, c.y) for c in blocked] == [(653, 520)]
    # 0 disables the distance gate
    assert len(filter_reachable_candidates(cands, width, height, 0.0)) == 4
