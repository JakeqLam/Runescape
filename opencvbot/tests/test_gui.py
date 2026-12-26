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
        assert [spec.id for spec in app.specs] == ["combat", "woodcutting", "travel"]
        assert app.main_frame.winfo_manager() == "pack"
        app._select_bot(app.specs[0])
        assert hasattr(app, "bot_tabs")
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
    finally:
        root.destroy()
