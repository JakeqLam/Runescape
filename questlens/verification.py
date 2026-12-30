"""Outcome facts from two observations, for replay and human review."""

from __future__ import annotations

from collections import Counter

from .observation import ObservationError, integer, source_ref, world
from .outcomes import door_candidates
from .planning import transition_record
from .spatial import CollisionGrid


def inventory_counts(data):
    inv = data.get("inventory")
    if not isinstance(inv, dict) or not isinstance(inv.get("occupied"), list):
        return None
    result = Counter()
    for row in inv["occupied"]:
        if (
            not isinstance(row, dict)
            or not integer(row.get("id"))
            or not integer(row.get("quantity"))
        ):
            return None
        result[row["id"]] += row["quantity"]
    return result


def collision_delta(before, after):
    """Report changed observed flag words only where both frames cover a tile."""
    if (before.get("scene") or {}).get("instance") is not False or (
        after.get("scene") or {}
    ).get("instance") is not False:
        return None
    try:
        a, b = (CollisionGrid(v.get("collision")) for v in (before, after))
    except ObservationError:
        return None
    if a.plane != b.plane:
        return None
    changed, observed = [], 0
    for x in range(
        max(a.base[0], b.base[0]), min(a.base[0] + a.width, b.base[0] + b.width)
    ):
        for y in range(
            max(a.base[1], b.base[1]), min(a.base[1] + a.height, b.base[1] + b.height)
        ):
            p = (x, y)
            if a.state(p) == "unknown" or b.state(p) == "unknown":
                continue
            observed += 1
            left, right = a.flags[a.index(p)], b.flags[b.index(p)]
            if left != right:
                changed.append(
                    {"world": [x, y, a.plane], "before": left, "after": right}
                )
    return {
        "shared_observed_tiles": observed,
        "count": len(changed),
        "changes": changed[:24],
        "truncated": len(changed) > 24,
    }


def object_delta(before, after):
    """Compare only matching unique object identities; do not treat absence as removal."""
    if before["player"]["world"][2] != after["player"]["world"][2]:
        return None

    def index(data):
        out = {}
        for row in data["objects"]:
            if not world(row.get("world")) or not integer(row.get("id")):
                continue
            key = (row.get("kind"), row["id"], tuple(row["world"]))
            out.setdefault(key, []).append(row)
        return out

    a, b = index(before), index(after)
    changes = []
    for key in sorted(a.keys() & b.keys(), key=str):
        if len(a[key]) != 1 or len(b[key]) != 1:
            continue
        left, right = a[key][0], b[key][0]
        diff = {}
        for field in ("active_id", "name", "actions", "definition"):
            if left.get(field) != right.get(field):
                diff[field] = [left.get(field), right.get(field)]
        if diff:
            changes.append(
                {"kind": key[0], "id": key[1], "world": list(key[2]), "changes": diff}
            )
    return {
        "count": len(changes),
        "changes": changes[:24],
        "truncated": len(changes) > 24,
        "note": "Only matched identities; no disappearance or causation claim.",
    }


def compare(before, after):
    """Only report directly observed differences; do not infer quest completion."""
    refs = {"before": source_ref(before), "after": source_ref(after)}
    for k in ("pid", "session", "world_id"):
        if before.get(k) != after.get(k):
            return {**refs, "status": "ambiguous", "reason": f"{k} changed"}
    if (
        before["player"]["name"] != after["player"]["name"]
        or after["sequence"] <= before["sequence"]
        or after["ts"] < before["capture_finished_ts"]
    ):
        return {
            **refs,
            "status": "ambiguous",
            "reason": "different character or overlapping/reversed observations",
        }
    left, right = inventory_counts(before), inventory_counts(after)
    delta = (
        None
        if left is None or right is None
        else {
            str(i): right[i] - left[i]
            for i in sorted(left.keys() | right.keys())
            if left[i] != right[i]
        }
    )
    a = (before.get("varbits") or {}).get("values") or {}
    b = (after.get("varbits") or {}).get("values") or {}
    changes = {
        k: [a[k], b[k]]
        for k in a.keys() & b.keys()
        if a[k] is not None and b[k] is not None and a[k] != b[k]
    }

    def texts(data):
        dialog = data.get("dialogue")
        if not isinstance(dialog, dict) or dialog.get("status") != "ok":
            return None
        return sorted((w["id"], w["index"], w["text"]) for w in dialog["widgets"])

    old, new = texts(before), texts(after)
    collision = collision_delta(before, after)
    return {
        **refs,
        "status": "compared",
        "position": {
            "before": before["player"]["world"],
            "after": after["player"]["world"],
        },
        "inventory_quantity_delta": delta,
        "varbit_changes": changes,
        "collision_delta": collision,
        "door_candidates": door_candidates(before, after, collision),
        "transition": transition_record(before, after),
        "object_definition_delta": object_delta(before, after),
        "dialogue_changed": None if old is None or new is None else old != new,
        "dialogue_after": new,
        "note": "Observed state differences are not proof an action caused them or that a quest is complete.",
    }
