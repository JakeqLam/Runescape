"""Persistent GUI settings: storage round-trip and reload into a fresh panel."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from opencvbot.storage import (
    gui_settings_path,
    load_gui_settings,
    save_gui_settings,
)

tk = pytest.importorskip("tkinter")


def test_gui_settings_storage_round_trip(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    assert load_gui_settings() == {}
    assert gui_settings_path() == tmp_path / "gui_settings.json"
    payload = {
        "version": 1,
        "run": {"break_after": "70", "break_for": "15", "mode": "background"},
        "options": {"combat": {"monster": "goblin"}},
    }
    path = save_gui_settings(payload)
    assert path == tmp_path / "gui_settings.json"
    assert load_gui_settings() == payload
    # Corrupt file -> empty settings instead of crashing the panel.
    path.write_text("{broken", encoding="utf-8")
    assert load_gui_settings() == {}


def test_break_and_bot_settings_reload_for_next_session(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - headless CI
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root)
        app._select_bot(app.specs[0])
        assert not hasattr(app, "duration_var")
        assert not hasattr(app, "actions_var")
        assert not hasattr(app, "probes_var")
        app.mode_var.set("background")
        app.break_after_min_var.set("40")
        app.break_after_max_var.set("80")
        app.break_for_min_var.set("5")
        app.break_for_max_var.set("15")
        app.idle_after_var.set("6")
        app.idle_for_var.set("20")
        app.camera_rotation_var.set(False)
        app.option_vars["monster"].set("any attackable monster")
        app.option_vars["pickup_loot"].set(False)
        app.option_vars["loot_items"].set("Coins, Bones")
        app.option_vars["wait_for_loot"].set(True)
        app.option_vars["loot_wait_seconds"].set("8")
        app.option_vars["bank_after_kills"].set("12")
        app.option_vars["kill_radius"].set("5")
        app._save_settings()
        app._back_to_main()
        settings_file = tmp_path / "gui_settings.json"
        assert settings_file.is_file()
        saved = json.loads(settings_file.read_text(encoding="utf-8"))
        assert saved["run"] == {
            "mode": "background",
            "break_after": "40-80",
            "break_for": "5-15",
            "idle_after": "6",
            "idle_for": "20",
            "camera_rotation": False,
            "world_hop_after_break": False,
            "world_hop_timer": "0",
        }
    finally:
        root.destroy()

    try:
        root2 = tk.Tk()
    except tk.TclError:  # pragma: no cover
        pytest.skip("no display available")
    root2.withdraw()
    try:
        from opencvbot import gui as gui_module
        from opencvbot.gui import BotApp

        errors: list[str] = []
        monkeypatch.setattr(
            gui_module.messagebox,
            "showerror",
            lambda _title, message: errors.append(str(message)),
        )
        app2 = BotApp(root2)
        app2._select_bot(app2.specs[0])
        assert app2.mode_var.get() == "background"
        assert app2.break_after_min_var.get() == "40"
        assert app2.break_after_max_var.get() == "80"
        assert app2.break_for_min_var.get() == "5"
        assert app2.break_for_max_var.get() == "15"
        assert app2.idle_after_var.get() == "6"
        assert app2.idle_for_var.get() == "20"
        assert bool(app2.camera_rotation_var.get()) is False
        shared = app2._parse_shared()
        assert shared == ((40.0, 80.0), (5.0, 15.0), 6.0, 20.0)
        # Range validation: min > max, min 0 with max > 0, and break-after
        # range without a break-duration range are rejected.
        app2.break_after_min_var.set("70")
        app2.break_after_max_var.set("40")
        assert app2._parse_shared() is None
        app2.break_after_min_var.set("0")
        app2.break_after_max_var.set("60")
        assert app2._parse_shared() is None
        app2.break_after_min_var.set("0")
        app2.break_after_max_var.set("0")
        app2.break_for_min_var.set("5")
        app2.break_for_max_var.set("15")
        assert app2._parse_shared() == ((0.0, 0.0), (5.0, 15.0), 6.0, 20.0)
        app2.break_after_min_var.set("30")
        app2.break_after_max_var.set("60")
        app2.break_for_min_var.set("0")
        app2.break_for_max_var.set("0")
        assert app2._parse_shared() is None
        assert len(errors) == 3
        idle_policy = app2._policy_for_idle(6.0, 20.0)
        assert idle_policy.break_after == (270.0, 450.0)
        assert idle_policy.break_length == (15.0, 25.0)
        off_policy = app2._policy_for_idle(0.0, 0.0)
        assert off_policy.break_after == (0.0, 0.0)
        assert off_policy.break_length == (0.0, 0.0)
        assert app2.option_vars["monster"].get() == "any attackable monster"
        assert bool(app2.option_vars["pickup_loot"].get()) is False
        assert app2.option_vars["loot_items"].get() == "Coins, Bones"
        assert bool(app2.option_vars["wait_for_loot"].get()) is True
        assert app2.option_vars["loot_wait_seconds"].get() == "8"
        assert "bank_macro" not in app2.option_vars
        assert app2.option_vars["bank_after_kills"].get() == "12"
        assert app2.option_vars["kill_radius"].get() == "5"
    finally:
        root2.destroy()


def test_frozen_user_data_uses_localappdata_and_migrates_legacy(
    tmp_path: Path, monkeypatch
) -> None:
    from opencvbot import storage

    monkeypatch.delenv("OPENCVBOT_DATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    exe = tmp_path / "dist" / "OSRS OpenCV Bot.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    legacy = exe.parent / "opencvbot_data"
    legacy.mkdir()
    (legacy / "gui_settings.json").write_text(
        '{"version": 1, "run": {"break_after": "120", "break_for": "90"}}',
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "executable", str(exe))
    data_dir = storage.user_data_dir()
    assert data_dir == tmp_path / "local" / "OSRS OpenCV Bot" / "opencvbot_data"
    assert (data_dir / "gui_settings.json").is_file()
    assert storage.load_gui_settings()["run"]["break_after"] == "120"
    assert storage.load_gui_settings()["run"]["break_for"] == "90"
    # A newer stable setting is not overwritten by the legacy folder.
    (data_dir / "gui_settings.json").write_text(
        '{"version": 1, "run": {"break_after": "200", "break_for": "30"}}',
        encoding="utf-8",
    )
    assert storage.load_gui_settings()["run"]["break_after"] == "200"
