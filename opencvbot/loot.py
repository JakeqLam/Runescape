"""Monster loot database helpers.

``assets/loot_tables.json`` is generated from the OSRS Wiki by
``tools/update_loot_db.py`` and maps each monster (keyed by its hover word,
e.g. ``goblin``) to its drops::

    {"item": "Coins", "quantity": "15, 20, 1", "rarity": "28/128",
     "category": "coins", "hover_word": "coins"}

The combat bot uses it to decide which ground items to pick up after a kill:
an item can only be verified if its tooltip word template exists in
``assets/hover/<hover_word>.png`` (capture with ``tools/capture_hover.py``).
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_LOOT_DB = Path(__file__).resolve().parent / "assets" / "loot_tables.json"

#: Loot filter modes -> allowed categories.
LOOT_MODES: dict[str, tuple[str, ...]] = {
    "coins": ("coins",),
    "valuable": ("coins", "clue", "other"),
    "all": ("coins", "clue", "other", "bones"),
}
LOOT_MODE_LABELS: dict[str, str] = {
    "Coins only": "coins",
    "Coins & valuables (skip bones)": "valuable",
    "All drops (including bones)": "all",
}


def normalize_item_name(name: object) -> str:
    """Normalise an item name for case-insensitive matching."""
    return " ".join(str(name or "").strip().lower().split())


def parse_loot_items(value: str | None) -> tuple[str, ...]:
    """Parse a comma-separated loot list into unique display names."""
    if not value:
        return ()
    result: list[str] = []
    seen: set[str] = set()
    for chunk in str(value).split(","):
        name = " ".join(chunk.strip().split())
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(name)
    return tuple(result)


@dataclass(frozen=True)
class LootItem:
    item: str
    hover_word: str
    category: str = "other"
    rarity: str = ""
    quantity: str = "1"


def monster_key(monster: str) -> str:
    """Normalise a monster label ("Giant rat" / "giant_rat" -> "giant_rat")."""
    key = monster.strip().lower().replace(" ", "_")
    return {"giant_spider": "giant_spider", "spider": "spider"}.get(key, key)


def load_loot_tables(path: Path | str = DEFAULT_LOOT_DB) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.is_file():
        return {}
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def loot_for_monster(
    monster: str, path: Path | str = DEFAULT_LOOT_DB
) -> list[LootItem]:
    """All drops of ``monster`` from the database (empty when unknown)."""
    data = load_loot_tables(path)
    monsters = data.get("monsters", {})
    if not isinstance(monsters, dict):
        return []
    key = monster_key(monster)
    entry = monsters.get(key)
    if not isinstance(entry, dict):
        return []
    items: list[LootItem] = []
    for drop in entry.get("drops", []):
        if not isinstance(drop, dict) or not drop.get("item"):
            continue
        items.append(
            LootItem(
                item=str(drop["item"]),
                hover_word=str(drop.get("hover_word") or "").lower(),
                category=str(drop.get("category", "other")),
                rarity=str(drop.get("rarity", "")),
                quantity=str(drop.get("quantity", "1")),
            )
        )
    return items


def select_loot(
    monster: str,
    mode: str,
    available_words: Iterable[str],
    path: Path | str = DEFAULT_LOOT_DB,
) -> tuple[list[LootItem], list[LootItem]]:
    """Split the monster's loot into ``(pickable, missing_hover_word)``.

    ``mode`` is one of :data:`LOOT_MODES`.  ``pickable`` entries have their
    tooltip word template available; ``missing`` entries are wanted by the
    chosen filter but need a captured hover word first.
    """
    allowed = LOOT_MODES.get(mode, LOOT_MODES["valuable"])
    words = {w.lower() for w in available_words}
    pickable: list[LootItem] = []
    missing: list[LootItem] = []
    for item in loot_for_monster(monster, path):
        if item.category not in allowed:
            continue
        if item.hover_word in words:
            pickable.append(item)
        else:
            missing.append(item)
    return pickable, missing


def monster_loot_names(monster: str, path: Path | str = DEFAULT_LOOT_DB) -> list[str]:
    """Item names of the monster's drops, most common first."""
    return [item.item for item in loot_for_monster(monster, path)]


def loot_hover_words(path: Path | str = DEFAULT_LOOT_DB) -> set[str]:
    """Every hover word suggested by any drop in the database."""
    words: set[str] = set()
    data = load_loot_tables(path)
    for table in data.get("monsters", {}).values():
        if not isinstance(table, dict):
            continue
        for drop in table.get("drops", []):
            word = str(drop.get("hover_word", "")).strip().lower()
            if word:
                words.add(word)
    return words
