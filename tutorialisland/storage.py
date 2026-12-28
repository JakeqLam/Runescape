"""Settings, recordings and benchmark persistence for Tutorial Island."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .paths import data_dir, workspace_dir


def _atomic_write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)
    return path


def settings_path() -> Path:
    return data_dir() / "settings.json"


def load_settings() -> dict[str, Any]:
    path = settings_path()
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def save_settings(settings: dict[str, Any]) -> Path:
    return _atomic_write(
        settings_path(), json.dumps(settings, indent=2, ensure_ascii=False) + "\n"
    )


def recordings_dir() -> Path:
    return workspace_dir("recordings")


def benchmark_dir() -> Path:
    return workspace_dir("benchmark")


def annotations_dir() -> Path:
    return workspace_dir("annotations")
