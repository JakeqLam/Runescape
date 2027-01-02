"""Rune slate GUI smoke tests: shell, settings, logs, exports and evidence."""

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
        assert app.spec is not None
        assert app.spec.id == "combat"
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
        assert any(
            "telemetry smoke" in record.message for record in app.log_store.records
        )
        # Clearing the structured view never deletes persisted logs/journals.
        app._refresh_log_view()
        assert len(app.log_tree.get_children()) >= 1
        log_before = app.telemetry.app_log_path.read_text(encoding="utf-8")
        journal_path = app.telemetry.journal_path
        assert journal_path is not None
        journal_before = journal_path.read_text(encoding="utf-8")
        app._clear_log_view()
        assert len(app.log_store) == 0
        assert app.telemetry.app_log_path.read_text(encoding="utf-8") == log_before
        assert journal_path.read_text(encoding="utf-8") == journal_before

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
            "questing",
        ]
        # Rune slate shell: fixed top command deck (timer, start/stop, client),
        # top-of-page setup band, main dashboard and workspace.
        assert app.main_frame.winfo_manager() == "pack"
        assert app.bottom_tabs.index("end") == 2
        assert app.bottom_tabs.tab(0, "text") == "Activity log"
        assert app.bottom_tabs.tab(1, "text") == "Diagnostics"
        assert app.options_section.is_open is True
        assert app.antiban_section.is_open is False
        app.antiban_section.toggle()
        assert app.antiban_section.is_open is True
        assert app.options_section.frame.master is app.setup_grid
        assert app.antiban_section.frame.master is app.setup_grid
        assert app.start_button.winfo_toplevel() is root
        assert str(app.start_button).startswith(str(app.header))
        assert str(app.elapsed_label).startswith(str(app.header))
        assert str(app.connection_label).startswith(str(app.header))
        assert app.setup_band.winfo_manager() == "pack"
        body_children = app.body_frame.pack_slaves()
        assert body_children[0] is app.setup_band
        assert body_children[1] is app.left_column
        assert app.client_combo.winfo_exists()
        assert app._client_dialog is not None
        assert app._client_dialog.state() == "withdrawn"
        app._open_client_dialog()
        assert app._client_dialog.state() == "normal"
        app._close_client_dialog()
        assert app._client_dialog.state() == "withdrawn"

        assert app.activity_identity_name.cget("text") == "Combat Fighter"
        assert app.flow_badge_label.cget("text") == "CONFIGURE"
        assert "Target: goblin" in app.options_section.summary_label.cget("text")
        assert "Idle" in app.health_value.cget("text")
        assert app.elapsed_label.winfo_exists()
        assert app.active_label.winfo_exists()
        assert app.inactive_label.winfo_exists()
        assert app.lifecycle_value.winfo_exists()
        assert app.health_value.winfo_exists()
        assert app.skill_name_label.winfo_exists()
        assert app.log_tree.winfo_exists()
        assert {"Runtime health", "Runtime heartbeat", "Progress freshness"} <= set(
            app._diag_value_labels
        )
        fps_text = app._diag_value_labels["Recognition FPS"].cget("text")
        assert "Unavailable" in fps_text and "not measured" in fps_text

        from opencvbot.antiban import RunTimer

        timer = RunTimer()
        timer.start(now=100.0)
        timer.begin_pause(now=110.0)
        app._update_timer_label(*timer.times(now=115.0))
        assert app.elapsed_label.cget("text") == "00:00:15"
        assert app.active_label.cget("text") == "00:00:10"
        assert app.inactive_label.cget("text") == "00:00:05"
        app._update_timer_label(15.0, 10.0, 5.0, break_remaining=90.0)
        app.run_timer = timer
        timer.begin_break(90.0, now=115.0)
        app._update_break_bar(now=120.0)
        assert app._break_bar_title == "On break"
        assert app._break_bar_value == "00:01:25 left"
        assert abs(app._break_bar_fraction - (85.0 / 90.0)) < 1e-6
        timer.end_break()
        app.run_timer = None
        app._update_timer_label(15.0, 10.0, 5.0)
        app._update_break_bar(now=120.0)
        assert app._break_bar_title == "Time until break"
        assert app._break_bar_value == "—"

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
        assert app._activity_var.get() == "Woodcutting"
        assert {
            "tree_word",
            "search_radius",
            "bank_when_full",
            "rotate_camera_start",
        } <= set(app.option_vars)
        app._back_to_main()
        app._select_bot(app.specs[2])
        assert {"spot_action", "bank_when_full"} <= set(app.option_vars)
        app._back_to_main()
        app._select_bot(app.specs[3])
        assert {"route", "repeat"} <= set(app.option_vars)
        app._back_to_main()
        app._select_bot(app.specs[4])
        assert app._activity_var.get() == "Questing"
        assert app.specs[4].antiban_details
        assert "quest" in set(app.option_vars)
        assert app.option_vars["quest"].get() == "Romeo & Juliet"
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


def test_dashboard_responsive_layout_and_activity_lock(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot import gui as gui_module
        from opencvbot.gui import BotApp

        app = BotApp(root)
        assert app.options_section.frame.grid_info()["row"] == 0
        assert app.options_section.frame.grid_info()["column"] == 0
        assert app.antiban_section.frame.grid_info()["row"] == 0
        assert app.antiban_section.frame.grid_info()["column"] == 1
        app._apply_responsive_layout(900)
        narrow = app.antiban_section.frame.grid_info()
        assert narrow["row"] == 1
        assert narrow["column"] == 0
        app._apply_responsive_layout(1260)
        wide = app.antiban_section.frame.grid_info()
        assert wide["row"] == 0
        assert wide["column"] == 1

        class RunningWorker:
            def is_alive(self) -> bool:
                return True

        messages: list[str] = []
        monkeypatch.setattr(
            gui_module.messagebox,
            "showinfo",
            lambda _title, message, **_kw: messages.append(str(message)),
        )
        original_worker = app.worker
        app.worker = RunningWorker()
        app._select_bot(app.specs[1])
        assert app.spec is not None and app.spec.id == "combat"
        app._activity_var.set("Fishing")
        app._on_activity_selected()
        assert app._activity_var.get() == "Combat"
        app._set_activity_locked(True)
        assert str(app.activity_combo.cget("state")) == "disabled"
        assert all(
            str(button.cget("state")) == "disabled"
            for button in app.activity_rail_buttons.values()
        )
        app.worker = original_worker
        app._set_activity_locked(False)
        assert str(app.activity_combo.cget("state")) == "readonly"
        assert all(
            str(button.cget("state")) == "normal"
            for button in app.activity_rail_buttons.values()
        )
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()


def test_structured_log_filters_export_and_diagnostics_redaction(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root)
        app._clear_log_view()
        app._append_log("Alpha info", level="INFO", source="Runtime")
        app._append_log("Beta warn", level="WARN", source="XP")
        app._append_log("Gamma error", level="ERROR", source="Runtime")
        app._append_log("secret token=TOPSECRET", level="INFO", source="Runtime")
        app._append_log("Bound to RuneLite - Alice", level="INFO", source="Client")
        app._refresh_log_view()
        assert app.log_tree["columns"] == ("time", "level", "source", "message")
        assert len(app.log_tree.get_children()) == 5

        app._log_search_var.set("beta")
        app._on_log_filter_changed()
        rows = [app.log_tree.item(iid, "values") for iid in app.log_tree.get_children()]
        assert len(rows) == 1
        assert rows[0][1] == "WARN" and rows[0][2] == "XP"
        app._log_search_var.set("")
        app._log_level_var.set("ERROR")
        app._on_log_filter_changed()
        assert len(app.log_tree.get_children()) == 1
        app._log_level_var.set("All levels")
        app._log_source_var.set("Runtime")
        app._on_log_filter_changed()
        assert len(app.log_tree.get_children()) == 3
        app._log_source_var.set("All sources")
        app._on_log_filter_changed()

        logs_path = tmp_path / "logs.json"
        app.export_logs(logs_path)
        exported = json.loads(logs_path.read_text(encoding="utf-8"))
        assert len(exported) == 5
        serialized = json.dumps(exported)
        assert "TOPSECRET" not in serialized
        assert "[REDACTED]" in serialized
        assert {"timestamp", "severity", "source", "message"} <= set(exported[0])

        monkeypatch.setattr(app, "_account_names", lambda: ["Alice"])
        app._refresh_dashboard()
        diag_path = tmp_path / "diagnostics.json"
        app.export_diagnostics(diag_path)
        diag_text = diag_path.read_text(encoding="utf-8")
        bundle = json.loads(diag_text)
        assert "Alice" not in diag_text
        assert "[REDACTED_ACCOUNT]" in diag_text
        assert "TOPSECRET" not in diag_text
        assert bundle["schema"] == "osrs-agent-diagnostics-v1"
        assert any(row["label"] == "Runtime health" for row in bundle["diagnostics"])
        assert bundle["logs"]
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()


def test_preview_fixture_mode_is_labelled_and_locks_live_controls(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root, preview_scenario="combat-running")
        assert app.preview_banner.cget("text").startswith("PREVIEW FIXTURE")
        view = app.current_view
        assert view is not None and view.preview is True
        assert view.health == "healthy"
        assert view.primary_skill is not None
        assert view.primary_skill.name == "Strength"
        assert app.elapsed_label.cget("text") == "00:41:49"
        assert app.active_label.cget("text") == "00:05:24"
        assert app.inactive_label.cget("text") == "00:36:25"
        assert app._break_bar_title == "Time until break"
        assert app._break_bar_value == "00:18:47"
        assert app.skill_name_label.cget("text") == "Strength"
        assert app.xp_gain_value.cget("text") == "3,240"
        assert app.xp_rate_value.cget("text") == "4,649"
        assert app.count_value_label.cget("text") == "235"
        assert app.flow_badge_label.cget("text") == "MONITOR"
        assert app.activity_identity_name.cget("text") == "Combat Fighter"
        assert app.options_section.is_open is False
        assert "goblin" in app.options_section.summary_label.cget("text")
        assert app.health_value.cget("text").startswith("\u25cf Healthy")
        assert app.health_reason_label.winfo_manager() == ""
        assert str(app.activity_combo.cget("state")) == "disabled"
        assert all(
            str(button.cget("state")) == "disabled"
            for button in app.activity_rail_buttons.values()
        )
        assert app.start_button.cget("state") == "disabled"
        assert app.stop_button.cget("state") == "disabled"
        assert app.login_button.cget("state") == "disabled"
        assert len(app.log_store) >= 5
        app._on_start()
        assert app.worker is None

        diag_path = tmp_path / "preview-diagnostics.json"
        app.export_diagnostics(diag_path)
        diag_text = diag_path.read_text(encoding="utf-8")
        bundle = json.loads(diag_text)
        assert bundle["view"]["preview"] is True
        assert "PREVIEW FIXTURE" in diag_text
        assert "PreviewCharacter" not in diag_text
        assert not (tmp_path / "gui_settings.json").exists()
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()


def test_log_severity_colors_use_semantic_tokens(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot import gui as gui_module
        from opencvbot.dashboard import THEME
        from opencvbot.gui import BotApp

        app = BotApp(root)
        assert str(app.log_tree.tag_configure("INFO", "foreground")) in {
            THEME["info"],
            gui_module.BLUE,
        }
        assert str(app.log_tree.tag_configure("DEBUG", "foreground")) == THEME["debug"]
        assert str(app.log_tree.tag_configure("WARN", "foreground")) == THEME["warning"]
        assert str(app.log_tree.tag_configure("ERROR", "foreground")) == THEME["error"]
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()


def test_stopped_preview_shows_review_card_diagnostics_groups_and_log_details(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENCVBOT_DATA", str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover
        pytest.skip(f"no display available: {exc}")
    root.withdraw()
    try:
        from opencvbot.gui import BotApp

        app = BotApp(root, preview_scenario="stopped")
        view = app.current_view
        assert view is not None
        assert view.flow_stage == "review"
        assert app._review_visible is True
        assert app.review_card.winfo_manager() == "pack"
        assert "SESSION REVIEW" in app.review_title_label.cget("text")
        labels = [title.cget("text") for title, _value in app.review_metric_labels]
        assert "FINAL ELAPSED" in labels
        assert "VERIFIED OUTCOMES" in labels
        assert "Verified outcomes" in app._diag_value_labels
        group_headers = [
            child.cget("text")
            for child in app.diag_rows_frame.grid_slaves()
            if child.cget("text")
            in {
                "SESSION",
                "RUNTIME HEALTH",
                "ACTIVITY PROGRESS",
                "CONNECTIVITY & OBSERVATIONS",
                "PERFORMANCE",
                "ERRORS & LOGS",
                "TELEMETRY",
            }
        ]
        assert "ACTIVITY PROGRESS" in group_headers

        app._refresh_log_view()
        children = app.log_tree.get_children()
        assert children
        app.log_tree.selection_set(children[0])
        app._on_log_selected()
        detail = app.log_detail_var.get()
        assert "session" in detail and "operation" in detail
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()


def test_modern_skill_feed_observations_baseline_final_stale_and_player_reset() -> None:
    from types import SimpleNamespace

    from opencvbot.gui import BotApp
    from opencvbot.plugin_feed import FeedPlayer, FeedSkill, FeedSnapshot

    class FakeFeed:
        def __init__(self) -> None:
            self.snapshot = None

        def read(self):
            return self.snapshot

    def snapshot(xp: int, *, player: str = "Alice", ts: float = 100.0):
        return FeedSnapshot(
            timestamp=ts + 0.25,
            game_state="LOGGED_IN",
            canvas_w=765,
            canvas_h=503,
            player=FeedPlayer(name=player),
            skills=(
                FeedSkill(skill="attack", xp=xp, level=10, boosted=11),
                FeedSkill(skill="woodcutting", xp=xp // 2, level=5, boosted=5),
            ),
            skills_timestamp=ts,
            skills_supported=True,
        )

    app = object.__new__(BotApp)
    app._target_feed = FakeFeed()
    app._skill_baseline_session_id = None
    app._skill_baseline_player = None
    app._skill_baseline_xp = {}
    app._skill_baseline_observed_at = None
    app._last_skill_snapshot = None
    app._skill_final_session_id = None
    app._skill_final_observations = {}

    def status(state: str, session_id: str | None = "session-1", outcome: str = ""):
        return {
            "state": state,
            "session_id": session_id,
            "details": {"outcome": outcome} if outcome else {},
        }

    # Pre-session observations expose real XP/levels but no fabricated baseline.
    app._target_feed.snapshot = snapshot(1000, ts=99.0)
    pre = app._feed_skill_observations(status("idle", None), now=100.0)
    assert pre["attack"]["xp"] == 1000
    assert pre["attack"]["level"] == 10
    assert pre["attack"]["boosted"] == 11
    assert pre["attack"]["observed_at_epoch"] == 99.0
    assert "session_start_xp" not in pre["attack"]

    # First active-session snapshot becomes the session baseline.
    app._target_feed.snapshot = snapshot(1000, ts=100.0)
    start = app._feed_skill_observations(status("starting"), now=100.5)
    assert start["attack"]["session_start_xp"] == 1000
    assert start["woodcutting"]["session_start_xp"] == 500

    # Later observations keep the same baseline and derive observed XP changes.
    app._target_feed.snapshot = snapshot(1120, ts=130.0)
    running = app._feed_skill_observations(status("running"), now=130.5)
    assert running["attack"]["xp"] == 1120
    assert running["attack"]["session_start_xp"] == 1000
    assert running["attack"]["observed_at_epoch"] == 130.0

    # A temporarily missing/stale feed retains last-known values for stale UI.
    app._target_feed.snapshot = None
    stale = app._feed_skill_observations(status("running"), now=140.0)
    assert stale["attack"]["xp"] == 1120
    assert stale["attack"]["session_start_xp"] == 1000
    assert stale["attack"]["observed_at_epoch"] == 130.0

    # Final/review state (idle + outcome) captures and freezes the final
    # observation for that session; later live gameplay cannot rewrite review.
    app._target_feed.snapshot = snapshot(1200, ts=150.0)
    final = app._feed_skill_observations(status("idle", outcome="stopped"), now=150.5)
    assert final["attack"]["xp"] == 1200
    assert final["attack"]["session_start_xp"] == 1000
    app._target_feed.snapshot = snapshot(1300, ts=151.0)
    frozen = app._feed_skill_observations(status("idle", outcome="stopped"), now=151.5)
    assert frozen["attack"]["xp"] == 1200
    assert frozen["attack"]["session_start_xp"] == 1000
    assert frozen["attack"]["observed_at_epoch"] == 150.0
    app._target_feed.snapshot = None
    frozen_again = app._feed_skill_observations(
        status("idle", outcome="stopped"), now=500.0
    )
    assert frozen_again["attack"]["xp"] == 1200

    # A different character resets context instead of mixing account baselines.
    app._target_feed.snapshot = snapshot(50, player="Bob", ts=160.0)
    other = app._feed_skill_observations(status("running"), now=160.5)
    assert other["attack"]["xp"] == 50
    assert other["attack"]["session_start_xp"] == 50

    # A new session resets the baseline too.
    app._target_feed.snapshot = snapshot(2000, player="Bob", ts=170.0)
    new_session = app._feed_skill_observations(
        status("starting", session_id="session-2"), now=170.5
    )
    assert new_session["attack"]["session_start_xp"] == 2000

    # An older plugin without the skills field simply produces no observations.
    app._target_feed.snapshot = SimpleNamespace(
        skills_supported=False,
        skills=(),
        skills_timestamp=None,
        timestamp=180.0,
        player=FeedPlayer(name="Bob"),
    )
    old = app._feed_skill_observations(
        status("running", session_id="session-2"), now=180.5
    )
    # Last-known values are still retained, but marked stale by the feed health.
    assert old["attack"]["xp"] == 2000
    assert old["attack"]["session_start_xp"] == 2000


def test_world_hop_settings_defaults_persist_and_validate(
    tmp_path, monkeypatch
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
        assert app._parse_world_hop_settings() == (False, 0.0)
        assert bool(app.world_hop_after_break_var.get()) is False
        assert app.world_hop_timer_var.get() == "0"
        app.world_hop_after_break_var.set(True)
        app.world_hop_timer_var.set("45")
        assert app._parse_world_hop_settings() == (True, 45.0)
        app._save_settings()
        saved = json.loads((tmp_path / "gui_settings.json").read_text(encoding="utf-8"))
        assert saved["run"]["world_hop_after_break"] is True
        assert saved["run"]["world_hop_timer"] == "45"

        # Invalid negative timers are rejected without saving/starting.
        errors: list[tuple[str, str]] = []
        monkeypatch.setattr(
            "opencvbot.gui_runtime.messagebox.showerror",
            lambda title, message: errors.append((title, message)),
        )
        app.world_hop_timer_var.set("-1")
        assert app._parse_world_hop_settings() is None
        assert errors and ">= 0" in errors[-1][1]
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()
