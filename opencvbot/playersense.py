"""PlayerSense-style persistent anti-ban profile.

Inspired by RuneMate's PlayerSense: instead of one fixed set of humanisation
constants, each user gets a persistent randomized behavioural profile
(``opencvbot_data/player_sense.json``) that consistently tunes timing and
movement traits across sessions.  This makes bot behaviour differ between
users/accounts without adding random mouse wandering or obvious random jumps.

The profile is keyed by the logged-in character name when available (from the
Target Lens feed) and falls back to a persistent ``default`` profile.  Base
traits are deterministic from the stored 128-bit sense key and can be edited
per account from the control panel; saved overrides are clamped to
``TRAIT_RANGES`` and versioned in the same JSON file.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import uuid
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from opencvbot.antiban import AntibanPolicy
from opencvbot.storage import user_data_dir

SENSE_FILE_NAME = "player_sense.json"

#: Trait ranges (min, max) - all are multipliers around 1.0.
TRAIT_RANGES: dict[str, tuple[float, float]] = {
    "reaction_bias": (0.78, 1.28),
    "dwell_bias": (0.80, 1.25),
    "hold_bias": (0.80, 1.30),
    "settle_bias": (0.85, 1.20),
    "fight_wait_bias": (0.80, 1.25),
    "retry_bias": (0.80, 1.25),
    "loot_bias": (0.80, 1.25),
    "pause_bias": (0.82, 1.30),
    "long_pause_bias": (0.75, 1.35),
    "mouse_speed_bias": (0.88, 1.16),
    "break_bias": (0.90, 1.12),
}

#: Human-readable labels used by the PlayerSense editor.
TRAIT_LABELS: dict[str, str] = {
    "reaction_bias": "Reaction delay",
    "dwell_bias": "Click dwell",
    "hold_bias": "Click hold",
    "settle_bias": "Hover settle",
    "fight_wait_bias": "Fight wait",
    "retry_bias": "Retry wait",
    "loot_bias": "Loot delay",
    "pause_bias": "Post-kill pause",
    "long_pause_bias": "Long pause chance",
    "mouse_speed_bias": "Mouse speed",
    "break_bias": "Short break spacing",
}


def _seed_rng(key: str) -> random.Random:
    digest = hashlib.sha256(key.encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


@dataclass(frozen=True)
class PlayerSense:
    """Persistent randomized behavioural profile for one user/account."""

    key: str
    account: str
    traits: dict[str, float]

    def seed_int(self, label: str) -> int:
        digest = hashlib.sha256(f"{self.key}:{label}".encode()).hexdigest()
        return int(digest[:16], 16)

    def rng(self, label: str = "session") -> random.Random:
        return random.Random(self.seed_int(label))

    def trait(self, name: str) -> float:
        return float(self.traits.get(name, 1.0))

    def summary(self) -> str:
        return (
            f"PlayerSense {self.key[:8]} ({self.account}): "
            f"reaction x{self.trait('reaction_bias'):.2f}, "
            f"dwell x{self.trait('dwell_bias'):.2f}, "
            f"pause x{self.trait('pause_bias'):.2f}, "
            f"mouse x{self.trait('mouse_speed_bias'):.2f}"
        )

    def tuned_policy(self, base: AntibanPolicy | None = None) -> AntibanPolicy:
        """Return an :class:`AntibanPolicy` scaled by this profile's traits."""
        policy = base or AntibanPolicy()

        def scaled(
            pair: tuple[float, float], trait: str, minimum: float
        ) -> tuple[float, float]:
            if pair[1] <= 0.0:
                return (0.0, 0.0)
            factor = self.trait(trait)
            return (
                max(minimum, pair[0] * factor),
                max(minimum * 1.15, pair[1] * factor),
            )

        long_pause_chance = min(0.35, max(0.0, float(policy.long_pause_chance)))
        return replace(
            policy,
            reaction=scaled(policy.reaction, "reaction_bias", 0.05),
            dwell=scaled(policy.dwell, "dwell_bias", 0.02),
            hold=scaled(policy.hold, "hold_bias", 0.02),
            settle=scaled(policy.settle, "settle_bias", 0.02),
            fight_wait=scaled(policy.fight_wait, "fight_wait_bias", 0.4),
            retry_wait=scaled(policy.retry_wait, "retry_bias", 0.2),
            loot_delay=scaled(policy.loot_delay, "loot_bias", 0.05),
            loot_hover_settle=scaled(policy.loot_hover_settle, "settle_bias", 0.03),
            loot_click_dwell=scaled(policy.loot_click_dwell, "dwell_bias", 0.02),
            post_loot=scaled(policy.post_loot, "loot_bias", 0.1),
            retry_hover_settle=scaled(policy.retry_hover_settle, "settle_bias", 0.03),
            post_kill=scaled(policy.post_kill, "pause_bias", 0.1),
            long_pause=scaled(policy.long_pause, "long_pause_bias", 0.2),
            long_pause_chance=min(
                0.4, long_pause_chance * self.trait("long_pause_bias")
            ),
            break_after=scaled(policy.break_after, "break_bias", 30.0),
            break_length=scaled(policy.break_length, "break_bias", 3.0),
        )


def _traits_for_key(key: str) -> dict[str, float]:
    rng = _seed_rng(key)
    return {
        name: round(rng.uniform(low, high), 4)
        for name, (low, high) in TRAIT_RANGES.items()
    }


def _account_key(account: str | None) -> str:
    return (account or "default").strip().lower() or "default"


def _clamp_trait(name: str, value: Any) -> float | None:
    low, high = TRAIT_RANGES[name]
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric):
        return None
    return round(max(low, min(high, numeric)), 4)


def _traits_from_entry(key: str, entry: Any) -> dict[str, float]:
    traits = _traits_for_key(key)
    if not isinstance(entry, dict):
        return traits
    raw = entry.get("traits")
    if not isinstance(raw, dict):
        return traits
    for name in TRAIT_RANGES:
        if name in raw:
            value = _clamp_trait(name, raw[name])
            if value is not None:
                traits[name] = value
    return traits


def _sense_path(data_dir: Path | str | None = None) -> Path:
    base = Path(data_dir) if data_dir is not None else user_data_dir()
    return base / SENSE_FILE_NAME


def _read_data(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError):
            data = {}
    profiles = data.get("profiles")
    if not isinstance(profiles, dict):
        profiles = {}
    data["profiles"] = profiles
    return data


def _write_data(path: Path, data: dict[str, Any]) -> None:
    data["version"] = 1
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def _new_key() -> str:
    return uuid.uuid4().hex + uuid.uuid4().hex


def load_player_sense(
    account: str | None = None,
    *,
    data_dir: Path | str | None = None,
) -> PlayerSense:
    """Load or create the persistent PlayerSense profile for ``account``."""
    path = _sense_path(data_dir)
    account_key = _account_key(account)
    data = _read_data(path)
    profiles = data["profiles"]
    entry = profiles.get(account_key)
    key = ""
    if isinstance(entry, dict):
        key = str(entry.get("key", ""))
    created = False
    if not key:
        key = _new_key()
        profiles[account_key] = {"key": key}
        entry = profiles[account_key]
        created = True
    if created or data.get("version") != 1:
        data["version"] = 1
        _write_data(path, data)
    return PlayerSense(
        key=key,
        account=account_key,
        traits=_traits_from_entry(key, entry),
    )


def save_player_sense(
    account: str | None,
    traits: dict[str, Any],
    *,
    data_dir: Path | str | None = None,
) -> PlayerSense:
    """Persist edited trait multipliers for ``account`` (clamped to ranges)."""
    path = _sense_path(data_dir)
    account_key = _account_key(account)
    data = _read_data(path)
    profiles = data["profiles"]
    entry = profiles.get(account_key)
    if not isinstance(entry, dict) or not str(entry.get("key", "")):
        entry = {"key": _new_key()}
    key = str(entry["key"])
    merged = _traits_from_entry(key, entry)
    if isinstance(traits, dict):
        for name in TRAIT_RANGES:
            if name in traits:
                value = _clamp_trait(name, traits[name])
                if value is not None:
                    merged[name] = value
    entry["key"] = key
    entry["traits"] = {name: merged[name] for name in TRAIT_RANGES}
    profiles[account_key] = entry
    _write_data(path, data)
    return PlayerSense(key=key, account=account_key, traits=merged)


def reroll_player_sense(
    account: str | None,
    *,
    data_dir: Path | str | None = None,
) -> PlayerSense:
    """Replace the profile key with a fresh random one and drop overrides."""
    path = _sense_path(data_dir)
    account_key = _account_key(account)
    data = _read_data(path)
    profiles = data["profiles"]
    key = _new_key()
    profiles[account_key] = {"key": key}
    _write_data(path, data)
    return PlayerSense(
        key=key,
        account=account_key,
        traits=_traits_for_key(key),
    )
