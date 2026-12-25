"""Read-only Python client and provider contract for the local RuneLite bridge plugin.

The plugin exposes cached snapshots on ``127.0.0.1`` only. This module keeps the
transport, freshness checks, normalized summaries and provider fallback contract
independent from the existing OpenCV capture/recognition path so the goblin loop
can migrate incrementally.
"""
from __future__ import annotations

import ipaddress
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from .config import (
    DEFAULT_BRIDGE_HOST,
    DEFAULT_BRIDGE_PORT,
    DEFAULT_BRIDGE_STALE_MS,
    DEFAULT_BRIDGE_TIMEOUT_MS,
)

BRIDGE_SCHEMA_VERSION = 1
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class BridgeError(RuntimeError):
    """Raised when the local bridge is unreachable or returns invalid data."""


def _ensure_loopback(host: str) -> str:
    normalized = str(host).strip()
    if normalized == "localhost":
        return normalized
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError as exc:
        raise ValueError("Bridge host must be a loopback address.") from exc
    if not address.is_loopback:
        raise ValueError("Bridge host must be a loopback address.")
    return normalized


@dataclass(frozen=True)
class BridgeConfig:
    host: str = DEFAULT_BRIDGE_HOST
    port: int = DEFAULT_BRIDGE_PORT
    timeout_s: float = DEFAULT_BRIDGE_TIMEOUT_MS / 1000.0
    stale_after_ms: int = DEFAULT_BRIDGE_STALE_MS

    def __post_init__(self) -> None:
        _ensure_loopback(self.host)
        if not 1 <= int(self.port) <= 65535:
            raise ValueError("Bridge port must be between 1 and 65535.")
        if self.timeout_s <= 0:
            raise ValueError("Bridge timeout must be positive.")
        if self.stale_after_ms < 0:
            raise ValueError("Bridge stale threshold must be non-negative.")


class PluginBridgeClient:
    """HTTP client for the read-only RuneLite plugin endpoints."""

    def __init__(
        self,
        host: str = DEFAULT_BRIDGE_HOST,
        port: int = DEFAULT_BRIDGE_PORT,
        timeout_s: float = DEFAULT_BRIDGE_TIMEOUT_MS / 1000.0,
    ) -> None:
        self.config = BridgeConfig(host=host, port=port, timeout_s=timeout_s)
        self.host = self.config.host
        self.port = self.config.port
        self.timeout_s = self.config.timeout_s

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not path.startswith("/"):
            raise ValueError("Bridge path must start with '/'.")
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "vision-studio-bridge-client/0.1"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read(512).decode("utf-8", "replace")
            except OSError:
                pass
            suffix = f": {detail}" if detail else ""
            raise BridgeError(f"Bridge HTTP {exc.code}{suffix}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise BridgeError(f"Bridge unreachable at {self.base_url}: {exc}") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise BridgeError("Bridge response exceeded size limit.")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BridgeError(f"Bridge returned invalid JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise BridgeError("Bridge returned a non-object JSON payload.")
        return payload

    def health(self) -> dict[str, Any]:
        return self._get_json("/health")

    def state(self) -> dict[str, Any]:
        payload = self._get_json("/state")
        if payload.get("schema") != BRIDGE_SCHEMA_VERSION:
            raise BridgeError(
                f"Unsupported bridge schema {payload.get('schema')!r}; expected {BRIDGE_SCHEMA_VERSION}."
            )
        return payload

    def events(self, since: int = 0) -> dict[str, Any]:
        since = max(0, int(since))
        payload = self._get_json("/events", {"since": since})
        if not isinstance(payload.get("events"), list):
            raise BridgeError("Bridge events payload is missing 'events'.")
        return payload


@dataclass(frozen=True)
class ProviderResult:
    source: str
    snapshot: dict[str, Any] | None
    fresh: bool
    age_ms: int | None
    error: str | None = None
    fallback_from: str | None = None


@runtime_checkable
class StateProvider(Protocol):
    name: str

    def poll(self) -> ProviderResult:
        """Return the latest normalized provider result."""

    def status(self) -> dict[str, Any]:
        """Return JSON-serializable provider status without full snapshot payload."""


class PluginStateProvider:
    """Primary live-state provider backed by the local RuneLite plugin bridge."""

    name = "runelite_plugin"

    def __init__(
        self,
        client: PluginBridgeClient | None = None,
        *,
        stale_after_ms: int = DEFAULT_BRIDGE_STALE_MS,
        clock_ms: Any = None,
    ) -> None:
        self.client = client or PluginBridgeClient()
        if stale_after_ms < 0:
            raise ValueError("stale_after_ms must be non-negative.")
        self.stale_after_ms = stale_after_ms
        self._clock_ms = clock_ms or (lambda: int(time.time() * 1000))
        self._last_result: ProviderResult | None = None

    def poll(self) -> ProviderResult:
        try:
            snapshot = self.client.state()
        except BridgeError as exc:
            result = ProviderResult(
                source=self.name, snapshot=None, fresh=False, age_ms=None, error=str(exc),
            )
            self._last_result = result
            return result
        timestamp = snapshot.get("timestamp_ms")
        now_ms = int(self._clock_ms())
        if not isinstance(timestamp, (int, float)):
            result = ProviderResult(
                source=self.name,
                snapshot=None,
                fresh=False,
                age_ms=None,
                error="snapshot missing timestamp_ms",
            )
        else:
            age_ms = max(0, now_ms - int(timestamp))
            fresh = age_ms <= self.stale_after_ms
            result = ProviderResult(
                source=self.name,
                snapshot=snapshot if fresh else None,
                fresh=fresh,
                age_ms=age_ms,
                error=None if fresh else "stale snapshot",
            )
        self._last_result = result
        return result

    def status(self) -> dict[str, Any]:
        result = self._last_result
        return {
            "name": self.name,
            "stale_after_ms": self.stale_after_ms,
            "last_poll": None if result is None else {
                "fresh": result.fresh,
                "age_ms": result.age_ms,
                "error": result.error,
                "sequence": (result.snapshot or {}).get("sequence"),
            },
        }


class FallbackStateProvider:
    """Use the primary provider while fresh; otherwise delegate to a fallback provider."""

    def __init__(self, primary: StateProvider, fallback: StateProvider) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = f"{primary.name}+fallback:{fallback.name}"

    def poll(self) -> ProviderResult:
        result = self.primary.poll()
        if result.fresh and result.snapshot is not None:
            return result
        fallback_result = self.fallback.poll()
        return ProviderResult(
            source=fallback_result.source,
            snapshot=fallback_result.snapshot,
            fresh=fallback_result.fresh,
            age_ms=fallback_result.age_ms,
            error=fallback_result.error or result.error,
            fallback_from=result.source,
        )

    def status(self) -> dict[str, Any]:
        return {"name": self.name, "primary": self.primary.status(), "fallback": self.fallback.status()}


def _health_fraction(actor: dict[str, Any]) -> float | None:
    ratio = actor.get("health_ratio")
    scale = actor.get("health_scale")
    if isinstance(ratio, (int, float)) and isinstance(scale, (int, float)) and scale > 0:
        return max(0.0, min(1.0, float(ratio) / float(scale)))
    return None


def _npc_summary(npc: dict[str, Any]) -> dict[str, Any]:
    return {
        "index": npc.get("index"),
        "id": npc.get("id"),
        "name": npc.get("name"),
        "combat_level": npc.get("combat_level"),
        "world": npc.get("world"),
        "local": npc.get("local"),
        "canvas": npc.get("canvas"),
        "animation": npc.get("animation"),
        "interacting": npc.get("interacting"),
        "health_ratio": npc.get("health_ratio"),
        "health_scale": npc.get("health_scale"),
        "health_fraction": _health_fraction(npc),
        "is_dead": npc.get("is_dead"),
    }


def _ground_item_summary(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("id"),
        "name": item.get("name"),
        "quantity": item.get("quantity"),
        "world": item.get("world"),
        "canvas": item.get("canvas"),
        "despawn_time": item.get("despawn_time"),
    }


def summarize_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Build a compact normalized view of a plugin snapshot for loops and diagnostics."""
    npcs = [_npc_summary(npc) for npc in snapshot.get("npcs") or [] if isinstance(npc, dict)]
    players = [player for player in snapshot.get("players") or [] if isinstance(player, dict)]
    player = snapshot.get("player") if isinstance(snapshot.get("player"), dict) else None
    player_name = player.get("name") if player else None

    target = None
    if player:
        interacting = player.get("interacting")
        if isinstance(interacting, dict):
            if interacting.get("kind") == "npc":
                match = next(
                    (npc for npc in npcs if npc.get("index") == interacting.get("index")),
                    None,
                )
                target = match or _npc_summary(interacting)
            else:
                target = interacting
    if target is None:
        engaged = [
            npc for npc in npcs
            if isinstance(npc.get("interacting"), dict)
            and npc["interacting"].get("kind") == "player"
            and (player_name is None or npc["interacting"].get("name") == player_name)
        ]
        if engaged:
            target = engaged[0]

    engaged_npcs = [
        npc for npc in npcs
        if isinstance(npc.get("interacting"), dict)
        and npc["interacting"].get("kind") == "player"
        and (player_name is None or npc["interacting"].get("name") == player_name)
    ]
    goblins = [
        npc for npc in npcs
        if isinstance(npc.get("name"), str) and "goblin" in npc["name"].lower()
    ]
    ground_items = [
        _ground_item_summary(item)
        for item in snapshot.get("ground_items") or []
        if isinstance(item, dict)
    ]
    ground_bones = [
        item for item in ground_items
        if isinstance(item.get("name"), str) and "bone" in item["name"].lower()
    ]
    ground_coins = [
        item for item in ground_items
        if isinstance(item.get("name"), str) and "coin" in item["name"].lower()
    ]
    skills = snapshot.get("skills") if isinstance(snapshot.get("skills"), dict) else {}
    attack = skills.get("attack") if isinstance(skills.get("attack"), dict) else {}
    hitpoints = skills.get("hitpoints") if isinstance(skills.get("hitpoints"), dict) else {}
    return {
        "plugin": snapshot.get("plugin"),
        "plugin_version": snapshot.get("plugin_version"),
        "sequence": snapshot.get("sequence"),
        "timestamp_ms": snapshot.get("timestamp_ms"),
        "game_state": snapshot.get("game_state"),
        "logged_in": bool(snapshot.get("logged_in")),
        "game_tick": snapshot.get("game_tick"),
        "world": snapshot.get("world"),
        "canvas": snapshot.get("canvas"),
        "player": player,
        "target": target,
        "engaged_npcs": engaged_npcs,
        "goblins": goblins,
        "npc_count": len(npcs),
        "player_count": len(players),
        "ground_items": ground_items,
        "ground_bones": ground_bones,
        "ground_coins": ground_coins,
        "attack_xp": attack.get("xp"),
        "hitpoints_xp": hitpoints.get("xp"),
        "inventory": snapshot.get("inventory") or [],
        "equipment": snapshot.get("equipment") or [],
        "menu": snapshot.get("menu") or {},
    }


def canvas_to_client_point(
    snapshot: dict[str, Any],
    canvas_x: float,
    canvas_y: float,
    client_bounds: Any,
) -> dict[str, float]:
    """Map a plugin canvas point to client-area pixels using the canvas screen origin.

    ``client_bounds`` may be a mapping with ``left``/``top`` or an object exposing those
    attributes (such as ``backend.app.coordinates.Bounds``).
    """
    canvas = snapshot.get("canvas") if isinstance(snapshot.get("canvas"), dict) else {}
    screen_x = canvas.get("screen_x")
    screen_y = canvas.get("screen_y")
    if not isinstance(screen_x, (int, float)) or not isinstance(screen_y, (int, float)):
        raise TypeError("Snapshot does not include canvas screen coordinates.")
    if isinstance(client_bounds, dict):
        left = client_bounds.get("left")
        top = client_bounds.get("top")
    else:
        left = getattr(client_bounds, "left", None)
        top = getattr(client_bounds, "top", None)
    if not isinstance(left, (int, float)) or not isinstance(top, (int, float)):
        raise TypeError("client_bounds must provide numeric left/top.")
    return {
        "x": float(screen_x) + float(canvas_x) - float(left),
        "y": float(screen_y) + float(canvas_y) - float(top),
    }
