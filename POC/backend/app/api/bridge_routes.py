"""Local read-only API routes for the RuneLite plugin bridge."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..runelite_bridge import BridgeError, summarize_snapshot
from ..services import AppServices, get_services

router = APIRouter()

Services = Annotated[AppServices, Depends(get_services)]


@router.get("/api/bridge/health")
def bridge_health(services: Services):
    client = services.bridge_client
    target = {"host": client.host, "port": client.port}
    try:
        health = client.health()
    except BridgeError as exc:
        return {"reachable": False, "bridge": target, "health": None, "error": str(exc)}
    return {"reachable": True, "bridge": target, "health": health, "error": None}


@router.get("/api/bridge/state")
def bridge_state(services: Services):
    result = services.bridge.poll()
    payload = {
        "reachable": result.error is None,
        "fresh": result.fresh,
        "age_ms": result.age_ms,
        "source": result.source,
        "error": result.error,
        "snapshot": result.snapshot,
    }
    if result.snapshot is not None:
        payload["summary"] = summarize_snapshot(result.snapshot)
    return payload


@router.get("/api/bridge/events")
def bridge_events(services: Services, since: int = Query(default=0, ge=0)):
    client = services.bridge_client
    try:
        payload = client.events(since=since)
    except BridgeError as exc:
        return {"reachable": False, "events": [], "error": str(exc)}
    return {"reachable": True, "error": None, **payload}
