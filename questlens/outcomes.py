"""Intent-specific evidence and conservative door correspondence."""

from collections import Counter

from .observation import ObservationError, integer, world


def door_candidates(before, after, collision):
    if not collision or not collision["count"]:
        return []
    changed = {tuple(x["world"]) for x in collision["changes"]}

    def rows(data):
        for obj in data["objects"]:
            if not world(obj.get("world")) or obj.get("name") not in ("Door", "Gate"):
                continue
            actions = set(obj.get("actions") or []) & {"Open", "Close"}
            if len(actions) == 1:
                yield (
                    obj["name"],
                    obj.get("kind"),
                    tuple(obj["world"]),
                    obj.get("id"),
                    actions.pop(),
                )

    a, b = Counter(rows(before)), Counter(rows(after))
    pairs = []
    for old in a - b:
        for new in b - a:
            x, y, z = old[2]
            u, v, w = new[2]
            if (
                a[old] == b[new] == 1
                and old[:2] == new[:2]
                and z == w
                and abs(x - u) + abs(y - v) <= 1
                and old[4] != new[4]
                and {old[2], new[2]} <= changed
            ):
                pairs.append((old, new))
    left, right = Counter(i for i, _ in pairs), Counter(j for _, j in pairs)
    return [
        {
            "name": i[0],
            "before": i[2:],
            "after": j[2:],
            "evidence": "unique_nearby_inverse_actions_and_collision",
        }
        for i, j in pairs
        if left[i] == right[j] == 1
    ]


def verdict(before, after, expect):
    from .verification import compare

    if (
        not isinstance(expect, dict)
        or not expect
        or set(expect)
        - {
            "position",
            "item_delta",
            "varbits",
            "dialogue_contains",
            "door_at",
            "quest_reward",
        }
    ):
        raise ObservationError("unsupported or empty expectation")
    from .observation import coherent

    if any(coherent(d) is False for d in (before, after)):
        return {"verdict": "ambiguous", "reason": "inconsistent_coordinates"}
    diff = compare(before, after)
    out = {k: diff[k] for k in ("before", "after")}
    if diff["status"] != "compared":
        return dict(out, verdict="ambiguous", reason=diff["reason"])
    out["expect"] = expect
    checks = {}
    for key, value in expect.items():
        if key in ("position", "door_at") and not world(value):
            raise ObservationError("invalid world point")
        if key == "position":
            check = (
                diff["position"]["after"] == value
                and diff["position"]["before"] != value
            )
        elif key in ("item_delta", "varbits"):
            if (
                not isinstance(value, dict)
                or not value
                or any(
                    not str(k).isdigit()
                    or not integer(v)
                    or (key == "item_delta" and v == 0)
                    for k, v in value.items()
                )
            ):
                raise ObservationError("expected id to integer mapping")
            if key == "item_delta":
                delta = diff["inventory_quantity_delta"]
                check = (
                    None
                    if delta is None
                    else all(delta.get(str(i)) == v for i, v in value.items())
                )
            else:
                if any(
                    (d.get("varbits") or {}).get("values", {}).get(str(i)) is None
                    for d in (before, after)
                    for i in value
                ):
                    check = None
                else:
                    check = all(
                        diff["varbit_changes"].get(str(i), [None, None])[1] == v
                        for i, v in value.items()
                    )
        elif key == "door_at":
            check = (
                True
                if any(
                    tuple(value) in (r["before"][0], r["after"][0])
                    for r in diff["door_candidates"]
                )
                else None
            )
        elif key == "quest_reward":
            if value is not True:
                raise ObservationError("quest_reward expects true")
            a, b = [
                (d.get("interface") or {}).get("quest_reward") for d in (before, after)
            ]
            check = None if a is None or b is None else (b and not a)
        else:
            if not isinstance(value, str) or not value.strip():
                raise ObservationError("dialogue_contains requires text")

            def contains(d, needle=value):
                section = d.get("dialogue") or {}
                if section.get("status") != "ok" or not section.get("widgets"):
                    return None
                return any(
                    needle.casefold() in row["text"].casefold()
                    for row in section["widgets"]
                )

            old, new = contains(before), contains(after)
            check = None if old is None or new is None else new and not old
        checks[key] = check
    if None in checks.values() or "partial" in (
        before.get("status"),
        after.get("status"),
    ):
        status = "ambiguous"
    elif all(checks.values()):
        status = "advanced"
    elif any(checks.values()):
        status = "partial"
    else:
        status = "expectation_unmet"
    return dict(out, verdict=status, checks=checks)
