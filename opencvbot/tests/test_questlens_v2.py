import copy
import json
import math
import time

import pytest

from opencvbot import webwalk as web
from opencvbot.tests.test_quest_lens_independent import grid, snap
from questlens import observation
from questlens.__main__ import main
from questlens.diagnostics import compact, profile, scorecard, vision
from questlens.observation import ObservationError, read_live, validate, wait_for_newer
from questlens.outcomes import verdict
from questlens.planning import graph_audit, plan
from questlens.spatial import E, W
from questlens.verification import compare


def pair():
    a = snap()
    b = copy.deepcopy(a)
    b.update(
        sequence=2,
        ts=a["capture_finished_ts"] + 1,
        capture_finished_ts=a["capture_finished_ts"] + 2,
    )
    return a, b


@pytest.mark.parametrize(
    "start", [(3113, 3201), (3166, 3241), (3114, 3176), (3226, 3339)]
)
def test_varrock(start):
    goal = 3253, 3400
    path, node = web._best_route(start, goal, set())
    assert path == web.world_route(start, goal, required=True)
    assert path[-1] == goal and math.dist(path[1], goal) < math.dist(start, goal)
    assert node is not None
    eligible = [
        i
        for i in web.nearest_nodes(*start, 36)
        if math.dist(start, web._world_nodes()[i]) <= 24
    ][:12]
    lengths = [
        web._polyline_length(p)
        for i in eligible
        if (p := web.world_route(start, goal, start_node=i, required=True))
    ]
    assert web._polyline_length(path) == pytest.approx(min(lengths))


def test_graph_contract(tmp_path):
    assert graph_audit()["nodes"] == 10810
    assert (
        web.world_route((0, 0), (1, 1), graph_path=tmp_path / "absent", required=True)
        == []
    )
    assert web._best_route(
        (3113, 3201), (3253, 3400), set(), tile_reachable=lambda x, y: False
    ) == ([], None)


def test_ui_and_floors():
    s = snap()
    s["menu"] = None
    s["dialogue"] = None
    s["interface"] = {"world_map": True}
    assert plan(s, [101, 100, 0])["status"] == "ui_modal"
    s["interface"]["world_map"] = False
    assert plan(s, [101, 100, 0])["status"] == "local"
    assert plan(s, [101, 100, 1])["status"] == "transition_required"
    assert plan(s, [101, 9600, 0])["status"] == "transition_required"
    a, b = pair()
    b["player"]["world"][2] = 1
    b["scene"]["plane"] = 1
    assert compare(a, b)["transition"]["plane_changed"]


def test_collision_correlated_door():
    a, b = pair()
    x = [0] * 20
    x[1], x[2] = E, W
    b["collision"] = grid(x)
    b["objects"][0].update(id=99, world=[101, 100, 0], actions=["Close"])
    assert verdict(a, b, {"door_at": [102, 100, 0]})["verdict"] == "advanced"
    b["objects"].append(copy.deepcopy(b["objects"][0]))
    assert not compare(a, b)["door_candidates"]


def test_semantic_gate():
    a, b = pair()
    assert verdict(a, b, {"item_delta": {"7": 1}})["verdict"] == "expectation_unmet"
    b["inventory"]["occupied"][0]["quantity"] += 1
    assert (
        verdict(a, b, {"item_delta": {"7": 1}, "varbits": {"5": 1}})["verdict"]
        == "partial"
    )
    b["varbits"]["values"]["5"] = 1
    assert (
        verdict(a, b, {"item_delta": {"7": 1}, "varbits": {"5": 1}})["verdict"]
        == "advanced"
    )
    b["dialogue"]["widgets"] = []
    assert verdict(a, b, {"dialogue_contains": "Test"})["verdict"] == "ambiguous"
    assert compact(b)["dialogue_evidence"] == "unknown"
    b["session"] = "different"
    assert verdict(a, b, {"item_delta": {"7": 1}})["verdict"] == "ambiguous"
    with pytest.raises(ObservationError):
        verdict(a, b, {})


def test_bad_coordinates_and_widgets(tmp_path):
    a = snap()
    a["player"]["scene"] = [10, 10]
    (tmp_path / "42.json").write_text(json.dumps(a))
    with pytest.raises(ObservationError, match="inconsistent"):
        read_live(tmp_path, character="Test Player")
    a["dialogue"]["widgets"] = [{}]
    with pytest.raises(ObservationError):
        validate(a)


def test_cli_journal_and_profile(tmp_path, capsys):
    a, b = pair()
    a["interface"] = {"quest_reward": False}
    b["interface"] = {"quest_reward": True}
    files = [tmp_path / k for k in ("a", "b", "expect")]
    for file, data in zip(files, [a, b, {"quest_reward": True}], strict=True):
        file.write_text(json.dumps(data))
    journal = tmp_path / "history.jsonl"
    assert main(["verify", *map(str, files), "--journal", str(journal)]) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "advanced"
    assert scorecard(journal)["verdicts"] == {"advanced": 1}
    assert profile(files[:2])["samples"][0]["consistent"]
    assert main(["--snapshot", str(files[0]), "state"]) == 0
    assert json.loads(capsys.readouterr().out)["observation_mode"] == "recorded"


def test_case_lookup(tmp_path, capsys):
    journal = str(tmp_path / "cases.jsonl")
    assert (
        main(
            [
                "learn",
                "unique_symptom",
                "--source",
                "replay",
                "--check",
                "test",
                "--journal",
                journal,
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert main(["recall", "unique_symptom", "--journal", journal]) == 0
    assert json.loads(capsys.readouterr().out)["matches"][0]["check"] == "test"


def test_changed_image(tmp_path):
    import cv2
    import numpy as np

    a, b = tmp_path / "a.png", tmp_path / "b.png"
    img = np.zeros((80, 80, 3), np.uint8)
    cv2.imwrite(str(a), img)
    img[20:40, 20:40] = (255, 255, 0)
    cv2.imwrite(str(b), img)
    v = vision(b, a)
    assert v["cyan_regions"] and v["changed_fraction"] == pytest.approx(0.0625)


def test_flat_telemetry_and_aggregate(tmp_path):
    path = tmp_path / "telemetry.jsonl"
    row = {
        "phase": "test",
        "duration_s": 3,
        "telemetry": {"assistant_requests": 6, "prompt_tokens_total": 10},
    }
    path.write_text(json.dumps(row) + "\n" + json.dumps({**row, "completed": True}))
    assert scorecard(path)["phase_totals"]["requests"] == 6


def test_already_at_goal():
    assert web.world_route((3113, 3201), (3113, 3201)) == [(3113, 3201)]


def test_sample_cli(monkeypatch, capsys):
    from questlens import tools

    a, b = pair()
    monkeypatch.setattr(observation, "read_live", lambda *args, **kwargs: a)
    monkeypatch.setattr(tools, "wait_for_newer", lambda *args, **kwargs: b)
    assert main(["--character", "Test Player", "sample", "--count", "2"]) == 0
    assert json.loads(capsys.readouterr().out)["skipped_sequences"] == 0


def test_read_live_retries_transient_transition(monkeypatch, tmp_path):
    path = tmp_path / "42.json"
    path.write_text("{}")
    unavailable = snap()
    unavailable["status"] = "unavailable"
    inconsistent = snap()
    inconsistent["player"]["scene"] = [99, 99]
    valid = snap()
    responses = [unavailable, inconsistent, valid]
    calls = []

    def fake_read_json(_path):
        calls.append(1)
        return responses[min(len(calls) - 1, len(responses) - 1)]

    monkeypatch.setattr(observation, "read_json", fake_read_json)
    result = read_live(tmp_path, character="Test Player", retry_ms=500)
    assert result["status"] == "ok" and len(calls) == 3


def test_read_live_retry_is_bounded(monkeypatch, tmp_path):
    path = tmp_path / "42.json"
    path.write_text("{}")
    unavailable = snap()
    unavailable["status"] = "unavailable"
    calls = []

    def fake_read_json(_path):
        calls.append(1)
        return unavailable

    monkeypatch.setattr(observation, "read_json", fake_read_json)
    started = time.monotonic()
    with pytest.raises(ObservationError, match="world observation unavailable"):
        read_live(tmp_path, character="Test Player", retry_ms=120)
    assert len(calls) >= 2 and time.monotonic() - started < 0.8


def test_read_live_immediate_wrong_identities(monkeypatch, tmp_path):
    path = tmp_path / "42.json"
    path.write_text("{}")
    wrong_character = snap()
    wrong_character["status"] = "unavailable"
    wrong_character["player"]["name"] = "Other"
    calls = []

    def fake_read_json(_path):
        calls.append(1)
        return wrong_character

    monkeypatch.setattr(observation, "read_json", fake_read_json)
    with pytest.raises(ObservationError, match="wrong character"):
        read_live(tmp_path, character="Test Player", retry_ms=500)
    assert len(calls) == 1

    calls.clear()
    (tmp_path / "99.json").write_text("{}")
    monkeypatch.setattr(
        observation, "read_json", lambda _path: calls.append(1) or snap()
    )
    with pytest.raises(ObservationError, match="wrong process"):
        read_live(tmp_path, pid=99, character="Test Player", retry_ms=500)
    assert len(calls) == 1

    before = snap()
    changed = copy.deepcopy(before)
    changed["session"] = "different-session"
    changed["sequence"] = before["sequence"] + 1
    changed["ts"] = before["capture_finished_ts"] + 1
    changed["capture_finished_ts"] = before["ts"] + 2
    monkeypatch.setattr(observation, "read_live", lambda *a, **k: changed)
    with pytest.raises(ObservationError, match="session or world changed"):
        wait_for_newer(before, timeout=5)
