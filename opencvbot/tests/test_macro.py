"""Tests for recorded macros: storage, coordinate conversion and replay."""

from __future__ import annotations

import random

import pytest

from opencvbot import layout, macro, storage


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    return tmp_path


def test_macro_storage_roundtrip(data_dir) -> None:
    route_events = [
        {"dt": 0.0, "kind": "minimap", "u": -0.5, "v": 0.25},
        {"dt": 1.25, "kind": "minimap", "u": 0.4, "v": -0.3},
        {"dt": 2.0, "kind": "screen", "u": 0.432, "v": 0.71},
    ]
    storage.save_macro("Lumbridge to Draynor", "route", route_events, duration=12.5)
    storage.save_macro(
        "Lumbridge bank trip",
        "bank",
        [{"dt": 0.5, "kind": "screen", "u": 0.1, "v": 0.2}],
        duration=30.0,
    )
    assert storage.macros_path().parent == data_dir
    assert storage.list_macros("route") == ["Lumbridge to Draynor"]
    assert storage.list_macros("bank") == ["Lumbridge bank trip"]
    assert set(storage.list_macros()) == {"Lumbridge to Draynor", "Lumbridge bank trip"}
    entry = storage.get_macro("Lumbridge to Draynor")
    assert (
        entry is not None
        and entry["kind"] == "route"
        and entry["events"] == route_events
    )
    assert storage.delete_macro("Lumbridge bank trip") is True
    assert storage.list_macros("bank") == []
    assert storage.delete_macro("missing") is False
    with pytest.raises(ValueError):
        storage.save_macro("   ", "route", route_events)


def test_minimap_geometry_and_event_coordinates() -> None:
    width, height = 1920, 1032
    cx, cy, radius = layout.minimap_geometry(width, height, "resizable")
    assert (cx, cy, radius) == (1810, 110, 82)
    assert layout.minimap_geometry(1920, 1032, "auto") == (cx, cy, radius)
    assert layout.minimap_geometry(1307, 667, "auto") == (1197, 110, 82)
    assert layout.minimap_geometry(765, 503, "fixed") == (639, 82, 70)
    with pytest.raises(ValueError):
        layout.minimap_geometry(0, 1032)
    assert macro.event_to_client_point(
        {"kind": "screen", "u": 0.5, "v": 0.5}, width, height, "resizable"
    ) == (960, 516)
    assert macro.event_to_client_point(
        {"kind": "minimap", "u": 0.0, "v": 0.0}, width, height, "resizable"
    ) == (cx, cy)
    assert macro.event_to_client_point(
        {"kind": "minimap", "u": 0.5, "v": -0.5}, width, height, "resizable"
    ) == (1851, 69)


class _FakeMouse:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int]] = []

    def click(self, x: int, y: int, button: str = "left", **_kwargs: object) -> bool:
        self.clicks.append((x, y))
        return True


def test_play_macro_replays_screen_and_minimap_clicks(monkeypatch, data_dir) -> None:
    monkeypatch.setattr(
        macro.win32, "get_client_rect", lambda _hwnd: (0, 0, 1920, 1032)
    )
    payload = {
        "events": [
            {"dt": 0.0, "kind": "screen", "u": 0.5, "v": 0.5},
            {"dt": 0.0, "kind": "minimap", "u": 0.0, "v": 0.0},
        ]
    }
    mouse = _FakeMouse()
    played = macro.play_macro(
        payload,
        mouse=mouse,
        hwnd=1,
        rng=random.Random(1),
        layout="resizable",
        initial_delay=(0.0, 0.0),
        jitter=0.0,
    )
    assert played == 2
    assert abs(mouse.clicks[0][0] - 960) <= 2 and abs(mouse.clicks[0][1] - 516) <= 2
    assert abs(mouse.clicks[1][0] - 1810) <= 2 and abs(mouse.clicks[1][1] - 110) <= 2


def test_play_macro_extra_human_pause_fn(monkeypatch) -> None:
    monkeypatch.setattr(
        macro.win32, "get_client_rect", lambda _hwnd: (0, 0, 1920, 1032)
    )
    sleeps: list[float] = []

    def fake_sleep(seconds: float, _stop) -> bool:
        sleeps.append(float(seconds))
        return True

    monkeypatch.setattr(macro, "_sleep_interruptible", fake_sleep)
    calls: list[int] = []
    logs: list[str] = []
    mouse = _FakeMouse()
    payload = {"events": [{"dt": 0.0, "kind": "screen", "u": 0.5, "v": 0.5}]}
    played = macro.play_macro(
        payload,
        mouse=mouse,
        hwnd=1,
        rng=random.Random(1),
        initial_delay=(0.0, 0.0),
        jitter=0.0,
        log=logs.append,
        pause_fn=lambda: (calls.append(1), 3.0)[1],
    )
    assert played == 1
    assert calls == [1]
    assert sleeps[-1] == 3.0
    assert any(
        "human pause: waiting 3.0s before the next click" in line for line in logs
    )


def test_play_macro_respects_stop_and_play_named_macro_missing(data_dir) -> None:
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(
            macro.win32, "get_client_rect", lambda _hwnd: (0, 0, 1920, 1032)
        )
        mouse = _FakeMouse()
        payload = {"events": [{"dt": 0.0, "kind": "screen", "u": 0.5, "v": 0.5}]}
        assert macro.play_macro(payload, mouse=mouse, hwnd=1, stop=lambda: True) == 0
        assert mouse.clicks == []
        assert macro.play_named_macro("does not exist", mouse=mouse, hwnd=1) == 0
        assert (
            macro.record_summary(payload["events"], 1.5)
            == "1 clicks (0 minimap, 1 screen) over 1.5s"
        )
    finally:
        monkeypatch.undo()


def test_macro_recorder_classifies_minimap_and_screen_clicks(
    monkeypatch, data_dir
) -> None:
    states = iter([0, 0x8000, 0, 0x8000])

    class _FakeUser32:
        def GetAsyncKeyState(self, _vk: int) -> int:
            return next(states)

    monkeypatch.setattr(macro.win32, "user32", _FakeUser32())
    monkeypatch.setattr(macro.win32, "foreground_window", lambda: 999)
    monkeypatch.setattr(macro.win32, "get_window_pid", lambda _h: -1)
    monkeypatch.setattr(macro.win32, "get_client_rect", lambda _h: (0, 0, 1920, 1032))
    positions = iter([(1810, 110), (960, 516)])
    monkeypatch.setattr(macro.wininput, "cursor_pos", lambda: next(positions))
    recorder = macro.MacroRecorder(1, kind="route", layout="resizable")
    recorder.poll()  # up
    recorder.poll()  # down inside the minimap centre
    recorder.poll()  # up
    recorder.poll()  # down at the screen centre
    assert len(recorder.events) == 2
    first, second = recorder.events
    assert first["kind"] == "minimap" and first["u"] == 0.0 and first["v"] == 0.0
    assert second["kind"] == "screen" and abs(second["u"] - 0.5) < 1e-4
    payload = recorder.finish()
    assert payload["kind"] == "route" and len(payload["events"]) == 2
    storage.save_macro(
        "recorded route",
        payload["kind"],
        payload["events"],
        duration=payload["duration"],
    )
    assert storage.list_macros("route") == ["recorded route"]


def test_macro_recorder_gate_event_and_gate_aware_replay(monkeypatch, data_dir) -> None:
    from types import SimpleNamespace

    class _Feed:
        def read(self):
            return SimpleNamespace(
                logged_in=True,
                objects=[
                    SimpleNamespace(
                        category="gate",
                        name="Gate",
                        actions=("Open",),
                        screen_hit=(960, 516),
                        obj_id=12964,
                        world_x=3221,
                        world_y=3218,
                        plane=0,
                    )
                ],
            )

    states = iter([0, 0x8000])

    class _FakeUser32:
        def GetAsyncKeyState(self, _vk: int) -> int:
            return next(states)

    monkeypatch.setattr(macro.win32, "user32", _FakeUser32())
    monkeypatch.setattr(macro.win32, "foreground_window", lambda: 999)
    monkeypatch.setattr(macro.win32, "get_window_pid", lambda _h: -1)
    monkeypatch.setattr(macro.win32, "get_client_rect", lambda _h: (0, 0, 1920, 1032))
    monkeypatch.setattr(macro.wininput, "cursor_pos", lambda: (960, 516))
    recorder = macro.MacroRecorder(1, kind="bank", layout="resizable", feed=_Feed())
    recorder.poll()
    recorder.poll()
    assert len(recorder.events) == 1
    event = recorder.events[0]
    assert event["kind"] == "gate" and event["name"] == "Gate"
    assert event["world"] == [3221, 3218] and event["obj_id"] == 12964
    assert "1 gate" in macro.record_summary(recorder.events, 1.0)

    payload = {
        "events": [
            {
                "dt": 0.0,
                "kind": "gate",
                "world": [3221, 3218],
                "plane": 0,
                "u": 0.5,
                "v": 0.5,
            },
            {"dt": 0.0, "kind": "screen", "u": 0.5, "v": 0.5},
        ]
    }
    mouse = _FakeMouse()
    opened: list[dict] = []
    before: list[int] = []
    played = macro.play_macro(
        payload,
        mouse=mouse,
        hwnd=1,
        rng=random.Random(1),
        layout="resizable",
        initial_delay=(0.0, 0.0),
        jitter=0.0,
        gate_opener=lambda ev: opened.append(ev) or True,
        before_event=lambda: before.append(1),
    )
    assert played == 2 and len(before) == 2
    assert len(opened) == 1 and opened[0]["world"] == [3221, 3218]
    assert len(mouse.clicks) == 1  # gate handled -> only the screen event clicked

    mouse2 = _FakeMouse()
    played2 = macro.play_macro(
        payload,
        mouse=mouse2,
        hwnd=1,
        rng=random.Random(1),
        layout="resizable",
        initial_delay=(0.0, 0.0),
        jitter=0.0,
        gate_opener=lambda _ev: False,  # no feed -> fall back to recorded coords
    )
    assert played2 == 2 and len(mouse2.clicks) == 2
