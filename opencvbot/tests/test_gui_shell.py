"""Rune slate shell, client dialog and Legacy V1 retirement tests."""

from __future__ import annotations

import importlib.util
import json

import pytest

tk = pytest.importorskip("tkinter")


def _make_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - headless CI
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    return root


def _close_app(root, app) -> None:
    telemetry = getattr(app, "telemetry", None)
    if telemetry is not None:
        telemetry.close(final_state="closed")
    try:
        root.destroy()
    except tk.TclError:
        pass


def test_legacy_v1_code_is_retired_and_old_settings_migrate(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    assert importlib.util.find_spec("opencvbot.gui_legacy") is None
    assert importlib.util.find_spec("opencvbot.ui_mode") is None

    (tmp_path / "gui_settings.json").write_text(
        json.dumps(
            {
                "version": 1,
                "interface": "legacy",
                "run": {"mode": "background", "break_after": "40-80"},
                "options": {"combat": {"monster": "cow", "kill_radius": "5"}},
                "client": {"pid": 1001, "title": "RuneLite - Alice"},
                "other_preference": {"keep": True},
            }
        ),
        encoding="utf-8",
    )
    root = _make_root()
    app = None
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root)
        assert not hasattr(app, "_interface_var")
        assert not hasattr(app, "restart_interface")
        app._select_bot(app.specs[0])
        assert app.mode_var.get() == "background"
        assert app.option_vars["monster"].get() == "cow"
        assert app.option_vars["kill_radius"].get() == "5"
        app._save_settings()
        saved = json.loads((tmp_path / "gui_settings.json").read_text(encoding="utf-8"))
        assert "interface" not in saved
        assert saved["run"]["mode"] == "background"
        assert saved["run"]["break_after"] == "40-80"
        assert saved["options"]["combat"]["monster"] == "cow"
        assert saved["client"]["pid"] == 1001
        assert saved["other_preference"] == {"keep": True}
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()


def test_retired_interface_cli_flag_and_preview_parser() -> None:
    from opencvbot import gui as gui_module

    assert gui_module._preview_from_args([]) is None
    assert (
        gui_module._preview_from_args(["--preview", "combat-running"])
        == "combat-running"
    )
    assert gui_module._preview_from_args(["--preview"]) == "combat-running"
    with pytest.raises(SystemExit, match="unknown --preview"):
        gui_module._preview_from_args(["--preview", "unknown"])
    gui_module._check_retired_args([])
    with pytest.raises(SystemExit, match="--interface was retired"):
        gui_module._check_retired_args(["--interface", "legacy"])
    with pytest.raises(SystemExit, match="--interface was retired"):
        gui_module._check_retired_args(["--interface=modern"])


def test_activity_rail_is_production_left_rail_and_switches_activities(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    from opencvbot.dashboard import THEME

    root = _make_root()
    app = None
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root)
        assert app.activity_rail.winfo_exists()
        assert app.workspace_shell.pack_slaves()[0] is app.activity_rail
        assert app.activity_rail.pack_info()["side"] == "left"
        assert set(app.activity_rail_buttons) == {spec.id for spec in app.specs}
        for button in app.activity_rail_buttons.values():
            assert button.pack_info()["side"] == "top"
        for activity_id in ("combat", "woodcutting", "fishing", "travel"):
            assert app.activity_rail_buttons[activity_id].cget("image")
        assert app.activity_rail_buttons["combat"].cget("bg") == THEME["accent_surface"]
        assert app.activity_rail_buttons["fishing"].cget("bg") == THEME["surface_alt"]
        app._on_rail_activity("fishing")
        assert app.spec is not None and app.spec.id == "fishing"
        assert app._activity_var.get() == "Fishing"
        assert (
            app.activity_rail_buttons["fishing"].cget("bg") == THEME["accent_surface"]
        )
        assert app.activity_rail_buttons["combat"].cget("bg") == THEME["surface_alt"]
        app._select_bot(app.specs[0])
        assert app.spec.id == "combat"
        assert app._activity_var.get() == "Combat"
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()


def test_rune_slate_shell_pins_timer_actions_and_setup_to_top(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    root = _make_root()
    app = None
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root)
        assert root.pack_slaves()[0] is app.header
        assert app.header.pack_info()["side"] == "top"
        assert not hasattr(app, "footer")
        for widget in (
            app.elapsed_label,
            app.active_label,
            app.inactive_label,
            app.start_button,
            app.stop_button,
            app.state_label,
            app.activity_combo,
            app.connection_label,
        ):
            assert str(widget).startswith(str(app.header))
        # Timer labels are in the first command row, above the activity /
        # connection row and above the scrollable dashboard.
        command = app.elapsed_label.master.master
        assert app.connection_label.master is not command
        assert app.start_button.master is command
        assert app.state_label.master is command
        assert app.connection_label.winfo_toplevel() is root
        assert app.elapsed_label.winfo_toplevel() is root
        body_children = app.body_frame.pack_slaves()
        assert body_children[0] is app.setup_band
        assert app.options_section.frame.grid_info()["row"] == 0
        assert app.options_section.frame.grid_info()["column"] == 0
        assert app.antiban_section.frame.grid_info()["row"] == 0
        assert app.antiban_section.frame.grid_info()["column"] == 1
        assert app.client_combo.winfo_exists()
        assert app.client_refresh_button.winfo_exists()
        assert app.client_pid_entry.winfo_exists()
        assert app.client_bind_button.winfo_exists()
        assert app.login_button.winfo_exists()
        assert app._client_dialog.state() == "withdrawn"
        app._open_client_dialog()
        assert app._client_dialog.state() == "normal"
        app._close_client_dialog()
        assert app._client_dialog.state() == "withdrawn"
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()


def test_client_modal_binds_manual_pid_and_validates_errors(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    from opencvbot import plugin_feed, win32

    monkeypatch.setattr(
        plugin_feed, "DEFAULT_FEED_PATH", tmp_path / "missing_feed.json"
    )
    clients = [
        (111, "RuneLite - Alice", 1001, (0, 0, 800, 600)),
        (222, "RuneLite - Bob", 1002, (900, 0, 800, 600)),
    ]
    titles = {111: "RuneLite - Alice", 222: "RuneLite - Bob"}
    pids = {111: 1001, 222: 1002}
    monkeypatch.setattr(win32, "list_game_windows", lambda *a, **k: list(clients))
    monkeypatch.setattr(win32, "get_client_rect", lambda _hwnd: (0, 0, 800, 600))
    monkeypatch.setattr(win32, "get_window_title", lambda hwnd: titles.get(hwnd, ""))
    monkeypatch.setattr(win32, "get_window_pid", lambda hwnd: pids.get(hwnd, 0))
    monkeypatch.setattr(win32, "is_foreground", lambda hwnd: hwnd == 111)
    monkeypatch.setattr(win32, "foreground_window", lambda: 111)
    monkeypatch.setattr(win32, "is_minimized", lambda _hwnd: False)

    root = _make_root()
    app = None
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root)
        app._open_client_dialog()
        assert app._client_dialog.state() == "normal"
        app.client_pid_var.set("1002")
        app._on_bind_pid()
        assert app._selected_hwnd == 222
        assert app.bound_client() is not None
        assert app.bound_client()["pid"] == 1002
        assert "Bound" in app._client_feedback_var.get()
        assert "PID 1002" in app.connection_label.cget("text")
        saved = json.loads((tmp_path / "gui_settings.json").read_text(encoding="utf-8"))
        assert saved["client"]["pid"] == 1002

        app.client_pid_var.set("not-a-pid")
        app._on_bind_pid()
        assert app._selected_hwnd == 222
        assert "numeric" in app._client_feedback_var.get().lower()

        app.client_pid_var.set("9999")
        app._bind_client_pid("9999")
        assert app._selected_hwnd == 222
        assert "No RuneLite window" in app._client_feedback_var.get()

        app.client_pid_var.set("-1")
        assert app._bind_client_pid("-1") is False
        assert "positive" in app._client_feedback_var.get().lower()
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()


def test_client_modal_is_read_only_in_preview_fixture(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    root = _make_root()
    app = None
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root, preview_scenario="combat-running")
        app._open_client_dialog()
        assert app._client_dialog.state() == "normal"
        assert str(app.client_combo.cget("state")) == "disabled"
        assert str(app.client_refresh_button.cget("state")) == "disabled"
        assert str(app.client_bind_button.cget("state")) == "disabled"
        assert str(app.client_pid_entry.cget("state")) == "disabled"
        assert str(app.login_button.cget("state")) == "disabled"
        assert "Preview fixture" in app.connection_label.cget("text")
        assert app._bind_client_pid("1001") is False
        assert str(app.connection_label.cget("state")) != "disabled"
    finally:
        if app is not None:
            _close_app(root, app)
        else:
            root.destroy()
