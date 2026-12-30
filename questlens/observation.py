"""Quest Lens transport and compact semantic observations."""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

DEFAULT_DIR = Path.home() / ".runelite" / "quest-lens"
MAX_BYTES = 32 * 1024 * 1024


class ObservationError(ValueError):
    pass


def integer(value):
    return type(value) is int


def world(value):
    return (
        isinstance(value, list)
        and len(value) == 3
        and all(integer(v) for v in value)
        and 0 <= value[2] <= 3
    )


def read_json(path: Path):
    try:
        for attempt in range(4):
            try:
                with path.open("rb") as source:
                    raw = source.read(MAX_BYTES + 1)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.025 * (attempt + 1))
        if len(raw) > MAX_BYTES:
            raise ObservationError("snapshot exceeds transport limit")
        value = json.loads(raw)
    except (OSError, ValueError, UnicodeError) as exc:
        raise ObservationError(f"cannot read {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise ObservationError("snapshot is not an object")
    return value


def validate(data, *, pid=None, character=None, now_ms=None, max_age_ms=1000):
    if data.get("plugin") != "quest-lens" or data.get("version") != 1:
        raise ObservationError("unsupported Quest Lens schema")
    if not integer(data.get("pid")) or data["pid"] <= 0:
        raise ObservationError("invalid process identity")
    if pid is not None and data["pid"] != pid:
        raise ObservationError("wrong process")
    if not isinstance(data.get("session"), str) or not data["session"]:
        raise ObservationError("missing session identity")
    if not integer(data.get("sequence")) or data["sequence"] <= 0:
        raise ObservationError("invalid snapshot sequence")
    ts, end = data.get("ts"), data.get("capture_finished_ts")
    if not integer(ts) or not integer(end) or end < ts:
        raise ObservationError("invalid capture interval")
    if now_ms is not None and not (0 <= now_ms - end <= max_age_ms):
        raise ObservationError("stale or future-dated snapshot")
    if now_ms is not None and now_ms - ts > max_age_ms:
        raise ObservationError("capture started too long ago")
    player = data.get("player")
    if (
        character is not None
        and isinstance(player, dict)
        and isinstance(player.get("name"), str)
        and player["name"].strip()
        and player["name"].casefold() != character.strip().casefold()
    ):
        raise ObservationError("wrong character")
    if data.get("game_state") != "LOGGED_IN" or data.get("status") not in (
        "ok",
        "partial",
    ):
        raise ObservationError("world observation unavailable")
    if not isinstance(player, dict) or not world(player.get("world")):
        raise ObservationError("invalid player location")
    if not isinstance(player.get("name"), str) or not player["name"].strip():
        raise ObservationError("missing character identity")
    for section in ("npcs", "objects", "ground_items"):
        rows = data.get(section)
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ObservationError(f"missing or invalid {section}")
    for key in ("scene", "interface", "menu", "dialogue", "inventory", "varbits"):
        if data.get(key) is not None and not isinstance(data[key], dict):
            raise ObservationError(f"invalid {key}")
    dialogue = data.get("dialogue") or {}
    if dialogue.get("status") == "ok":
        widgets = dialogue.get("widgets")
        if not isinstance(widgets, list) or any(
            not isinstance(w, dict)
            or not integer(w.get("id"))
            or not integer(w.get("index"))
            or not isinstance(w.get("text"), str)
            for w in widgets
        ):
            raise ObservationError("invalid dialogue widgets")
    if not isinstance(data.get("coverage"), dict):
        raise ObservationError("missing coverage diagnostics")
    return data


def coherent(data):
    scene = data.get("scene") or {}
    player = data["player"]
    if scene.get("instance") is not False:
        return None
    base = scene.get("base")
    xy = player.get("scene")
    if not all(
        isinstance(a, list) and len(a) == 2 and all(type(i) is int for i in a)
        for a in (base, xy)
    ):
        return False
    return [base[0] + xy[0], base[1] + xy[1], scene.get("plane")] == player["world"]


def _transient_observation(error):
    """True for a producer's expected mid-transition snapshot, not bad identity."""
    return error in (
        "world observation unavailable",
        "inconsistent world/scene coordinates",
    ) or "cannot read " in error and "PermissionError" in error


def read_live(
    directory=DEFAULT_DIR, *, pid=None, character=None, max_age_ms=1000, retry_ms=750
):
    """Require exactly one fresh and matching producer; never select a random client."""
    if not character or not character.strip() or character.strip() == "?":
        raise ObservationError("a named character is required")
    if not integer(retry_ms) or not 0 <= retry_ms <= 5000:
        raise ObservationError("retry-ms must be 0..5000")
    directory = Path(directory)
    candidates = (
        [directory / f"{pid}.json"]
        if pid is not None
        else sorted(directory.glob("*.json"))
    )
    deadline = time.monotonic() + retry_ms / 1000.0
    while True:
        matches, errors = [], []
        for path in candidates:
            try:
                if not path.stem.isdigit():
                    continue
                value = validate(
                    read_json(path),
                    pid=int(path.stem),
                    character=character,
                    now_ms=int(time.time() * 1000),
                    max_age_ms=max_age_ms,
                )
                if coherent(value) is False:
                    raise ObservationError("inconsistent world/scene coordinates")
                matches.append(value)
            except ObservationError as exc:
                errors.append((path.name, str(exc)))
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ObservationError("multiple matching clients; specify --pid")
        if (
            errors
            and any(_transient_observation(message) for _, message in errors)
            and time.monotonic() < deadline
        ):
            time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))
            continue
        messages = [f"{name}: {message}" for name, message in errors]
        raise ObservationError(
            "no fresh matching producer"
            + (": " + "; ".join(messages[:4]) if messages else "")
        )


def wait_for_newer(before, *, directory=DEFAULT_DIR, timeout=2.0, max_age_ms=1000):
    """Wait for a nonoverlapping observation from the same producer and world."""
    validate(before)
    if not 0 < timeout <= 10:
        raise ObservationError("timeout must be in (0, 10] seconds")
    deadline = time.monotonic() + timeout
    while True:
        try:
            current = read_live(
                directory,
                pid=before["pid"],
                character=before["player"]["name"],
                max_age_ms=max_age_ms,
            )
        except ObservationError:
            current = None
        if current is not None:
            if any(current.get(k) != before.get(k) for k in ("session", "world_id")):
                raise ObservationError("producer session or world changed")
            if (
                current["sequence"] > before["sequence"]
                and current["ts"] >= before["capture_finished_ts"]
            ):
                return current
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ObservationError("no newer nonoverlapping observation before timeout")
        time.sleep(min(0.05, remaining))


def source_ref(data):
    return {
        k: data.get(k)
        for k in (
            "pid",
            "session",
            "sequence",
            "ts",
            "capture_finished_ts",
            "tick",
            "world_id",
            "status",
        )
    }


def summary(data):
    rows = data["objects"]
    return {
        "source": source_ref(data),
        "player": data["player"],
        "scene": data.get("scene"),
        "canvas": data.get("canvas"),
        "coverage": data["coverage"],
        "capture_ms": data.get("capture_ms"),
        "object_kinds": dict(Counter(r.get("kind", "unknown") for r in rows)),
        "counts": {k: len(data[k]) for k in ("npcs", "objects", "ground_items")},
        "unknown_object_names": sum(not r.get("name") for r in rows),
        "unknown_object_actions": sum(r.get("actions") is None for r in rows),
        "empty_object_actions": sum(r.get("actions") == [] for r in rows),
        "collision_available": isinstance(data.get("collision"), dict),
        "inventory_available": isinstance(data.get("inventory"), dict),
        "menu_open": (data.get("menu") or {}).get("open"),
        "dialogue_status": (data.get("dialogue") or {}).get("status"),
    }


def _normalize(s):
    return s.strip().casefold() if isinstance(s, str) else ""


def locate(data, *, name=None, entity_id=None, kind="any", at=None, limit=12):
    if name is None and entity_id is None and at is None:
        raise ObservationError("query needs a name, id or world coordinate")
    if not 1 <= limit <= 100:
        raise ObservationError("limit must be 1..100")
    if kind not in ("any", "npcs", "objects", "ground_items"):
        raise ObservationError("invalid entity kind")
    if at is not None and not world(at):
        raise ObservationError("world coordinate needs x,y,plane")
    results = []
    px, py, plane = data["player"]["world"]
    for section in ("npcs", "objects", "ground_items"):
        if kind not in ("any", section):
            continue
        for entry in data[section]:
            if name is not None and _normalize(name) != _normalize(entry.get("name")):
                continue
            if entity_id is not None and entity_id not in (
                entry.get("id"),
                entry.get("active_id"),
            ):
                continue
            if at is not None and entry.get("world") != at:
                continue
            point = entry.get("world")
            distance = (
                max(abs(point[0] - px), abs(point[1] - py))
                if world(point) and point[2] == plane
                else None
            )
            results.append({"source_kind": section, "distance": distance, **entry})
    results.sort(key=lambda r: (r["distance"] is None, r["distance"] or 0))
    return {
        "source": source_ref(data),
        "coverage": data["coverage"],
        "query": {"name": name, "id": entity_id, "at": at, "kind": kind},
        "status": "candidates" if results else "not_observed",
        "count": len(results),
        "truncated": len(results) > limit,
        "candidates": results[:limit],
        "note": "Projection is not visibility or action confirmation. Absence is scoped to this snapshot.",
    }


def inspect_menu(data, *, option, target, identifier=None):
    menu = data.get("menu")
    if (
        not isinstance(menu, dict)
        or not menu.get("open")
        or not isinstance(menu.get("entries"), list)
    ):
        return {"source": source_ref(data), "status": "unavailable"}
    matches = [
        row
        for row in menu["entries"]
        if isinstance(row, dict)
        and _normalize(row.get("option")) == _normalize(option)
        and _normalize(row.get("target")) == _normalize(target)
        and (identifier is None or row.get("identifier") == identifier)
    ]
    return {
        "source": source_ref(data),
        "status": "unique_row"
        if len(matches) == 1
        else ("ambiguous" if matches else "not_observed"),
        "matches": matches,
        "note": "A matching open-menu row is evidence of an offered action, not an executed action or verified target instance.",
    }


def legacy_audit(data):
    """Audit a historical Target Lens snapshot with its original filtering intact."""
    if data.get("plugin") != "target-lens":
        raise ObservationError("expected a historical Target Lens snapshot")
    fields = ("npcs", "quest_npcs", "objects", "quest_objects", "items")
    coverage = {}
    for key in fields:
        rows = data.get(key)
        coverage[key] = (
            None
            if not isinstance(rows, list)
            else {
                "count": len(rows),
                "unnamed": sum(not r.get("name") for r in rows if isinstance(r, dict)),
                "no_actions": sum(
                    not r.get("actions") for r in rows if isinstance(r, dict)
                ),
                "no_hit": sum(not r.get("hit") for r in rows if isinstance(r, dict)),
                "names": sorted(
                    {
                        r["name"]
                        for r in rows
                        if isinstance(r, dict) and isinstance(r.get("name"), str)
                    }
                ),
            }
        )
    return {
        "ts": data.get("ts"),
        "player": data.get("player"),
        "legacy_fields": coverage,
        "raw_collision_available": False,
        "limitation": "These are exported rows only; unexported entities cannot be reconstructed or counted.",
    }
