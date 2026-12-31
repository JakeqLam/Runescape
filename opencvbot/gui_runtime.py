"""Shared runtime/controller mixin for Legacy V1 and Modern V2 interfaces.

Both interface modules inherit these session, client, settings, login,
recorder, timer and durability methods so there is only one runtime/controller
implementation. Layout, rendering and interface-specific dialogs live in the
UI modules.
"""

from __future__ import annotations

import os
import queue
import random
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

from opencvbot import win32
from opencvbot.antiban import AntibanPolicy, RunTimer
from opencvbot.bots import BotRunContext, BotSpec, list_specs
from opencvbot.login import LoginHandler
from opencvbot.macro import record_summary
from opencvbot.observability import Telemetry
from opencvbot.playersense import PlayerSense, load_player_sense
from opencvbot.plugin_feed import TargetFeed, target_lens_inactive_warning
from opencvbot.runelite import RuneliteLaunch
from opencvbot.storage import (
    load_gui_settings,
    save_gui_settings,
    save_macro,
    user_data_dir,
)
from opencvbot.ui_mode import (
    UI_MODE_DEFAULT,
    UI_MODE_LABELS,
    UI_MODE_MODERN,
    UI_MODES,
    mode_label,
    normalize_ui_mode,
    save_ui_mode,
)

POLL_MS = 120
STATUS_MS = 800
TIMER_MS = 250
RECORD_POLL_MS = 15
VK_F9 = 0x78
UI_FONT = "Segoe UI"
MONO_FONT = "Consolas"


class RuntimeControllerMixin:
    """Single shared runtime/controller layer for both Tk interface modes."""

    UI_OK_COLOR = "#83ca91"
    UI_WARN = "#eda54d"
    UI_DANGER = "#e58282"
    UI_MUTED = "#a1a6af"

    def _init_runtime_state(
        self,
        root: tk.Tk,
        templates_dir: Path | str,
        hover_dir: Path | str,
        *,
        ui_mode: str = UI_MODE_MODERN,
        preview_scenario: str | None = None,
    ) -> None:
        self.root = root
        self.templates_dir = Path(templates_dir)
        self.hover_dir = Path(hover_dir)
        self.q: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.specs = list_specs()
        self.spec: BotSpec | None = None
        self.worker: threading.Thread | None = None
        self.stop_event: threading.Event | None = None
        self.option_vars: dict[str, tk.Variable] = {}
        self.option_widgets: dict[str, ttk.Combobox] = {}
        self._recorder = None
        self._record_dialog: tk.Toplevel | None = None
        self._sense_dialog: tk.Toplevel | None = None
        self._help_dialog: tk.Toplevel | None = None
        self._record_name: str = ""
        self._record_kind: str = "route"
        self._record_count: tk.Label | None = None
        self._record_refresh_key: str = ""
        self._record_after_id: str | None = None
        self._window_labels: list[tk.Label] = []
        self._last_status_error: str | None = None
        self._target_feed = TargetFeed(max_age=5.0)
        self._runelite_note = ""
        self._runelite_note_error = False
        self._settings = load_gui_settings()
        self._selected_hwnd: int | None = None
        self._clients: list[tuple[int, str, int, tuple[int, int, int, int]]] = []
        self._client_labels: dict[str, int] = {}
        self._client_label_by_hwnd: dict[int, str] = {}
        self._client_values: tuple[str, ...] = ()
        self._client_var = tk.StringVar(value="")
        self._login_thread: threading.Thread | None = None
        self._login_stop: threading.Event | None = None
        self.run_timer: RunTimer | None = None
        self._worker_had_error = False
        self._initializing = True
        self._ui_mode = normalize_ui_mode(ui_mode) or UI_MODE_DEFAULT
        self._interface_var = tk.StringVar(value=mode_label(self._ui_mode))
        self._interface_combos: list[ttk.Combobox] = []
        self.restart_interface: str | None = None
        self._preview_scenario = (
            str(preview_scenario).strip() if preview_scenario else None
        )
        self._preview_fixture: dict[str, Any] | None = None
        if self._preview_scenario:
            from opencvbot.dashboard import get_preview_fixture

            self._preview_fixture = get_preview_fixture(self._preview_scenario)
        self._last_timer_times: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._last_break_remaining: float | None = None
        self._last_progress_note = ""
        self._last_progress_fields: dict[str, Any] = {}
        self._current_operation = ""
        self._state_entered_epoch: float | None = None
        self._last_status_state_key: tuple[str, str] | None = None
        self._last_logged_activity: str | None = None
        self._log_refresh_after: str | None = None
        self._layout_stacked: bool | None = None
        self.current_view = None
        from opencvbot.mouse_overlay import MouseDotOverlay

        self._mouse_overlay: MouseDotOverlay | None = (
            MouseDotOverlay(root, enabled=self._preview_scenario is None)
            if self._preview_scenario is None
            else None
        )
        if self._mouse_overlay is not None:
            self._mouse_overlay.start()
        self.telemetry: Telemetry | None = None
        try:
            self.telemetry = Telemetry(
                user_data_dir(),
                component="opencvbot-gui",
                initial_state="idle",
                metadata={"application": "OSRS Agent"},
            )
        except Exception:  # noqa: BLE001 - observability must never block the UI
            self.telemetry = None

    # ---------------------------------------------------------- UI hooks
    def _set_activity_locked(self, locked: bool) -> None:
        _ = locked

    def _refresh_dashboard(self) -> None:
        return

    def _render_timer_tick(
        self,
        elapsed: float,
        active: float,
        antiban: float,
        break_remaining: float | None = None,
    ) -> None:
        _ = (elapsed, active, antiban, break_remaining)

    def _after_timer_tick(self) -> None:
        return

    def _session_active(self) -> bool:
        return bool(
            (self.worker is not None and self.worker.is_alive())
            or (self._login_thread is not None and self._login_thread.is_alive())
        )

    # ------------------------------------------------------ interface switch
    def _make_interface_selector(
        self,
        parent: tk.Misc,
        *,
        bg: str,
        fg: str,
        muted: str,
        font: tuple[str, int] | None = None,
    ) -> tk.Frame:
        frame = tk.Frame(parent, bg=bg)
        tk.Label(
            frame,
            text="Interface",
            bg=bg,
            fg=muted,
            font=font or (UI_FONT, 9),
        ).pack(side="left", padx=(0, 4))
        combo = ttk.Combobox(
            frame,
            textvariable=self._interface_var,
            state="readonly",
            width=10,
            values=[UI_MODE_LABELS[mode] for mode in UI_MODES],
            font=font or (UI_FONT, 9),
        )
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", self._on_interface_selected)
        self._interface_combos.append(combo)
        return frame

    def _on_interface_selected(self, _event: object = None) -> None:
        selected = normalize_ui_mode(self._interface_var.get())
        if selected is None or selected == self._ui_mode:
            self._interface_var.set(mode_label(self._ui_mode))
            return
        if getattr(self, "_preview_fixture", None) is not None:
            messagebox.showinfo(
                "Preview fixture",
                "Exit preview mode before switching interfaces.",
                parent=self.root,
            )
            self._interface_var.set(mode_label(self._ui_mode))
            return
        if self._session_active():
            messagebox.showinfo(
                "Session active",
                "Stop the session before switching interfaces.",
                parent=self.root,
            )
            self._interface_var.set(mode_label(self._ui_mode))
            return
        self._request_interface_switch(selected)

    def _request_interface_switch(self, mode: str) -> bool:
        normalized = normalize_ui_mode(mode)
        if normalized is None or normalized == self._ui_mode:
            return False
        if self._session_active():
            messagebox.showinfo(
                "Session active",
                "Stop the session before switching interfaces.",
                parent=self.root,
            )
            return False
        self._save_settings()
        self._settings["interface"] = normalized
        try:
            save_ui_mode(normalized)
        except OSError:
            pass
        self.restart_interface = normalized
        self._on_close()
        return True

    def _save_settings(self) -> None:
        """Persist run settings, bot options, client and interface preference."""
        if getattr(self, "_preview_fixture", None) is not None:
            return
        saved_run = self._settings.get("run")
        run: dict[str, Any] = dict(saved_run) if isinstance(saved_run, dict) else {}
        for key, attr in (
            ("mode", "mode_var"),
            ("idle_after", "idle_after_var"),
            ("idle_for", "idle_for_var"),
            ("camera_rotation", "camera_rotation_var"),
            ("world_hop_after_break", "world_hop_after_break_var"),
            ("world_hop_timer", "world_hop_timer_var"),
        ):
            var = getattr(self, attr, None)
            if var is None:
                continue
            try:
                value = var.get()
            except tk.TclError:
                continue
            run[key] = value

        def _break_range_value(
            key: str,
            low_var: tk.StringVar,
            high_var: tk.StringVar,
        ) -> str:
            formatted = f"{low_var.get().strip()}-{high_var.get().strip()}"
            raw = saved_run.get(key) if isinstance(saved_run, dict) else None
            if isinstance(raw, str) and raw.strip() and "-" not in raw.strip():
                try:
                    value = float(raw.strip())
                except ValueError:
                    return formatted
                if value > 0:
                    expected = f"{max(1.0, value - 30.0):g}-{value + 30.0:g}"
                    if formatted == expected:
                        return raw.strip()
                    if raw.strip() == "0" and formatted == "0-0":
                        return raw.strip()
            return formatted

        if hasattr(self, "break_after_min_var"):
            run["break_after"] = _break_range_value(
                "break_after", self.break_after_min_var, self.break_after_max_var
            )
        if hasattr(self, "break_for_min_var"):
            run["break_for"] = _break_range_value(
                "break_for", self.break_for_min_var, self.break_for_max_var
            )
        saved_options = self._settings.get("options")
        options: dict[str, Any] = (
            dict(saved_options) if isinstance(saved_options, dict) else {}
        )
        if self.spec is not None and self.option_vars:
            current: dict[str, Any] = {}
            for field in self.spec.options:
                var = self.option_vars.get(field.key)
                if var is None:
                    continue
                try:
                    value = var.get()
                except tk.TclError:
                    continue
                current[field.key] = bool(value) if field.kind == "bool" else str(value)
            options[self.spec.id] = current
        existing = dict(self._settings)
        settings: dict[str, Any] = {"version": 1, "run": run, "options": options}
        for key, value in existing.items():
            if key not in {"version", "run", "options", "client"}:
                settings[key] = value
        saved_client = self._settings.get("client")
        if isinstance(saved_client, dict) and saved_client:
            settings["client"] = dict(saved_client)
        interface = normalize_ui_mode(self._settings.get("interface"))
        if interface is not None:
            settings["interface"] = interface
        self._settings = settings
        try:
            save_gui_settings(self._settings)
        except OSError:
            pass

    def _refresh_option_choices(self) -> None:
        if self.spec is None:
            return
        for field in self.spec.options:
            if field.kind != "choice":
                continue
            combo = self.option_widgets.get(field.key)
            if combo is None:
                continue
            choices = field.resolved_choices()
            combo.configure(values=choices)
            var = self.option_vars.get(field.key)
            if var is not None and var.get() not in choices and choices:
                var.set(choices[0])
        self._append_log("Refreshed option choices.", source="Config")

    # --------------------------------------------------------------- main switch

    @staticmethod
    def _client_label(
        title: str, pid: int, rect: tuple[int, int, int, int] | None
    ) -> str:
        size = f"{rect[2]}×{rect[3]}" if rect else "?"
        return f"PID {pid}  ·  {title}  ·  {size}"

    def _saved_client_hwnd(self) -> int | None:
        saved = self._settings.get("client")
        if not isinstance(saved, dict):
            return None
        try:
            saved_pid = int(saved.get("pid", 0) or 0)
        except (TypeError, ValueError):
            saved_pid = 0
        saved_title = str(saved.get("title", "") or "")
        for hwnd, title, pid, _rect in self._clients:
            if (
                saved_pid
                and pid == saved_pid
                and (not saved_title or title == saved_title)
            ):
                return hwnd
        return None

    def _apply_client_binding(self, hwnd: int | None, *, persist: bool = False) -> None:
        previous = self._selected_hwnd
        self._selected_hwnd = hwnd
        if hwnd is None:
            self._client_var.set("")
            self._target_feed.set_player_name(None)
            return
        entry = next((item for item in self._clients if item[0] == hwnd), None)
        if entry is None:
            self._selected_hwnd = None
            self._client_var.set("")
            self._target_feed.set_player_name(None)
            return
        _hwnd, title, pid, rect = entry
        self._client_var.set(
            self._client_label_by_hwnd.get(hwnd) or self._client_label(title, pid, rect)
        )
        expected = win32.game_window_character(title)
        if expected is not None:
            self._target_feed.set_player_name(expected)
        elif hwnd != previous:
            # Logged-out/plain "RuneLite" title on a newly bound client:
            # don't retain another character's filter.
            self._target_feed.set_player_name(None)
        if persist:
            self._settings["client"] = {"pid": pid, "title": title}
            self._save_settings()

    def _refresh_clients(self, *, initial: bool = False, persist: bool = False) -> None:
        try:
            windows = win32.list_game_windows()
        except Exception:  # noqa: BLE001 - window enumeration must never crash UI
            windows = []
        self._clients = windows
        label_to_hwnd: dict[str, int] = {}
        label_by_hwnd: dict[int, str] = {}
        values: list[str] = []
        for hwnd, title, pid, rect in windows:
            label = self._client_label(title, pid, rect)
            if label in label_to_hwnd:
                label = f"{label}  ·  hwnd {hwnd}"
            label_to_hwnd[label] = hwnd
            label_by_hwnd[hwnd] = label
            values.append(label)
        self._client_labels = label_to_hwnd
        self._client_label_by_hwnd = label_by_hwnd
        value_tuple = tuple(values)
        combo = getattr(self, "client_combo", None)
        if combo is not None:
            if value_tuple != self._client_values:
                combo.configure(values=values)
                self._client_values = value_tuple
            try:
                combo.configure(state="readonly" if values else "disabled")
            except tk.TclError:
                pass
        target: int | None = None
        current = self._selected_hwnd
        if current is not None and any(item[0] == current for item in windows):
            target = current
        else:
            target = self._saved_client_hwnd()
            if target is None and initial:
                env_pid = os.environ.get("OPENCVBOT_CLIENT_PID", "").strip()
                try:
                    wanted_pid = int(env_pid) if env_pid else 0
                except ValueError:
                    wanted_pid = 0
                if wanted_pid:
                    target = next(
                        (item[0] for item in windows if item[2] == wanted_pid),
                        None,
                    )
            if target is None and windows:
                foreground = win32.foreground_window()
                if any(item[0] == foreground for item in windows):
                    target = foreground
                else:
                    target = windows[0][0]
        self._apply_client_binding(target, persist=persist)

    def _on_client_selected(self, _event: object = None) -> None:
        hwnd = self._client_labels.get(self._client_var.get())
        if hwnd is None:
            return
        self._apply_client_binding(hwnd, persist=True)
        info = self.bound_client()
        if info is not None:
            self._append_log(
                f"Bound to {info['title']} (PID {info['pid']}, hwnd {info['hwnd']})."
            )
        self._refresh_status()

    def _on_client_refresh(self) -> None:
        self._refresh_clients()
        self._refresh_status()
        info = self.bound_client()
        if info is not None:
            self._append_log(
                f"Bound to {info['title']} (PID {info['pid']}, hwnd {info['hwnd']})."
            )

    def select_client(self, *, hwnd: int | None = None, pid: int | None = None) -> bool:
        """Bind the GUI (and its feed filter) to a specific RuneLite client.

        Agents/tests can call this after startup, e.g. ``app.select_client(pid=20888)``.
        Returns True when a matching game window was found and bound.
        """
        self._refresh_clients()
        target: int | None = None
        if hwnd is not None:
            target = next(
                (item[0] for item in self._clients if item[0] == int(hwnd)), None
            )
        elif pid is not None:
            target = next(
                (item[0] for item in self._clients if item[2] == int(pid)), None
            )
        if target is None:
            return False
        self._apply_client_binding(target, persist=True)
        info = self.bound_client()
        if info is not None:
            self._append_log(
                f"Bound to {info['title']} (PID {info['pid']}, hwnd {info['hwnd']})."
            )
        self._refresh_status()
        return True

    def bound_client(self) -> dict[str, object] | None:
        """Details of the currently selected RuneLite client, if any."""
        hwnd = self._selected_hwnd
        if hwnd is None:
            return None
        entry = next((item for item in self._clients if item[0] == hwnd), None)
        if entry is None:
            return None
        _hwnd, title, pid, _rect = entry
        return {
            "hwnd": hwnd,
            "pid": pid,
            "title": title,
            "player_name": self._target_feed.player_name,
        }

    def _resolve_game_hwnd(self) -> int | None:
        self._refresh_clients()
        return self._selected_hwnd

    # ------------------------------------------------------------------- status

    def set_runelite_launch(self, launch: RuneliteLaunch | None) -> None:
        """Show the launcher-integration state on the main page status line."""
        if launch is None:
            return
        if launch.status == "configured":
            self._runelite_note = (
                "Game window: not found — start RuneLite yourself "
                "(Jagex Launcher → Play → RuneLite); Target Lens is installed "
                "and loads automatically"
            )
            self._runelite_note_error = False
            self._refresh_status()
            return
        if launch.status in {"already_running", "unsupported"}:
            return
        self._runelite_note = launch.message
        self._runelite_note_error = launch.status == "failed"
        self._refresh_status()

    def _update_timer_label(
        self,
        elapsed: float,
        active: float,
        antiban: float,
        break_remaining: float | None = None,
    ) -> None:
        self._last_timer_times = (float(elapsed), float(active), float(antiban))
        self._last_break_remaining = break_remaining
        self._render_timer_tick(elapsed, active, antiban, break_remaining)

    def _refresh_timer(self) -> None:
        if getattr(self, "_preview_fixture", None) is not None:
            return
        timer = getattr(self, "run_timer", None)
        if timer is not None:
            elapsed, active, antiban = timer.times()
            break_remaining = timer.break_remaining()
            self._update_timer_label(elapsed, active, antiban, break_remaining)
            telemetry = getattr(self, "telemetry", None)
            if telemetry is not None:
                metrics: dict[str, float] = {
                    "elapsed_s": round(elapsed, 1),
                    "active_s": round(active, 1),
                    "antiban_s": round(antiban, 1),
                }
                if break_remaining is not None:
                    metrics["break_remaining_s"] = round(break_remaining, 1)
                telemetry.set_metrics(metrics)
        self._after_timer_tick()

    def _timer_loop(self) -> None:
        if getattr(self, "_preview_fixture", None) is None:
            self._refresh_timer()
        self.root.after(TIMER_MS, self._timer_loop)

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self._append_log(str(payload), source="Runtime")
                elif kind == "done":
                    self._on_worker_done(payload)
                elif kind == "login_done":
                    self._on_login_done(payload)
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self._poll_queue)

    @staticmethod
    def _parse_break_range(
        low_var: tk.StringVar, high_var: tk.StringVar, label: str
    ) -> tuple[float, float] | None:
        try:
            low = float(low_var.get().strip() or "0")
            high = float(high_var.get().strip() or "0")
        except (tk.TclError, ValueError):
            messagebox.showerror(
                "Invalid setting", f"{label} range values must be numbers."
            )
            return None
        if low < 0 or high < 0:
            messagebox.showerror("Invalid setting", f"{label} values must be >= 0.")
            return None
        if low == 0 and high == 0:
            return 0.0, 0.0
        if low <= 0 or high <= 0 or low > high:
            messagebox.showerror(
                "Invalid setting",
                f"{label} range must be min to max with both values > 0 "
                "(or both 0 to disable).",
            )
            return None
        return low, high

    def _parse_shared(
        self,
    ) -> tuple[tuple[float, float], tuple[float, float], float, float] | None:
        try:
            idle_after = float(self.idle_after_var.get().strip() or "0")
            idle_for = float(self.idle_for_var.get().strip() or "0")
        except (tk.TclError, ValueError):
            messagebox.showerror(
                "Invalid setting",
                "Idle break minutes/seconds must be numbers.",
            )
            return None
        if min(idle_after, idle_for) < 0:
            messagebox.showerror("Invalid setting", "Idle break times must be >= 0.")
            return None
        break_after = self._parse_break_range(
            self.break_after_min_var,
            self.break_after_max_var,
            "Break after",
        )
        if break_after is None:
            return None
        break_for = self._parse_break_range(
            self.break_for_min_var,
            self.break_for_max_var,
            "Break duration",
        )
        if break_for is None:
            return None
        if break_after[1] > 0 and break_for[1] <= 0:
            messagebox.showerror(
                "Invalid setting",
                "Set a break duration range greater than 0, or set both break "
                "after values to 0.",
            )
            return None
        if (idle_after > 0) != (idle_for > 0):
            messagebox.showerror(
                "Invalid setting",
                "Set both idle break minutes and seconds greater than 0, "
                "or set both to 0 to disable idle breaks.",
            )
            return None
        return break_after, break_for, idle_after, idle_for

    def _parse_world_hop_settings(self) -> tuple[bool, float] | None:
        """Parse the Modern V2 post-break / timer world-hop controls."""
        after_var = getattr(self, "world_hop_after_break_var", None)
        timer_var = getattr(self, "world_hop_timer_var", None)
        after = False
        timer = 0.0
        try:
            if after_var is not None:
                after = bool(after_var.get())
            if timer_var is not None:
                timer = float(str(timer_var.get()).strip() or "0")
        except (tk.TclError, ValueError):
            messagebox.showerror(
                "Invalid setting",
                "World hop timer minutes must be a number (0 = off).",
            )
            return None
        if timer < 0:
            messagebox.showerror(
                "Invalid setting", "World hop timer minutes must be >= 0."
            )
            return None
        return after, timer

    @staticmethod
    def _policy_for_idle(
        idle_after_minutes: float, idle_for_seconds: float
    ) -> AntibanPolicy:
        """Base policy carrying the configured short idle-break timing."""
        if idle_after_minutes <= 0 or idle_for_seconds <= 0:
            return AntibanPolicy(break_after=(0.0, 0.0), break_length=(0.0, 0.0))
        after_seconds = idle_after_minutes * 60.0
        length_seconds = idle_for_seconds
        return AntibanPolicy(
            break_after=(
                max(1.0, after_seconds * 0.75),
                max(1.15, after_seconds * 1.25),
            ),
            break_length=(
                max(1.0, length_seconds * 0.75),
                max(1.15, length_seconds * 1.25),
            ),
        )

    def _current_account_name(self) -> str | None:
        """Logged-in character name from the live feed when available."""
        try:
            snapshot = self._target_feed.read()
        except Exception:  # noqa: BLE001 - optional profile hint
            return None
        if snapshot is None or snapshot.player is None:
            return None
        name = str(snapshot.player.name or "").strip()
        return name if name and name != "?" else None

    def _refresh_playersense_summary(self, sense: PlayerSense | None = None) -> None:
        if sense is None:
            sense = load_player_sense(self._current_account_name())
        var = getattr(self, "_sense_summary_var", None)
        if var is None:
            return
        try:
            var.set(sense.summary())
        except tk.TclError:
            pass

    def _collect_options(self) -> dict[str, Any] | None:
        if self.spec is None:
            return None
        options: dict[str, Any] = {}
        for field in self.spec.options:
            var = self.option_vars.get(field.key)
            raw = var.get() if var is not None else field.default
            if field.kind == "bool":
                options[field.key] = bool(raw)
            elif field.kind == "int":
                try:
                    options[field.key] = int(str(raw).strip())
                except ValueError:
                    messagebox.showerror(
                        "Invalid option", f"{field.label} must be a whole number."
                    )
                    return None
            elif field.kind == "float":
                try:
                    options[field.key] = float(str(raw).strip())
                except ValueError:
                    messagebox.showerror(
                        "Invalid option", f"{field.label} must be a number."
                    )
                    return None
            else:
                options[field.key] = str(raw).strip()
        return options

    def _on_start(self) -> None:
        if self._preview_fixture is not None:
            return
        if self.spec is None:
            return
        if self.worker is not None and self.worker.is_alive():
            return
        options = self._collect_options()
        if options is None:
            return
        shared = self._parse_shared()
        if shared is None:
            return
        self._save_settings()
        break_after, break_for, idle_after, idle_for = shared
        world_hop_settings = self._parse_world_hop_settings()
        if world_hop_settings is None:
            return
        world_hop_after_break, world_hop_timer = world_hop_settings
        hwnd = self._resolve_game_hwnd()
        if hwnd is None:
            messagebox.showwarning(
                "RuneLite not found",
                "Open RuneLite (logged in, not minimised) and try again.",
            )
            return
        background = self.mode_var.get() == "background"
        self.stop_event = threading.Event()
        account_name: str | None = None
        feed_active_now = False
        try:
            feed_snapshot = self._target_feed.read()
            feed_active_now = feed_snapshot is not None
            if feed_snapshot is not None and feed_snapshot.player is not None:
                raw_name = str(feed_snapshot.player.name or "").strip()
                if raw_name and raw_name != "?":
                    account_name = raw_name
        except Exception:  # noqa: BLE001 - optional profile hint
            account_name = None
        sense = load_player_sense(account_name)
        base_policy = self._policy_for_idle(idle_after, idle_for)
        self.run_timer = RunTimer()
        self.run_timer.start()
        self._last_progress_note = ""
        self._last_progress_fields = {}
        self._current_operation = "Starting runtime"
        self._state_entered_epoch = time.time()
        self._last_status_state_key = None
        self._set_activity_locked(True)
        self._update_timer_label(0.0, 0.0, 0.0)
        self._worker_had_error = False
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.new_session(
                state="starting",
                phase=self.spec.id if self.spec is not None else "bot",
                metadata={
                    "application": "OSRS Agent",
                    "bot_id": self.spec.id if self.spec is not None else "",
                    "input_mode": "background" if background else "cursor",
                    "options": options,
                    "break_after_minutes": break_after[0],
                    "break_after_max_minutes": break_after[1],
                    "break_for_minutes": break_for[0],
                    "break_for_max_minutes": break_for[1],
                    "world_hop_after_break": world_hop_after_break,
                    "world_hop_timer_minutes": world_hop_timer,
                    "client_hwnd": hwnd,
                    "client_pid": win32.get_window_pid(hwnd),
                    "client_title": win32.get_window_title(hwnd),
                },
            )
            telemetry.update_details(
                current_operation="Starting runtime", progress_fields={}
            )
            telemetry.set_metrics({"elapsed_s": 0.0, "active_s": 0.0, "antiban_s": 0.0})
        ctx = BotRunContext(
            hwnd=hwnd,
            background=background,
            stop_event=self.stop_event,
            log=lambda message: self.q.put(("log", message)),
            rng=random.Random(),
            policy=sense.tuned_policy(base_policy),
            break_after_range=break_after,
            break_for_range=break_for,
            occasional_camera_rotation=bool(self.camera_rotation_var.get()),
            mouse_speed=sense.trait("mouse_speed_bias"),
            timer=self.run_timer,
            feed=self._target_feed,
            progress=self._on_bot_progress,
            world_hop_after_break=world_hop_after_break,
            world_hop_timer_minutes=world_hop_timer,
            mouse_position_callback=(
                self._mouse_overlay.update
                if getattr(self, "_mouse_overlay", None) is not None
                else None
            ),
        )
        if not feed_active_now:
            self.q.put(
                (
                    "log",
                    target_lens_inactive_warning(
                        "Target Lens-based bots will warn or fall back to screen "
                        "detection until the plugin feed is active"
                    ),
                )
            )
        if break_after[1] > 0:
            break_msg = (
                f"breaks: after {break_after[0]:g}-{break_after[1]:g} min, "
                f"for {break_for[0]:g}-{break_for[1]:g} min "
                "(random inside each range; logs out during break and logs "
                "back in after)"
            )
            self.q.put(("log", break_msg))
        if idle_after > 0 and idle_for > 0:
            self.q.put(
                (
                    "log",
                    (
                        f"idle breaks: after ~{idle_after:g} min for ~{idle_for:g} s "
                        "(randomized +/-25%)"
                    ),
                )
            )
        else:
            self.q.put(("log", "idle breaks: off"))
        if world_hop_after_break or world_hop_timer > 0:
            hop_parts = []
            if world_hop_after_break:
                hop_parts.append("after each scheduled long break")
            if world_hop_timer > 0:
                hop_parts.append(f"timer every {world_hop_timer:g} min")
            self.q.put(("log", "world hop: " + "; ".join(hop_parts)))
        if self.camera_rotation_var.get():
            self.q.put(
                (
                    "log",
                    (
                        "camera: occasional left/right arrow-key rotation "
                        "(up to 180 deg) enabled"
                    ),
                )
            )
        self.q.put(("log", sense.summary()))
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.state_label.configure(text="Running…", fg=self.UI_OK_COLOR)
        self._minimised_for_run = False
        if not background:
            # Cursor mode pauses while our own panel is foreground (it never
            # steals focus from the Stop button).  Clicking Start is an
            # explicit request to run, so tuck the panel away and hand focus
            # to RuneLite; the panel comes back when the run ends.
            try:
                self.root.iconify()
                self._minimised_for_run = True
            except tk.TclError:
                pass
            self.root.after(250, lambda: win32.focus_window(hwnd))
            self._append_log(
                "Cursor mode: panel minimised, focusing RuneLite (F12 stops the bot; "
                "restore the panel from the taskbar to press Stop)."
            )
        option_text = ", ".join(f"{k}={v!r}" for k, v in options.items())
        self._append_log(
            f"Starting {self.spec.name}: {option_text or 'no options'}; "
            f"mode={'background' if background else 'cursor'}",
            source="Session",
        )
        self.worker = threading.Thread(
            target=self._worker_main,
            args=(self.spec, options, ctx),
            daemon=True,
        )
        self.worker.start()
        self._refresh_dashboard()

    def _on_login(self) -> None:
        if self._preview_fixture is not None:
            return
        if self.worker is not None and self.worker.is_alive():
            messagebox.showinfo("Session active", "Stop the session before logging in.")
            return
        if self._login_thread is not None and self._login_thread.is_alive():
            return
        hwnd = self._resolve_game_hwnd()
        if hwnd is None:
            messagebox.showwarning(
                "RuneLite not found",
                "Open RuneLite (not minimised) and try again.",
            )
            return
        saved_run = self._settings.get("run")
        mode = (
            str(saved_run.get("mode", "cursor"))
            if isinstance(saved_run, dict)
            else "cursor"
        )
        background = mode == "background"
        self._login_stop = threading.Event()
        self._current_operation = "Logging in"
        self._state_entered_epoch = time.time()
        self._last_status_state_key = None
        self._set_activity_locked(True)
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.new_session(
                state="logging_in",
                phase="login",
                metadata={
                    "application": "OSRS Agent",
                    "action": "login",
                    "input_mode": "background" if background else "cursor",
                    "client_hwnd": hwnd,
                    "client_pid": win32.get_window_pid(hwnd),
                    "client_title": win32.get_window_title(hwnd),
                },
            )
            telemetry.update_details(current_operation="Logging in")
        self._login_thread = threading.Thread(
            target=self._login_worker,
            args=(hwnd, background),
            daemon=True,
        )
        try:
            self.login_button.configure(state="disabled")
            self.login_status_label.configure(text="Logging in...", fg=self.UI_WARN)
        except tk.TclError:
            pass
        if not background:
            win32.focus_window(hwnd)
        self._login_thread.start()
        self._refresh_dashboard()

    def _login_worker(self, hwnd: int, background: bool) -> None:
        try:
            rng = random.Random()
            stop = self._login_stop

            def guard() -> bool:
                if stop is not None and stop.is_set():
                    return False
                if win32.is_key_down(win32.VK_F12):
                    return False
                return True if background else win32.is_foreground(hwnd)

            with LoginHandler(
                hwnd,
                background=background,
                feed=self._target_feed,
                rng=rng,
                stop_event=stop,
                guard=guard,
                on_move=(
                    self._mouse_overlay.update
                    if getattr(self, "_mouse_overlay", None) is not None
                    else None
                ),
            ) as handler:
                result = handler.login()
            telemetry = getattr(self, "telemetry", None)
            if telemetry is not None:
                telemetry.record_event(
                    "login_result",
                    fields={
                        "ok": result.ok,
                        "final_state": result.final_state,
                        "clicks": len(result.clicks),
                        "elapsed_ms": result.elapsed_ms,
                        "steps": list(result.steps),
                    },
                )
                if result.ok:
                    telemetry.progress(
                        "login",
                        fields={
                            "action": result.action,
                            "final_state": result.final_state,
                        },
                    )
            self.q.put(("login_done", result))
        except Exception as exc:  # noqa: BLE001 - report login failure in the panel
            telemetry = getattr(self, "telemetry", None)
            if telemetry is not None:
                telemetry.record_error(
                    exc,
                    context={"where": "login_worker"},
                    include_traceback=True,
                )
            self.q.put(("login_done", exc))

    def _on_login_done(self, payload: Any) -> None:
        self._login_thread = None
        self._login_stop = None
        self._set_activity_locked(False)
        self._state_entered_epoch = time.time()
        try:
            self.login_button.configure(state="normal")
        except tk.TclError:
            pass
        if isinstance(payload, Exception):
            message = f"Login failed: {payload}"
            try:
                self.login_status_label.configure(text=message, fg=self.UI_DANGER)
            except tk.TclError:
                pass
            self._append_log(message, level="ERROR", source="Login")
            telemetry = getattr(self, "telemetry", None)
            if telemetry is not None:
                telemetry.set_state(
                    "idle",
                    phase="idle",
                    details={
                        "outcome": "login_error",
                        "current_operation": "Login failed",
                    },
                )
            self._refresh_dashboard()
            return
        message = payload.summary()
        try:
            self.login_status_label.configure(
                text=message, fg=self.UI_OK_COLOR if payload.ok else self.UI_DANGER
            )
        except tk.TclError:
            pass
        self._append_log(
            message,
            level="INFO" if payload.ok else "WARN",
            source="Login",
        )
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.set_state(
                "idle",
                phase="idle",
                details={
                    "outcome": "login_ok" if payload.ok else "login_failed",
                    "summary": message,
                    "current_operation": "Login confirmed"
                    if payload.ok
                    else "Login not completed",
                },
            )
        self._refresh_dashboard()

    def _worker_main(
        self, spec: BotSpec, options: dict[str, Any], ctx: BotRunContext
    ) -> None:
        summary: str | None = None
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.set_state(
                "running",
                phase=spec.id,
                details={
                    "bot_id": spec.id,
                    "current_operation": "Running — awaiting verified progress",
                    "progress_fields": {},
                },
            )
        try:
            result = spec.runner(options, ctx)
            summary = result.summary() if hasattr(result, "summary") else str(result)
        except Exception as exc:  # noqa: BLE001 - report unexpected worker failures in the log
            self._worker_had_error = True
            if telemetry is not None:
                telemetry.record_error(
                    exc,
                    context={"where": "worker_main", "bot": spec.id},
                    message=str(exc),
                    include_traceback=True,
                )
            ctx.log(f"Worker error: {exc}")
        finally:
            self.q.put(("done", summary))

    def _on_worker_done(self, summary: str | None) -> None:
        was_stopping = self.stop_event is not None and self.stop_event.is_set()
        had_error = bool(getattr(self, "_worker_had_error", False))
        timer = getattr(self, "run_timer", None)
        timer_times = timer.times() if timer is not None else None
        if timer_times is not None:
            self._update_timer_label(*timer_times)
        self._last_break_remaining = None
        self.run_timer = None
        overlay = getattr(self, "_mouse_overlay", None)
        if overlay is not None:
            overlay.clear()
        outcome = "error" if had_error else ("stopped" if was_stopping else "completed")
        operation = {
            "error": "Runtime error",
            "stopped": "Stopped by user",
            "completed": "Session completed",
        }[outcome]
        self._current_operation = operation
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            if timer_times is not None:
                elapsed, active, antiban = timer_times
                telemetry.set_metrics(
                    {
                        "elapsed_s": round(elapsed, 1),
                        "active_s": round(active, 1),
                        "antiban_s": round(antiban, 1),
                    }
                )
            telemetry.set_state(
                "idle",
                phase="idle",
                details={
                    "outcome": outcome,
                    "summary": summary or "",
                    "current_operation": operation,
                },
            )
        self.worker = None
        self.stop_event = None
        self._state_entered_epoch = time.time()
        self._set_activity_locked(False)
        try:
            self.start_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self.state_label.configure(text="Idle", fg=self.UI_MUTED)
            if summary:
                self.stats_label.configure(text=summary)
                self._append_log(
                    "done: " + summary,
                    level="ERROR" if had_error else "INFO",
                    source="Session",
                )
        except tk.TclError:
            pass
        if getattr(self, "_minimised_for_run", False):
            self._minimised_for_run = False
            try:
                self.root.deiconify()
                self.root.lift()
            except tk.TclError:
                pass
        self._refresh_dashboard()

    def _on_bot_progress(self, note: str, fields: dict[str, Any]) -> None:
        self._last_progress_note = str(note or "")
        self._last_progress_fields = dict(fields or {})
        try:
            from opencvbot.dashboard import operation_from_progress

            self._current_operation = operation_from_progress(note, fields)
        except Exception:  # noqa: BLE001 - progress description fallback
            self._current_operation = str(note or "")
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.progress(note, fields=fields)
            try:
                telemetry.update_details(
                    current_operation=self._current_operation,
                    progress_fields=dict(fields or {}),
                )
            except Exception:  # noqa: BLE001, S110 - optional detail updates
                pass

    def _on_stop(self) -> None:
        if self._preview_fixture is not None:
            return
        self._save_settings()
        if self.stop_event is not None:
            self.stop_event.set()
            self._current_operation = "Stopping requested"
            telemetry = getattr(self, "telemetry", None)
            if telemetry is not None:
                telemetry.set_state(
                    "stopping",
                    phase="stopping",
                    details={
                        "stop_requested": True,
                        "current_operation": "Stopping requested",
                    },
                )
            self._append_log("Stop requested by user…", level="WARN", source="Session")
            try:
                self.stop_button.configure(state="disabled")
            except tk.TclError:
                pass
            self._refresh_dashboard()

    # -------------------------------------------------------------- recording

    def _record_poll(self) -> None:
        rec = self._recorder
        if rec is None:
            return
        try:
            count = rec.poll()
            if self._record_count is not None:
                self._record_count.configure(
                    text=f"● Recording… {count} click(s). F9 stops (or click Stop & save).",
                    fg=self.UI_DANGER,
                )
            if win32.is_key_down(VK_F9):
                self._finish_recording()
                return
        except tk.TclError:
            return
        self._record_after_id = self.root.after(RECORD_POLL_MS, self._record_poll)

    def _finish_recording(self) -> None:
        rec = self._recorder
        if rec is None:
            return
        self._recorder = None
        if self._record_after_id is not None:
            try:
                self.root.after_cancel(self._record_after_id)
            except tk.TclError:
                pass
            self._record_after_id = None
        payload = rec.finish()
        events = payload["events"]
        name = self._record_name
        kind = self._record_kind
        self._close_record_dialog()
        if not events:
            messagebox.showinfo(
                "Nothing recorded",
                "No clicks were recorded. Start again and click inside RuneLite "
                "(clicks on this dialog are ignored).",
            )
            return
        try:
            save_macro(name, kind, events, duration=float(payload.get("duration", 0.0)))
        except (OSError, ValueError) as exc:
            messagebox.showerror("Could not save", str(exc))
            return
        self._refresh_option_choices()
        var = self.option_vars.get(self._record_refresh_key)
        if var is not None:
            var.set(name)
        self._append_log(
            f"Saved {kind} macro {name!r}: {record_summary(events, float(payload.get('duration', 0.0)))}"
        )
        messagebox.showinfo(
            "Recording saved",
            f"Saved {kind} {name!r}: {record_summary(events, float(payload.get('duration', 0.0)))}.\n"
            "It is now selected in the dropdown.",
        )

    def _cancel_recorder(self) -> None:
        self._recorder = None
        if self._record_after_id is not None:
            try:
                self.root.after_cancel(self._record_after_id)
            except tk.TclError:
                pass
            self._record_after_id = None
        self._close_record_dialog()

    def _close_record_dialog(self) -> None:
        dlg = self._record_dialog
        self._record_dialog = None
        self._record_count = None
        if dlg is not None:
            try:
                dlg.destroy()
            except tk.TclError:
                pass

    # -------------------------------------------------------------------- close

    def _on_close(self) -> None:
        self._save_settings()
        if self._log_refresh_after is not None:
            try:
                self.root.after_cancel(self._log_refresh_after)
            except tk.TclError:
                pass
            self._log_refresh_after = None
        if self._recorder is not None:
            self._cancel_recorder()
        for dialog_attr in ("_sense_dialog", "_help_dialog"):
            dialog = getattr(self, dialog_attr, None)
            if dialog is not None:
                try:
                    dialog.destroy()
                except tk.TclError:
                    pass
                setattr(self, dialog_attr, None)
        overlay = getattr(self, "_mouse_overlay", None)
        if overlay is not None:
            overlay.close()
        if self.stop_event is not None:
            self.stop_event.set()
        if self._login_stop is not None:
            self._login_stop.set()
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.close(final_state="closed")
        self.root.destroy()

    def _status_loop(self) -> None:
        if getattr(self, "_preview_fixture", None) is not None:
            self._refresh_status()
            self._refresh_dashboard()
            self.root.after(STATUS_MS, self._status_loop)
            return
        self._refresh_clients()
        self._refresh_status()
        self._refresh_dashboard()
        self.root.after(STATUS_MS, self._status_loop)


__all__ = ["RuntimeControllerMixin"]
