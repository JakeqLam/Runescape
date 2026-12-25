"""Tests for the read-only RuneLite plugin bridge client and provider contract."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

from backend.app import main as app_main
from backend.app.runelite_bridge import (
    BridgeConfig,
    BridgeError,
    FallbackStateProvider,
    PluginBridgeClient,
    PluginStateProvider,
    ProviderResult,
    canvas_to_client_point,
    summarize_snapshot,
)
from backend.app.services import app_services


def _snapshot(timestamp_ms: int = 1000, sequence: int = 7) -> dict:
    return {
        "schema": 1,
        "plugin": "vision-studio-bridge",
        "plugin_version": "0.1.0",
        "sequence": sequence,
        "timestamp_ms": timestamp_ms,
        "game_state": "LOGGED_IN",
        "logged_in": True,
        "game_tick": 42,
        "world": 476,
        "canvas": {"width": 765, "height": 503, "screen_x": 100, "screen_y": 200},
        "player": {
            "name": "Tester",
            "combat_level": 3,
            "interacting": {"kind": "npc", "index": 12, "name": "Goblin"},
        },
        "npcs": [
            {
                "index": 12,
                "id": 100,
                "name": "Goblin",
                "combat_level": 2,
                "health_ratio": 51,
                "health_scale": 255,
                "interacting": {"kind": "player", "name": "Tester"},
                "canvas": {"x": 300, "y": 250},
            },
            {
                "index": 13,
                "id": 101,
                "name": "Cow",
                "combat_level": 2,
                "health_ratio": 255,
                "health_scale": 255,
                "interacting": None,
            },
        ],
        "players": [{"name": "Other"}],
        "ground_items": [
            {"id": 526, "name": "Bones", "quantity": 1, "canvas": {"x": 10, "y": 20}},
            {"id": 995, "name": "Coins", "quantity": 12, "canvas": {"x": 30, "y": 40}},
        ],
        "skills": {
            "attack": {"xp": 100, "level": 2, "boosted": 2},
            "hitpoints": {"xp": 1154, "level": 10, "boosted": 10},
        },
        "inventory": [{"slot": 0, "id": 995, "quantity": 5, "name": "Coins"}],
        "equipment": [],
        "menu": {"open": False, "entries": []},
    }


class _BridgeHandler(BaseHTTPRequestHandler):
    payloads: ClassVar[dict[str, tuple[int, dict]]] = {}
    requested_paths: ClassVar[list[str]] = []

    def do_GET(self):
        type(self).requested_paths.append(self.path)
        path = self.path.split("?", 1)[0]
        status, payload = type(self).payloads.get(path, (404, {"error": "not found"}))
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


@pytest.fixture()
def bridge_server():
    _BridgeHandler.payloads = {
        "/health": (200, {"ok": True, "plugin": "vision-studio-bridge"}),
        "/state": (200, _snapshot()),
        "/events": (200, {"ok": True, "sequence": 1, "events": [{"seq": 1, "type": "hitsplat"}]}),
    }
    _BridgeHandler.requested_paths = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _BridgeHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_config_rejects_non_loopback_and_invalid_values():
    with pytest.raises(ValueError):
        BridgeConfig(host="192.168.1.20")
    with pytest.raises(ValueError):
        BridgeConfig(port=0)
    with pytest.raises(ValueError):
        BridgeConfig(timeout_s=0)
    with pytest.raises(ValueError):
        BridgeConfig(stale_after_ms=-1)
    assert BridgeConfig(host="localhost").host == "localhost"


def test_client_reads_bridge_endpoints_and_passes_since(bridge_server):
    client = PluginBridgeClient(port=bridge_server.server_address[1], timeout_s=1.0)
    assert client.health()["ok"] is True
    state = client.state()
    assert state["plugin"] == "vision-studio-bridge"
    assert state["sequence"] == 7
    events = client.events(since=4)
    assert events["events"][0]["seq"] == 1
    assert "/events?since=4" in _BridgeHandler.requested_paths


def test_client_reports_http_and_schema_errors(bridge_server):
    port = bridge_server.server_address[1]
    _BridgeHandler.payloads["/state"] = (503, {"ok": False, "error": "snapshot_not_ready"})
    client = PluginBridgeClient(port=port, timeout_s=1.0)
    with pytest.raises(BridgeError, match="HTTP 503"):
        client.state()
    _BridgeHandler.payloads["/state"] = (200, {"schema": 99, "timestamp_ms": 1})
    with pytest.raises(BridgeError, match="Unsupported bridge schema"):
        client.state()


def test_plugin_provider_tracks_fresh_stale_and_unreachable():
    class FakeClient:
        def __init__(self, snapshot):
            self.snapshot = snapshot
            self.fail = False

        def state(self):
            if self.fail:
                raise BridgeError("offline")
            return self.snapshot

    fake = FakeClient(_snapshot(timestamp_ms=1000))
    provider = PluginStateProvider(fake, stale_after_ms=500, clock_ms=lambda: 1200)
    fresh = provider.poll()
    assert fresh.fresh is True and fresh.age_ms == 200 and fresh.error is None
    assert provider.status()["last_poll"]["sequence"] == 7

    provider._clock_ms = lambda: 2000
    stale = provider.poll()
    assert stale.fresh is False and stale.snapshot is None
    assert stale.age_ms == 1000 and stale.error == "stale snapshot"

    fake.fail = True
    offline = provider.poll()
    assert offline.fresh is False and offline.snapshot is None
    assert "offline" in offline.error


def test_fallback_provider_uses_primary_when_fresh_and_fallback_otherwise():
    class FakeProvider:
        def __init__(self, name, result):
            self.name = name
            self.result = result

        def poll(self):
            return self.result

        def status(self):
            return {"name": self.name}

    primary = FakeProvider(
        "primary",
        ProviderResult(source="primary", snapshot={"ok": True}, fresh=True, age_ms=10),
    )
    fallback = FakeProvider(
        "fallback",
        ProviderResult(source="fallback", snapshot={"ok": False}, fresh=True, age_ms=20),
    )
    combined = FallbackStateProvider(primary, fallback)
    assert combined.poll().source == "primary"

    primary.result = ProviderResult(
        source="primary", snapshot=None, fresh=False, age_ms=5000, error="stale snapshot",
    )
    result = combined.poll()
    assert result.source == "fallback"
    assert result.fallback_from == "primary"
    assert result.snapshot == {"ok": False}


def test_summarize_snapshot_extracts_target_goblins_ground_items_and_xp():
    summary = summarize_snapshot(_snapshot())
    assert summary["logged_in"] is True
    assert summary["target"]["index"] == 12
    assert summary["target"]["health_fraction"] == pytest.approx(0.2)
    assert [npc["name"] for npc in summary["goblins"]] == ["Goblin"]
    assert len(summary["engaged_npcs"]) == 1
    assert summary["ground_bones"][0]["name"] == "Bones"
    assert summary["ground_coins"][0]["quantity"] == 12
    assert summary["attack_xp"] == 100
    assert summary["hitpoints_xp"] == 1154


def test_canvas_to_client_point_uses_canvas_screen_origin_and_bounds():
    snapshot = _snapshot()
    point = canvas_to_client_point(snapshot, 300, 250, {"left": 40, "top": 60})
    assert point == {"x": 360.0, "y": 390.0}
    point_attr = canvas_to_client_point(snapshot, 0, 0, type("B", (), {"left": 100, "top": 200})())
    assert point_attr == {"x": 0.0, "y": 0.0}
    with pytest.raises(TypeError):
        canvas_to_client_point({"canvas": {}}, 0, 0, {"left": 0, "top": 0})


def test_bridge_routes_return_state_summary_and_health(monkeypatch):
    class FakeClient:
        host = "127.0.0.1"
        port = 8765

        def health(self):
            return {"ok": True, "plugin": "vision-studio-bridge"}

        def state(self):
            return _snapshot(timestamp_ms=10**15)

        def events(self, since=0):
            return {"ok": True, "sequence": 1, "events": [{"seq": 1, "type": "hitsplat"}]}

    fake_client = FakeClient()
    fake_provider = PluginStateProvider(fake_client, stale_after_ms=10**15, clock_ms=lambda: 10**15)
    monkeypatch.setattr(app_services, "bridge_client", fake_client)
    monkeypatch.setattr(app_services, "bridge", fake_provider)
    with TestClient(app_main.app, base_url="http://127.0.0.1") as client:
        health = client.get("/api/bridge/health")
        assert health.status_code == 200 and health.json()["reachable"] is True
        state = client.get("/api/bridge/state")
        assert state.status_code == 200
        body = state.json()
        assert body["fresh"] is True
        assert body["summary"]["target"]["name"] == "Goblin"
        events = client.get("/api/bridge/events?since=0")
        assert events.status_code == 200 and events.json()["events"][0]["seq"] == 1
