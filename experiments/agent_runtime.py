"""Minimal general-purpose agent tool interface and observe-reason-act-verify loop.

This module bridges existing repository capabilities instead of rebuilding
perception: read-only window/session capture, the player-filtered Target Lens
``TargetFeed`` observations, local reference knowledge, the QH-001 objective /
predicate engine and authorized simulation episodes.  It exposes a small tool
surface: observe the environment, consult reference knowledge, interpret
objectives, evaluate an abstract action in authorized simulation and verify
outcomes independently.  Live environments are observation-only; actions are
accepted only by explicitly constructed authorized simulation environments.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2

from experiments.quest_grounding.contracts import observation_envelope, sha256_frame
from experiments.quest_harness.contracts import BlockMeta, StateView
from experiments.quest_harness.interpreter import (
    VERIFIED_POLICY,
    InterpretationResult,
    interpret_observation,
)
from experiments.quest_harness.objectives import ObjectiveSpec, load_objective
from experiments.quest_harness.predicates import PredicateResult, evaluate_predicate
from experiments.quest_harness.session import Decision, QuestSession
from opencvbot import session as game_session
from opencvbot import win32
from opencvbot.plugin_feed import FeedSnapshot, TargetFeed

REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class AbstractAction:
    """An abstract, offline action intent; never live input by itself."""

    kind: str
    target: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    live_control_allowed: bool = False

    @classmethod
    def from_any(cls, action: Any) -> AbstractAction:
        if isinstance(action, cls):
            return action
        if isinstance(action, dict):
            return cls(
                kind=str(action.get("kind", "observe")),
                target=(
                    str(action["target"]) if action.get("target") is not None else None
                ),
                parameters=dict(action.get("parameters") or {}),
                reason=str(action.get("reason", "")),
                live_control_allowed=bool(action.get("live_control_allowed", False)),
            )
        return cls(
            kind=str(getattr(action, "kind", "observe")),
            target=(
                str(action.target)
                if getattr(action, "target", None) is not None
                else None
            ),
            parameters=dict(getattr(action, "parameters", {}) or {}),
            reason=str(getattr(action, "reason", "")),
            live_control_allowed=bool(getattr(action, "live_control_allowed", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "target": self.target,
            "parameters": dict(self.parameters),
            "reason": self.reason,
            "live_control_allowed": self.live_control_allowed,
        }


@dataclass(frozen=True)
class ActionEvaluation:
    allowed: bool
    executed: bool
    advanced: bool
    acknowledged: bool
    reason: str
    environment: str
    previous_observation_id: str | None = None
    next_observation_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "executed": self.executed,
            "advanced": self.advanced,
            "acknowledged": self.acknowledged,
            "reason": self.reason,
            "environment": self.environment,
            "previous_observation_id": self.previous_observation_id,
            "next_observation_id": self.next_observation_id,
        }


@dataclass(frozen=True)
class Observation:
    observation_id: str
    source: str
    captured_at_ms: int
    envelope: dict[str, Any]
    environment: dict[str, Any]
    provenance: dict[str, Any] = field(default_factory=dict)

    @property
    def payload(self) -> dict[str, Any]:
        return self.envelope.get("payload", {})

    @property
    def signals(self) -> dict[str, Any]:
        return self.payload.get("signals", {})

    def to_dict(self, *, include_envelope: bool = True) -> dict[str, Any]:
        result = {
            "observation_id": self.observation_id,
            "source": self.source,
            "captured_at_ms": self.captured_at_ms,
            "environment": self.environment,
            "provenance": self.provenance,
            "signals": self.signals,
        }
        if include_envelope:
            result["envelope"] = self.envelope
        return result


@dataclass(frozen=True)
class ReferenceHit:
    record_id: str
    source: str
    title: str
    text: str
    score: int
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "source": self.source,
            "title": self.title,
            "text": self.text,
            "score": self.score,
            "metadata": self.metadata,
        }


class ReferenceLibrary:
    """Small JSON-backed local reference search (no network, no new data)."""

    def __init__(self, sources: list[tuple[str, Path]] | None = None) -> None:
        self.sources = list(sources) if sources is not None else self._default_sources()
        self.records = self._load_records()

    @staticmethod
    def _default_sources() -> list[tuple[str, Path]]:
        return [
            (
                "tutorial_island_reference",
                REPO_ROOT
                / "experiments"
                / "tutorial_island"
                / "reference"
                / "quest_helper_tutorial_island_reference_v1.json",
            ),
            (
                "knowledge_registry",
                REPO_ROOT / "experiments" / "knowledge" / "knowledge.json",
            ),
        ]

    def _load_records(self) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        for source_name, path in self.sources:
            if not path.is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            records.extend(self._extract_records(source_name, str(path), data))
        return records

    def _extract_records(
        self, source_name: str, path_text: str, data: Any
    ) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        if isinstance(data, dict) and isinstance(data.get("steps"), list):
            for index, item in enumerate(data["steps"]):
                if not isinstance(item, dict):
                    continue
                guidance = item.get("guidance")
                if not isinstance(guidance, str) or not guidance.strip():
                    continue
                step_id = str(item.get("step_id", item.get("id", index)))
                expected = item.get("expected_observation")
                records.append(
                    {
                        "record_id": step_id,
                        "source": f"{source_name}:{path_text}",
                        "title": step_id.replace("_", " "),
                        "text": guidance,
                        "metadata": {
                            "expected_observation": expected,
                            "confidence": item.get("confidence"),
                            "reference_source": item.get("source"),
                        },
                    }
                )
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            for item in data["entries"]:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title", "")).strip()
                statement = str(item.get("statement", "")).strip()
                interpretation = str(item.get("interpretation", "")).strip()
                text = " ".join(
                    part for part in (title, statement, interpretation) if part
                )
                if not text:
                    continue
                records.append(
                    {
                        "record_id": str(item.get("id", "knowledge_entry")),
                        "source": f"{source_name}:{path_text}",
                        "title": title or str(item.get("id", "knowledge")),
                        "text": text,
                        "metadata": {
                            "type": item.get("type"),
                            "status": item.get("status"),
                        },
                    }
                )
        if not records:
            self._flatten_strings(source_name, path_text, data, "$", records)
        return records

    def _flatten_strings(
        self,
        source_name: str,
        path_text: str,
        value: Any,
        pointer: str,
        records: list[dict[str, Any]],
    ) -> None:
        if isinstance(value, str) and value.strip():
            records.append(
                {
                    "record_id": pointer,
                    "source": f"{source_name}:{path_text}",
                    "title": pointer,
                    "text": value.strip(),
                    "metadata": {},
                }
            )
        elif isinstance(value, dict):
            for key, child in value.items():
                self._flatten_strings(
                    source_name, path_text, child, f"{pointer}.{key}", records
                )
        elif isinstance(value, list):
            for index, child in enumerate(value):
                self._flatten_strings(
                    source_name, path_text, child, f"{pointer}[{index}]", records
                )

    def search(self, query: str, *, limit: int = 3) -> list[ReferenceHit]:
        tokens = [
            token
            for token in re.findall(r"[a-z0-9]+", query.lower())
            if len(token) >= 3
        ]
        if not tokens:
            return []
        scored: list[ReferenceHit] = []
        for record in self.records:
            title = str(record["title"]).lower()
            body = str(record["text"]).lower()
            combined = f"{title} {body}"
            matched = [token for token in tokens if token in combined]
            if not matched:
                continue
            score = sum(3 if token in title else 2 for token in matched)
            scored.append(
                ReferenceHit(
                    record_id=str(record["record_id"]),
                    source=str(record["source"]),
                    title=str(record["title"]),
                    text=str(record["text"]),
                    score=score,
                    metadata=dict(record.get("metadata") or {}),
                )
            )
        scored.sort(key=lambda item: (-item.score, item.source, item.record_id))
        return scored[: max(0, int(limit))]


def _feed_facts_from_document(
    document: dict[str, Any] | None,
    *,
    max_age_s: float = 5.0,
) -> dict[str, Any]:
    if not isinstance(document, dict):
        return {"available": False, "reason": "feed_unavailable", "age_s": None}
    age_s = document.get("age_at_capture_s")
    if not isinstance(age_s, (int, float)) or isinstance(age_s, bool):
        age_s = None
    game_state = document.get("game_state")
    player_raw = document.get("player")
    player: dict[str, Any] | None = None
    if isinstance(player_raw, dict):
        world = player_raw.get("world")
        if (
            isinstance(world, list)
            and len(world) == 2
            and all(
                isinstance(value, int) and not isinstance(value, bool)
                for value in world
            )
        ):
            player = {
                "name": player_raw.get("name"),
                "world": [int(world[0]), int(world[1])],
                "plane": int(player_raw.get("plane", 0)),
            }
    available = bool(
        game_state == "LOGGED_IN"
        and player is not None
        and age_s is not None
        and 0.0 <= float(age_s) <= float(max_age_s)
    )
    if not available:
        return {
            "available": False,
            "reason": "feed_stale_or_incomplete",
            "age_s": age_s,
            "game_state": game_state,
        }
    objects = []
    for item in document.get("objects") or []:
        if not isinstance(item, dict):
            continue
        world = item.get("world")
        if not (
            isinstance(world, list)
            and len(world) == 2
            and all(isinstance(v, int) and not isinstance(v, bool) for v in world)
        ):
            continue
        objects.append(
            {
                "name": str(item.get("name", "")),
                "kind": str(item.get("kind", "")),
                "category": str(item.get("category", "")),
                "world": [int(world[0]), int(world[1])],
                "plane": int(item.get("plane", 0)),
                "distance": int(item.get("distance", 0)),
                "reachable": bool(item.get("reachable", False)),
                "actions": [str(action) for action in item.get("actions") or []],
                "hull": item.get("hull"),
                "hit": item.get("hit"),
            }
        )
    npcs = []
    for item in document.get("npcs") or []:
        if not isinstance(item, dict):
            continue
        world = item.get("world")
        if not (
            isinstance(world, list)
            and len(world) == 2
            and all(isinstance(v, int) and not isinstance(v, bool) for v in world)
        ):
            continue
        npcs.append(
            {
                "name": str(item.get("name", "")),
                "category": str(item.get("category", "")),
                "world": [int(world[0]), int(world[1])],
                "plane": int(item.get("plane", 0)),
                "distance": int(item.get("distance", 0)),
                "reachable": bool(item.get("reachable", False)),
                "attackable": bool(item.get("attackable", False)),
                "actions": [str(action) for action in item.get("actions") or []],
            }
        )
    inventory_raw = document.get("inventory")
    inventory = None
    if isinstance(inventory_raw, dict):
        inventory = {
            "used": int(inventory_raw.get("used", 0)),
            "slots": int(inventory_raw.get("slots", 0)),
        }
    return {
        "available": True,
        "reason": "",
        "age_s": round(float(age_s), 3),
        "game_state": game_state,
        "player": player,
        "objects": objects,
        "npcs": npcs,
        "items": list(document.get("items") or []),
        "inventory": inventory,
    }


def feed_document_from_snapshot(
    snapshot: FeedSnapshot | None, *, age_override_s: float | None = None
) -> dict[str, Any] | None:
    if snapshot is None:
        return None
    age = snapshot.age if age_override_s is None else float(age_override_s)
    player = None
    if snapshot.player is not None:
        player = {
            "name": snapshot.player.name,
            "world": [snapshot.player.world_x, snapshot.player.world_y],
            "plane": snapshot.player.plane,
        }
    return {
        "schema_version": 1,
        "game_state": snapshot.game_state,
        "player": player,
        "objects": [
            {
                "name": obj.name,
                "kind": obj.kind,
                "category": obj.category,
                "world": [obj.world_x, obj.world_y],
                "plane": obj.plane,
                "distance": obj.distance,
                "reachable": bool(obj.reachable),
                "actions": list(obj.actions),
                "hull": list(obj.hull) if obj.hull is not None else None,
                "hit": list(obj.hit) if obj.hit is not None else None,
            }
            for obj in snapshot.objects
        ],
        "npcs": [
            {
                "name": npc.name,
                "category": npc.category,
                "world": [npc.world_x, npc.world_y],
                "plane": npc.plane,
                "distance": npc.distance,
                "reachable": bool(npc.reachable),
                "attackable": bool(npc.attackable),
                "actions": list(npc.actions),
            }
            for npc in snapshot.npcs
        ],
        "items": [
            {
                "name": item.name,
                "world": [item.world_x, item.world_y],
                "plane": item.plane,
                "distance": item.distance,
                "quantity": item.quantity,
                "reachable": bool(item.reachable),
            }
            for item in snapshot.items
        ],
        "inventory": (
            {"used": snapshot.inventory.used, "slots": snapshot.inventory.slots}
            if snapshot.inventory is not None
            else None
        ),
        "age_at_capture_s": round(float(age), 3),
    }


def _feed_facts_from_snapshot(
    snapshot: FeedSnapshot | None, *, max_age_s: float = 5.0
) -> dict[str, Any]:
    if snapshot is None:
        return {"available": False, "reason": "feed_unavailable", "age_s": None}
    age = snapshot.age
    if age > max_age_s:
        return {
            "available": False,
            "reason": "feed_stale",
            "age_s": round(float(age), 3),
            "game_state": snapshot.game_state,
        }
    document = feed_document_from_snapshot(snapshot, age_override_s=age)
    return _feed_facts_from_document(document, max_age_s=max_age_s)


def _nearest_reachable_interactable(
    objects: list[dict[str, Any]],
) -> dict[str, Any] | None:
    candidates = [
        item
        for item in objects
        if item.get("reachable") and item.get("actions") and item.get("actions")
    ]
    if not candidates:
        candidates = [item for item in objects if item.get("actions")]
    if not candidates:
        return None
    return min(
        candidates, key=lambda item: (int(item.get("distance", 0)), item["name"])
    )


def _build_observation(
    *,
    frame: Any | None,
    session_state: game_session.SessionState,
    feed_facts: dict[str, Any],
    observation_id: str,
    source: str,
    source_kind: str,
    source_id: str,
    captured_at_ms: int,
    provenance: dict[str, Any] | None = None,
) -> Observation:
    frame_hash = (
        sha256_frame(frame)
        if frame is not None
        else hashlib.sha256(b"no-frame-provided").hexdigest()
    )
    payload: dict[str, Any] = {
        "confidence": 0.85,
        "world": {
            "logged_in": session_state.logged_in,
            "game_state": session_state.effective_state,
        },
        "signals": {},
    }
    signals = payload["signals"]
    if session_state.logged_in is not None:
        signals["env.session.logged_in"] = {
            "value": bool(session_state.logged_in),
            "confidence": float(session_state.confidence or 0.5),
        }
    signals["env.session.state"] = str(session_state.effective_state)
    signals["env.feed.available"] = bool(feed_facts.get("available"))
    summary: dict[str, Any] = {
        "session_state": session_state.effective_state,
        "logged_in": session_state.logged_in,
        "player_world": None,
        "player_plane": None,
        "object_count": 0,
        "reachable_object_count": 0,
        "nearest_reachable_interactable": None,
        "npc_count": 0,
        "inventory": None,
    }
    if feed_facts.get("available"):
        player = feed_facts.get("player")
        if isinstance(player, dict) and player.get("world") is not None:
            world = player["world"]
            plane = int(player.get("plane", 0))
            signals["env.player.world_x"] = int(world[0])
            signals["env.player.world_y"] = int(world[1])
            signals["env.player.plane"] = plane
            payload["spatial"] = {
                "position": [int(world[0]), int(world[1])],
                "plane": plane,
                "region": "live_world",
                "reachable": None,
            }
            summary["player_world"] = [int(world[0]), int(world[1])]
            summary["player_plane"] = plane
        objects = list(feed_facts.get("objects") or [])
        npcs = list(feed_facts.get("npcs") or [])
        reachable_count = sum(1 for item in objects if item.get("reachable"))
        signals["env.objects.count"] = len(objects)
        signals["env.objects.reachable.count"] = reachable_count
        signals["env.npcs.count"] = len(npcs)
        nearest = _nearest_reachable_interactable(objects)
        if nearest is not None:
            signals["env.objects.nearest.name"] = str(nearest["name"])
            signals["env.objects.nearest.reachable"] = bool(nearest["reachable"])
            signals["env.objects.nearest.distance"] = int(nearest["distance"])
            actions = list(nearest.get("actions") or [])
            if actions:
                signals["env.objects.nearest.action"] = str(actions[0])
            world = nearest.get("world")
            if isinstance(world, list) and len(world) == 2:
                signals["env.objects.nearest.world_x"] = int(world[0])
                signals["env.objects.nearest.world_y"] = int(world[1])
        inventory = feed_facts.get("inventory")
        if isinstance(inventory, dict):
            signals["env.inventory.used"] = int(inventory.get("used", 0))
            signals["env.inventory.slots"] = int(inventory.get("slots", 0))
        summary.update(
            {
                "object_count": len(objects),
                "reachable_object_count": reachable_count,
                "nearest_reachable_interactable": nearest,
                "npc_count": len(npcs),
                "inventory": inventory,
            }
        )
    payload["grounding"] = {
        "providers": {
            "capture_session": {
                "provider": "opencvbot_capture_session",
                "provider_version": "agent-runtime-1.0.0",
                "frame_sha256": frame_hash,
                "coordinate_space": "client_px",
                "captured_at_ms": captured_at_ms,
                "metadata": {"session_state": session_state.to_dict()},
            },
            "target_feed": {
                "provider": "opencvbot_target_feed",
                "provider_version": "agent-runtime-1.0.0",
                "frame_sha256": frame_hash,
                "coordinate_space": "world_tile",
                "captured_at_ms": captured_at_ms,
                "metadata": {
                    "available": bool(feed_facts.get("available")),
                    "age_s": feed_facts.get("age_s"),
                    "reason": feed_facts.get("reason"),
                    "player": feed_facts.get("player"),
                    "object_count": len(feed_facts.get("objects") or []),
                    "npc_count": len(feed_facts.get("npcs") or []),
                },
            },
        }
    }
    envelope = observation_envelope(
        observation_id=observation_id,
        sequence=1,
        source_id=source_id,
        provider_version="agent-runtime-1.0.0",
        payload=payload,
        captured_at_ms=captured_at_ms,
        evaluated_at_ms=captured_at_ms + 100,
        freshness_ttl_ms=5000,
        source_kind=source_kind,
        redacted=True,
    )
    environment = {
        "session": session_state.to_dict(),
        "frame": {
            "sha256": frame_hash,
            "width": int(frame.shape[1]) if frame is not None else None,
            "height": int(frame.shape[0]) if frame is not None else None,
        },
        "feed": feed_facts,
        "summary": summary,
    }
    return Observation(
        observation_id=observation_id,
        source=source,
        captured_at_ms=captured_at_ms,
        envelope=envelope,
        environment=environment,
        provenance=dict(provenance or {}),
    )


class LiveEnvironment:
    """Read-only live observation tool backed by capture/session + TargetFeed."""

    name = "live_read_only"

    def __init__(
        self,
        *,
        pid: int | None = None,
        title_hint: str | None = None,
        max_feed_age_s: float = 5.0,
        feed_poll_timeout_s: float = 1.5,
    ) -> None:
        self.pid = pid
        self.title_hint = title_hint
        self.max_feed_age_s = float(max_feed_age_s)
        self.feed_poll_timeout_s = float(feed_poll_timeout_s)
        self._feeds: dict[str | None, TargetFeed] = {}

    def _select_client(self):
        clients = game_session.list_game_clients()
        if self.pid is not None:
            return game_session.select_game_client(clients, pid=self.pid)
        if self.title_hint:
            return game_session.select_game_client(clients, title_hint=self.title_hint)
        return game_session.select_game_client(clients)

    def observe(
        self, *, observation_id: str | None = None, sequence: int = 1
    ) -> Observation:
        client = self._select_client()
        if client is None:
            raise RuntimeError(
                "no matching RuneLite client "
                f"(pid={self.pid!r}, title_hint={self.title_hint!r})"
            )
        key = client.character
        feed = self._feeds.get(key)
        if feed is None:
            feed = TargetFeed(max_age=self.max_feed_age_s, player_name=client.character)
            self._feeds[key] = feed
        deadline = time.monotonic() + max(0.0, self.feed_poll_timeout_s)
        snapshot = feed.read()
        while snapshot is None and time.monotonic() < deadline:
            time.sleep(0.05)
            snapshot = feed.read()
        frame = win32.capture_window(client.hwnd)
        if frame is None:
            raise RuntimeError(
                f"could not capture client {client.title!r} (pid {client.pid})"
            )
        feed_matches = bool(
            snapshot is not None
            and (
                client.character is None
                or (
                    snapshot.player is not None
                    and snapshot.player.name == client.character
                )
            )
        )
        fresh_snapshot = snapshot if feed_matches else None
        _, state = game_session.analyze_window_frame(frame, client.hwnd, fresh_snapshot)
        feed_facts = _feed_facts_from_snapshot(
            fresh_snapshot, max_age_s=self.max_feed_age_s
        )
        captured_ms = int(time.time() * 1000)
        if observation_id is None:
            observation_id = f"live_{client.pid}_{captured_ms}"
        return _build_observation(
            frame=frame,
            session_state=state,
            feed_facts=feed_facts,
            observation_id=observation_id,
            source="live_read_only",
            source_kind="live_readonly_capture",
            source_id=f"live:{client.title}",
            captured_at_ms=captured_ms,
            provenance={
                "client": client.to_dict(),
                "capture_read_only": True,
                "feed_player_filter": client.character,
                "sequence": sequence,
            },
        )

    def act(self, action: Any) -> ActionEvaluation:
        intent = AbstractAction.from_any(action)
        return ActionEvaluation(
            allowed=False,
            executed=False,
            advanced=False,
            acknowledged=False,
            reason=(
                "live environment is observation-only; live control is disabled "
                f"for action {intent.kind!r}"
            ),
            environment=self.name,
        )


def observation_from_recording(
    frame_path: Path | str,
    feed_document_path: Path | str | None = None,
    *,
    observation_id: str = "recorded_live_observation",
    captured_at_ms: int = 1_798_600_000_000,
) -> Observation:
    path = Path(frame_path)
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"could not read recorded frame {path}")
    state = game_session.detect_session_state(image)
    feed_document = None
    if feed_document_path is not None:
        feed_document = json.loads(Path(feed_document_path).read_text(encoding="utf-8"))
    feed_facts = _feed_facts_from_document(feed_document)
    return _build_observation(
        frame=image,
        session_state=state,
        feed_facts=feed_facts,
        observation_id=observation_id,
        source="recorded_live_observation",
        source_kind="recorded_real_client_frame",
        source_id=str(path.name),
        captured_at_ms=captured_at_ms,
        provenance={
            "frame_path": str(path),
            "feed_document_path": (
                str(feed_document_path) if feed_document_path is not None else None
            ),
            "read_only": True,
        },
    )


class SimulationEnvironment:
    """Authorized simulation environment driven by existing QH observation episodes.

    ``action_matchers[i]`` decides whether an abstract action is valid at state i
    and advances to state i+1. An acknowledged action never marks completion by
    itself; the caller must re-observe and independently verify the outcome.
    """

    name = "authorized_simulation"

    def __init__(
        self,
        observations: list[dict[str, Any]],
        action_matchers: list[Callable[[AbstractAction], bool]],
    ) -> None:
        if not observations:
            raise ValueError("simulation requires at least one observation")
        if len(action_matchers) != len(observations) - 1:
            raise ValueError(
                "simulation requires exactly one action matcher per transition"
            )
        self.observations = copy.deepcopy(observations)
        self.action_matchers = list(action_matchers)
        self.index = 0

    @property
    def terminal(self) -> bool:
        return self.index >= len(self.observations) - 1

    def observe(
        self, *, observation_id: str | None = None, sequence: int = 1
    ) -> Observation:
        envelope = copy.deepcopy(self.observations[self.index])
        payload = envelope.get("payload") or {}
        environment = {
            "simulation": {
                "index": self.index,
                "state_count": len(self.observations),
                "terminal": self.terminal,
                "authorized_simulation": True,
            },
            "world": payload.get("world"),
            "dialogue": payload.get("dialogue"),
            "entities": payload.get("entities"),
            "spatial": payload.get("spatial"),
            "signals": payload.get("signals"),
        }
        return Observation(
            observation_id=(
                observation_id
                if observation_id is not None
                else str(envelope["observation_id"])
            ),
            source="authorized_simulation",
            captured_at_ms=int(envelope.get("captured_at_ms", 0)),
            envelope=envelope,
            environment=environment,
            provenance={
                "source_id": envelope.get("source_id"),
                "source_kind": envelope.get("source_kind"),
                "simulation_index": self.index,
                "authorized_simulation": True,
                "sequence": sequence,
            },
        )

    def act(self, action: Any) -> ActionEvaluation:
        intent = AbstractAction.from_any(action)
        previous = self.observations[self.index]
        if self.terminal:
            return ActionEvaluation(
                allowed=False,
                executed=False,
                advanced=False,
                acknowledged=False,
                reason="simulation is at its terminal observation; verify outcome",
                environment=self.name,
                previous_observation_id=str(previous.get("observation_id")),
                next_observation_id=None,
            )
        matcher = self.action_matchers[self.index]
        if not matcher(intent):
            return ActionEvaluation(
                allowed=False,
                executed=False,
                advanced=False,
                acknowledged=False,
                reason=(
                    f"action {intent.kind!r} target={intent.target!r} rejected "
                    f"at simulation state {self.index}"
                ),
                environment=self.name,
                previous_observation_id=str(previous.get("observation_id")),
                next_observation_id=None,
            )
        self.index += 1
        next_obs = self.observations[self.index]
        return ActionEvaluation(
            allowed=True,
            executed=True,
            advanced=True,
            acknowledged=True,
            reason=(
                "authorized simulation transition applied; acknowledgement is not "
                "independent completion"
            ),
            environment=self.name,
            previous_observation_id=str(previous.get("observation_id")),
            next_observation_id=str(next_obs.get("observation_id")),
        )


def _meta_summary(meta: BlockMeta, **extra: Any) -> dict[str, Any]:
    return {
        "status": meta.status,
        "confidence": meta.confidence,
        "sources": list(meta.sources),
        "observed_at_ms": meta.observed_at_ms,
        "valid_until_ms": meta.valid_until_ms,
        "conflicts": list(meta.conflicts),
        **extra,
    }


def summarize_state(state: StateView) -> dict[str, Any]:
    return {
        "observation_id": state.observation_id,
        "now_ms": state.now_ms,
        "world": _meta_summary(
            state.world.meta,
            logged_in=state.world.logged_in,
            game_state=state.world.game_state,
        ),
        "inventory": _meta_summary(
            state.inventory.meta,
            items=dict(state.inventory.items),
            occupied_slots=state.inventory.occupied_slots,
        ),
        "entities": _meta_summary(
            state.entities.meta,
            entities=[
                {
                    "id": entity.entity_id,
                    "name": entity.name,
                    "kind": entity.kind,
                    "confidence": entity.confidence,
                }
                for entity in state.entities.entities
            ],
        ),
        "spatial": _meta_summary(
            state.spatial.meta,
            position=list(state.spatial.position) if state.spatial.position else None,
            plane=state.spatial.plane,
            region=state.spatial.region,
        ),
        "dialogue": _meta_summary(
            state.dialogue.meta,
            active=state.dialogue.active,
            speaker=state.dialogue.speaker,
            lines=list(state.dialogue.lines),
            options=list(state.dialogue.options),
            topics=list(state.dialogue.topics),
            seen_topics=list(state.dialogue.seen_topics),
            abstained=state.dialogue.abstained,
        ),
        "signals": {
            name: {
                "value": fact.value,
                "status": fact.meta.status,
                "confidence": fact.meta.confidence,
            }
            for name, fact in state.signals.items()
        },
    }


@dataclass(frozen=True)
class ReasoningOutcome:
    objective_id: str
    observation_id: str
    interpretation: InterpretationResult
    decision: Decision
    decision_dict: dict[str, Any]
    state_summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective_id": self.objective_id,
            "observation_id": self.observation_id,
            "decision": self.decision_dict,
            "state_summary": self.state_summary,
        }


@dataclass(frozen=True)
class VerificationResult:
    objective_id: str
    observation_id: str
    verified: bool
    status: str
    detail: str
    completion_result: PredicateResult

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective_id": self.objective_id,
            "observation_id": self.observation_id,
            "verified": self.verified,
            "status": self.status,
            "detail": self.detail,
            "completion_result": self.completion_result.to_dict(include_spec=True),
        }


class ObjectiveSession:
    """Objectives interpretation/progression + independent outcome verification."""

    def __init__(self, objective: ObjectiveSpec) -> None:
        self.objective = objective
        self.session = QuestSession(objective)

    def interpret(self, observation: Observation) -> ReasoningOutcome:
        interpretation = interpret_observation(
            observation.envelope,
            self.objective.dialogue_topics,
            policy=VERIFIED_POLICY,
        )
        decision = self.session.observe(
            interpretation.state, interpretation.diagnostics
        )
        return ReasoningOutcome(
            objective_id=self.objective.objective_id,
            observation_id=observation.observation_id,
            interpretation=interpretation,
            decision=decision,
            decision_dict=decision.to_dict(),
            state_summary=summarize_state(interpretation.state),
        )

    def verify(self, observation: Observation) -> VerificationResult:
        interpretation = interpret_observation(
            observation.envelope,
            self.objective.dialogue_topics,
            policy=VERIFIED_POLICY,
        )
        state = interpretation.state.with_dialogue_seen_topics(
            tuple(self.session.store.dialogue_topics)
        )
        result = evaluate_predicate(self.objective.completion, state)
        return VerificationResult(
            objective_id=self.objective.objective_id,
            observation_id=observation.observation_id,
            verified=result.satisfied,
            status=result.status,
            detail=result.detail,
            completion_result=result,
        )


class AgentToolbox:
    """Minimum viable general tool surface used by an agent loop."""

    def __init__(
        self,
        environment: LiveEnvironment | SimulationEnvironment,
        reference: ReferenceLibrary | None = None,
    ) -> None:
        self.environment = environment
        self.reference = reference if reference is not None else ReferenceLibrary()

    def observe(self) -> Observation:
        return self.environment.observe()

    def consult_reference(self, query: str, *, limit: int = 3) -> list[ReferenceHit]:
        return self.reference.search(query, limit=limit)

    def interpret_objectives(
        self, session: ObjectiveSession, observation: Observation
    ) -> ReasoningOutcome:
        return session.interpret(observation)

    def evaluate_action(self, action: Any) -> ActionEvaluation:
        return self.environment.act(action)

    def verify_outcome(
        self, session: ObjectiveSession, observation: Observation
    ) -> VerificationResult:
        return session.verify(observation)


@dataclass(frozen=True)
class CycleResult:
    objective_id: str
    environment: str
    completed: bool
    final_verification: VerificationResult
    observations: tuple[Observation, ...]
    references: tuple[ReferenceHit, ...]
    actions: tuple[AbstractAction, ...]
    action_evaluations: tuple[ActionEvaluation, ...]
    trace: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective_id": self.objective_id,
            "environment": self.environment,
            "completed": self.completed,
            "final_verification": self.final_verification.to_dict(),
            "observations": [
                observation.to_dict(include_envelope=False)
                for observation in self.observations
            ],
            "references": [hit.to_dict() for hit in self.references],
            "actions": [action.to_dict() for action in self.actions],
            "action_evaluations": [
                evaluation.to_dict() for evaluation in self.action_evaluations
            ],
            "trace": list(self.trace),
        }


def run_observe_reason_act_verify_cycle(
    toolbox: AgentToolbox,
    objective: ObjectiveSpec,
    *,
    policy: Callable[[ReasoningOutcome, Observation], Any],
    reference_query: str | None = None,
    max_steps: int = 8,
) -> CycleResult:
    """Run the complete cycle until independent verification succeeds or stalls."""
    session = ObjectiveSession(objective)
    observation = toolbox.observe()
    observations: list[Observation] = [observation]
    trace: list[dict[str, Any]] = []
    references = tuple(
        toolbox.consult_reference(reference_query or objective.title, limit=3)
    )
    trace.append(
        {
            "phase": "observe",
            "observation_id": observation.observation_id,
            "source": observation.source,
            "environment_summary": observation.environment.get("summary"),
        }
    )
    trace.append(
        {
            "phase": "reference",
            "query": reference_query or objective.title,
            "hits": [hit.to_dict() for hit in references],
        }
    )
    actions: list[AbstractAction] = []
    evaluations: list[ActionEvaluation] = []
    final_verification = session.verify(observation)
    for _step in range(max_steps):
        outcome = toolbox.interpret_objectives(session, observation)
        trace.append(
            {
                "phase": "reason",
                "observation_id": observation.observation_id,
                "status": outcome.decision_dict.get("status"),
                "active_step": outcome.decision_dict.get("active_step"),
                "completion": outcome.decision_dict.get("completion"),
                "diagnostics": [
                    diagnostic.get("code")
                    for diagnostic in outcome.decision_dict.get("diagnostics", [])
                    if isinstance(diagnostic, dict)
                ],
            }
        )
        final_verification = toolbox.verify_outcome(session, observation)
        trace.append(
            {
                "phase": "verify",
                "observation_id": observation.observation_id,
                "verified": final_verification.verified,
                "status": final_verification.status,
                "detail": final_verification.detail,
            }
        )
        if final_verification.verified and outcome.decision_dict.get("completion"):
            return CycleResult(
                objective_id=objective.objective_id,
                environment=toolbox.environment.name,
                completed=True,
                final_verification=final_verification,
                observations=tuple(observations),
                references=references,
                actions=tuple(actions),
                action_evaluations=tuple(evaluations),
                trace=tuple(trace),
            )
        action = AbstractAction.from_any(policy(outcome, observation))
        actions.append(action)
        evaluation = toolbox.evaluate_action(action)
        evaluations.append(evaluation)
        trace.append(
            {
                "phase": "act",
                "observation_id": observation.observation_id,
                "action": action.to_dict(),
                "evaluation": evaluation.to_dict(),
            }
        )
        if not evaluation.advanced:
            break
        observation = toolbox.observe()
        observations.append(observation)
        trace.append(
            {
                "phase": "observe",
                "observation_id": observation.observation_id,
                "source": observation.source,
                "environment_summary": observation.environment.get("summary"),
            }
        )
    return CycleResult(
        objective_id=objective.objective_id,
        environment=toolbox.environment.name,
        completed=False,
        final_verification=final_verification,
        observations=tuple(observations),
        references=references,
        actions=tuple(actions),
        action_evaluations=tuple(evaluations),
        trace=tuple(trace),
    )


def build_guide_simulation_environment() -> SimulationEnvironment:
    """Build the authorized simulation environment from existing TI simulation data."""
    dataset_path = (
        REPO_ROOT
        / "experiments"
        / "tutorial_island"
        / "datasets"
        / "simulation"
        / "runescape_guide_reasoning_sim_v1.json"
    )
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    episode = next(
        item for item in dataset["episodes"] if item["id"] == "guide_full_success"
    )

    def _match(
        *,
        kind: str,
        target_contains: str | None = None,
    ) -> Callable[[AbstractAction], bool]:
        def matcher(action: AbstractAction) -> bool:
            if action.kind != kind or action.live_control_allowed:
                return False
            if target_contains is not None:
                target = (action.target or "").lower()
                return target_contains.lower() in target
            return True

        return matcher

    matchers = [
        _match(kind="interact_npc", target_contains="gielinor guide"),
        _match(kind="continue_dialogue"),
        _match(kind="select_option", target_contains="brand new"),
        _match(kind="observe"),
    ]
    return SimulationEnvironment(episode["observations"], matchers)


def guide_demo_policy(
    outcome: ReasoningOutcome, observation: Observation
) -> AbstractAction:
    """Demo action policy reusing the repository's existing abstract planner."""
    del observation
    from tutorialisland.execution import plan_next_action

    return AbstractAction.from_any(plan_next_action(outcome))


def _load_demo_objective() -> ObjectiveSpec:
    return load_objective(
        REPO_ROOT
        / "experiments"
        / "tutorial_island"
        / "curriculum"
        / "runescape_guide_v1.json"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--simulation",
        action="store_true",
        help="Run the complete observe-reason-act-verify cycle in authorized simulation",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Read live environment state through capture + TargetFeed",
    )
    parser.add_argument("--title", default="SuperHehe", help="Live client title hint")
    parser.add_argument("--pid", type=int, default=None, help="Live client PID")
    parser.add_argument("--output", default=None, help="Write JSON result to path")
    args = parser.parse_args(argv)
    if not args.simulation and not args.live:
        args.simulation = True
    output: dict[str, Any] = {"tool": "agent_runtime", "version": "1.0.0"}
    if args.simulation:
        objective = _load_demo_objective()
        environment = build_guide_simulation_environment()
        toolbox = AgentToolbox(environment, ReferenceLibrary())
        cycle = run_observe_reason_act_verify_cycle(
            toolbox,
            objective,
            policy=guide_demo_policy,
            reference_query="Gielinor Guide settings experience welcome",
        )
        output["simulation_cycle"] = cycle.to_dict()
    if args.live:
        try:
            live = LiveEnvironment(pid=args.pid, title_hint=args.title)
            observation = live.observe(observation_id="live_validation")
            output["live_observation"] = {
                "ok": True,
                "observation": observation.to_dict(include_envelope=False),
                "envelope_payload_keys": sorted(observation.payload.keys()),
            }
        except Exception as exc:  # noqa: BLE001 - CLI must report unavailable live env
            output["live_observation"] = {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
    text = json.dumps(output, indent=2, ensure_ascii=False)
    if args.output:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n", encoding="utf-8", newline="\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
