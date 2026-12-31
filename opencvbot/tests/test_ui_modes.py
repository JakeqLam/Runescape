"""Tests for UX-003 legacy/modern interface mode compatibility."""

from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

tk = pytest.importorskip("tkinter")

from opencvbot import gui as gui_module
from opencvbot.gui import BotApp, create_interface_app
from opencvbot.gui_legacy import LegacyBotApp
from opencvbot.gui_runtime import RuntimeControllerMixin
from opencvbot.ui_mode import (
    UI_MODE_DEFAULT,
    UI_MODE_LABELS,
    UI_MODE_LEGACY,
    UI_MODE_MODERN,
    load_ui_mode,
    normalize_ui_mode,
    parse_interface_arg,
    save_ui_mode,
)


def _make_root():
    last_error: Exception | None = None
    for _attempt in range(5):
        try:
            root = tk.Tk()
            root.withdraw()
            return root
        except tk.TclError as exc:  # pragma: no cover - headless CI
            last_error = exc
            if "display" in str(exc).lower() or "init.tcl" in str(exc).lower():
                time.sleep(0.05)
                continue
            break
    pytest.skip(f"no display available: {last_error}")


def _close_app(root, app) -> None:
    telemetry = getattr(app, "telemetry", None)
    if telemetry is not None:
        telemetry.close(final_state="closed")
    try:
        root.destroy()
    except tk.TclError:
        pass


def test_ui_mode_preference_defaults_to_modern_and_persists(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    assert load_ui_mode() == UI_MODE_MODERN
    assert UI_MODE_DEFAULT == UI_MODE_MODERN
    assert normalize_ui_mode("v1") == UI_MODE_LEGACY
    assert normalize_ui_mode("Legacy V1") == UI_MODE_LEGACY
    assert normalize_ui_mode("v2") == UI_MODE_MODERN
    assert normalize_ui_mode("garbage") is None

    settings_path = tmp_path / "gui_settings.json"
    settings_path.write_text(
        json.dumps(
            {
                "version": 1,
                "interface": "legacy",
                "run": {"mode": "background"},
                "options": {"combat": {"monster": "cow"}},
                "client": {"pid": 123, "title": "RuneLite - Alice"},
            }
        ),
        encoding="utf-8",
    )
    assert load_ui_mode() == UI_MODE_LEGACY
    save_ui_mode("modern")
    saved = json.loads(settings_path.read_text(encoding="utf-8"))
    assert saved["interface"] == "modern"
    assert saved["run"] == {"mode": "background"}
    assert saved["options"] == {"combat": {"monster": "cow"}}
    assert saved["client"]["pid"] == 123
    assert load_ui_mode() == UI_MODE_MODERN


def test_cli_interface_override_and_preview_resolution() -> None:
    assert parse_interface_arg(["gui"]) is None
    assert parse_interface_arg(["gui", "--interface", "legacy"]) == UI_MODE_LEGACY
    assert parse_interface_arg(["gui", "--interface=modern"]) == UI_MODE_MODERN
    assert parse_interface_arg(["gui", "--interface", "v1"]) == UI_MODE_LEGACY
    with pytest.raises(SystemExit):
        parse_interface_arg(["gui", "--interface"])
    with pytest.raises(SystemExit):
        parse_interface_arg(["gui", "--interface", "nope"])

    assert gui_module._resolve_launch_mode([], persisted_mode="legacy") == (
        UI_MODE_LEGACY,
        None,
    )
    assert gui_module._resolve_launch_mode(
        ["--interface", "modern"], persisted_mode="legacy"
    ) == (UI_MODE_MODERN, None)
    with pytest.raises(SystemExit):
        gui_module._resolve_launch_mode(
            ["--interface", "legacy", "--preview", "combat-running"]
        )
    assert gui_module._resolve_launch_mode(["--preview", "combat-running"]) == (
        UI_MODE_MODERN,
        "combat-running",
    )
    with pytest.raises(SystemExit):
        gui_module._resolve_launch_mode(["--preview", "unknown"])


def test_shared_runtime_and_legacy_feature_freeze(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    root = _make_root()
    app = None
    try:
        app = create_interface_app(root, UI_MODE_LEGACY)
        assert isinstance(app, LegacyBotApp)
        assert isinstance(app, RuntimeControllerMixin)
        assert app._ui_mode == UI_MODE_LEGACY
        assert app._interface_var.get() == UI_MODE_LABELS[UI_MODE_LEGACY]
        # Shared controller/session implementation, not a separate backend.
        for name in (
            "_on_start",
            "_on_stop",
            "_on_login",
            "_on_login_done",
            "_worker_main",
            "_on_worker_done",
            "_on_bot_progress",
            "_save_settings",
            "_refresh_clients",
            "_refresh_timer",
            "_status_loop",
            "_poll_queue",
            "_on_close",
        ):
            assert getattr(BotApp, name) is getattr(RuntimeControllerMixin, name)
            assert getattr(LegacyBotApp, name) is getattr(RuntimeControllerMixin, name)
        # Original legacy layout is restored.
        assert app.main_frame.winfo_manager() == "pack"
        assert app.spec is None
        assert len(app._interface_combos) == 1
        assert not hasattr(app, "log_store")
        assert not hasattr(app, "options_section")
        assert not hasattr(app, "log_tree")
        assert not hasattr(app, "review_card")
        assert not hasattr(app, "flow_badge_label")
        app._select_bot(app.specs[0])
        assert app.bot_tabs.index("end") == 2
        assert app.log_text.winfo_exists()
        assert app.timer_label.winfo_exists()
        assert len(app._interface_combos) == 2
        assert {"monster", "pickup_loot", "kill_radius"} <= set(app.option_vars)
        assert not hasattr(app, "flow_badge_label")
        assert not hasattr(app, "skill_name_label")
        # OBS-001 skill telemetry presentation belongs to Modern V2 only.
        assert not hasattr(app, "_feed_skill_observations")
        assert not hasattr(app, "_skill_baseline_xp")
        assert not hasattr(LegacyBotApp, "_feed_skill_observations")
        assert hasattr(BotApp, "_feed_skill_observations")
        app._back_to_main()
        assert app.main_frame.winfo_manager() == "pack"
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()


def _write_shared_settings(tmp_path: Path) -> None:
    (tmp_path / "gui_settings.json").write_text(
        json.dumps(
            {
                "version": 1,
                "interface": "legacy",
                "run": {
                    "mode": "background",
                    "break_after": "40-80",
                    "break_for": "5-15",
                    "idle_after": "6",
                    "idle_for": "20",
                    "camera_rotation": False,
                },
                "options": {
                    "combat": {
                        "monster": "cow",
                        "pickup_loot": False,
                        "loot_items": "Coins, Bones",
                        "wait_for_loot": True,
                        "loot_wait_seconds": "8",
                        "bank_after_kills": "12",
                        "kill_radius": "5",
                        "rotate_camera_start": False,
                    }
                },
                "client": {"pid": 1001, "title": "RuneLite - Alice"},
            }
        ),
        encoding="utf-8",
    )


def test_legacy_interface_loads_existing_settings(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    _write_shared_settings(tmp_path)
    root = _make_root()
    app = None
    try:
        app = create_interface_app(root, load_ui_mode())
        assert isinstance(app, LegacyBotApp)
        app._select_bot(app.specs[0])
        assert app.mode_var.get() == "background"
        assert app.break_after_min_var.get() == "40"
        assert app.break_after_max_var.get() == "80"
        assert app.break_for_min_var.get() == "5"
        assert app.break_for_max_var.get() == "15"
        assert app.idle_after_var.get() == "6"
        assert app.idle_for_var.get() == "20"
        assert bool(app.camera_rotation_var.get()) is False
        assert app.option_vars["monster"].get() == "cow"
        assert bool(app.option_vars["pickup_loot"].get()) is False
        assert app.option_vars["loot_items"].get() == "Coins, Bones"
        assert app.option_vars["kill_radius"].get() == "5"
        assert app._parse_shared() == ((40.0, 80.0), (5.0, 15.0), 6.0, 20.0)
        app._save_settings()
        saved = json.loads((tmp_path / "gui_settings.json").read_text(encoding="utf-8"))
        assert saved["interface"] == "legacy"
        assert saved["client"]["pid"] == 1001
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()


def test_modern_interface_reuses_existing_legacy_settings(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    _write_shared_settings(tmp_path)
    root = _make_root()
    modern = None
    try:
        modern = create_interface_app(root, UI_MODE_MODERN)
        assert isinstance(modern, BotApp)
        modern._select_bot(modern.specs[0])
        assert modern.mode_var.get() == "background"
        assert modern.break_after_min_var.get() == "40"
        assert modern.break_after_max_var.get() == "80"
        assert modern.break_for_min_var.get() == "5"
        assert modern.break_for_max_var.get() == "15"
        assert modern.idle_after_var.get() == "6"
        assert modern.idle_for_var.get() == "20"
        assert bool(modern.camera_rotation_var.get()) is False
        assert modern.option_vars["monster"].get() == "cow"
        assert bool(modern.option_vars["pickup_loot"].get()) is False
        assert modern.option_vars["loot_items"].get() == "Coins, Bones"
        assert modern.option_vars["kill_radius"].get() == "5"
        modern._save_settings()
        saved = json.loads((tmp_path / "gui_settings.json").read_text(encoding="utf-8"))
        assert saved["interface"] == "legacy"
    finally:
        if modern is not None:
            _close_app(root, modern)
        else:
            root.destroy()


def test_interface_switch_both_directions_updates_persistence_and_closes_old_controller(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    settings_path = tmp_path / "gui_settings.json"
    root = _make_root()
    app = create_interface_app(root, UI_MODE_MODERN)
    assert isinstance(app, BotApp)
    old_telemetry = app.telemetry
    assert old_telemetry is not None
    # Modern -> Legacy
    app._interface_var.set(UI_MODE_LABELS[UI_MODE_LEGACY])
    app._on_interface_selected()
    assert app.restart_interface == UI_MODE_LEGACY
    assert load_ui_mode() == UI_MODE_LEGACY
    saved = json.loads(settings_path.read_text(encoding="utf-8"))
    assert saved["interface"] == "legacy"
    # Old telemetry heartbeat/controller is closed; root destroyed.
    old_thread = getattr(old_telemetry, "_heartbeat_thread", None)
    assert old_thread is None or not old_thread.is_alive()
    assert old_telemetry.current_status()["heartbeat_active"] is False
    with pytest.raises(tk.TclError):
        root.winfo_exists()

    # Legacy -> Modern
    root2 = _make_root()
    legacy = create_interface_app(root2, load_ui_mode())
    assert isinstance(legacy, LegacyBotApp)
    legacy_telemetry = legacy.telemetry
    assert legacy_telemetry is not None
    legacy._interface_var.set(UI_MODE_LABELS[UI_MODE_MODERN])
    legacy._on_interface_selected()
    assert legacy.restart_interface == UI_MODE_MODERN
    assert load_ui_mode() == UI_MODE_MODERN
    saved = json.loads(settings_path.read_text(encoding="utf-8"))
    assert saved["interface"] == "modern"
    legacy_thread = getattr(legacy_telemetry, "_heartbeat_thread", None)
    assert legacy_thread is None or not legacy_thread.is_alive()
    with pytest.raises(tk.TclError):
        root2.winfo_exists()

    # New process-equivalent app follows persisted preference and has one telemetry.
    root3 = _make_root()
    modern = create_interface_app(root3, load_ui_mode())
    assert isinstance(modern, BotApp)
    assert modern._ui_mode == UI_MODE_MODERN
    assert modern.telemetry is not None
    assert modern.telemetry is not old_telemetry
    _close_app(root3, modern)


@pytest.mark.parametrize("mode", [UI_MODE_MODERN, UI_MODE_LEGACY])
def test_interface_switch_blocked_during_active_session(
    tmp_path, monkeypatch, mode
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    messages: list[str] = []
    monkeypatch.setattr(
        "opencvbot.gui_runtime.messagebox.showinfo",
        lambda _title, message, **_kw: messages.append(str(message)),
    )

    class RunningWorker:
        def is_alive(self) -> bool:
            return True

    root = _make_root()
    app = create_interface_app(root, mode)
    original_worker = app.worker
    app.worker = RunningWorker()
    try:
        target = UI_MODE_LEGACY if mode == UI_MODE_MODERN else UI_MODE_MODERN
        app._interface_var.set(UI_MODE_LABELS[target])
        app._on_interface_selected()
        assert app.restart_interface is None
        assert app._interface_var.get() == UI_MODE_LABELS[mode]
        assert messages and "Stop the session" in messages[-1]
        assert app.worker is not None and app.worker.is_alive()
        assert root.winfo_exists()
        assert not (tmp_path / "gui_settings.json").exists() or (load_ui_mode() == mode)
        app.worker = original_worker
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()


def test_modern_preview_fixtures_remain_modern_and_lock_interface_switch(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    messages: list[str] = []
    monkeypatch.setattr(
        "opencvbot.gui_runtime.messagebox.showinfo",
        lambda _title, message, **_kw: messages.append(str(message)),
    )
    root = _make_root()
    app = None
    try:
        app = create_interface_app(
            root, UI_MODE_MODERN, preview_scenario="combat-running"
        )
        assert isinstance(app, BotApp)
        assert app._preview_fixture is not None
        assert app.current_view is not None and app.current_view.preview is True
        assert app.current_view.health == "healthy"
        assert len(app._interface_combos) == 1
        assert str(app._interface_combos[0].cget("state")) == "disabled"
        app._interface_var.set(UI_MODE_LABELS[UI_MODE_LEGACY])
        app._on_interface_selected()
        assert app.restart_interface is None
        assert app._interface_var.get() == UI_MODE_LABELS[UI_MODE_MODERN]
        assert messages and "preview" in messages[-1].lower()
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()


def test_main_loop_creates_one_interface_at_a_time_across_restart(monkeypatch) -> None:
    created: list[tuple[str, str | None]] = []

    class FakeRoot:
        def __init__(self) -> None:
            self.destroyed = False

        def mainloop(self) -> None:
            return

        def destroy(self) -> None:
            self.destroyed = True

    class FakeApp:
        def __init__(self, root, mode, preview) -> None:
            self.root = root
            self.mode = mode
            self.preview = preview
            self.restart_interface: str | None = None
            self.closed = False
            self.launch = None

        def set_runelite_launch(self, launch) -> None:
            self.launch = launch

        def _on_close(self) -> None:
            self.closed = True
            self.root.destroy()

    roots: list[FakeRoot] = []

    def fake_root() -> FakeRoot:
        root = FakeRoot()
        roots.append(root)
        return root

    def fake_create(root, mode, *, preview_scenario=None):
        created.append((mode, preview_scenario))
        app = FakeApp(root, mode, preview_scenario)
        if len(created) == 1:
            app.restart_interface = UI_MODE_LEGACY
        return app

    monkeypatch.setattr(gui_module, "tk", SimpleNamespace(Tk=fake_root))
    monkeypatch.setattr(gui_module, "create_interface_app", fake_create)
    monkeypatch.setattr(
        gui_module.sys, "argv", ["opencvbot.gui", "--preview", "combat-running"]
    )
    monkeypatch.setattr(gui_module.win32, "enable_dpi_awareness", lambda: None)
    gui_module.main()
    assert created == [
        (UI_MODE_MODERN, "combat-running"),
        (UI_MODE_LEGACY, None),
    ]
    assert len(roots) == 2
    assert roots[0] is not roots[1]
