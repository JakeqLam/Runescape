"""Application paths and independent persistent data location."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Tutorial Island Agent Lab"
APP_VERSION = "1.0.0"
DATA_ENV = "TUTORIAL_ISLAND_DATA"


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def repository_root() -> Path:
    if _frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[1]


def bundled_data_root() -> Path:
    root = repository_root() / "experiments" / "tutorial_island"
    if root.is_dir():
        return root
    fallback = Path(__file__).resolve().parents[1] / "experiments" / "tutorial_island"
    return fallback


def data_dir() -> Path:
    """Writable independent user data directory (never inside the exe bundle)."""
    env = os.environ.get(DATA_ENV)
    if env:
        base = Path(env).expanduser()
    elif _frozen():
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        base = Path(local) / "Tutorial Island Agent Lab" / "data"
    else:
        base = Path(__file__).resolve().parents[1] / "tutorial_island_data"
    base.mkdir(parents=True, exist_ok=True)
    return base


def workspace_dir(kind: str) -> Path:
    path = data_dir() / kind
    path.mkdir(parents=True, exist_ok=True)
    return path
