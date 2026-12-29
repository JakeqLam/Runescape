import json
import time
from pathlib import Path

import pytest

from experiments.live_client import _feed_summary, inspect_npc, observation_ref
from opencvbot.plugin_feed import TargetFeed, parse_snapshot


def feed():
    return {
        "plugin": "target-lens",
        "ts": int(time.time() * 1000),
        "game_state": "LOGGED_IN",
        "canvas": {
            "w": 765,
            "h": 503,
            "tick": 17,
            "camera_yaw": 77,
            "camera_pitch": 42,
        },
        "player": {"name": "A", "world": [1, 2], "plane": 0},
        "npcs": [{"name": "Goblin", "index": 1, "world": [1, 3], "attackable": True}],
        "quest_npcs": [
            {
                "name": "Cook",
                "index": 2,
                "id": 9,
                "world": [2, 3],
                "minimap": [601, 30],
                "hit": [70, 80],
                "anim": 33,
            }
        ],
        "menu": {
            "entries": [
                {"option": "Talk-to", "target": "<col=ffff00>Cook</col>", "id": 2}
            ]
        },
    }


def test_separate_views():
    snap = parse_snapshot(feed())
    assert [n.name for n in snap.npcs] == ["Goblin"]
    summary = _feed_summary(snap, -300, 0)
    assert summary["camera_yaw"] == 77 and summary["camera_pitch"] == 42
    assert summary["tick"] == 17
    npc = summary["quest_npcs"][0]
    assert [npc[k] for k in ("index", "id", "minimap", "animation", "canvas_hit")] == [
        2,
        9,
        [601, 30],
        33,
        [70, 80],
    ]
    assert summary["menu"]["entries"][0]["target"] == "Cook"
    result = inspect_npc(snap, "cook", "Talk-to")
    assert result["status"] == "candidate" and result["menu_text_match"] is True
    assert inspect_npc(snap, "Cook", "Attack")["menu_text_match"] is False
    assert inspect_npc(snap, "Coo", "Talk-to")["status"] == "not_observed"
    assert "advanced" not in result


def test_missing_and_empty():
    data = feed()
    del data["quest_npcs"], data["menu"]
    legacy = inspect_npc(parse_snapshot(data), "Cook", "Talk-to")
    assert legacy["status"] == "limited_coverage" and legacy["menu_text_match"] is None
    data["quest_npcs"] = []
    assert (
        inspect_npc(parse_snapshot(data), "Cook", "Talk-to")["status"] == "not_observed"
    )
    assert inspect_npc(None, "Cook", "Talk-to")["status"] == "unavailable"


def test_multiple():
    data = feed()
    data["quest_npcs"].append(dict(data["quest_npcs"][0], index=7))
    assert inspect_npc(parse_snapshot(data), "Cook", "Talk-to")["status"] == "ambiguous"
    data["quest_npcs"][0]["dead"] = True
    data["quest_npcs"][1]["plane"] = 1
    assert (
        inspect_npc(parse_snapshot(data), "Cook", "Talk-to")["status"] == "not_observed"
    )


@pytest.mark.parametrize("shift", [-2000, 2000])
def test_time(shift):
    data = feed()
    data["ts"] += shift
    assert inspect_npc(parse_snapshot(data), "Cook", "Talk-to")["status"] == "stale"


def test_wrong_player(tmp_path):
    path = tmp_path / "feed.json"
    path.write_text(json.dumps(feed()))
    assert TargetFeed(path, player_name="B").read() is None


def test_quest_objects_missing_empty_and_separate_summary():
    data = feed()
    data.pop("quest_objects", None)
    snap = parse_snapshot(data)
    assert snap is not None and snap.quest_objects is None
    assert _feed_summary(snap, -300, 0)["quest_objects"] is None

    data["quest_objects"] = []
    snap = parse_snapshot(data)
    assert snap is not None and snap.quest_objects == ()
    assert _feed_summary(snap, -300, 0)["quest_objects"] == []

    data["quest_objects"] = [
        {
            "id": 1782,
            "kind": "game",
            "name": "Flour bin",
            "category": "object",
            "world": [4, 5],
            "plane": 0,
            "dist": 3,
            "reachable": True,
            "actions": ["Empty"],
            "hit": [70, 80],
            "screen_hit": [100, 120],
        }
    ]
    snap = parse_snapshot(data)
    assert snap is not None
    assert snap.objects == ()
    assert len(snap.quest_objects) == 1
    obj = snap.quest_objects[0]
    assert (obj.name, obj.category, obj.actions, obj.world_x, obj.world_y) == (
        "Flour bin",
        "object",
        ("Empty",),
        4,
        5,
    )
    summary = _feed_summary(snap, 20, 10)["quest_objects"]
    assert summary[0]["canvas_hit"] == [80, 110]
    assert summary[0]["actions"] == ["Empty"]
    assert summary[0]["reachable"] is True


def test_record_outcome_writes_crops_and_hashes(tmp_path):
    import cv2
    import numpy as np

    from experiments import live_client as lc

    before = np.zeros((60, 80, 3), dtype=np.uint8)
    after = before.copy()
    after[10:20, 10:20] = 255
    before_path = tmp_path / "before.png"
    after_path = tmp_path / "after.png"
    cv2.imwrite(str(before_path), before)
    cv2.imwrite(str(after_path), after)

    entry = lc.record_outcome(
        tmp_path,
        objective="open door",
        before_image=before_path,
        after_image=after_path,
        crop=(5, 5, 40, 30),
        expected="door opens",
        actual="door opened",
        retry=1,
        human_input=True,
    )
    assert entry["objective"] == "open door"
    assert entry["expected"] == "door opens" and entry["actual"] == "door opened"
    assert entry["retry"] == 1 and entry["human_input"] is True
    assert Path(entry["before"]["path"]).exists()
    assert Path(entry["after"]["path"]).exists()
    assert entry["before"]["pixel_sha256"] != entry["after"]["pixel_sha256"]
    saved = json.loads((tmp_path / "outcomes.jsonl").read_text(encoding="utf-8"))
    assert saved["after"]["crop"] == [5, 5, 40, 30]

    with pytest.raises(ValueError):
        lc.record_outcome(
            tmp_path,
            objective="bad crop",
            before_image=before_path,
            after_image=after_path,
            crop=(100, 0, 10, 10),
            expected="x",
            actual="y",
        )


def test_recording(tmp_path, monkeypatch):
    from unittest.mock import Mock

    import numpy as np

    from experiments import live_client as lc

    client = Mock()
    client.to_dict.return_value = {}
    monkeypatch.setattr(lc, "_select_client", lambda *a: client)
    monkeypatch.setattr(lc, "_canvas_origin", lambda *a: (0, 0, 765, 503))
    monkeypatch.setattr(lc, "_read_feed", lambda *a: parse_snapshot(feed()))
    frame = np.zeros((503, 765, 3), dtype=np.uint8)
    monkeypatch.setattr(
        lc,
        "capture_window_frame",
        lambda **kw: {"frame": frame, "session_state": client},
    )
    before = observation_ref(lc.observe(None, None, tmp_path))
    frame[1, 1] = 255
    after = observation_ref(lc.observe(None, None, tmp_path))
    assert before["pixel_sha256"] != after["pixel_sha256"]
    assert before["tick"] == 17 and after["feed_minus_capture_end_ms"] is not None
