"""Application services: explicit ownership and lifecycle for shared state.

``AppServices`` owns the cached WindowService, the generic InputManager, the
goblin interaction service and the last XP-watch snapshot. Routes depend on
``get_services``; FastAPI's lifespan sets/cleans them up in ``main.py``.
"""
from __future__ import annotations

from collections.abc import Callable

from .capture import grab_client_area
from .config import (
    DEFAULT_GOBLIN_COOLDOWN_MS,
    DEFAULT_GOBLIN_MIN_CONFIDENCE,
    DEFAULT_GOBLIN_POLL_MS,
)
from .input import ClickLoopRunner, InputManager
from .loot import detect_bones
from .ocr import read_uptext
from .recognition import detect
from .runelite_bridge import PluginBridgeClient, PluginStateProvider
from .windows import WindowService, cursor_position
from .xp_tracker import read_xp_gained
from .xp_watch import detect_xp


class AppServices:
    """Owns long-lived application services. Functions are attributes so tests can swap them."""

    def __init__(self) -> None:
        self._window_service: WindowService | None = None
        self.grab_client_area: Callable = grab_client_area
        self.cursor_position: Callable = cursor_position
        self.detect: Callable = detect
        self.read_uptext: Callable = read_uptext
        self.detect_xp: Callable = detect_xp
        self.read_xp_total: Callable = read_xp_gained
        self.detect_bones: Callable = detect_bones
        self.bridge_client = PluginBridgeClient()
        self.bridge = PluginStateProvider(self.bridge_client)
        self.input = InputManager()
        self.runner = ClickLoopRunner()
        self.xp_state: dict = {}
        from .interaction import GoblinClickService

        self.goblin = GoblinClickService(self)

    def windows(self) -> WindowService:
        if self._window_service is None:
            self._window_service = WindowService()
        return self._window_service

    def stop_and_release(self) -> None:
        self.runner.stop()
        self.input.release_all()


app_services = AppServices()


def get_services() -> AppServices:
    return app_services


__all__ = [
    "DEFAULT_GOBLIN_COOLDOWN_MS",
    "DEFAULT_GOBLIN_MIN_CONFIDENCE",
    "DEFAULT_GOBLIN_POLL_MS",
    "AppServices",
    "app_services",
    "get_services",
]
