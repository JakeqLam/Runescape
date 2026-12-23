"""Offline tests for the input subsystem (no real OS input is sent)."""
from __future__ import annotations

import sys
import time
import types

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import input as inp
from backend.app.input import (
    ClickLoopRunner,
    DesktopInput,
    InputError,
    InputManager,
    LoopDecision,
    WindowInput,
)
from backend.app.windows import Bounds, CaptureError


class FakePyAutoGUI(types.SimpleNamespace):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[tuple] = []
        self.fail_move = False

    def position(self):
        return types.SimpleNamespace(x=10, y=20)

    def moveTo(self, x, y, duration=0.0):
        self.calls.append(("moveTo", x, y, duration))
        if self.fail_move:
            raise RuntimeError("move failed")

    def moveRel(self, dx, dy, duration=0.0):
        self.calls.append(("moveRel", dx, dy, duration))

    def click(self, button="left"):
        self.calls.append(("click", button))

    def doubleClick(self, button="left"):
        self.calls.append(("doubleClick", button))

    def mouseDown(self, button="left"):
        self.calls.append(("mouseDown", button))

    def mouseUp(self, button="left"):
        self.calls.append(("mouseUp", button))

    def scroll(self, amount):
        self.calls.append(("scroll", amount))

    def hscroll(self, amount):
        self.calls.append(("hscroll", amount))


@pytest.fixture()
def fake_gui(monkeypatch):
    gui = FakePyAutoGUI()
    monkeypatch.setitem(sys.modules, "pyautogui", gui)
    return gui


def test_desktop_primitives(fake_gui):
    ctrl = DesktopInput()
    assert ctrl.position() == (10.0, 20.0)
    ctrl.move(100.4, 200.6, 0.1)
    ctrl.move_relative(5, -5, 0)
    ctrl.click("right")
    ctrl.double_click("middle")
    ctrl.scroll(3)
    ctrl.scroll(-2, horizontal=True)
    ctrl.button_down("left")
    ctrl.button_up("left")
    assert ("moveTo", 100, 201, 0.1) in fake_gui.calls
    assert ("click", "right") in fake_gui.calls
    assert ("doubleClick", "middle") in fake_gui.calls
    assert ("scroll", 3) in fake_gui.calls
    assert ("hscroll", -2) in fake_gui.calls
    assert fake_gui.FAILSAFE is True


def test_desktop_hover_includes_duration(fake_gui, monkeypatch):
    slept = []
    monkeypatch.setattr(inp.time, "sleep", lambda s: slept.append(s))
    ctrl = DesktopInput()
    ctrl.hover(50, 60, 250)
    assert ("moveTo", 50, 60, 0.0) in fake_gui.calls
    assert slept == [0.25]


def test_desktop_drag_releases_button_on_failure(fake_gui):
    ctrl = DesktopInput()
    fake_gui.fail_move = True
    with pytest.raises(RuntimeError):
        ctrl.drag("left", 10, 10, 0.01)
    assert ("mouseDown", "left") in fake_gui.calls
    assert ("mouseUp", "left") in fake_gui.calls
    assert ctrl._held == set()


def test_desktop_rejects_unknown_button():
    ctrl = DesktopInput()
    with pytest.raises(InputError):
        ctrl.click("thumb")


class FakeUser32:
    def __init__(self) -> None:
        self.posts: list[tuple[int, int, int]] = []
        self.fail_after: int | None = None

    def IsWindow(self, hwnd):
        return True

    def PostMessageW(self, hwnd, message, wparam, lparam):
        if self.fail_after is not None and len(self.posts) >= self.fail_after:
            return 0
        self.posts.append((message, wparam, lparam))
        return 1


def make_window_input():
    win = WindowInput.__new__(WindowInput)
    win.hwnd = 12345
    win._user32 = FakeUser32()
    win._held = set()
    win._last_desktop = None
    win._client_origin = lambda: (10, 20)
    win._client_rect = lambda: (800, 600)
    return win


def unpack(lparam):
    x = lparam & 0xFFFF
    y = (lparam >> 16) & 0xFFFF
    return x, y


def test_window_input_client_coordinates_and_messages():
    win = make_window_input()
    win.move(110, 220)
    assert win._user32.posts[-1] == (0x0200, 0, (100) | (200 << 16))

    win.click("left")
    down, up = win._user32.posts[-2:]
    assert down == (0x0201, 0x0001, (100) | (200 << 16))
    assert up == (0x0202, 0, (100) | (200 << 16))

    win.click("right")
    assert win._user32.posts[-2][0] == 0x0204 and win._user32.posts[-1][0] == 0x0205
    win.click("middle")
    assert win._user32.posts[-2] == (0x0207, 0x0010, (100) | (200 << 16))
    assert win._user32.posts[-1][0] == 0x0208


def test_window_input_scroll_uses_screen_coordinates():
    win = make_window_input()
    win.move(300, 400)
    win.scroll(2)
    msg, wparam, lparam = win._user32.posts[-1]
    assert msg == 0x020A
    assert ((wparam >> 16) & 0xFFFF) == 240
    assert unpack(lparam) == (300, 400)  # screen coords = desktop coords

    win.scroll(-1, horizontal=True)
    msg, wparam, lparam = win._user32.posts[-1]
    assert msg == 0x020E
    assert ((wparam >> 16) & 0xFFFF) == ((-120) & 0xFFFF)


def test_window_input_drag_moves_and_releases():
    win = make_window_input()
    win.move(50, 60)
    win.drag("left", 250, 260, duration=0.02)
    messages = [m for m, _, _ in win._user32.posts]
    assert messages.count(0x0201) == 1 and messages.count(0x0202) == 1
    assert win._held == set()
    xs = [unpack(lp)[0] for m, _, lp in win._user32.posts if m == 0x0200]
    assert xs[-1] == 240  # 250 desktop - 10 client origin


def test_window_input_rejects_outside_client():
    win = make_window_input()
    with pytest.raises(InputError):
        win.move(1000, 100)


def test_window_input_failed_message_releases_held_buttons():
    win = make_window_input()
    win.move(100, 100)
    win.button_down("left")
    win._user32.fail_after = len(win._user32.posts)
    with pytest.raises(InputError):
        win.move(120, 120)
    # release_all should attempt the button-up message (fake fails -> ignores, still clears)
    win.release_all()
    assert win._held == set()


def test_input_manager_dry_run_and_arming(monkeypatch):
    manager = InputManager()
    assert manager.state()["dry_run"] is True and manager.state()["armed"] is False
    with pytest.raises(InputError):
        manager.configure(armed=True)
    result = manager.perform("click", target={"hwnd": 1}, hwnd=1, desktop=(10, 20), resolved={})
    assert result["sent"] is False and result["dry_run"] is True
    manager.configure(dry_run=False)
    with pytest.raises(InputError):
        manager.perform("click", target={"hwnd": 1}, hwnd=1, desktop=(10, 20), resolved={})
    manager.configure(armed=True)
    fake = FakeController()
    monkeypatch.setattr(manager, "_controller", lambda backend, hwnd: fake)
    monkeypatch.setattr(inp, "foreground_window", lambda: 1)
    result = manager.perform("click", target={"hwnd": 1}, hwnd=1, desktop=(10, 20), resolved={})
    assert result["sent"] is True
    assert fake.calls == [("move", 10, 20, 0.0), ("click", "left")]
    manager.configure(armed=False)
    assert manager.state()["armed"] is False


class FakeController:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def move(self, x, y, duration=0.0):
        self.calls.append(("move", x, y, duration))

    def move_relative(self, dx, dy, duration=0.0):
        self.calls.append(("move_relative", dx, dy, duration))

    def hover(self, x, y, duration_ms=0):
        self.calls.append(("hover", x, y, duration_ms))

    def click(self, button="left"):
        self.calls.append(("click", button))

    def double_click(self, button="left"):
        self.calls.append(("double_click", button))

    def button_down(self, button="left"):
        self.calls.append(("button_down", button))

    def button_up(self, button="left"):
        self.calls.append(("button_up", button))

    def scroll(self, amount, horizontal=False):
        self.calls.append(("scroll", amount, horizontal))

    def drag(self, button, x, y, duration=0.3):
        self.calls.append(("drag", button, x, y, duration))

    def release_all(self):
        self.calls.append(("release_all",))


def test_input_manager_rejects_unfocused_desktop_and_releases_on_error(monkeypatch):
    manager = InputManager()
    manager.configure(dry_run=False, armed=True)
    fake = FakeController()
    monkeypatch.setattr(manager, "_controller", lambda backend, hwnd: fake)
    monkeypatch.setattr(inp, "foreground_window", lambda: 99)
    with pytest.raises(InputError):
        manager.perform("move", target={"hwnd": 1}, hwnd=1, desktop=(1, 1))
    assert manager.log[-1].result == "rejected"

    monkeypatch.setattr(inp, "foreground_window", lambda: 1)

    def fail_scroll(amount, horizontal=False):
        raise RuntimeError("boom")

    fake.scroll = fail_scroll
    with pytest.raises(InputError):
        manager.perform("scroll", target={"hwnd": 1}, hwnd=1, desktop=(5, 6), amount=1)
    assert ("release_all",) in fake.calls
    assert manager.log[-1].result == "error"


def test_click_loop_runner_cooldown_and_max_clicks():
    runner = ClickLoopRunner()
    targets = iter([{"id": 1}, {"id": 2}, {"id": 3}])
    picks = []

    def pick_fn():
        picks.append(time.perf_counter())
        target = next(targets, None)
        return LoopDecision.click(target) if target else LoopDecision.wait()

    def click_fn(target):
        return {"sent": True, "target": target}

    runner.start(cooldown_ms=15, max_clicks=3, pick_fn=pick_fn, click_fn=click_fn, poll_ms=10)
    deadline = time.time() + 3
    while runner.running and time.time() < deadline:
        time.sleep(0.01)
    status = runner.status().as_dict()
    assert status["running"] is False
    assert status["clicks"] == 3 and status["attempts"] == 3
    assert len(picks) >= 3
    assert picks[2] - picks[0] >= 0.02  # rate-limited by the cooldown sleep


def test_click_loop_runner_stop():
    runner = ClickLoopRunner()
    runner.start(cooldown_ms=5000, max_clicks=None, pick_fn=LoopDecision.wait, click_fn=lambda t: {"sent": True}, poll_ms=50)
    time.sleep(0.05)
    status = runner.stop()
    assert status["running"] is False


# ------------------------------------------------------------------ API tests
class FakeWindowService:
    def resolve(self, window_id, pid):
        if str(window_id) != "123" or pid != 456:
            raise CaptureError("Selected window closed or changed.")
        return Bounds(100, 50, 2560, 1369)

    def title(self, window_id):
        return "Vision Test Window"


@pytest.fixture()
def api(monkeypatch):
    from backend.app import main as app_main

    monkeypatch.setattr(app_main.services, "windows", lambda: FakeWindowService())
    monkeypatch.setattr(app_main.services, "input", InputManager())
    monkeypatch.setattr(app_main.services, "runner", ClickLoopRunner())
    client = TestClient(app_main.app, base_url="http://localhost")
    return client, app_main


def test_api_state_defaults_dry_run(api):
    client, _ = api
    state = client.get("/api/input/state").json()
    assert state["dry_run"] is True and state["armed"] is False


def test_api_coordinates(api):
    client, _ = api
    response = client.post("/api/input/coordinates", json={
        "window_id": "123", "pid": 456, "space": "image", "x": 500, "y": 300,
        "image_width": 2560, "image_height": 1369, "roi": [100, 50, 800, 600],
    })
    assert response.status_code == 200
    spaces = response.json()["spaces"]
    assert spaces["image"] == {"x": 500.0, "y": 300.0}
    assert spaces["client"] == {"x": 500.0, "y": 300.0}
    assert spaces["desktop"] == {"x": 600.0, "y": 350.0}
    assert spaces["roi"] == {"x": 400.0, "y": 250.0}
    bad = client.post("/api/input/coordinates", json={
        "window_id": "123", "pid": 456, "space": "image", "x": -5, "y": 0,
    })
    assert bad.status_code == 422


def test_api_preview_coordinates(api):
    client, _ = api
    response = client.post("/api/input/coordinates", json={
        "window_id": "123", "pid": 456, "space": "preview", "x": 640, "y": 450,
        "image_width": 2560, "image_height": 1369, "container_width": 1280, "container_height": 900,
    })
    assert response.status_code == 200
    spaces = response.json()["spaces"]
    assert spaces["image"]["x"] == 1280.0
    assert abs(spaces["image"]["y"] - 684.5) < 1.0


def test_api_action_dry_run_and_arming_gate(api):
    client, _ = api
    body = {"window_id": "123", "pid": 456, "space": "image", "x": 500, "y": 300, "action": "click"}
    planned = client.post("/api/input/action", json=body)
    assert planned.status_code == 200
    payload = planned.json()
    assert payload["sent"] is False and payload["dry_run"] is True
    assert payload["event"]["result"] == "planned"
    assert payload["spaces"]["desktop"] == {"x": 600.0, "y": 350.0}

    armed = client.post("/api/input/config", json={"dry_run": False, "armed": True})
    assert armed.status_code == 200 and armed.json()["armed"] is True
    # clicking with fake window id still validates target
    bad = client.post("/api/input/action", json={**body, "window_id": "999"})
    assert bad.status_code in (409, 422)


def test_api_arm_requires_dry_run_off(api):
    client, _ = api
    response = client.post("/api/input/config", json={"armed": True})
    assert response.status_code == 409
    assert client.get("/api/input/state").json()["armed"] is False


def test_api_stop_disarms_and_releases(api, monkeypatch):
    client, app_main = api
    client.post("/api/input/config", json={"dry_run": False, "armed": True})
    released = []
    monkeypatch.setattr(app_main.services.input, "release_all", lambda: released.append(True))
    response = client.post("/api/input/stop")
    assert response.status_code == 200
    state = client.get("/api/input/state").json()
    assert state["armed"] is False


def test_api_goblin_start_requires_arming_for_real_clicking(api):
    client, _ = api
    client.post("/api/input/config", json={"dry_run": False})
    response = client.post("/api/input/goblin/start", json={"window_id": "123", "pid": 456})
    assert response.status_code == 409


def test_api_goblin_dry_run_loop_plans_click(api, monkeypatch):
    client, app_main = api
    frame = np.full((300, 400, 3), (36, 70, 84), np.uint8)
    img = cv2.imread("assets/goblin/original/goblin_0003.png")
    h, w = img.shape[:2]
    frame[150 - h // 2:150 - h // 2 + h, 200 - w // 2:200 - w // 2 + w] = img
    monkeypatch.setattr(app_main.services, "grab_client_area", lambda *_: (frame, Bounds(100, 50, 400, 300)))
    monkeypatch.setattr(app_main.services, "windows", lambda: types.SimpleNamespace(
        resolve=lambda *_: Bounds(100, 50, 400, 300), title=lambda *_: "Vision Test Window"))
    response = client.post("/api/input/goblin/start", json={
        "window_id": "123", "pid": 456, "min_confidence": 0.0, "cooldown_ms": 10,
        "max_clicks": 1, "poll_ms": 10,
    })
    assert response.status_code == 200
    deadline = time.time() + 5
    while time.time() < deadline:
        status = client.get("/api/input/goblin/status").json()["runner"]
        if not status["running"]:
            break
        time.sleep(0.02)
    status = client.get("/api/input/goblin/status").json()["runner"]
    assert status["running"] is False
    assert status["plans"] == 1 and status["clicks"] == 0
    assert status["last_target"]["confidence"] > 0
    assert status["last_target"]["desktop"]["x"] == 100 + status["last_target"]["client"]["x"]


def test_api_move_relative_dry_run_contract(api, monkeypatch):
    client, app_main = api
    response = client.post("/api/input/action", json={
        "window_id": "123", "pid": 456, "action": "move_relative", "x": 0, "y": 0, "dx": 12, "dy": -8,
    })
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"ok", "sent", "dry_run", "resolved", "backend"}
    assert payload["dry_run"] is True and payload["sent"] is False
    assert payload["resolved"] == {"dx": 12.0, "dy": -8.0}
    assert app_main.services.input.log[-1].operation == "move_relative"


def test_manager_dispatches_move_relative(monkeypatch):
    manager = InputManager()
    manager.configure(dry_run=False, armed=True)
    fake = FakeController()
    monkeypatch.setattr(manager, "_controller", lambda backend, hwnd: fake)
    monkeypatch.setattr(inp, "foreground_window", lambda: 1)
    result = manager.perform("move_relative", target={"hwnd": 1}, hwnd=1, relative=(10, -5), resolved={"dx": 10, "dy": -5})
    assert result["sent"] is True
    assert fake.calls == [("move_relative", 10, -5, 0.0)]
