"""Fetch monster drop tables from the OSRS Wiki and write the loot database.

Usage (from the repository root)::

    uv run python -m opencvbot.tools.update_loot_db

Writes ``opencvbot/assets/loot_tables.json``.  The bot reads this file to
decide which ground items are worth picking up after a kill.  Each drop is
tagged with a category (``coins``, ``bones``, ``clue``, ``other``) used by the
combat bot's loot filter, and a suggested hover word name (the tooltip word to
capture with ``tools/capture_hover.py --name <hover_word>``).

Source: OSRS Wiki ``action=parse&prop=wikitext`` drop tables (DropsLine /
DropsLineClue templates).  The wiki is community-maintained; re-run this tool
after drop-table updates.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "assets" / "loot_tables.json"
API = "https://oldschool.runescape.wiki/api.php"
DEFAULT_MONSTERS = (
    "Goblin",
    "Chicken",
    "Cow",
    "Giant rat",
    "Giant spider",
    "Duck",
)

_DROPS_LINE = re.compile(r"\{\{DropsLine\|([^{}]*)\}\}")
_DROPS_CLUE = re.compile(r"\{\{DropsLineClue\|([^{}]*)\}\}")


def _slug(item: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", item.lower()).strip("_")
    return text or "item"


def _category(item: str) -> str:
    low = item.lower()
    if low == "coins":
        return "coins"
    if "bones" in low:
        return "bones"
    if low.startswith("clue scroll"):
        return "clue"
    return "other"


def _rarity_probability(rarity: str) -> float:
    text = rarity.strip().lower()
    named = {"always": 1.0, "common": 0.08, "uncommon": 0.03, "rare": 0.01}
    if text in named:
        return named[text]
    if "very rare" in text or "very, very rare" in text:
        return 0.002
    match = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", text)
    if match:
        num, den = float(match.group(1)), float(match.group(2))
        if den > 0:
            return num / den
    match = re.search(r"1\s*/\s*(\d+(?:\.\d+)?)", text)
    if match:
        return 1.0 / max(1.0, float(match.group(1)))
    return 0.0


def _parse_params(blob: str) -> dict[str, str]:
    params: dict[str, str] = {}
    for token in blob.split("|"):
        if "=" in token:
            key, value = token.split("=", 1)
            params[key.strip()] = value.strip()
    return params


def fetch_wikitext(page: str, timeout: float = 20.0) -> str:
    query = urllib.parse.urlencode(
        {
            "action": "parse",
            "page": page,
            "prop": "wikitext",
            "format": "json",
            "formatversion": "2",
        }
    )
    request = urllib.request.Request(
        f"{API}?{query}",
        headers={"User-Agent": "opencvbot-lootdb/1.0 (local OSRS bot)"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    return str(data.get("parse", {}).get("wikitext", ""))


def parse_drops(wikitext: str) -> list[dict[str, Any]]:
    drops: dict[str, dict[str, Any]] = {}

    def add(item: str, quantity: str, rarity: str) -> None:
        item = item.strip()
        if not item or item.lower() == "nothing":
            return
        entry = drops.get(item)
        prob = _rarity_probability(rarity)
        if entry is None:
            drops[item] = {
                "item": item,
                "quantity": quantity.strip() or "1",
                "rarity": rarity.strip() or "Unknown",
                "probability": prob,
                "_quantities": {quantity.strip() or "1"},
            }
        else:
            entry["_quantities"].add(quantity.strip() or "1")
            if prob > entry["probability"]:
                entry["probability"] = prob
                entry["rarity"] = rarity.strip() or entry["rarity"]

    for blob in _DROPS_LINE.findall(wikitext):
        params = _parse_params(blob)
        if "name" not in params:
            continue
        add(
            params["name"], params.get("quantity", "1"), params.get("rarity", "Unknown")
        )
    for blob in _DROPS_CLUE.findall(wikitext):
        params = _parse_params(blob)
        clue_type = params.get("type", "beginner")
        add(f"Clue scroll ({clue_type})", "1", params.get("rarity", "Unknown"))

    result: list[dict[str, Any]] = []
    for entry in drops.values():
        quantities = sorted(entry.pop("_quantities"), key=lambda q: (len(q), q))
        entry["quantity"] = ", ".join(quantities)
        entry["category"] = _category(entry["item"])
        entry["hover_word"] = _slug(entry["item"])
        entry.pop("probability", None)
        result.append(entry)
    result.sort(key=lambda d: (-_rarity_probability(d["rarity"]), d["item"]))
    return result


def build_database(monsters: tuple[str, ...] = DEFAULT_MONSTERS) -> dict[str, Any]:
    tables: dict[str, Any] = {}
    for page in monsters:
        key = page.lower().replace(" ", "_")
        try:
            wikitext = fetch_wikitext(page)
        except Exception as exc:  # noqa: BLE001 - keep going if one page fails
            print(f"  {page}: failed ({exc})")
            continue
        drops = parse_drops(wikitext)
        tables[key] = {"name": page, "drops": drops}
        print(f"  {page}: {len(drops)} drop entries")
        time.sleep(0.25)
    return {
        "source": "OSRS Wiki drop tables (action=parse prop=wikitext, DropsLine/DropsLineClue)",
        "generated_by": "opencvbot.tools.update_loot_db",
        "monsters": tables,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch OSRS Wiki drop tables into loot_tables.json"
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--monster",
        action="append",
        dest="monsters",
        help="wiki page name (repeatable)",
    )
    args = parser.parse_args(argv)
    monsters = tuple(args.monsters) if args.monsters else DEFAULT_MONSTERS
    print("Fetching loot tables:", ", ".join(monsters))
    data = build_database(monsters)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(
        f"wrote {args.out} ({sum(len(t['drops']) for t in data['monsters'].values())} drops)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
