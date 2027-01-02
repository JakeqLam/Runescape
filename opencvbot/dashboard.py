"""Read-only presentation adapter for the single-session OSRS Agent dashboard.

This module deliberately contains no Tkinter code and no game/input behavior.
It maps the existing OpenCVBot observability contract, ``RunTimer`` counters,
the Target Lens feed, and optional skill-XP observations into view data.  It
never invents telemetry: missing or stale fields remain explicitly marked so
the UI can distinguish healthy, stalled, disconnected, stale and unavailable
states.
"""

from __future__ import annotations

import json
import math
import time
from bisect import bisect_right
from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any

from opencvbot.observability import sanitize_text, sanitize_value, utc_iso

UI_FONT = "Segoe UI"
MONO_FONT = "Consolas"

# Shared semantic design tokens. Keep colours here rather than scattering hex
# literals through widgets; the accompanying docs/ui-draft/design-tokens.md
# documents their intended meaning.
THEME = {
    "window": "#15171a",
    "surface": "#202328",
    "surface_alt": "#1c1f23",
    "raised": "#272a30",
    "input": "#30343a",
    "input_hover": "#3a3f47",
    "selection": "#3a2f1c",
    "border": "#383c43",
    "border_strong": "#484d55",
    "text": "#e2e4e7",
    "muted": "#a1a6af",
    "disabled": "#7a8089",
    "accent": "#eda54d",
    "accent_hover": "#f3b76a",
    "accent_surface": "#33291b",
    "success": "#83ca91",
    "success_surface": "#1f3327",
    "warning": "#eda54d",
    "warning_surface": "#33291b",
    "error": "#e58282",
    "error_hover": "#f09a9a",
    "error_surface": "#3a2326",
    "info": "#7da9dc",
    "info_surface": "#1f2d3d",
    "objective": "#b5a0df",
    "objective_surface": "#2b2440",
    "debug": "#a1a6af",
    "inactive": "#a1a6af",
    "unavailable": "#a1a6af",
    "inactive_surface": "#292c31",
    "start": "#eda54d",
    "start_hover": "#f3b76a",
    "stop": "#3a2326",
    "stop_hover": "#4a2c30",
}

# Spacing scale (px) for layout code and documentation.
SPACING = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}
RADIUS_PX = 5  # Tk widgets use flat frames/highlights; documented target token.
LOG_BUFFER_LIMIT = 1000

SKILL_ICON_DIR = Path(__file__).resolve().parent / "assets" / "skills"
SKILL_ICON_DIR_NAME = "opencvbot/assets/skills"

PROGRESS_STALL_AFTER_S = 120.0
HEARTBEAT_STALE_AFTER_S = 5.0
FEED_STALE_AFTER_S = 5.0
SKILL_STALE_AFTER_S = 60.0
LOG_BUFFER_LIMIT = 1000
MAX_SKILL_LEVEL = 99
MAX_XP = 13_034_431

ACTIVITY_NAMES = {
    "combat": "Combat",
    "woodcutting": "Woodcutting",
    "fishing": "Fishing",
    "travel": "Travel",
    "questing": "Questing",
    "login": "Login",
    "stopping": "Stopping",
    "idle": "Idle",
}
ACTIVITY_SKILLS = {
    # Combat can train several skills; do not attribute unobserved XP to
    # Strength. Observed skill telemetry supplies the real skills instead.
    "combat": "Combat skills",
    "woodcutting": "Woodcutting",
    "fishing": "Fishing",
}
COMBAT_SKILL_CANDIDATES = (
    "attack",
    "strength",
    "defence",
    "hitpoints",
    "ranged",
    "prayer",
    "magic",
)

ACTIVITY_COUNTERS = {
    "combat": ("Kills", "kills"),
    "woodcutting": ("Chops", "chops"),
    "fishing": ("Fish", "fish"),
    "travel": ("Routes", "routes"),
}

SKILL_DISPLAY_NAMES = {
    "attack": "Attack",
    "strength": "Strength",
    "defence": "Defence",
    "ranged": "Ranged",
    "prayer": "Prayer",
    "magic": "Magic",
    "runecraft": "Runecraft",
    "construction": "Construction",
    "hitpoints": "Hitpoints",
    "agility": "Agility",
    "herblore": "Herblore",
    "thieving": "Thieving",
    "crafting": "Crafting",
    "fletching": "Fletching",
    "slayer": "Slayer",
    "hunter": "Hunter",
    "mining": "Mining",
    "smithing": "Smithing",
    "fishing": "Fishing",
    "cooking": "Cooking",
    "firemaking": "Firemaking",
    "woodcutting": "Woodcutting",
    "farming": "Farming",
    "sailing": "Sailing",
}

LIFECYCLE_LABELS = {
    "idle": "Idle",
    "starting": "Starting",
    "running": "Running",
    "stopping": "Stopping",
    "logging_in": "Logging in",
    "stopped": "Stopped",
    "completed": "Completed",
    "error": "Error",
    "closed": "Closed",
    "unavailable": "Unavailable",
}

HEALTH_LABELS = {
    "healthy": "Healthy",
    "stalled": "Stalled",
    "disconnected": "Disconnected",
    "stale": "Stale",
    "unavailable": "Unavailable",
    "idle": "Idle",
    "stopped": "Stopped",
    "completed": "Completed",
    "error": "Error",
}

HEALTH_TONES = {
    "healthy": "success",
    "stalled": "error",
    "disconnected": "error",
    "stale": "warning",
    "unavailable": "muted",
    "idle": "muted",
    "stopped": "muted",
    "completed": "success",
    "error": "error",
}

HEALTH_GLYPHS = {
    "healthy": "●",
    "stalled": "▲",
    "disconnected": "✕",
    "stale": "◌",
    "unavailable": "—",
    "idle": "○",
    "stopped": "■",
    "completed": "✓",
    "error": "✕",
}

FLOW_LABELS = {
    "configure": "Configure",
    "monitor": "Monitor",
    "review": "Review",
}


# --------------------------------------------------------------------- format
def format_hms(seconds: float | None) -> str:
    """Format seconds as zero-padded ``HH:MM:SS``."""
    if seconds is None:
        return "—"
    try:
        total = max(0, int(float(seconds)))
    except (TypeError, ValueError):
        return "—"
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_age(seconds: float | None) -> str:
    """Compact, human-readable age for diagnostics."""
    if seconds is None:
        return "Unavailable"
    try:
        age = max(0.0, float(seconds))
    except (TypeError, ValueError):
        return "Unavailable"
    if age < 10.0:
        return f"{age:.1f}s"
    if age < 60.0:
        return f"{age:.0f}s"
    minutes, secs = divmod(int(age), 60)
    if minutes < 60:
        return f"{minutes}m {secs:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m"


def format_number(value: float | None, *, decimals: int = 0) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if math.isnan(number) or math.isinf(number):
        return "—"
    if decimals:
        return f"{number:,.{decimals}f}"
    return f"{round(number):,}"


def normalize_skill_name(name: Any) -> str:
    text = str(name or "").strip()
    if not text:
        return ""
    key = text.lower().replace(" ", "").replace("_", "")
    if key == "runecrafting":
        key = "runecraft"
    return SKILL_DISPLAY_NAMES.get(key, text[:1].upper() + text[1:])


def skill_icon_path(name: str | None, *, directory: Path | None = None) -> Path | None:
    """Return the bundled PNG path for a skill when present (no network)."""
    if not name:
        return None
    key = normalize_skill_name(name).lower().replace(" ", "_").replace("-", "_")
    if key == "runecrafting":
        key = "runecraft"
    root = Path(directory) if directory is not None else SKILL_ICON_DIR
    path = root / f"{key}.png"
    return path if path.is_file() else None


@cache
def xp_for_level(level: int) -> int:
    """OSRS total experience required to reach ``level`` (1..99)."""
    level = int(level)
    if level <= 1:
        return 0
    level = min(level, MAX_SKILL_LEVEL)
    total = 0
    for i in range(1, level):
        total += math.floor(i + 300 * (2 ** (i / 7)))
    return math.floor(total / 4)


_XP_TABLE: tuple[int, ...] = tuple(
    xp_for_level(level) for level in range(1, MAX_SKILL_LEVEL + 1)
)


def level_for_xp(xp: float | None) -> int | None:
    if xp is None:
        return None
    try:
        value = max(0, int(xp))
    except (TypeError, ValueError):
        return None
    return min(MAX_SKILL_LEVEL, bisect_right(_XP_TABLE, value))


def xp_progress(
    xp: float | None,
) -> tuple[int | None, int | None, float | None, int | None]:
    """Return ``(level, next_level, percent, xp_remaining)`` for an XP total."""
    if xp is None:
        return None, None, None, None
    try:
        value = max(0, int(xp))
    except (TypeError, ValueError):
        return None, None, None, None
    level = level_for_xp(value)
    if level is None:
        return None, None, None, None
    if level >= MAX_SKILL_LEVEL:
        return level, None, 100.0, 0
    current_floor = xp_for_level(level)
    next_floor = xp_for_level(level + 1)
    span = max(1, next_floor - current_floor)
    percent = max(0.0, min(100.0, 100.0 * (value - current_floor) / span))
    return level, level + 1, percent, max(0, next_floor - value)


# ---------------------------------------------------------------------- feed
@dataclass(frozen=True)
class FeedHealth:
    status: str  # active | stale | missing | invalid | other_client
    label: str
    age_s: float | None = None
    game_state: str | None = None
    logged_in: bool | None = None
    max_age_s: float = FEED_STALE_AFTER_S
    reason: str = ""
    fresh: bool = False
    player_present: bool | None = None

    @property
    def active(self) -> bool:
        return self.status == "active" and self.fresh

    @property
    def tone(self) -> str:
        if self.active:
            return "info"
        if self.status == "stale":
            return "warning"
        return "muted"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "label": self.label,
            "age_s": self.age_s,
            "game_state": self.game_state,
            "logged_in": self.logged_in,
            "max_age_s": self.max_age_s,
            "reason": self.reason,
            "fresh": self.fresh,
        }


def _unavailable_feed(
    status: str, label: str, reason: str, **kwargs: Any
) -> FeedHealth:
    return FeedHealth(
        status=status,
        label=label,
        reason=reason,
        fresh=False,
        **kwargs,
    )


def inspect_feed(
    path: Path | str,
    *,
    player_name: str | None = None,
    max_age: float = FEED_STALE_AFTER_S,
    now: float | None = None,
) -> FeedHealth:
    """Inspect the Target Lens JSON file without modifying it."""
    from opencvbot.plugin_feed import parse_snapshot

    current = time.time() if now is None else float(now)
    target = Path(path)
    try:
        raw = target.read_bytes()
    except FileNotFoundError:
        return _unavailable_feed(
            "missing",
            "Unavailable",
            "Target Lens feed file not found",
            max_age_s=max_age,
        )
    except OSError as exc:
        return _unavailable_feed(
            "missing",
            "Unavailable",
            f"Target Lens feed could not be read: {exc.__class__.__name__}",
            max_age_s=max_age,
        )
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return _unavailable_feed(
            "invalid",
            "Unavailable",
            "Target Lens feed is not valid JSON",
            max_age_s=max_age,
        )
    snapshot = parse_snapshot(data)
    if snapshot is None:
        return _unavailable_feed(
            "invalid", "Unavailable", "Target Lens feed is malformed", max_age_s=max_age
        )
    age = max(0.0, current - snapshot.timestamp)
    game_state = snapshot.game_state or None
    logged_in = snapshot.logged_in
    if snapshot.timestamp - current > 5.0:
        return _unavailable_feed(
            "invalid",
            "Unavailable",
            "Target Lens feed timestamp is in the future",
            age_s=age,
            game_state=game_state,
            logged_in=logged_in,
            max_age_s=max_age,
            player_present=snapshot.player is not None,
        )
    if age > float(max_age):
        return FeedHealth(
            status="stale",
            label="Stale",
            age_s=age,
            game_state=game_state,
            logged_in=logged_in,
            max_age_s=float(max_age),
            reason=f"Last observation is {format_age(age)} old (limit {float(max_age):g}s)",
            fresh=False,
            player_present=snapshot.player is not None,
        )
    if player_name:
        expected = str(player_name).strip()
        actual = snapshot.player.name.strip() if snapshot.player is not None else ""
        if expected and actual and actual != expected:
            return _unavailable_feed(
                "other_client",
                "Other client",
                f"Feed is currently showing another client ({actual})",
                age_s=age,
                game_state=game_state,
                logged_in=logged_in,
                max_age_s=max_age,
                player_present=snapshot.player is not None,
            )
    return FeedHealth(
        status="active",
        label="Active",
        age_s=age,
        game_state=game_state,
        logged_in=logged_in,
        max_age_s=float(max_age),
        reason="",
        fresh=True,
        player_present=snapshot.player is not None,
    )


def inspect_target_feed(
    feed: Any,
    *,
    now: float | None = None,
) -> FeedHealth:
    """Feed health for a :class:`opencvbot.plugin_feed.TargetFeed` instance."""
    current = time.time() if now is None else float(now)
    try:
        snapshot = feed.read()
    except Exception:  # noqa: BLE001 - never break the UI on feed access
        snapshot = None
    if snapshot is not None:
        age = max(0.0, current - snapshot.timestamp)
        return FeedHealth(
            status="active",
            label="Active",
            age_s=age,
            game_state=snapshot.game_state or None,
            logged_in=snapshot.logged_in,
            max_age_s=float(getattr(feed, "max_age", FEED_STALE_AFTER_S)),
            reason="",
            fresh=True,
            player_present=snapshot.player is not None,
        )
    return inspect_feed(
        getattr(feed, "path", ""),
        player_name=getattr(feed, "player_name", None),
        max_age=float(getattr(feed, "max_age", FEED_STALE_AFTER_S)),
        now=current,
    )


@dataclass(frozen=True)
class ClientHealth:
    connected: bool
    label: str
    detail: str = ""
    pid: int | None = None
    size: tuple[int, int] | None = None
    state: str = ""
    reason: str = ""

    @property
    def tone(self) -> str:
        if self.connected:
            return "success"
        return "error"


def disconnected_client(reason: str = "No RuneLite client bound") -> ClientHealth:
    return ClientHealth(
        connected=False,
        label="Disconnected",
        detail=reason,
        reason=reason,
    )


# -------------------------------------------------------------------- skills
@dataclass(frozen=True)
class SkillView:
    name: str
    icon_path: Path | None
    available: bool
    xp: int | None = None
    level: int | None = None
    next_level: int | None = None
    progress_pct: float | None = None
    xp_remaining: int | None = None
    session_start_xp: int | None = None
    session_xp: int | None = None
    xp_per_hour: float | None = None
    xp_per_hour_active: float | None = None
    status: str = (
        "unavailable"  # ok | stale | no_baseline | unavailable | not_applicable
    )
    reason: str = ""
    observed_age_s: float | None = None
    stale: bool = False
    reported_level: int | None = None
    boosted_level: int | None = None

    @property
    def tone(self) -> str:
        if not self.available or self.status in {"unavailable", "not_applicable"}:
            return "muted"
        if self.stale or self.status == "stale":
            return "warning"
        return "success"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "available": self.available,
            "status": self.status,
            "stale": self.stale,
            "xp": self.xp,
            "level": self.level,
            "next_level": self.next_level,
            "progress_pct": self.progress_pct,
            "xp_remaining": self.xp_remaining,
            "session_start_xp": self.session_start_xp,
            "session_xp": self.session_xp,
            "xp_per_hour": self.xp_per_hour,
            "xp_per_hour_active": self.xp_per_hour_active,
            "reason": self.reason,
            "observed_age_s": self.observed_age_s,
            "reported_level": self.reported_level,
            "boosted_level": self.boosted_level,
        }


def unavailable_skill(
    name: str, reason: str, *, status: str = "unavailable"
) -> SkillView:
    display = normalize_skill_name(name)
    return SkillView(
        name=display or "—",
        icon_path=skill_icon_path(display),
        available=False,
        status=status,
        reason=reason,
    )


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def extract_skill_observations(
    status: Mapping[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """Read optional skill observations from existing status maps.

    Supported optional shape (no game behavior depends on this):
    ``status["metrics"]["skills" | "xp"]`` or ``status["details"]["skills"]``::

        {"woodcutting": {"xp": 12345, "session_start_xp": 12000,
                         "observed_at_epoch": 1700000000.0}}
    """
    if not isinstance(status, Mapping):
        return {}
    containers: list[Any] = []
    for key in ("metrics", "details"):
        section = _mapping(status.get(key))
        containers.extend(
            [
                section.get("skills"),
                section.get("xp"),
                section.get("skill_xp"),
            ]
        )
    containers.extend([status.get("skills"), status.get("skill_xp"), status.get("xp")])
    found: dict[str, dict[str, Any]] = {}
    for raw in containers:
        if isinstance(raw, Mapping):
            for name, value in raw.items():
                display = normalize_skill_name(name)
                if not display:
                    continue
                if isinstance(value, Mapping):
                    item = dict(value)
                elif isinstance(value, (int, float)) and not isinstance(value, bool):
                    item = {"xp": value}
                else:
                    continue
                found.setdefault(display.lower(), item)
        elif isinstance(raw, list):
            for value in raw:
                if not isinstance(value, Mapping):
                    continue
                display = normalize_skill_name(value.get("name"))
                if display:
                    found.setdefault(display.lower(), dict(value))
    return found


def normalize_skill_observations(
    observations: Mapping[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """Normalise optional plugin/runtime skill observations by display key."""
    found: dict[str, dict[str, Any]] = {}
    if not isinstance(observations, Mapping):
        return found
    for name, value in observations.items():
        display = normalize_skill_name(name)
        if not display or not isinstance(value, Mapping):
            continue
        key = display.lower()
        if key not in found:
            found[key] = dict(value)
    return found


def _skill_observation_fields(
    raw: Mapping[str, Any],
) -> tuple[int | None, int | None, float | None]:
    xp_raw = raw.get("xp", raw.get("current_xp", raw.get("experience")))
    baseline_raw = raw.get(
        "session_start_xp",
        raw.get("baseline_xp", raw.get("start_xp")),
    )
    observed_raw = raw.get(
        "observed_at_epoch",
        raw.get("observed_at"),
    )
    try:
        xp = int(xp_raw) if xp_raw is not None else None
    except (TypeError, ValueError):
        xp = None
    try:
        baseline = int(baseline_raw) if baseline_raw is not None else None
    except (TypeError, ValueError):
        baseline = None
    observed: float | None = None
    if isinstance(observed_raw, (int, float)) and not isinstance(observed_raw, bool):
        observed = float(observed_raw)
    elif isinstance(observed_raw, str) and observed_raw.strip():
        try:
            observed = datetime.fromisoformat(observed_raw.strip()).timestamp()
        except (TypeError, ValueError, OSError):
            observed = None
    return xp, baseline, observed


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def build_skill_view(
    name: str,
    raw: Mapping[str, Any] | None,
    *,
    elapsed_s: float,
    active_s: float,
    now: float,
    heartbeat_fresh: bool | None,
    feed_fresh: bool = True,
) -> SkillView:
    display = normalize_skill_name(name)
    icon = skill_icon_path(display)
    if not raw:
        return unavailable_skill(display, "Skill XP telemetry unavailable")
    xp, baseline, observed = _skill_observation_fields(raw)
    if xp is None or xp < 0:
        return unavailable_skill(display, "Skill XP telemetry is missing an XP value")
    level, next_level, pct, remaining = xp_progress(xp)
    if level is None:
        return unavailable_skill(display, "Skill XP value is invalid")
    observed_age = max(0.0, now - observed) if observed is not None else None
    stale = (
        heartbeat_fresh is False
        or not feed_fresh
        or (observed_age is not None and observed_age > SKILL_STALE_AFTER_S)
    )
    session_xp: int | None = None
    reason = ""
    status = "ok"
    if baseline is None:
        status = "no_baseline"
        reason = "Session baseline XP not provided"
    elif baseline < 0 or xp < baseline:
        status = "no_baseline"
        reason = "Session baseline XP is invalid for this observation"
    else:
        session_xp = xp - baseline
    if stale:
        status = "stale"
        reason = (
            "Runtime heartbeat is stale — last known skill observation"
            if heartbeat_fresh is False
            else (
                "Observation feed is stale — last known skill observation"
                if not feed_fresh
                else f"Skill observation is {format_age(observed_age)} old"
            )
        )
    xp_per_hour = None
    xp_per_hour_active = None
    if session_xp is not None:
        if elapsed_s > 0:
            xp_per_hour = session_xp * 3600.0 / elapsed_s
        if active_s > 0:
            xp_per_hour_active = session_xp * 3600.0 / active_s
    return SkillView(
        name=display,
        icon_path=icon,
        available=True,
        xp=xp,
        level=level,
        next_level=next_level,
        progress_pct=pct,
        xp_remaining=remaining,
        session_start_xp=baseline,
        session_xp=session_xp,
        xp_per_hour=xp_per_hour,
        xp_per_hour_active=xp_per_hour_active,
        status=status,
        reason=reason,
        observed_age_s=observed_age,
        stale=stale,
        reported_level=_optional_int(raw.get("level")),
        boosted_level=_optional_int(raw.get("boosted")),
    )


# ------------------------------------------------------------------ progress
def operation_from_progress(
    note: str | None, fields: Mapping[str, Any] | None = None
) -> str:
    text = str(note or "").strip()
    if not text:
        return "—"
    data = dict(fields or {})
    key = text.lower()
    if key == "kill":
        target = data.get("monster") or data.get("target") or data.get("name")
        return f"Kill confirmed · {target}" if target else "Kill confirmed"
    if key == "chop":
        tree = data.get("tree")
        return f"Chopping · {tree}" if tree else "Chopping tree"
    if key == "cast":
        spot = data.get("spot")
        return f"Casting · {spot}" if spot else "Casting fishing spot"
    if key == "fish":
        return "Fishing catch confirmed"
    if key == "route":
        route = data.get("route")
        return f"Replaying route · {route}" if route else "Replaying route"
    if key == "login":
        return "Login confirmed"
    return text.replace("_", " ").capitalize()


def activity_counter(
    activity_id: str, fields: Mapping[str, Any] | None
) -> tuple[str, int | None]:
    label, key = ACTIVITY_COUNTERS.get(activity_id, ("Actions", "actions"))
    data = fields if isinstance(fields, Mapping) else {}
    raw = data.get(key)
    try:
        value = int(raw) if raw is not None and not isinstance(raw, bool) else None
    except (TypeError, ValueError):
        value = None
    return label, value


# --------------------------------------------------------------------- view
@dataclass(frozen=True)
class SessionView:
    preview: bool
    preview_label: str
    session_id: str
    lifecycle: str
    lifecycle_label: str
    phase: str
    phase_label: str
    operation: str
    state_entered_epoch: float | None
    state_duration_s: float | None
    elapsed_s: float
    active_s: float
    inactive_s: float
    break_remaining_s: float | None
    health: str
    health_label: str
    health_tone: str
    reason: str
    heartbeat_age_s: float | None
    heartbeat_fresh: bool | None
    heartbeat_label: str
    progress_age_s: float | None
    progress_fresh: bool | None
    progress_label: str
    progress_note: str
    progress_description: str
    progress_seq: int
    completed_work: int
    completed_work_at: float | None
    feed: FeedHealth
    client: ClientHealth
    skills: tuple[SkillView, ...]
    primary_skill: SkillView | None
    activity_id: str
    activity_name: str
    count_label: str
    count_value: int | None
    last_error: str | None
    error_count: int
    telemetry_available: bool
    status_dict: Mapping[str, Any] = field(default_factory=dict, repr=False)

    @property
    def flow_stage(self) -> str:
        if self.lifecycle in {"starting", "running", "stopping", "logging_in"}:
            return "monitor"
        if self.lifecycle in {"stopped", "completed", "error"}:
            return "review"
        return "configure"

    @property
    def flow_label(self) -> str:
        return FLOW_LABELS[self.flow_stage]

    @property
    def health_glyph(self) -> str:
        return HEALTH_GLYPHS.get(self.health, "—")

    def to_dict(self) -> dict[str, Any]:
        return {
            "preview": self.preview,
            "preview_label": self.preview_label,
            "session_id": self.session_id,
            "lifecycle": self.lifecycle,
            "lifecycle_label": self.lifecycle_label,
            "phase": self.phase,
            "phase_label": self.phase_label,
            "operation": self.operation,
            "state_entered_epoch": self.state_entered_epoch,
            "state_duration_s": self.state_duration_s,
            "elapsed_s": self.elapsed_s,
            "active_s": self.active_s,
            "inactive_s": self.inactive_s,
            "break_remaining_s": self.break_remaining_s,
            "health": self.health,
            "health_label": self.health_label,
            "health_glyph": self.health_glyph,
            "flow_stage": self.flow_stage,
            "flow_label": self.flow_label,
            "reason": self.reason,
            "heartbeat_age_s": self.heartbeat_age_s,
            "heartbeat_fresh": self.heartbeat_fresh,
            "heartbeat_label": self.heartbeat_label,
            "progress_age_s": self.progress_age_s,
            "progress_fresh": self.progress_fresh,
            "progress_label": self.progress_label,
            "progress_note": self.progress_note,
            "progress_description": self.progress_description,
            "progress_seq": self.progress_seq,
            "completed_work": self.completed_work,
            "feed": self.feed.to_dict(),
            "client": {
                "connected": self.client.connected,
                "label": self.client.label,
                "detail": self.client.detail,
                "pid": self.client.pid,
                "size": list(self.client.size) if self.client.size else None,
                "state": self.client.state,
                "reason": self.client.reason,
            },
            "skills": [skill.to_dict() for skill in self.skills],
            "activity_id": self.activity_id,
            "activity_name": self.activity_name,
            "count_label": self.count_label,
            "count_value": self.count_value,
            "last_error": self.last_error,
            "error_count": self.error_count,
            "telemetry_available": self.telemetry_available,
        }


def _phase_label(phase: Any) -> str:
    text = str(phase or "").strip()
    if not text:
        return "—"
    return ACTIVITY_NAMES.get(text.lower(), text.replace("_", " ").capitalize())


def _lifecycle_from_status(
    status: Mapping[str, Any] | None,
) -> tuple[str, Mapping[str, Any]]:
    if not isinstance(status, Mapping):
        return "unavailable", {}
    state = str(status.get("state") or "idle").strip().lower()
    details = _mapping(status.get("details"))
    outcome = str(details.get("outcome") or "").strip().lower()
    if state == "idle" and outcome in {"stopped", "completed", "error"}:
        state = outcome
    elif state == "closed":
        state = "stopped"
    return state, details


def _progress_status(
    lifecycle: str,
    progress_age_s: float | None,
    no_progress_elapsed_s: float | None,
    stall_after_s: float,
) -> tuple[str, bool | None, str, str]:
    if lifecycle not in {"starting", "running", "stopping", "logging_in"}:
        return "Not active", None, "Not active", ""
    if progress_age_s is not None:
        if lifecycle == "running" and progress_age_s > stall_after_s:
            reason = (
                f"No verified progress for {format_age(progress_age_s)} "
                f"(limit {stall_after_s:g}s)"
            )
            return "Stalled", False, "Stalled", reason
        return "Fresh", True, f"Fresh · {format_age(progress_age_s)}", ""
    if lifecycle == "running":
        elapsed = no_progress_elapsed_s if no_progress_elapsed_s is not None else 0.0
        if elapsed > stall_after_s:
            reason = (
                f"No verified progress for {format_age(elapsed)} "
                f"(limit {stall_after_s:g}s)"
            )
            return "Stalled", False, "Stalled", reason
        return (
            "No verified progress yet",
            None,
            "No verified progress yet",
            "",
        )
    return "Not active", None, "Not active", ""


def _select_combat_skill(skill_views: list[SkillView]) -> SkillView:
    by_name = {skill.name.lower(): skill for skill in skill_views}
    candidates = [by_name[name] for name in COMBAT_SKILL_CANDIDATES if name in by_name]
    if not candidates:
        return skill_views[0]
    return max(
        candidates,
        key=lambda skill: (
            skill.session_xp if skill.session_xp is not None else 0,
            -COMBAT_SKILL_CANDIDATES.index(skill.name.lower()),
        ),
    )


def build_session_view(
    *,
    status: Mapping[str, Any] | None,
    now: float | None = None,
    elapsed_s: float | None = None,
    active_s: float | None = None,
    inactive_s: float | None = None,
    break_remaining_s: float | None = None,
    state_entered_epoch: float | None = None,
    feed: FeedHealth | None = None,
    client: ClientHealth | None = None,
    expected_skill: str | None = None,
    activity_id: str = "",
    activity_name: str = "",
    progress_fields: Mapping[str, Any] | None = None,
    skill_observations: Mapping[str, Any] | None = None,
    preview: bool = False,
    preview_label: str = "",
    heartbeat_age_s: float | None = None,
    heartbeat_fresh: bool | None = None,
    heartbeat_interval_s: float | None = None,
    process_alive: bool | None = None,
    process_identity_ok: bool | None = None,
    stall_after_s: float = PROGRESS_STALL_AFTER_S,
    heartbeat_max_age_s: float = HEARTBEAT_STALE_AFTER_S,
) -> SessionView:
    current = time.time() if now is None else float(now)
    metrics = _mapping(status.get("metrics")) if isinstance(status, Mapping) else {}
    details = _mapping(status.get("details")) if isinstance(status, Mapping) else {}
    lifecycle, _ = _lifecycle_from_status(status)
    lifecycle_label = LIFECYCLE_LABELS.get(
        lifecycle, lifecycle.replace("_", " ").capitalize()
    )
    if not status:
        lifecycle = "unavailable"
        lifecycle_label = "Unavailable"
    phase_raw = status.get("phase") if isinstance(status, Mapping) else None
    phase = str(phase_raw or "")
    phase_label = _phase_label(phase_raw)
    session_id = (
        str(status.get("session_id") or "") if isinstance(status, Mapping) else ""
    )

    # Timers: prefer explicit RunTimer values, then existing status metrics.
    def _num(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        return number if math.isfinite(number) else None

    if elapsed_s is None:
        elapsed_s = _num(metrics.get("elapsed_s"))
    if active_s is None:
        active_s = _num(metrics.get("active_s"))
    if inactive_s is None:
        inactive_s = _num(metrics.get("antiban_s"))
        if inactive_s is None:
            inactive_s = _num(metrics.get("inactive_s"))
    if elapsed_s is None:
        if active_s is not None and inactive_s is not None:
            elapsed_s = active_s + inactive_s
        else:
            elapsed_s = 0.0
    if active_s is None:
        active_s = max(0.0, elapsed_s - (inactive_s or 0.0))
    if inactive_s is None:
        inactive_s = max(0.0, elapsed_s - active_s)
    elapsed_s = max(0.0, float(elapsed_s))
    active_s = max(0.0, float(active_s))
    inactive_s = max(0.0, float(inactive_s))

    # Heartbeat freshness.
    if heartbeat_age_s is None and isinstance(status, Mapping):
        hb_epoch = _num(status.get("heartbeat_epoch"))
        if hb_epoch is not None:
            heartbeat_age_s = max(0.0, current - hb_epoch)
    if heartbeat_interval_s is None and isinstance(status, Mapping):
        heartbeat_interval_s = _num(status.get("heartbeat_interval_s"))
    effective_heartbeat_limit = max(
        float(heartbeat_max_age_s),
        float(heartbeat_interval_s or 0.0) * 3.0,
    )
    if heartbeat_fresh is None:
        if heartbeat_age_s is None:
            heartbeat_fresh = None
        else:
            heartbeat_fresh = heartbeat_age_s <= effective_heartbeat_limit
    if heartbeat_fresh is True:
        heartbeat_label = f"Fresh · {format_age(heartbeat_age_s)}"
    elif heartbeat_fresh is False:
        heartbeat_label = f"Stale · {format_age(heartbeat_age_s)}"
    else:
        heartbeat_label = "Unavailable"

    # Verified progress.
    progress_epoch = (
        _num(status.get("last_progress_epoch")) if isinstance(status, Mapping) else None
    )
    progress_age_s = (
        max(0.0, current - progress_epoch) if progress_epoch is not None else None
    )
    started_epoch = (
        _num(status.get("started_epoch")) if isinstance(status, Mapping) else None
    )
    no_progress_elapsed = (
        max(0.0, current - started_epoch)
        if progress_epoch is None and started_epoch is not None
        else None
    )
    progress_label, progress_fresh, _progress_detail, progress_reason = (
        _progress_status(lifecycle, progress_age_s, no_progress_elapsed, stall_after_s)
    )
    progress_note = (
        str(status.get("last_progress_note") or "")
        if isinstance(status, Mapping)
        else ""
    )
    try:
        progress_seq = (
            int(status.get("progress_seq") or 0) if isinstance(status, Mapping) else 0
        )
    except (TypeError, ValueError):
        progress_seq = 0
    try:
        completed_work = (
            int(status.get("completed_work") or 0) if isinstance(status, Mapping) else 0
        )
    except (TypeError, ValueError):
        completed_work = 0
    completed_work_at = progress_epoch

    # Operation.
    raw_fields = progress_fields
    if raw_fields is None and isinstance(status, Mapping):
        raw_fields = details.get("progress_fields") or details.get(
            "last_progress_fields"
        )
    if not isinstance(raw_fields, Mapping):
        raw_fields = {}
    progress_description = (
        operation_from_progress(progress_note, raw_fields)
        if progress_note.strip()
        else ""
    )
    operation = (
        str(details.get("current_operation") or "").strip()
        if isinstance(status, Mapping)
        else ""
    )
    if not operation:
        if progress_note:
            operation = progress_description or progress_note
        elif lifecycle == "starting":
            operation = "Starting runtime"
        elif lifecycle == "logging_in":
            operation = "Logging in"
        elif lifecycle == "stopping":
            operation = "Stopping requested"
        elif lifecycle == "running":
            operation = "Awaiting verified progress"
        elif lifecycle == "error":
            operation = "Runtime error"
        elif lifecycle == "unavailable":
            operation = "Unavailable"
        else:
            operation = "—"
    if state_entered_epoch is None and isinstance(status, Mapping):
        for key in ("state_entered_epoch", "updated_epoch"):
            candidate = _num(status.get(key))
            if candidate is not None:
                state_entered_epoch = candidate
                break
    state_duration_s = (
        max(0.0, current - float(state_entered_epoch))
        if state_entered_epoch is not None
        else None
    )

    feed = feed or _unavailable_feed(
        "missing", "Unavailable", "Target Lens feed has not been checked"
    )
    client = client or disconnected_client()
    last_error_obj = status.get("last_error") if isinstance(status, Mapping) else None
    last_error = None
    if isinstance(last_error_obj, Mapping):
        last_error = str(
            last_error_obj.get("message") or last_error_obj.get("type") or ""
        )
    elif last_error_obj:
        last_error = str(last_error_obj)
    try:
        error_count = (
            int(status.get("error_count") or 0) if isinstance(status, Mapping) else 0
        )
    except (TypeError, ValueError):
        error_count = 0

    # Health classification — keeps liveness, connectivity, observation and
    # progress separate and never reports fresh heartbeat as healthy if a
    # required signal is stale/unavailable or progress has stalled.
    reason = ""
    if not status:
        health = "unavailable"
        reason = "Runtime telemetry is unavailable"
    elif lifecycle in {"idle", "stopped", "completed"}:
        health = lifecycle
        reason = ""
    elif lifecycle == "error":
        health = "error"
        reason = last_error or "Runtime ended with an error"
    elif process_alive is False:
        health = "stale"
        reason = "Runtime process is not alive"
    elif process_identity_ok is False:
        health = "stale"
        reason = "Runtime process identity does not match the session snapshot"
    elif heartbeat_fresh is not True:
        if heartbeat_age_s is None:
            health = "unavailable"
            reason = "Runtime heartbeat is unavailable"
        else:
            health = "stale"
            reason = (
                f"Runtime heartbeat is {format_age(heartbeat_age_s)} old "
                f"(limit {effective_heartbeat_limit:g}s)"
            )
    elif not client.connected:
        health = "disconnected"
        reason = client.reason or client.detail or "RuneLite client is not connected"
    elif lifecycle in {"starting", "running", "stopping"} and not feed.active:
        if feed.status == "stale":
            health = "stale"
            reason = feed.reason or "Target Lens observation feed is stale"
        else:
            health = "unavailable"
            reason = feed.reason or "Target Lens observation feed is unavailable"
    elif lifecycle == "running" and progress_fresh is False:
        health = "stalled"
        reason = progress_reason or "Task progress is stalled"
    else:
        health = "healthy"
        reason = ""

    # Skill observations.
    expected = normalize_skill_name(expected_skill) if expected_skill else ""
    raw_skills = (
        normalize_skill_observations(skill_observations)
        if skill_observations is not None
        else extract_skill_observations(status)
    )
    skill_views: list[SkillView] = []
    if raw_skills:
        ordered_names = list(raw_skills)
        if expected:
            expected_key = expected.lower()
            ordered_names.sort(key=lambda key: (key != expected_key, key))
        for key in ordered_names:
            skill_views.append(
                build_skill_view(
                    key,
                    raw_skills[key],
                    elapsed_s=elapsed_s,
                    active_s=active_s,
                    now=current,
                    heartbeat_fresh=heartbeat_fresh,
                    feed_fresh=feed.active,
                )
            )
    elif expected:
        if lifecycle in {"idle", "stopped", "completed"}:
            reason_skill = "No skill observations in the current session"
        elif feed.status == "stale" or heartbeat_fresh is False:
            reason_skill = (
                "Skill XP telemetry unavailable — last runtime telemetry is stale"
            )
        else:
            reason_skill = (
                "Skill XP telemetry unavailable — no skill observation available"
            )
        skill_views.append(unavailable_skill(expected, reason_skill))
    primary_skill: SkillView | None = None
    if skill_views and str(activity_id or phase or "").lower() != "travel":
        if expected:
            primary_skill = next(
                (
                    skill
                    for skill in skill_views
                    if skill.name.lower() == expected.lower()
                ),
                None,
            )
            if (
                primary_skill is None
                and str(activity_id or phase or "").lower() == "combat"
            ):
                primary_skill = _select_combat_skill(skill_views)
        elif str(activity_id or phase or "").lower() == "combat":
            primary_skill = _select_combat_skill(skill_views)
        else:
            primary_skill = skill_views[0]

    activity_id = str(activity_id or phase or "")
    activity_display = activity_name or ACTIVITY_NAMES.get(activity_id.lower(), "")
    count_label, count_value = activity_counter(activity_id, raw_fields)

    return SessionView(
        preview=bool(preview),
        preview_label=str(preview_label or ""),
        session_id=session_id,
        lifecycle=lifecycle,
        lifecycle_label=lifecycle_label,
        phase=phase,
        phase_label=phase_label,
        operation=operation,
        state_entered_epoch=state_entered_epoch,
        state_duration_s=state_duration_s,
        elapsed_s=elapsed_s,
        active_s=active_s,
        inactive_s=inactive_s,
        break_remaining_s=break_remaining_s,
        health=health,
        health_label=HEALTH_LABELS.get(health, health.replace("_", " ").capitalize()),
        health_tone=HEALTH_TONES.get(health, "muted"),
        reason=reason,
        heartbeat_age_s=heartbeat_age_s,
        heartbeat_fresh=heartbeat_fresh,
        heartbeat_label=heartbeat_label,
        progress_age_s=progress_age_s,
        progress_fresh=progress_fresh,
        progress_label=progress_label,
        progress_note=progress_note,
        progress_description=progress_description,
        progress_seq=progress_seq,
        completed_work=completed_work,
        completed_work_at=completed_work_at,
        feed=feed,
        client=client,
        skills=tuple(skill_views),
        primary_skill=primary_skill,
        activity_id=activity_id,
        activity_name=activity_display or activity_id or "Activity",
        count_label=count_label,
        count_value=count_value,
        last_error=last_error,
        error_count=error_count,
        telemetry_available=isinstance(status, Mapping) and bool(status),
        status_dict=dict(status) if isinstance(status, Mapping) else {},
    )


@dataclass(frozen=True)
class DiagnosticRow:
    label: str
    value: str
    tone: str = "normal"  # normal | muted | success | warning | error | info | accent
    group: str = "Session"


@dataclass(frozen=True)
class ReviewMetric:
    label: str
    value: str
    tone: str = "normal"


def review_metrics(view: SessionView) -> list[ReviewMetric]:
    """Final-session summary derived only from existing runtime telemetry."""
    if view.telemetry_available:
        if view.completed_work or view.progress_seq:
            verified = (
                f"{view.completed_work} completed · {view.progress_seq} verified events"
            )
            verified_tone = "success"
        elif view.flow_stage == "monitor":
            verified = "Awaiting verified outcome"
            verified_tone = "warning"
        else:
            verified = "No verified outcomes recorded"
            verified_tone = "muted"
    else:
        verified = "Unavailable"
        verified_tone = "muted"
    count_value = (
        str(view.count_value) if view.count_value is not None else "Unavailable"
    )
    error_value = str(view.error_count)
    if view.last_error:
        error_value += f" · {view.last_error}"
    return [
        ReviewMetric("Final elapsed", format_hms(view.elapsed_s), "normal"),
        ReviewMetric(
            "Active",
            format_hms(view.active_s),
            "success" if view.active_s > 0 else "muted",
        ),
        ReviewMetric("Inactive", format_hms(view.inactive_s), "muted"),
        ReviewMetric(
            view.count_label,
            count_value,
            "normal" if view.count_value is not None else "muted",
        ),
        ReviewMetric("Verified outcomes", verified, verified_tone),
        ReviewMetric(
            "Errors",
            error_value,
            "error" if (view.error_count or view.last_error) else "muted",
        ),
    ]


def _skill_telemetry_summary(view: SessionView) -> str:
    observed = [skill for skill in view.skills if skill.available]
    if observed:
        with_baseline = [skill for skill in observed if skill.session_xp is not None]
        stale = [skill for skill in observed if skill.stale]
        if with_baseline:
            changed = sum(1 for skill in with_baseline if skill.session_xp > 0)
            text = f"{len(observed)} observed · {changed} changed this session"
        else:
            text = f"{len(observed)} observed · baseline unavailable"
        if stale:
            text += f" · {len(stale)} stale"
        return text
    if view.primary_skill is not None and not view.primary_skill.available:
        return view.primary_skill.reason or "Unavailable"
    if view.telemetry_available:
        return "No skill observations"
    return "Unavailable"


def _skill_telemetry_tone(view: SessionView) -> str:
    observed = [skill for skill in view.skills if skill.available]
    if observed:
        return "warning" if any(skill.stale for skill in observed) else "info"
    return "muted"


def diagnostic_rows(
    view: SessionView,
    *,
    buffered_events: int = 0,
    log_limit: int = LOG_BUFFER_LIMIT,
    source_label: str = "OpenCVBot observability + Target Lens feed",
) -> list[DiagnosticRow]:
    client_detail = view.client.label
    if view.client.detail:
        client_detail = f"{view.client.label} · {view.client.detail}"
    feed_value = view.feed.label
    if view.feed.age_s is not None:
        feed_value += f" · {format_age(view.feed.age_s)} old"
    if view.feed.game_state:
        feed_value += f" · {view.feed.game_state}"
    progress_value = view.progress_label
    if view.progress_age_s is not None:
        progress_value += f" · age {format_age(view.progress_age_s)}"
    elif view.progress_description or view.progress_note:
        progress_value += f" · {view.progress_description or view.progress_note}"
    health_tone = view.health_tone
    progress_tone = (
        "success"
        if view.progress_fresh
        else "error"
        if view.progress_fresh is False
        else "warning"
        if view.lifecycle == "running"
        else "muted"
    )
    feed_value_tone = view.feed.tone
    if view.telemetry_available:
        if view.completed_work or view.progress_seq:
            verified_value = (
                f"{view.completed_work} completed · {view.progress_seq} verified events"
            )
            verified_tone = "success"
        elif view.flow_stage == "monitor":
            verified_value = "Awaiting verified outcome"
            verified_tone = "warning"
        else:
            verified_value = "No verified outcomes recorded"
            verified_tone = "muted"
    else:
        verified_value = "Unavailable"
        verified_tone = "muted"
    rows = [
        DiagnosticRow("Session ID", view.session_id or "—", group="Session"),
        DiagnosticRow("Lifecycle", view.lifecycle_label, group="Session"),
        DiagnosticRow("Phase", view.phase_label, group="Session"),
        DiagnosticRow("Operation", view.operation, group="Session"),
        DiagnosticRow(
            "Lifecycle state age",
            format_hms(view.state_duration_s),
            group="Session",
        ),
        DiagnosticRow(
            "Runtime health",
            f"{view.health_glyph} {view.health_label}",
            health_tone,
            group="Runtime health",
        ),
        DiagnosticRow(
            "Health reason",
            view.reason or "None",
            health_tone if view.reason else "muted",
            group="Runtime health",
        ),
        DiagnosticRow(
            "Runtime heartbeat",
            view.heartbeat_label,
            "success"
            if view.heartbeat_fresh
            else "warning"
            if view.heartbeat_age_s is not None
            else "muted",
            group="Runtime health",
        ),
        DiagnosticRow(
            "Last verified progress",
            (
                f"{format_age(view.progress_age_s)} ago · "
                f"{view.progress_description or view.progress_note or 'verified progress'}"
                if view.progress_age_s is not None
                else (
                    "No verified progress recorded"
                    if view.telemetry_available
                    else "Unavailable"
                )
            ),
            progress_tone,
            group="Activity progress",
        ),
        DiagnosticRow(
            "Progress freshness",
            progress_value,
            progress_tone,
            group="Activity progress",
        ),
        DiagnosticRow(
            "Verified outcomes",
            verified_value,
            verified_tone,
            group="Activity progress",
        ),
        DiagnosticRow(
            "Skill telemetry",
            _skill_telemetry_summary(view),
            _skill_telemetry_tone(view),
            group="Activity progress",
        ),
        DiagnosticRow(
            "Client connection",
            client_detail,
            "success" if view.client.connected else "error",
            group="Connectivity & observations",
        ),
        DiagnosticRow(
            "Target Lens feed",
            feed_value,
            feed_value_tone,
            group="Connectivity & observations",
        ),
        DiagnosticRow(
            "Observation freshness",
            (
                f"{view.feed.label} · {format_age(view.feed.age_s)} (limit {view.feed.max_age_s:g}s)"
                if view.feed.age_s is not None
                else f"{view.feed.label} · {view.feed.reason or 'no observation'}"
            ),
            feed_value_tone,
            group="Connectivity & observations",
        ),
        DiagnosticRow(
            "Game state",
            view.feed.game_state or "Unavailable",
            "normal" if view.feed.game_state else "muted",
            group="Connectivity & observations",
        ),
        DiagnosticRow(
            "Recognition FPS",
            "Unavailable — not measured",
            "muted",
            group="Performance",
        ),
        DiagnosticRow(
            "CPU / RSS",
            "Unavailable — not measured",
            "muted",
            group="Performance",
        ),
        DiagnosticRow(
            "Last error",
            view.last_error or "None",
            "error" if view.last_error else "muted",
            group="Errors & logs",
        ),
        DiagnosticRow("Error count", str(view.error_count), group="Errors & logs"),
        DiagnosticRow(
            "Buffered events",
            f"{buffered_events} / {log_limit}",
            "muted",
            group="Errors & logs",
        ),
        DiagnosticRow(
            "Telemetry source",
            "PREVIEW FIXTURE · simulated telemetry — not connected to RuneLite"
            if view.preview
            else source_label,
            "accent" if view.preview else "normal",
            group="Telemetry",
        ),
    ]
    return rows


# ---------------------------------------------------------------------- logs
@dataclass(frozen=True)
class LogRecord:
    timestamp_epoch: float
    timestamp: str
    level: str
    source: str
    message: str
    session_id: str | None = None
    operation: str | None = None

    def to_export_dict(self) -> dict[str, Any]:
        return {
            "timestamp": sanitize_text(self.timestamp, limit=80),
            "timestamp_epoch": self.timestamp_epoch,
            "severity": sanitize_text(self.level, limit=20),
            "source": sanitize_text(self.source, limit=120),
            "message": sanitize_text(self.message),
            "session_id": sanitize_text(self.session_id, limit=160)
            if self.session_id
            else None,
            "operation": sanitize_text(self.operation, limit=120)
            if self.operation
            else None,
        }


def normalize_severity(level: Any, message: str = "") -> str:
    text = str(level or "").strip().upper()
    if text in {"DEBUG", "INFO", "WARN", "WARNING", "ERROR"}:
        return "WARN" if text == "WARNING" else text
    lower = message.lower()
    if "error" in lower or "failed" in lower or "exception" in lower:
        return "ERROR"
    if "warning" in lower or "not active" in lower:
        return "WARN"
    return "INFO"


class LogStore:
    """Bounded in-memory structured log view; never touches persisted logs."""

    def __init__(self, limit: int = LOG_BUFFER_LIMIT) -> None:
        self.limit = max(1, int(limit))
        self._records: deque[LogRecord] = deque(maxlen=self.limit)

    @property
    def records(self) -> list[LogRecord]:
        return list(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def append(
        self,
        message: str,
        *,
        level: str | None = None,
        source: str = "GUI",
        timestamp_epoch: float | None = None,
        session_id: str | None = None,
        operation: str | None = None,
    ) -> LogRecord:
        epoch = time.time() if timestamp_epoch is None else float(timestamp_epoch)
        text = sanitize_text(str(message))
        severity = normalize_severity(level, text)
        record = LogRecord(
            timestamp_epoch=epoch,
            timestamp=utc_iso(epoch),
            level=severity,
            source=sanitize_text(str(source or "GUI"), limit=120),
            message=text,
            session_id=session_id,
            operation=operation,
        )
        self._records.append(record)
        return record

    def clear_view(self) -> None:
        self._records.clear()

    def sources(self) -> list[str]:
        return sorted({record.source for record in self._records})

    def filtered(
        self,
        *,
        search: str = "",
        level: str = "All levels",
        source: str = "All sources",
        limit: int | None = None,
    ) -> list[LogRecord]:
        query = str(search or "").strip().lower()
        wanted_level = str(level or "All levels").strip().upper()
        wanted_source = str(source or "All sources").strip()
        result: list[LogRecord] = []
        for record in self._records:
            if (
                wanted_level not in {"", "ALL LEVELS", "ALL"}
                and record.level != wanted_level
            ):
                continue
            if (
                wanted_source not in {"", "All sources"}
                and record.source != wanted_source
            ):
                continue
            if query:
                text_haystack = (
                    f"{record.level} {record.source} "
                    f"{record.message} {record.operation or ''}"
                ).lower()
                full_haystack = f"{record.timestamp} {text_haystack}"
                if query not in full_haystack and not (
                    len(query.split()) > 1
                    and all(token in text_haystack for token in query.split())
                ):
                    continue
            result.append(record)
        if limit is not None:
            result = result[-max(0, int(limit)) :]
        return result

    def format_lines(self, records: Iterable[LogRecord] | None = None) -> str:
        chosen = self.records if records is None else list(records)
        lines = []
        for record in chosen:
            local_time = datetime.fromtimestamp(record.timestamp_epoch).strftime(
                "%H:%M:%S"
            )
            lines.append(
                f"{local_time}  {record.level:<5}  {record.source:<12}  {record.message}"
            )
        return "\n".join(lines)

    def export_records(
        self, records: Iterable[LogRecord] | None = None
    ) -> list[dict[str, Any]]:
        chosen = self.records if records is None else list(records)
        return [sanitize_value(record.to_export_dict()) for record in chosen]


# ---------------------------------------------------------------- diagnostics
_ACCOUNT_SENSITIVE_KEYS = {
    "client_title",
    "client_name",
    "character",
    "character_name",
    "player",
    "player_name",
    "account",
    "account_name",
    "title",
}


def _redact_accounts(value: Any, names: Iterable[str]) -> Any:
    cleaned_names = sorted(
        {str(name).strip() for name in names if name and len(str(name).strip()) >= 3},
        key=len,
        reverse=True,
    )

    def walk(item: Any, key: str | None = None) -> Any:
        if key is not None and key.lower() in _ACCOUNT_SENSITIVE_KEYS:
            return "[REDACTED_ACCOUNT]" if item not in (None, "") else item
        if isinstance(item, Mapping):
            return {k: walk(v, str(k)) for k, v in item.items()}
        if isinstance(item, (list, tuple)):
            return [walk(v) for v in item]
        if isinstance(item, str):
            text = item
            for name in cleaned_names:
                text = text.replace(name, "[REDACTED_ACCOUNT]")
            return text
        return item

    return walk(value)


def redact_account_names(value: Any, names: Iterable[str]) -> Any:
    """Public wrapper used by log/diagnostic export redaction."""
    return _redact_accounts(value, names)


def _redact_path(value: Any, key: str | None = None) -> Any:
    if (
        key is not None
        and key.lower()
        in {"path", "file", "journal_path", "run_status_file", "app_log_path"}
        and isinstance(value, str)
    ):
        return Path(value).name if value else value
    if isinstance(value, Mapping):
        return {k: _redact_path(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_path(v) for v in value]
    return value


def collect_account_names(
    *,
    status: Mapping[str, Any] | None = None,
    client: ClientHealth | None = None,
    feed: FeedHealth | None = None,
) -> list[str]:
    _ = feed
    names: set[str] = set()
    if client is not None and client.detail and " - " in client.detail:
        # ClientHealth detail starts with the window title; the suffix after
        # " - " is treated as a character name for export redaction.
        names.add(client.detail.rsplit(" - ", 1)[1].split(" · ", 1)[0].strip())
    if isinstance(status, Mapping):
        metadata = _mapping(status.get("metadata"))
        title = str(metadata.get("client_title") or "")
        if " - " in title:
            names.add(title.rsplit(" - ", 1)[1].strip())
    return sorted(n for n in names if n and len(n) >= 3)


def build_diagnostic_bundle(
    view: SessionView,
    *,
    status: Mapping[str, Any] | None,
    logs: Iterable[LogRecord | Mapping[str, Any]] = (),
    diagnostics: Iterable[DiagnosticRow] = (),
    settings: Mapping[str, Any] | None = None,
    account_names: Iterable[str] = (),
    extra: Mapping[str, Any] | None = None,
    exported_at: float | None = None,
) -> dict[str, Any]:
    """Build a secret/account-redacted diagnostic export dictionary."""
    epoch = time.time() if exported_at is None else float(exported_at)
    names = set(
        collect_account_names(status=status, client=view.client, feed=view.feed)
    )
    names.update(str(name) for name in account_names if name)
    log_dicts: list[dict[str, Any]] = []
    for record in logs:
        if isinstance(record, LogRecord):
            log_dicts.append(record.to_export_dict())
        elif isinstance(record, Mapping):
            log_dicts.append(sanitize_value(dict(record)))
    diag_rows = [
        {"label": row.label, "value": row.value, "tone": row.tone}
        for row in diagnostics
    ]
    bundle: dict[str, Any] = {
        "schema": "osrs-agent-diagnostics-v1",
        "exported_at": utc_iso(epoch),
        "exported_epoch": epoch,
        "privacy": (
            "Credentials and account identifiers are redacted; local absolute "
            "paths are reduced to filenames. Verify before sharing."
        ),
        "view": view.to_dict(),
        "diagnostics": diag_rows,
        "logs": log_dicts,
        "runtime_status": sanitize_value(dict(status or {})),
        "config": sanitize_value(dict(settings or {})),
    }
    if extra:
        bundle["extra"] = sanitize_value(dict(extra))
    bundle = sanitize_value(bundle)
    bundle = _redact_accounts(bundle, names)
    bundle = _redact_path(bundle)
    return bundle


# ------------------------------------------------------------------- fixtures
PREVIEW_SCENARIOS = (
    "combat-running",
    "woodcutting-running",
    "fishing-running",
    "stalled-progress",
    "disconnected",
    "stale-telemetry",
    "missing-xp",
    "multiple-skills",
    "idle",
    "stopped",
)


def _preview_status(
    *,
    now: float,
    state: str,
    phase: str,
    started_offset: float,
    heartbeat_offset: float = 0.4,
    elapsed: float = 0.0,
    active: float = 0.0,
    inactive: float = 0.0,
    progress_offset: float | None = 3.0,
    progress_note: str = "",
    progress_fields: Mapping[str, Any] | None = None,
    operation: str = "",
    skills: Mapping[str, Any] | None = None,
    outcome: str | None = None,
    last_error: str | None = None,
) -> dict[str, Any]:
    details: dict[str, Any] = {
        "current_operation": operation,
        "progress_fields": dict(progress_fields or {}),
    }
    if outcome:
        details["outcome"] = outcome
    metrics: dict[str, Any] = {
        "elapsed_s": elapsed,
        "active_s": active,
        "antiban_s": inactive,
    }
    if skills:
        metrics["skills"] = dict(skills)
    return {
        "schema_version": 1,
        "run_id": "previewfixture000000000000000000",
        "session_id": f"preview-{phase}-{state}",
        "component": "opencvbot-gui-preview",
        "pid": 0,
        "started_at": utc_iso(now - started_offset),
        "started_epoch": now - started_offset,
        "state": state,
        "phase": phase,
        "heartbeat_at": utc_iso(now - heartbeat_offset),
        "heartbeat_epoch": now - heartbeat_offset,
        "heartbeat_interval_s": 1.0,
        "heartbeat_active": True,
        "updated_at": utc_iso(now),
        "updated_epoch": now,
        "last_activity_at": utc_iso(now - max(0.0, heartbeat_offset)),
        "last_activity_epoch": now - max(0.0, heartbeat_offset),
        "last_progress_at": utc_iso(now - progress_offset)
        if progress_offset is not None
        else None,
        "last_progress_epoch": now - progress_offset
        if progress_offset is not None
        else None,
        "last_progress_note": progress_note,
        "progress_seq": 12 if progress_offset is not None else 0,
        "completed_work": 12 if progress_offset is not None else 0,
        "metadata": {
            "application": "OSRS Agent",
            "bot_id": phase,
            "client_title": "RuneLite - PreviewCharacter",
        },
        "details": details,
        "metrics": metrics,
        "last_error": {
            "type": "PreviewError",
            "message": last_error,
        }
        if last_error
        else None,
        "error_count": 1 if last_error else 0,
    }


def _preview_logs(
    now: float, entries: list[tuple[float, str, str, str]]
) -> list[dict[str, Any]]:
    rows = []
    for offset, level, source, message in entries:
        rows.append(
            {
                "timestamp_epoch": now - offset,
                "level": level,
                "source": source,
                "message": message,
                "session_id": "preview",
            }
        )
    return rows


def get_preview_fixture(
    scenario: str = "combat-running", *, now: float | None = None
) -> dict[str, Any]:
    """Return an explicitly simulated fixture for preview/tests only."""
    current = time.time() if now is None else float(now)
    name = str(scenario or "combat-running").strip().lower()
    if name not in PREVIEW_SCENARIOS:
        raise ValueError(f"unknown preview scenario: {scenario}")
    connected = ClientHealth(
        connected=True,
        label="Connected",
        detail="RuneLite - PreviewCharacter · PID 42840 · 1038×503 · background",
        pid=42840,
        size=(1038, 503),
        state="background",
    )
    active_feed = FeedHealth(
        status="active",
        label="Active",
        age_s=0.4,
        game_state="LOGGED_IN",
        logged_in=True,
        max_age_s=5.0,
        fresh=True,
        player_present=True,
    )
    missing_feed = _unavailable_feed(
        "missing", "Unavailable", "Target Lens feed file not found"
    )
    strength_base = xp_for_level(12)
    strength_xp = strength_base + 3240
    base_common = {
        "preview": True,
        "preview_label": "PREVIEW FIXTURE · simulated telemetry, not connected to RuneLite",
        "now": current,
        "feed": active_feed,
        "client": connected,
        "elapsed_s": 2509.0,
        "active_s": 324.0,
        "inactive_s": 2185.0,
        "break_remaining_s": None,
        "break_next_in_s": 1127.0,
        "break_interval_s": 1800.0,
        "state_entered_epoch": current - 2495.0,
        "activity_id": "combat",
        "activity_name": "Combat",
        "expected_skill": "Strength",
        "progress_fields": {"kills": 235, "attacks": 245},
        "skills": {
            "Strength": {
                "xp": strength_xp,
                "session_start_xp": strength_base,
                "observed_at_epoch": current - 0.5,
            }
        },
        "status": _preview_status(
            now=current,
            state="running",
            phase="combat",
            started_offset=2509.0,
            progress_offset=12.0,
            progress_note="kill",
            progress_fields={"kills": 235, "attacks": 245},
            operation="Engage · Cow #2858",
            elapsed=2509.0,
            active=324.0,
            inactive=2185.0,
            skills={
                "Strength": {
                    "xp": strength_xp,
                    "session_start_xp": strength_base,
                    "observed_at_epoch": current - 0.5,
                }
            },
        ),
        "logs": _preview_logs(
            current,
            [
                (2509, "INFO", "Session", "Simulation started — preview fixture"),
                (2495, "DEBUG", "Runtime", "Combat runtime initialized"),
                (12, "INFO", "Runtime", "Kill #235 confirmed · Cow"),
                (9, "INFO", "XP", "Strength +3240 XP observed (fixture)"),
                (
                    5,
                    "WARN",
                    "XP",
                    "Interaction retry (target did not engage) [fixture]",
                ),
                (2, "INFO", "Runtime", "Attack Cow · Target Lens fast path"),
            ],
        ),
    }
    if name == "combat-running":
        return base_common
    if name == "woodcutting-running":
        base_xp = xp_for_level(35)
        cur_xp = base_xp + 420
        status = _preview_status(
            now=current,
            state="running",
            phase="woodcutting",
            started_offset=900.0,
            progress_offset=4.0,
            progress_note="chop",
            progress_fields={"chops": 42, "tree": "Oak"},
            operation="Chopping · Oak",
            elapsed=900.0,
            active=820.0,
            inactive=80.0,
            skills={
                "Woodcutting": {
                    "xp": cur_xp,
                    "session_start_xp": base_xp,
                    "observed_at_epoch": current - 0.3,
                }
            },
        )
        return {
            **base_common,
            "activity_id": "woodcutting",
            "activity_name": "Woodcutting",
            "expected_skill": "Woodcutting",
            "elapsed_s": 900.0,
            "active_s": 820.0,
            "inactive_s": 80.0,
            "state_entered_epoch": current - 895.0,
            "progress_fields": {"chops": 42, "tree": "Oak"},
            "skills": {
                "Woodcutting": {
                    "xp": cur_xp,
                    "session_start_xp": base_xp,
                    "observed_at_epoch": current - 0.3,
                }
            },
            "status": status,
            "logs": _preview_logs(
                current,
                [
                    (
                        900,
                        "INFO",
                        "Session",
                        "Simulation started — woodcutting preview",
                    ),
                    (4, "INFO", "Runtime", "Chop #42 confirmed · Oak [fixture]"),
                    (2, "INFO", "XP", "Woodcutting +420 XP observed (fixture)"),
                ],
            ),
        }
    if name == "fishing-running":
        base_xp = xp_for_level(50)
        cur_xp = base_xp + 650
        status = _preview_status(
            now=current,
            state="running",
            phase="fishing",
            started_offset=1200.0,
            progress_offset=5.0,
            progress_note="fish",
            progress_fields={"fish": 18, "casts": 24},
            operation="Fishing catch confirmed",
            elapsed=1200.0,
            active=1100.0,
            inactive=100.0,
            skills={
                "Fishing": {
                    "xp": cur_xp,
                    "session_start_xp": base_xp,
                    "observed_at_epoch": current - 0.4,
                }
            },
        )
        return {
            **base_common,
            "activity_id": "fishing",
            "activity_name": "Fishing",
            "expected_skill": "Fishing",
            "elapsed_s": 1200.0,
            "active_s": 1100.0,
            "inactive_s": 100.0,
            "state_entered_epoch": current - 1195.0,
            "progress_fields": {"fish": 18, "casts": 24},
            "skills": {
                "Fishing": {
                    "xp": cur_xp,
                    "session_start_xp": base_xp,
                    "observed_at_epoch": current - 0.4,
                }
            },
            "status": status,
            "logs": _preview_logs(
                current,
                [
                    (1200, "INFO", "Session", "Simulation started — fishing preview"),
                    (5, "INFO", "Runtime", "Fishing catch confirmed [fixture]"),
                    (2, "INFO", "XP", "Fishing +650 XP observed (fixture)"),
                ],
            ),
        }
    if name == "stalled-progress":
        status = dict(base_common["status"])
        status = dict(status)
        status["last_progress_epoch"] = current - 241.0
        status["last_progress_at"] = utc_iso(current - 241.0)
        status["details"] = {
            **dict(status.get("details") or {}),
            "current_operation": "Waiting for target · Cow",
        }
        logs = _preview_logs(
            current,
            [
                (2509, "INFO", "Session", "Simulation started — preview fixture"),
                (241, "INFO", "Runtime", "Kill #235 confirmed · Cow [fixture]"),
                (0, "ERROR", "Watchdog", "No verified progress for 4m (fixture)"),
            ],
        )
        return {
            **base_common,
            "status": status,
            "logs": logs,
            "skills": {
                "Strength": {
                    "xp": strength_xp,
                    "session_start_xp": strength_base,
                    "observed_at_epoch": current - 240.0,
                }
            },
        }
    if name == "disconnected":
        status = _preview_status(
            now=current,
            state="running",
            phase="combat",
            started_offset=120.0,
            progress_offset=30.0,
            progress_note="kill",
            operation="Waiting for client",
            elapsed=120.0,
            active=100.0,
            inactive=20.0,
            skills={
                "Strength": {
                    "xp": strength_xp,
                    "session_start_xp": strength_base,
                    "observed_at_epoch": current - 30.0,
                }
            },
        )
        return {
            **base_common,
            "client": disconnected_client(
                "Bound RuneLite window is no longer available"
            ),
            "feed": missing_feed,
            "elapsed_s": 120.0,
            "active_s": 100.0,
            "inactive_s": 20.0,
            "state_entered_epoch": current - 110.0,
            "status": status,
            "logs": _preview_logs(
                current,
                [
                    (120, "INFO", "Session", "Simulation started — preview fixture"),
                    (30, "WARN", "Runtime", "RuneLite client disconnected [fixture]"),
                ],
            ),
        }
    if name == "stale-telemetry":
        status = _preview_status(
            now=current,
            state="running",
            phase="combat",
            started_offset=180.0,
            heartbeat_offset=14.0,
            progress_offset=20.0,
            progress_note="kill",
            operation="Last known operation",
            elapsed=180.0,
            active=150.0,
            inactive=30.0,
            skills={
                "Strength": {
                    "xp": strength_xp,
                    "session_start_xp": strength_base,
                    "observed_at_epoch": current - 20.0,
                }
            },
        )
        feed = FeedHealth(
            status="stale",
            label="Stale",
            age_s=18.0,
            game_state="LOGGED_IN",
            logged_in=True,
            max_age_s=5.0,
            reason="Last observation is 18s old (limit 5s)",
            fresh=False,
            player_present=True,
        )
        return {
            **base_common,
            "feed": feed,
            "elapsed_s": 180.0,
            "active_s": 150.0,
            "inactive_s": 30.0,
            "state_entered_epoch": current - 170.0,
            "status": status,
            "logs": _preview_logs(
                current,
                [
                    (180, "INFO", "Session", "Simulation started — preview fixture"),
                    (14, "WARN", "Runtime", "Heartbeat delayed (fixture)"),
                    (18, "WARN", "Target Lens", "Observation feed stale (fixture)"),
                ],
            ),
        }
    if name == "missing-xp":
        status = _preview_status(
            now=current,
            state="running",
            phase="woodcutting",
            started_offset=100.0,
            progress_offset=7.0,
            progress_note="chop",
            progress_fields={"chops": 5, "tree": "Tree"},
            operation="Chopping · Tree",
            elapsed=100.0,
            active=90.0,
            inactive=10.0,
        )
        return {
            **base_common,
            "activity_id": "woodcutting",
            "activity_name": "Woodcutting",
            "expected_skill": "Woodcutting",
            "elapsed_s": 100.0,
            "active_s": 90.0,
            "inactive_s": 10.0,
            "state_entered_epoch": current - 95.0,
            "progress_fields": {"chops": 5, "tree": "Tree"},
            "skills": {},
            "status": status,
            "logs": _preview_logs(
                current,
                [
                    (100, "INFO", "Session", "Simulation started — preview fixture"),
                    (7, "INFO", "Runtime", "Chop #5 confirmed · Tree [fixture]"),
                ],
            ),
        }
    if name == "multiple-skills":
        hp_xp = xp_for_level(13) + 40
        atk_xp = xp_for_level(15) + 120
        skills = {
            "Strength": {
                "xp": strength_xp,
                "session_start_xp": strength_base,
                "observed_at_epoch": current - 0.4,
            },
            "Hitpoints": {
                "xp": hp_xp,
                "session_start_xp": xp_for_level(13),
                "observed_at_epoch": current - 0.4,
            },
            "Attack": {
                "xp": atk_xp,
                "session_start_xp": xp_for_level(15),
                "observed_at_epoch": current - 0.4,
            },
        }
        status = _preview_status(
            now=current,
            state="running",
            phase="combat",
            started_offset=600.0,
            progress_offset=5.0,
            progress_note="kill",
            progress_fields={"kills": 77, "attacks": 79},
            operation="Kill confirmed · Cow",
            elapsed=600.0,
            active=560.0,
            inactive=40.0,
            skills=skills,
        )
        return {
            **base_common,
            "elapsed_s": 600.0,
            "active_s": 560.0,
            "inactive_s": 40.0,
            "state_entered_epoch": current - 595.0,
            "progress_fields": {"kills": 77, "attacks": 79},
            "skills": skills,
            "status": status,
            "logs": _preview_logs(
                current,
                [
                    (600, "INFO", "Session", "Simulation started — preview fixture"),
                    (5, "INFO", "Runtime", "Kill #77 confirmed · Cow [fixture]"),
                    (3, "INFO", "XP", "Multiple skill observations (fixture)"),
                ],
            ),
        }
    if name == "stopped":
        base_xp = xp_for_level(12)
        cur_xp = base_xp + 3240
        status = _preview_status(
            now=current,
            state="idle",
            phase="idle",
            started_offset=2509.0,
            heartbeat_offset=0.3,
            progress_offset=12.0,
            progress_note="kill",
            progress_fields={"kills": 235, "attacks": 245},
            operation="Stopped by user",
            elapsed=2509.0,
            active=324.0,
            inactive=2185.0,
            skills={
                "Strength": {
                    "xp": cur_xp,
                    "session_start_xp": base_xp,
                    "observed_at_epoch": current - 12.0,
                }
            },
            outcome="stopped",
        )
        status["metrics"]["skills"] = {
            "Strength": {
                "xp": cur_xp,
                "session_start_xp": base_xp,
                "observed_at_epoch": current - 12.0,
            }
        }
        return {
            **base_common,
            "status": status,
            "elapsed_s": 2509.0,
            "active_s": 324.0,
            "inactive_s": 2185.0,
            "state_entered_epoch": current - 30.0,
            "progress_fields": {"kills": 235, "attacks": 245},
            "skills": status["metrics"]["skills"],
            "logs": _preview_logs(
                current,
                [
                    (2509, "INFO", "Session", "Simulation started — preview fixture"),
                    (30, "INFO", "Session", "Stop requested by user [fixture]"),
                    (
                        30,
                        "INFO",
                        "Session",
                        "Done: elapsed=2509.0s active=324.0s antiban=2185.0s kills=235 [fixture]",
                    ),
                    (12, "INFO", "Runtime", "Kill #235 confirmed ? Cow [fixture]"),
                ],
            ),
        }
    # idle
    status = _preview_status(
        now=current,
        state="idle",
        phase="idle",
        started_offset=0.0,
        heartbeat_offset=0.2,
        progress_offset=None,
        operation="—",
    )
    status["metrics"] = {}
    return {
        **base_common,
        "status": status,
        "feed": missing_feed,
        "client": disconnected_client(),
        "elapsed_s": 0.0,
        "active_s": 0.0,
        "inactive_s": 0.0,
        "state_entered_epoch": current - 0.2,
        "progress_fields": {},
        "skills": {},
        "expected_skill": "Combat skills",
        "logs": _preview_logs(
            current,
            [
                (0, "INFO", "Session", "Preview fixture ready \u2014 idle"),
            ],
        ),
    }
