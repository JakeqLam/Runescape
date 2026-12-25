r"""Writable user data folder and recorded macro/route storage.

Recorded routes and bank macros must survive running from the one-file exe
(where bundled assets live in a temporary read-only extraction folder), so
they are stored in a per-user data directory:

* ``%OPENCVBOT_DATA%`` if set,
* otherwise ``%LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data`` when frozen
  (stable across exe rebuilds; legacy ``<exe folder>/opencvbot_data`` files are
  migrated automatically on first use),
* otherwise ``<repository root>/opencvbot_data`` when running from source.

``macros.json`` holds a dict of named macros:

.. code-block:: json

    {
      "Lumbridge to Draynor": {
        "kind": "route",
        "duration": 48.2,
        "events": [
          {"dt": 0.0, "kind": "minimap", "u": -0.55, "v": 0.32},
          {"dt": 2.9, "kind": "minimap", "u": 0.4, "v": -0.2},
          {"dt": 4.1, "kind": "screen", "u": 0.432, "v": 0.71}
        ]
      }
    }

``kind`` is ``"route"`` for city-travel routes, ``"bank"`` for bank macros
(walk to bank, open bank, deposit, walk back, ...) or anything else.  Minimap
events store ``u, v`` as offsets from the minimap centre in units of the
minimap radius; screen events store fractions of the client width/height.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

MACRO_KINDS = ("route", "bank", "macro")


def frozen_user_data_dir() -> Path:
    """Stable per-user data folder for the one-file exe (survives rebuilds)."""
    local = os.environ.get("LOCALAPPDATA")
    root = Path(local) if local else Path.home() / "AppData" / "Local"
    return root / "OSRS OpenCV Bot" / "opencvbot_data"


def _migrate_legacy_dir(source: Path, target: Path) -> None:
    """Copy missing/older-saved user files from the old exe-adjacent folder."""
    if not source.is_dir():
        return
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    try:
        entries = list(source.iterdir())
    except OSError:
        return
    for item in entries:
        try:
            if not item.is_file():
                continue
            dest = target / item.name
            if not dest.exists() or item.stat().st_mtime > dest.stat().st_mtime:
                shutil.copy2(item, dest)
        except OSError:
            continue


def user_data_dir() -> Path:
    """Directory for writable user data (created on demand)."""
    env = os.environ.get("OPENCVBOT_DATA")
    if env:
        base = Path(env).expanduser()
    elif getattr(sys, "frozen", False):
        base = frozen_user_data_dir()
        # Older builds stored settings/macros next to the exe (inside dist/,
        # which was wiped on rebuild).  Copy them once to the stable folder.
        _migrate_legacy_dir(
            Path(sys.executable).resolve().parent / "opencvbot_data", base
        )
    else:
        base = Path(__file__).resolve().parent.parent / "opencvbot_data"
    base.mkdir(parents=True, exist_ok=True)
    return base


def macros_path() -> Path:
    return user_data_dir() / "macros.json"


def load_macros() -> dict[str, dict[str, Any]]:
    path = macros_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    macros: dict[str, dict[str, Any]] = {}
    for name, entry in data.items():
        if isinstance(name, str) and isinstance(entry, dict):
            events = entry.get("events", [])
            if isinstance(events, list):
                macros[name] = {
                    "kind": str(entry.get("kind", "macro")),
                    "duration": float(entry.get("duration", 0.0) or 0.0),
                    "events": [e for e in events if isinstance(e, dict)],
                }
    return macros


def save_macros(macros: dict[str, dict[str, Any]]) -> Path:
    path = macros_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(macros, indent=2), encoding="utf-8")
    tmp.replace(path)
    return path


def save_macro(
    name: str,
    kind: str,
    events: list[dict[str, Any]],
    *,
    duration: float = 0.0,
    description: str = "",
) -> Path:
    name = name.strip()
    if not name:
        raise ValueError("macro name must not be empty")
    macros = load_macros()
    macros[name] = {
        "kind": kind,
        "duration": round(float(duration), 2),
        "events": list(events),
        "description": description,
    }
    return save_macros(macros)


def get_macro(name: str) -> dict[str, Any] | None:
    return load_macros().get(name)


def list_macros(kind: str | None = None) -> list[str]:
    """Sorted macro names, optionally filtered by kind ("route", "bank", ...)."""
    macros = load_macros()
    return sorted(
        name
        for name, entry in macros.items()
        if kind is None or entry.get("kind") == kind
    )


def delete_macro(name: str) -> bool:
    macros = load_macros()
    if name not in macros:
        return False
    del macros[name]
    save_macros(macros)
    return True


def gui_settings_path() -> Path:
    """Path of the persistent control-panel settings file."""
    return user_data_dir() / "gui_settings.json"


def load_gui_settings() -> dict[str, Any]:
    """Load saved control-panel settings (empty dict when missing/invalid)."""
    path = gui_settings_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_gui_settings(settings: dict[str, Any]) -> Path:
    """Atomically persist control-panel settings (break times, options...)."""
    path = gui_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    tmp.replace(path)
    return path
