"""Synthetic observation contracts; no RuneLite or game input."""

import base64
import copy
import json
import struct
import time
from pathlib import Path

import pytest

from questlens.__main__ import main
from questlens.observation import (
    ObservationError,
    inspect_menu,
    legacy_audit,
    locate,
    read_live,
    summary,
    validate,
)
from questlens.spatial import FULL, E, W, route
from questlens.verification import compare


def grid(flags=None, absent=()):
    w, h = 5, 4
    cells = [0] * (w * h) if flags is None else flags
    present = bytearray([255, 255, 15])
    for i in absent:
        present[i // 8] &= ~(1 << (i % 8))
    return {
        "base": [100, 100],
        "plane": 0,
        "w": w,
        "h": h,
        "encoding": "u32le-yx",
        "flags": base64.b64encode(struct.pack(f"<{w * h}I", *cells)).decode(),
        "present": base64.b64encode(present).decode(),
    }


def snap():
    now = int(time.time() * 1000)
    return {
        "plugin": "quest-lens",
        "version": 1,
        "pid": 42,
        "session": "s1",
        "sequence": 1,
        "ts": now - 20,
        "capture_finished_ts": now - 10,
        "tick": 3,
        "world_id": 1,
        "status": "ok",
        "game_state": "LOGGED_IN",
        "player": {"name": "Test Player", "world": [100, 100, 0], "scene": [0, 0]},
        "scene": {"base": [100, 100], "plane": 0, "instance": False, "radius": 24},
        "coverage": {"category_filter": False, "visible_only": False, "row_cap": None},
        "npcs": [
            {
                "name": "Instructor",
                "id": 1,
                "index": 22,
                "world": [102, 101, 0],
                "actions": ["Talk-to"],
            }
        ],
        "objects": [
            {
                "name": "Door",
                "kind": "wall",
                "id": 2,
                "active_id": 3,
                "world": [102, 100, 0],
                "actions": ["Open"],
                "projection": None,
            },
            {
                "name": None,
                "id": 4,
                "kind": "decor",
                "world": [103, 100, 0],
                "actions": None,
                "definition": "inactive_transform",
            },
            {
                "name": "Lever",
                "id": 5,
                "kind": "wall",
                "world": [104, 101, 0],
                "actions": ["Pull"],
                "projection": {"bounds": None},
            },
        ],
        "ground_items": [
            {"name": "Key", "id": 6, "world": [103, 103, 0], "quantity": 1}
        ],
        "collision": grid(),
        "menu": {
            "open": True,
            "entries": [
                {
                    "option": "Talk-to",
                    "target": "Instructor",
                    "identifier": 22,
                    "type": "NPC_FIRST_OPTION",
                }
            ],
        },
        "inventory": {"occupied": [{"id": 7, "slot": 5, "quantity": 1}]},
        "dialogue": {
            "status": "ok",
            "widgets": [{"id": 1, "index": 0, "text": "Hello"}],
        },
        "varbits": {"values": {"5": 0, "6": None}},
    }


def test_unfiltered_query():
    s = snap()
    s["objects"] += [
        {"name": "Other", "id": x + 100, "world": [101, 101, 0], "actions": []}
        for x in range(100)
    ]
    validate(s)
    assert locate(s, name="Lever")["count"] == 1
    assert locate(s, entity_id=4)["candidates"][0]["name"] is None
    assert locate(s, entity_id=3)["candidates"][0]["id"] == 2
    assert locate(s, at=[102, 100, 0])["candidates"][0]["projection"] is None
    assert locate(s, name="missing")["status"] == "not_observed"
    assert locate(s, name="Other", limit=1)["truncated"]
    assert summary(s)["counts"]["objects"] == 103


def test_client_and_age(tmp_path):
    s = snap()
    p = tmp_path / "42.json"
    p.write_text(json.dumps(s))
    assert read_live(tmp_path, character="test player")["pid"] == 42
    with pytest.raises(ObservationError):
        read_live(tmp_path, character="Other")
    s["pid"] = 43
    (tmp_path / "43.json").write_text(json.dumps(s))
    with pytest.raises(ObservationError, match="multiple"):
        read_live(tmp_path, character="Test Player")
    assert read_live(tmp_path, character="Test Player", pid=43)["pid"] == 43
    with pytest.raises(ObservationError):
        validate(s, now_ms=s["ts"] + 5000)
    with pytest.raises(ObservationError):
        validate(s, now_ms=s["ts"] - 10)
    with pytest.raises(ObservationError):
        validate(s, pid=42)


def test_menu():
    s = snap()
    assert (
        inspect_menu(s, option="Talk-to", target="Instructor", identifier=22)["status"]
        == "unique_row"
    )
    assert (
        inspect_menu(s, option="Attack", target="Instructor")["status"]
        == "not_observed"
    )
    s["menu"]["entries"] *= 2
    assert (
        inspect_menu(s, option="Talk-to", target="Instructor")["status"] == "ambiguous"
    )
    s["menu"]["open"] = False
    assert (
        inspect_menu(s, option="Talk-to", target="Instructor")["status"]
        == "unavailable"
    )


def test_route_open_and_wall():
    s = snap()
    assert route(s, [104, 100, 0])["steps"] == 4
    # A vertical wall between x=1 and x=2, with an opening on the final row.
    cells = [0] * 20
    for y in range(3):
        cells[y * 5 + 1] = E
        cells[y * 5 + 2] = W
    s["collision"] = grid(cells)
    path = route(s, [104, 100, 0])
    assert path["status"] == "route_found"
    assert path["steps"] == 10
    assert [101, 103, 0] in path["path"]
    cells[16] = E
    cells[17] = W
    s["collision"] = grid(cells)
    assert route(s, [104, 100, 0])["status"] == "no_known_route"
    cells[16] = cells[17] = 0
    s["collision"] = grid(cells)
    assert route(s, [104, 100, 0])["status"] == "route_found"


def test_one_sided_wall():
    s = snap()
    cells = [0] * 20
    cells[0] = E
    s["collision"] = grid(cells)
    assert route(s, [101, 100, 0])["steps"] == 3


def test_missing_and_floor():
    s = snap()
    s["collision"] = grid(absent=[4])
    assert route(s, [104, 100, 0])["status"] == "unknown"
    assert route(s, [104, 100, 1])["status"] == "floor_transition_required"
    assert route(s, [200, 100, 0])["status"] == "unknown"
    s["scene"]["instance"] = True
    assert route(s, [104, 100, 0])["status"] == "unsupported_scene"
    s["scene"]["instance"] = False
    s["player"]["scene"] = [1, 1]
    assert route(s, [104, 100, 0])["status"] == "unknown"


def test_blocked_and_adjacent():
    s = snap()
    cells = [0] * 20
    cells[4] = FULL
    s["collision"] = grid(cells)
    assert route(s, [104, 100, 0])["status"] == "blocked_tile"
    r = route(s, [104, 100, 0], adjacent=True)
    assert r["status"] == "route_found" and r["path"][-1] == [103, 100, 0]


def test_collision_malformed():
    s = snap()
    s["collision"]["flags"] = ""
    assert route(s, [101, 100, 0])["status"] == "unknown"


def test_observed_deltas():
    a = snap()
    b = copy.deepcopy(a)
    b.update(
        sequence=2,
        ts=a["capture_finished_ts"] + 1,
        capture_finished_ts=a["capture_finished_ts"] + 2,
    )
    b["inventory"]["occupied"].append({"id": 8, "quantity": 3, "slot": 7})
    b["dialogue"]["widgets"][0]["text"] = "Goodbye"
    b["varbits"]["values"] = {"5": 1, "6": 9}
    r = compare(a, b)
    assert r["inventory_quantity_delta"] == {"8": 3}
    assert r["varbit_changes"] == {"5": [0, 1]}
    assert r["dialogue_changed"] is True
    b["inventory"] = None
    assert compare(a, b)["inventory_quantity_delta"] is None
    b["session"] = "different"
    assert compare(a, b)["status"] == "ambiguous"


def test_door_deltas():
    a = snap()
    b = copy.deepcopy(a)
    b.update(
        sequence=2,
        ts=a["capture_finished_ts"] + 1,
        capture_finished_ts=a["capture_finished_ts"] + 2,
    )
    cells = [0] * 20
    cells[0] = E
    cells[1] = W
    a["collision"] = grid(cells)
    b["objects"][0]["active_id"] = 9
    b["objects"][0]["actions"] = ["Close"]
    r = compare(a, b)
    assert r["collision_delta"]["count"] == 2
    assert r["object_definition_delta"]["count"] == 1
    assert r["object_definition_delta"]["changes"][0]["changes"]["actions"] == [
        ["Open"],
        ["Close"],
    ]
    b["collision"] = grid(absent=[0])
    assert compare(a, b)["collision_delta"]["count"] == 1
    b["objects"] = []
    assert compare(a, b)["object_definition_delta"]["count"] == 0


def test_cli_and_replay(tmp_path, capsys):
    s = snap()
    f = tmp_path / "fixture.json"
    f.write_text(json.dumps(s))
    assert main(["--snapshot", str(f), "locate", "--name", "Door"]) == 0
    assert json.loads(capsys.readouterr().out)["observation_mode"] == "recorded"
    dest = tmp_path / "record.json"
    assert main(["--snapshot", str(f), "record", str(dest)]) == 0
    assert main(["--snapshot", str(f), "record", str(dest)]) == 2
    assert dest.exists()


def test_legacy():
    data = {
        "plugin": "target-lens",
        "npcs": [],
        "quest_objects": [{"name": "Crate", "actions": ["Search"], "hit": [1, 2]}],
    }
    audit = legacy_audit(data)
    assert audit["legacy_fields"]["quest_npcs"] is None
    assert audit["legacy_fields"]["npcs"]["count"] == 0
    assert audit["legacy_fields"]["quest_objects"]["count"] == 1
    assert not audit["raw_collision_available"]


def test_java_ownership():
    root = Path(__file__).resolve().parents[2] / "quest_lens_plugin"
    src = (root / "src/main/java/questlens/QuestLensPlugin.java").read_text()
    assert 'name = "Quest Lens"' in src and "enabledByDefault = false" in src
    assert '"quest-lens"' in src and '"visible_only", false' in src
    assert "getImpostor()" in src
    assert all(
        name in src
        for name in (
            "getWallObject()",
            "getGameObjects()",
            "getDecorativeObject()",
            "getGroundObject()",
        )
    )
    assert "TargetLens" not in src and "invokeMenuAction" not in src


def test_read_json_transient_permission_error(tmp_path, monkeypatch):
    from questlens.observation import read_json

    path = tmp_path / "42.json"
    path.write_text('{"ok": true}')
    original = Path.open
    attempts = []

    def flaky(self, *args, **kwargs):
        if self == path:
            attempts.append(1)
            if len(attempts) < 3:
                raise PermissionError("sharing violation")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", flaky)
    assert read_json(path) == {"ok": True}
    assert len(attempts) == 3


def test_wait_for_newer_rejects_session_change(tmp_path, monkeypatch):
    from questlens import observation

    before = snap()
    after = copy.deepcopy(before)
    after["session"] = "new"
    monkeypatch.setattr(observation, "read_live", lambda *a, **k: after)
    with pytest.raises(ObservationError, match="session or world changed"):
        observation.wait_for_newer(before, directory=tmp_path)


def test_wait_for_newer_accepts_nonoverlapping_capture(tmp_path, monkeypatch):
    from questlens import observation

    before = snap()
    after = copy.deepcopy(before)
    after["sequence"] += 1
    after["ts"] = before["capture_finished_ts"]
    after["capture_finished_ts"] = after["ts"] + 1
    samples = iter([before, after])
    monkeypatch.setattr(observation, "read_live", lambda *a, **k: next(samples))
    assert observation.wait_for_newer(before, directory=tmp_path) == after
