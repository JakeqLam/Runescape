"""GUI smoke test: main screen bot picker, bot pages, back navigation."""

from __future__ import annotations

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
        assert [spec.id for spec in app.specs] == ["combat", "woodcutting", "travel"]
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
        assert app.bot_tabs.index("end") == 2
        assert app.bot_tabs.tab(0, "text") == "Bot"
        assert app.bot_tabs.tab(1, "text") == "Antiban"
        assert app.specs[0].antiban_details
        assert app.break_after_var.get()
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
        assert {"tree_word", "chop_seconds", "bank_macro"} <= set(app.option_vars)
        app._back_to_main()
        app._select_bot(app.specs[2])
        assert app.bot_tabs.tab(1, "text") == "Antiban"
        assert app.specs[2].antiban_details
        assert {"route", "repeat"} <= set(app.option_vars)
        app._back_to_main()
        app.telemetry.close(final_state="closed")
    finally:
        root.destroy()
