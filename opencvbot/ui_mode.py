"""Interface mode selection (Modern V2 default, Legacy V1 compatibility)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from opencvbot.storage import load_gui_settings, save_gui_settings

UI_MODE_MODERN = "modern"
UI_MODE_LEGACY = "legacy"
UI_MODES = (UI_MODE_MODERN, UI_MODE_LEGACY)
UI_MODE_DEFAULT = UI_MODE_MODERN
UI_MODE_LABELS = {
    UI_MODE_MODERN: "Modern V2",
    UI_MODE_LEGACY: "Legacy V1",
}
_LABEL_TO_MODE = {label.lower(): mode for mode, label in UI_MODE_LABELS.items()}
_ALIASES = {
    "modern": UI_MODE_MODERN,
    "v2": UI_MODE_MODERN,
    "2": UI_MODE_MODERN,
    "modern v2": UI_MODE_MODERN,
    "modern_v2": UI_MODE_MODERN,
    "legacy": UI_MODE_LEGACY,
    "v1": UI_MODE_LEGACY,
    "1": UI_MODE_LEGACY,
    "legacy v1": UI_MODE_LEGACY,
    "legacy_v1": UI_MODE_LEGACY,
}


def normalize_ui_mode(value: Any) -> str | None:
    """Return canonical mode name or None when unrecognised."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if text in _ALIASES:
        return _ALIASES[text]
    return _LABEL_TO_MODE.get(text)


def mode_label(mode: str) -> str:
    return UI_MODE_LABELS.get(normalize_ui_mode(mode) or UI_MODE_DEFAULT, "Modern V2")


def load_ui_mode(settings: Mapping[str, Any] | None = None) -> str:
    """Selected interface mode from existing gui_settings.json; default modern."""
    data = dict(settings) if isinstance(settings, Mapping) else load_gui_settings()
    return normalize_ui_mode(data.get("interface")) or UI_MODE_DEFAULT


def save_ui_mode(mode: str) -> str:
    """Persist interface preference in gui_settings.json, preserving other keys."""
    normalized = normalize_ui_mode(mode) or UI_MODE_DEFAULT
    settings = load_gui_settings()
    settings["interface"] = normalized
    save_gui_settings(settings)
    return normalized


def parse_interface_arg(argv: list[str] | tuple[str, ...]) -> str | None:
    """Parse optional ``--interface modern|legacy`` (temporary CLI override)."""
    args = list(argv)
    raw: str | None = None
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--interface":
            if index + 1 >= len(args) or args[index + 1].startswith("-"):
                raise SystemExit("--interface requires modern or legacy")
            raw = args[index + 1]
            index += 2
            continue
        if arg.startswith("--interface="):
            raw = arg.split("=", 1)[1]
            index += 1
            continue
        index += 1
    if raw is None:
        return None
    normalized = normalize_ui_mode(raw)
    if normalized is None:
        raise SystemExit(
            f"unknown interface {raw!r}; choose modern (V2) or legacy (V1)"
        )
    return normalized


__all__ = [
    "UI_MODES",
    "UI_MODE_DEFAULT",
    "UI_MODE_LABELS",
    "UI_MODE_LEGACY",
    "UI_MODE_MODERN",
    "load_ui_mode",
    "mode_label",
    "normalize_ui_mode",
    "parse_interface_arg",
    "save_ui_mode",
]
