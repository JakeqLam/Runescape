"""GUI smoke test: main screen bot picker, bot pages, back navigation."""

from __future__ import annotations

import json

import pytest

tk = pytest.importorskip("tkinter")


def test_gui_can_switch_between_bots_and_back(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - headless CI
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root)
        assert app.spec is None
        assert str(app.vscroll.cget("orient")) == "vertical"
        assert app.canvas.winfo_manager() == "pack"
        assert app.login_button.winfo_exists()
        assert app.login_status_label.winfo_exists()
        assert app.telemetry is not None
        from opencvbot.observability import read_runtime_status

        status_snapshot = read_runtime_status(
            app.telemetry.status_path, check_process=False
        )
        assert status_snapshot.status is not None
        assert status_snapshot.status["state"] == "idle"
        assert status_snapshot.status["component"] == "opencvbot-gui"
        app._append_log("telemetry smoke token=GUI_SECRET_TOKEN")
        log_text = app.telemetry.app_log_path.read_text(encoding="utf-8")
        assert "telemetry smoke" in log_text
        assert "GUI_SECRET_TOKEN" not in log_text
        assert "[REDACTED]" in log_text
        from opencvbot.login import LoginResult

        app._on_login_done(
            LoginResult(action="login", final_state="in_game", already_done=False)
        )
        assert "in_game" in app.login_status_label.cget("text")
        assert [spec.id for spec in app.specs] == [
            "combat",
            "woodcutting",
            "fishing",
            "travel",
        ]
        assert app.main_frame.winfo_manager() == "pack"
        app._select_bot(app.specs[0])
        assert hasattr(app, "bot_tabs")
        assert app.timer_label.winfo_exists()
        assert "Antiban time" in app.timer_label.cget("text")
        from opencvbot.antiban import RunTimer

        timer = RunTimer()
        timer.start(now=100.0)
        timer.begin_pause(now=110.0)
        app._update_timer_label(*timer.times(now=115.0))
        timer_text = app.timer_label.cget("text")
        assert "Active 00:10" in timer_text
        assert "Antiban time 00:05" in timer_text
        assert "Elapsed 00:15" in timer_text
        app._update_timer_label(15.0, 10.0, 5.0, break_remaining=90.0)
        break_text = app.timer_label.cget("text")
        assert "Break 01:30 left" in break_text
        app._update_timer_label(15.0, 10.0, 5.0)
        assert "Break" not in app.timer_label.cget("text")
        assert app.bot_tabs.index("end") == 2
        assert app.bot_tabs.tab(0, "text") == "Bot"
        assert app.bot_tabs.tab(1, "text") == "Antiban"
        assert app.specs[0].antiban_details
        assert app.break_after_min_var.get()
        assert app.break_after_max_var.get()
        assert app.break_for_min_var.get()
        assert app.break_for_max_var.get()
        assert app.idle_after_var.get() == "4"
        assert app.idle_for_var.get() == "15"
        assert bool(app.camera_rotation_var.get()) is True
        assert app._sense_summary_var.get().startswith("PlayerSense")
        app._open_playersense_dialog()
        assert app._sense_dialog is not None
        app._sense_dialog.destroy()
        app._sense_dialog = None
        assert app.mode_var.get() in {"cursor", "background"}
        assert set(app.option_vars) == {
            "monster",
            "pickup_loot",
            "loot_items",
            "wait_for_loot",
            "loot_wait_seconds",
            "bank_after_kills",
            "kill_radius",
            "rotate_camera_start",
        }
        assert not hasattr(app, "duration_var")
        assert not hasattr(app, "actions_var")
        assert not hasattr(app, "probes_var")
        app._back_to_main()
        assert app.main_frame.winfo_manager() == "pack"
        app._select_bot(app.specs[1])
        assert app.bot_tabs.tab(1, "text") == "Antiban"
        assert app.specs[1].antiban_details
        assert {
            "tree_word",
            "search_radius",
            "bank_when_full",
            "rotate_camera_start",
        } <= set(app.option_vars)
        app._back_to_main()
        app._select_bot(app.specs[2])
        assert app.bot_tabs.tab(1, "text") == "Antiban"
        assert app.specs[2].antiban_details
        assert {"spot_action", "bank_when_full"} <= set(app.option_vars)
        app._back_to_main()
        app._select_bot(app.specs[3])
        assert app.bot_tabs.tab(1, "text") == "Antiban"
        assert app.specs[3].antiban_details
        assert {"route", "repeat"} <= set(app.option_vars)
        app._back_to_main()
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()


def test_client_selection_preserves_saved_break_settings(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - headless CI
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot import plugin_feed, win32
        from opencvbot.gui import BotApp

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
        monkeypatch.setattr(
            win32, "get_window_title", lambda hwnd: titles.get(hwnd, "")
        )
        monkeypatch.setattr(win32, "get_window_pid", lambda hwnd: pids.get(hwnd, 0))
        monkeypatch.setattr(win32, "is_foreground", lambda hwnd: hwnd == 111)
        monkeypatch.setattr(win32, "foreground_window", lambda: 111)
        (tmp_path / "gui_settings.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "run": {
                        "mode": "background",
                        "break_after": "33",
                        "break_for": "7",
                        "idle_after": "2",
                        "idle_for": "11",
                        "camera_rotation": False,
                    },
                    "client": {"pid": 1001, "title": "RuneLite - Alice"},
                }
            ),
            encoding="utf-8",
        )
        app = BotApp(root)
        # Selecting a client on the main screen saves settings before any bot
        # page (and its Antiban tab vars) has been constructed.
        label = next(
            value for value in app.client_combo.cget("values") if "PID 1002" in value
        )
        app._client_var.set(label)
        app._on_client_selected()
        saved = json.loads((tmp_path / "gui_settings.json").read_text(encoding="utf-8"))
        assert saved["client"]["pid"] == 1002
        assert saved["run"]["mode"] == "background"
        assert saved["run"]["break_after"] == "33"
        assert saved["run"]["break_for"] == "7"
        assert saved["run"]["idle_after"] == "2"
        assert saved["run"]["idle_for"] == "11"
        assert saved["run"]["camera_rotation"] is False
        # Opening the bot page then derives its Antiban controls from those
        # preserved scheduled break values.
        app._select_bot(app.specs[0])
        assert app.mode_var.get() == "background"
        # Legacy single values were centered with a +/-1-30 minute window.
        assert app.break_after_min_var.get() == "3"
        assert app.break_after_max_var.get() == "63"
        assert app.break_for_min_var.get() == "1"
        assert app.break_for_max_var.get() == "37"
        assert app.idle_after_var.get() == "2"
        assert app.idle_for_var.get() == "11"
        assert bool(app.camera_rotation_var.get()) is False
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()


def test_gui_client_dropdown_binds_selected_pid(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - headless CI
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot import plugin_feed, win32
        from opencvbot.gui import BotApp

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
        monkeypatch.setattr(
            win32, "get_window_title", lambda hwnd: titles.get(hwnd, "")
        )
        monkeypatch.setattr(win32, "get_window_pid", lambda hwnd: pids.get(hwnd, 0))
        monkeypatch.setattr(win32, "is_foreground", lambda hwnd: hwnd == 111)
        monkeypatch.setattr(win32, "foreground_window", lambda: 111)
        (tmp_path / "gui_settings.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "client": {"pid": 1002, "title": "RuneLite - Bob"},
                }
            ),
            encoding="utf-8",
        )
        app = BotApp(root)
        assert app._selected_hwnd == 222  # saved client restored
        assert app._target_feed.player_name == "Bob"
        assert "PID 1002" in app._client_var.get()
        values = list(app.client_combo.cget("values"))
        assert any("PID 1001" in value for value in values)
        assert any("PID 1002" in value for value in values)
        assert app.select_client(pid=1001) is True
        assert app._selected_hwnd == 111
        assert app._target_feed.player_name == "Alice"
        assert app._resolve_game_hwnd() == 111
        info = app.bound_client()
        assert (
            info is not None
            and info["pid"] == 1001
            and info["title"] == "RuneLite - Alice"
        )
        saved = json.loads((tmp_path / "gui_settings.json").read_text(encoding="utf-8"))
        assert saved["client"]["pid"] == 1001
        label = next(
            value for value in app.client_combo.cget("values") if "PID 1002" in value
        )
        app._client_var.set(label)
        app._on_client_selected()
        assert app._selected_hwnd == 222
        assert app._target_feed.player_name == "Bob"
        assert app.select_client(pid=9999) is False
        assert app._selected_hwnd == 222
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()
