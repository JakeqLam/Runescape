"""Tkinter OSRS Agent dashboard + existing OpenCVBot runtime.

Launch from the repository root::

    uv run python -m opencvbot.gui
    uv run python -m opencvbot.gui --preview combat-running

The Rune slate dashboard is a presentation layer over the existing bots,
observability status/journal, Target Lens feed and Win32 client binding:
Configure -> Monitor -> Review.  Lifecycle controls remain Start/Stop (F12
also stops); there is no fabricated Pause control.  Travel route recording
remains in the collapsible activity configuration / route dialog.
"""

from __future__ import annotations

import json
import os
import sys
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from opencvbot import win32
from opencvbot.bots import BotSpec, OptionField
from opencvbot.dashboard import (
    ACTIVITY_NAMES,
    ACTIVITY_SKILLS,
    LOG_BUFFER_LIMIT,
    MONO_FONT,
    PREVIEW_SCENARIOS,
    SKILL_ICON_DIR,
    SPACING,
    THEME,
    UI_FONT,
    ClientHealth,
    DiagnosticRow,
    LogRecord,
    LogStore,
    SessionView,
    SkillView,
    build_diagnostic_bundle,
    build_session_view,
    diagnostic_rows,
    disconnected_client,
    format_age,
    format_hms,
    format_number,
    inspect_target_feed,
    redact_account_names,
    review_metrics,
)
from opencvbot.gui_runtime import RuntimeControllerMixin
from opencvbot.hover import DEFAULT_HOVER_DIR
from opencvbot.macro import MacroRecorder
from opencvbot.playersense import (
    TRAIT_LABELS,
    TRAIT_RANGES,
    load_player_sense,
    reroll_player_sense,
    save_player_sense,
)
from opencvbot.runelite import RuneliteLaunch, prepare_launcher_integration
from opencvbot.storage import (
    list_macros,
)
from opencvbot.vision import DEFAULT_TEMPLATES_DIR

# Dark graphite palette — semantic tokens live in opencvbot.dashboard.THEME.
BG = THEME["window"]
PANEL = THEME["surface"]
RAISED = THEME["raised"]
SURFACE_ALT = THEME["surface_alt"]
FIELD = THEME["input"]
FIELD_HOVER = THEME["input_hover"]
FG = THEME["text"]
MUTED = THEME["muted"]
DISABLED = THEME["disabled"]
ACCENT = THEME["accent"]
ACCENT_HOVER = THEME["accent_hover"]
ACCENT_SURFACE = THEME["accent_surface"]
DANGER = THEME["error"]
DANGER_HOVER = THEME["error_hover"]
DANGER_SURFACE = THEME["error_surface"]
BORDER = THEME["border"]
BORDER_STRONG = THEME["border_strong"]
WARN = THEME["warning"]
WARN_SURFACE = THEME["warning_surface"]
OK_COLOR = THEME["success"]
OK_SURFACE = THEME["success_surface"]
BLUE = THEME["info"]
INFO_SURFACE = THEME["info_surface"]
OBJECTIVE = THEME["objective"]
OBJECTIVE_SURFACE = THEME["objective_surface"]
SELECTION = THEME["selection"]
START_BG = THEME["start"]
START_HOVER = THEME["start_hover"]
STOP_BG = THEME["stop"]
STOP_HOVER = THEME["stop_hover"]
DEBUG_COLOR = THEME["debug"]
INACTIVE = THEME["inactive"]

POLL_MS = 120
STATUS_MS = 800
TIMER_MS = 250
RECORD_POLL_MS = 15
LOG_REFRESH_MS = 80

TONE_COLORS = {
    "normal": FG,
    "muted": MUTED,
    "success": OK_COLOR,
    "warning": WARN,
    "error": DANGER,
    "accent": ACCENT,
    "info": BLUE,
    "objective": OBJECTIVE,
}


ACTIVITY_HEADER_ICONS = {
    "combat": "attack",
    "woodcutting": "woodcutting",
    "fishing": "fishing",
}
ACTIVITY_RAIL_ICONS = {
    "combat": "attack",
    "woodcutting": "woodcutting",
    "fishing": "fishing",
    "travel": "agility",
}
ACTIVITY_RAIL_LABELS = {
    "combat": "Combat",
    "woodcutting": "Wood",
    "fishing": "Fish",
    "travel": "Travel",
    "questing": "Quest",
}


def _info_button(
    parent: tk.Misc,
    command: Any,
    *,
    bg: str = PANEL,
    tip: str = "",
) -> tk.Button:
    """Small keyboard-accessible contextual help button."""
    button = tk.Button(
        parent,
        text="i",
        command=command,
        bg=bg,
        fg=MUTED,
        activebackground=bg,
        activeforeground=ACCENT,
        disabledforeground=MUTED,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER_STRONG,
        highlightcolor=ACCENT,
        font=(UI_FONT, 8, "bold"),
        width=2,
        padx=0,
        pady=0,
        cursor="hand2",
        takefocus=1,
    )
    button.bind("<Return>", lambda _event: button.invoke())
    button.bind("<space>", lambda _event: button.invoke())
    if tip:
        button.configure(text="i")
        # Keep the tooltip accessible via the dialog; native tooltips are not
        # required (and would add wall-of-text hover noise).
    return button


class CollapsibleSection:
    """Collapsible right-column configuration group."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        *,
        open: bool = True,
        info_command: Any | None = None,
        on_change: Any | None = None,
    ) -> None:
        self.title = title
        self._on_change = on_change
        self._summary = ""
        self.frame = tk.Frame(
            parent,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.header = tk.Frame(self.frame, bg=RAISED)
        self.header.pack(fill="x")
        self.toggle_button = tk.Button(
            self.header,
            text="",
            command=self.toggle,
            bg=RAISED,
            fg=FG,
            activebackground=RAISED,
            activeforeground=ACCENT,
            relief="flat",
            bd=0,
            anchor="w",
            font=(UI_FONT, 10, "bold"),
            padx=8,
            pady=7,
            cursor="hand2",
            takefocus=1,
        )
        self.toggle_button.pack(side="left", fill="x", expand=True)
        self.toggle_button.bind("<Return>", lambda _event: self.toggle())
        self.toggle_button.bind("<space>", lambda _event: self.toggle())
        if info_command is not None:
            _info_button(self.header, info_command, bg=RAISED).pack(
                side="right", padx=(0, 8)
            )
        self.summary_label = tk.Label(
            self.header,
            text="",
            bg=RAISED,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="e",
        )
        self.summary_label.pack(side="right", padx=(4, 4))
        self.content = tk.Frame(self.frame, bg=PANEL)
        self._open = bool(open)
        self._render()

    def set_summary(self, text: str) -> None:
        summary = str(text or "").strip()
        if summary == self._summary:
            return
        self._summary = summary
        try:
            self.summary_label.configure(text=summary)
        except tk.TclError:
            pass

    def _render(self) -> None:
        arrow = "▾" if self._open else "▸"
        self.toggle_button.configure(text=f"{arrow}  {self.title}")
        if self._open:
            self.content.pack(fill="x", padx=SPACING["md"], pady=(2, 10))
        else:
            self.content.pack_forget()
        if callable(self._on_change):
            try:
                self._on_change()
            except Exception:  # noqa: BLE001, S110 - layout callback best effort
                pass

    def set_open(self, open: bool) -> None:
        self._open = bool(open)
        self._render()

    def toggle(self) -> None:
        self.set_open(not self._open)

    @property
    def is_open(self) -> bool:
        return self._open


VK_F9 = 0x78


class BotApp(RuntimeControllerMixin):
    """Single-session OSRS Agent dashboard backed by existing OpenCVBot runtime."""

    def __init__(
        self,
        root: tk.Tk,
        templates_dir: Path | str = DEFAULT_TEMPLATES_DIR,
        hover_dir: Path | str = DEFAULT_HOVER_DIR,
        preview_scenario: str | None = None,
    ) -> None:
        self._init_runtime_state(
            root,
            templates_dir,
            hover_dir,
            preview_scenario=preview_scenario,
        )
        self.log_store = LogStore(LOG_BUFFER_LIMIT)
        self._log_search_var = tk.StringVar(value="")
        self._log_level_var = tk.StringVar(value="All levels")
        self._log_source_var = tk.StringVar(value="All sources")
        self._log_count_var = tk.StringVar(value="0 shown ? 0 buffered")
        self._activity_var = tk.StringVar(value="")
        self._activity_by_label: dict[str, BotSpec] = {}
        self._activity_label_by_id: dict[str, str] = {}
        for spec in self.specs:
            label = ACTIVITY_NAMES.get(spec.id, spec.name)
            self._activity_by_label[label] = spec
            self._activity_label_by_id[spec.id] = label
        self._skill_images: dict[str, tk.PhotoImage] = {}
        self._primary_icon_photo: tk.PhotoImage | None = None
        self._activity_header_photo: tk.PhotoImage | None = None
        self._rail_images: dict[str, tk.PhotoImage] = {}
        self.activity_rail_buttons: dict[str, tk.Button] = {}
        self._extra_skills_signature: tuple[str, ...] = ()
        self._diag_value_labels: dict[str, tk.Label] = {}
        self._xp_fraction = 0.0
        self._xp_fill_color = OK_COLOR
        self._break_bar_fraction = 0.0
        self._break_bar_title = "Time until break"
        self._break_bar_value = "—"
        self._break_bar_muted = True
        self._canvas_sync_after: str | None = None
        self._syncing_canvas = False
        self._canvas_last_size: tuple[int, int] = (0, 0)
        self._reason_visible = False
        self._review_visible = False
        self._rail_locked = False
        self._last_flow_stage: str | None = None
        self._log_row_records: dict[str, LogRecord] = {}
        self._skill_baseline_session_id: str | None = None
        self._skill_baseline_player: str | None = None
        self._skill_baseline_xp: dict[str, int] = {}
        self._skill_baseline_observed_at: float | None = None
        self._last_skill_snapshot: tuple[tuple[Any, ...], float, str] | None = None
        self._skill_final_session_id: str | None = None
        self._skill_final_observations: dict[str, dict[str, Any]] = {}
        self.current_view = None

        root.title(
            "OSRS Agent — Preview Fixture"
            if self._preview_fixture is not None
            else "OSRS Agent — OSRS OpenCV Bot"
        )
        root.geometry("1280x900")
        root.minsize(960, 680)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._setup_style()
        self._build_top_bar()
        # Rune slate shell: a compact vertical OSRS activity rail sits to the
        # left of the scrollable workspace, under the fixed command deck.
        self.workspace_shell = tk.Frame(root, bg=BG)
        self.workspace_shell.pack(fill="both", expand=True)
        self._build_activity_rail()
        wrap = tk.Frame(self.workspace_shell, bg=BG)
        wrap.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0, bd=0)
        self.vscroll = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vscroll.set)
        self.vscroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg=BG)
        self._content_window = self.canvas.create_window(
            (0, 0), window=self.content, anchor="nw"
        )
        self.content.bind("<Configure>", self._on_content_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        root.bind("<MouseWheel>", self._on_mousewheel)
        self.main_frame = tk.Frame(self.content, bg=BG)
        self.bot_frame = self.main_frame
        self._build_dashboard()
        self._build_client_dialog()

        initial_spec: BotSpec | None = None
        if self._preview_fixture is not None:
            wanted = str(self._preview_fixture.get("activity_id") or "")
            initial_spec = next((s for s in self.specs if s.id == wanted), None)
        if initial_spec is None and self.specs:
            initial_spec = self.specs[0]
        if initial_spec is not None:
            self._select_bot(initial_spec)

        if self._preview_fixture is not None:
            self._load_preview_fixture()
            self._refresh_clients_placeholder()
        else:
            self._refresh_clients(initial=True)
            self._show_main()
        self._initializing = False
        if self._preview_fixture is None:
            self._append_log(
                "Session dashboard ready — no active session.", source="Session"
            )
        self._refresh_status()
        self._refresh_dashboard()
        self._schedule_canvas_sync()
        self.root.after(POLL_MS, self._poll_queue)
        self.root.after(STATUS_MS, self._status_loop)
        self.root.after(TIMER_MS, self._timer_loop)

    # ------------------------------------------------------------- scrolling
    def _on_content_configure(self, _event: object = None) -> None:
        self._schedule_canvas_sync()

    def _on_canvas_configure(self, event: tk.Event) -> None:
        width = int(getattr(event, "width", 0) or 0)
        self._apply_responsive_layout(width)
        self._schedule_canvas_sync()

    def _schedule_canvas_sync(self) -> None:
        if getattr(self, "_canvas_sync_after", None) is not None:
            return
        try:
            self._canvas_sync_after = self.root.after_idle(self._sync_canvas_height)
        except tk.TclError:
            self._canvas_sync_after = None

    def _sync_canvas_height(self) -> None:
        self._canvas_sync_after = None
        if getattr(self, "_syncing_canvas", False) or not hasattr(self, "canvas"):
            return
        try:
            width = max(1, int(self.canvas.winfo_width()))
            view_height = max(1, int(self.canvas.winfo_height()))
            natural_height = max(1, int(self.content.winfo_reqheight()))
            target_height = max(view_height, natural_height)
            self._syncing_canvas = True
            if (width, target_height) != self._canvas_last_size:
                self._canvas_last_size = (width, target_height)
                self.canvas.itemconfigure(
                    self._content_window, width=width, height=target_height
                )
            self.canvas.configure(scrollregion=(0, 0, width, target_height))
        except tk.TclError:
            pass
        finally:
            self._syncing_canvas = False

    def _on_mousewheel(self, event: tk.Event) -> None:
        widget = getattr(event, "widget", None)
        log_widget = getattr(self, "log_tree", None)
        if widget is log_widget or (
            log_widget is not None and str(widget).startswith(str(log_widget))
        ):
            return  # the log has its own scrollbar
        try:
            delta = int(getattr(event, "delta", 0))
        except (TypeError, ValueError):
            return
        if delta:
            self.canvas.yview_scroll(
                int(-delta / 120) or (-1 if delta > 0 else 1), "units"
            )

    # ------------------------------------------------------------------ styling
    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=PANEL)
        style.configure("Bg.TFrame", background=BG)
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=FIELD,
            foreground=MUTED,
            padding=(16, 6),
            font=(UI_FONT, 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", PANEL), ("active", FIELD_HOVER)],
            foreground=[("selected", FG), ("active", FG)],
        )
        style.configure("TLabel", background=PANEL, foreground=FG, font=(UI_FONT, 10))
        style.configure(
            "Muted.TLabel", background=PANEL, foreground=MUTED, font=(UI_FONT, 9)
        )
        style.configure(
            "Header.TLabel", background=BG, foreground=FG, font=(UI_FONT, 18, "bold")
        )
        style.configure(
            "PageHeader.TLabel",
            background=BG,
            foreground=FG,
            font=(UI_FONT, 15, "bold"),
        )
        style.configure(
            "Sub.TLabel", background=BG, foreground=MUTED, font=(UI_FONT, 10)
        )
        style.configure(
            "Warning.TLabel", background=PANEL, foreground=WARN, font=(UI_FONT, 9)
        )
        style.configure("TLabelframe", background=PANEL, bordercolor=BORDER)
        style.configure(
            "TLabelframe.Label",
            background=PANEL,
            foreground=MUTED,
            font=(UI_FONT, 9, "bold"),
        )
        style.configure(
            "TRadiobutton", background=PANEL, foreground=FG, font=(UI_FONT, 10)
        )
        style.map(
            "TRadiobutton", background=[("active", PANEL)], foreground=[("active", FG)]
        )
        style.configure(
            "TCheckbutton", background=PANEL, foreground=FG, font=(UI_FONT, 10)
        )
        style.map(
            "TCheckbutton", background=[("active", PANEL)], foreground=[("active", FG)]
        )
        style.configure(
            "TCombobox",
            fieldbackground=FIELD,
            background=FIELD,
            foreground=FG,
            arrowcolor=FG,
            bordercolor=BORDER,
            lightcolor=FIELD,
            darkcolor=FIELD,
            selectbackground=FIELD,
            selectforeground=FG,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", FIELD), ("disabled", PANEL)],
            foreground=[("readonly", FG), ("disabled", MUTED)],
            selectbackground=[("readonly", FIELD)],
            selectforeground=[("readonly", FG)],
        )
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", BG)
        style.configure(
            "Small.TButton",
            background=FIELD,
            foreground=FG,
            bordercolor=BORDER,
            lightcolor=FIELD,
            darkcolor=FIELD,
            font=(UI_FONT, 9),
            padding=(8, 3),
        )
        style.map("Small.TButton", background=[("active", FIELD_HOVER)])
        style.configure(
            "Dashboard.TNotebook",
            background=PANEL,
            borderwidth=0,
            tabmargins=(0, 0, 0, 0),
        )
        style.configure(
            "Dashboard.TNotebook.Tab",
            background=PANEL,
            foreground=MUTED,
            padding=(14, 7),
            font=(UI_FONT, 10, "bold"),
            borderwidth=0,
        )
        style.map(
            "Dashboard.TNotebook.Tab",
            background=[("selected", PANEL), ("active", PANEL)],
            foreground=[("selected", ACCENT), ("active", FG)],
        )
        style.configure(
            "Dashboard.Treeview",
            background=SURFACE_ALT,
            fieldbackground=SURFACE_ALT,
            foreground=FG,
            bordercolor=BORDER,
            lightcolor=SURFACE_ALT,
            darkcolor=SURFACE_ALT,
            rowheight=24,
            font=(UI_FONT, 9),
        )
        style.configure(
            "Dashboard.Treeview.Heading",
            background=RAISED,
            foreground=MUTED,
            font=(UI_FONT, 9, "bold"),
            relief="flat",
        )
        style.map(
            "Dashboard.Treeview",
            background=[("selected", FIELD_HOVER)],
            foreground=[("selected", FG)],
        )
        style.configure(
            "Vertical.TScrollbar",
            background=FIELD,
            troughcolor=BG,
            bordercolor=BG,
            arrowcolor=MUTED,
        )

    def _panel(self, parent: tk.Widget) -> tk.Frame:
        frame = tk.Frame(
            parent,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        return frame

    def _button(
        self,
        parent: tk.Widget,
        text: str,
        command: Any,
        *,
        bg: str = ACCENT,
        active: str = ACCENT_HOVER,
        fg: str | None = None,
        active_fg: str | None = None,
        font_size: int = 10,
        padx: int = 16,
        pady: int = 7,
    ) -> tk.Button:
        if fg is None:
            fg = BG if bg in {ACCENT, ACCENT_HOVER, START_BG, START_HOVER} else FG
        if active_fg is None:
            active_fg = fg
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active,
            activeforeground=active_fg,
            disabledforeground=DISABLED,
            relief="flat",
            font=(UI_FONT, font_size, "bold"),
            padx=padx,
            pady=pady,
            cursor="hand2",
            bd=0,
            highlightthickness=1,
            highlightbackground=bg,
            highlightcolor=ACCENT,
            takefocus=1,
        )

    # ---------------------------------------------------------------- top bar
    # ---------------------------------------------------- break countdown telemetry
    def _reset_break_schedule(self) -> None:
        with self._break_schedule_lock:
            self._break_enabled_for_run = False
            self._break_schedule_received = False
            self._break_cycle_started_at = None
            self._next_break_at = None
            self._break_interval_s = None

    def _begin_break_schedule_tracking(self, enabled: bool) -> None:
        with self._break_schedule_lock:
            self._break_enabled_for_run = bool(enabled)
            self._break_schedule_received = False
            self._break_cycle_started_at = None
            self._next_break_at = None
            self._break_interval_s = None

    def _on_break_schedule(
        self,
        cycle_started_at: float | None,
        next_break_at: float | None,
        interval_seconds: float | None,
    ) -> None:
        with self._break_schedule_lock:
            self._break_cycle_started_at = cycle_started_at
            self._next_break_at = next_break_at
            self._break_interval_s = interval_seconds
            self._break_schedule_received = True

    def _get_break_schedule(
        self,
    ) -> tuple[
        bool,
        bool,
        float | None,
        float | None,
        float | None,
    ]:
        with self._break_schedule_lock:
            return (
                self._break_enabled_for_run,
                self._break_schedule_received,
                self._break_cycle_started_at,
                self._next_break_at,
                self._break_interval_s,
            )

    # ---------------------------------------------------------------- top bar
    def _build_top_bar(self) -> None:
        """Build the fixed top command deck.

        Rune slate keeps the timer, lifecycle controls, activity selector and
        client connection at the top of the window instead of in a footer or
        side column. Setup groups live at the top of the scrollable body.
        """
        self.header = tk.Frame(self.root, bg=PANEL)
        self.header.pack(side="top", fill="x")
        inner = tk.Frame(self.header, bg=PANEL)
        inner.pack(fill="x", padx=18, pady=(10, 8))

        command = tk.Frame(inner, bg=PANEL)
        command.pack(fill="x")
        brand = tk.Frame(command, bg=PANEL)
        brand.pack(side="left", padx=(0, 24))
        tk.Frame(brand, bg=ACCENT, width=4, height=28).pack(side="left", padx=(0, 9))
        tk.Label(
            brand,
            text="OSRS Agent",
            bg=PANEL,
            fg=FG,
            font=(UI_FONT, 16, "bold"),
        ).pack(side="left")

        # The timer is the first thing across the top row after the wordmark.
        elapsed_box = tk.Frame(command, bg=PANEL)
        elapsed_box.pack(side="left")
        tk.Label(
            elapsed_box,
            text="Total elapsed",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9, "bold"),
        ).pack(anchor="w")
        self.elapsed_label = tk.Label(
            elapsed_box,
            text="00:00:00",
            bg=PANEL,
            fg=FG,
            font=(MONO_FONT, 24, "bold"),
        )
        self.elapsed_label.pack(anchor="w", pady=(1, 0))

        tk.Frame(command, bg=BORDER_STRONG, width=1, height=38).pack(
            side="left", padx=18
        )
        active_box = tk.Frame(command, bg=PANEL)
        active_box.pack(side="left", padx=(0, 20))
        tk.Label(
            active_box,
            text="Active",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9, "bold"),
        ).pack(anchor="w")
        self.active_label = tk.Label(
            active_box,
            text="00:00:00",
            bg=PANEL,
            fg=MUTED,
            font=(MONO_FONT, 14, "bold"),
        )
        self.active_label.pack(anchor="w", pady=(3, 0))

        inactive_box = tk.Frame(command, bg=PANEL)
        inactive_box.pack(side="left")
        inactive_title = tk.Frame(inactive_box, bg=PANEL)
        inactive_title.pack(anchor="w")
        tk.Label(
            inactive_title,
            text="Antiban",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9, "bold"),
        ).pack(side="left")
        _info_button(
            inactive_title,
            lambda: self._show_help(
                "Inactive time",
                "Antiban time: scheduled long breaks, short idle breaks, "
                "world hops and explicit human action pauses. Normal "
                "fight/scan/loot/bank/reaction waits count as active. "
                "Elapsed = active + inactive for RunTimer sessions; break "
                "countdowns do not add extra time. The bar below the command "
                "deck shows the countdown to the next scheduled long break "
                "(or remaining break time while on a break).",
            ),
            bg=PANEL,
        ).pack(side="left", padx=(4, 0))
        self.inactive_label = tk.Label(
            inactive_box,
            text="00:00:00",
            bg=PANEL,
            fg=MUTED,
            font=(MONO_FONT, 14, "bold"),
        )
        self.inactive_label.pack(anchor="w", pady=(3, 0))

        self.start_button = self._button(
            command,
            "▶  Start",
            self._on_start,
            bg=START_BG,
            active=START_HOVER,
            font_size=11,
            padx=20,
            pady=8,
        )
        self.start_button.pack(side="right", padx=(8, 0))
        self.stop_button = self._button(
            command,
            "■  Stop",
            self._on_stop,
            bg=STOP_BG,
            active=STOP_HOVER,
            fg=DANGER,
            active_fg=DANGER_HOVER,
            font_size=11,
            padx=20,
            pady=8,
        )
        self.stop_button.configure(state="disabled")
        self.stop_button.pack(side="right")

        self.state_label = tk.Label(
            command,
            text="Idle",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 11, "bold"),
        )
        self.state_label.pack(side="right", padx=(0, 14))

        context = tk.Frame(inner, bg=PANEL)
        context.pack(fill="x", pady=(7, 0))
        tk.Label(
            context,
            text="Activity",
            bg=PANEL,
            fg=ACCENT,
            font=(UI_FONT, 9, "bold"),
        ).pack(side="left", padx=(0, 8))
        self.activity_header_icon = tk.Label(
            context,
            text="",
            width=25,
            height=25,
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(UI_FONT, 8, "bold"),
            compound="center",
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.activity_header_icon.pack(side="left", padx=(0, 5))
        self.activity_combo = ttk.Combobox(
            context,
            textvariable=self._activity_var,
            state="readonly",
            width=15,
            values=list(self._activity_by_label),
            font=(UI_FONT, 11, "bold"),
        )
        self.activity_combo.pack(side="left")
        self.activity_combo.bind("<<ComboboxSelected>>", self._on_activity_selected)
        self.flow_badge_label = tk.Label(
            context,
            text="CONFIGURE",
            bg=SURFACE_ALT,
            fg=BLUE,
            font=(UI_FONT, 9, "bold"),
            padx=9,
            pady=4,
        )
        self.flow_badge_label.pack(side="left", padx=(10, 0))
        self.connection_label = tk.Button(
            context,
            text="● Checking RuneLite…  ▾",
            command=self._open_client_dialog,
            bg=SURFACE_ALT,
            fg=MUTED,
            activebackground=RAISED,
            activeforeground=FG,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            font=(UI_FONT, 10, "bold"),
            padx=12,
            pady=5,
            cursor="hand2",
            takefocus=1,
        )
        self.connection_label.pack(side="left", padx=(14, 0))
        self.client_button = self.connection_label
        _info_button(
            context,
            lambda: self._show_help(
                "About OSRS Agent",
                "Single-session Rune slate control dashboard for the existing "
                "OpenCVBot runtime. Telemetry is read from opencvbot.observability "
                "and Target Lens; the dashboard does not add gameplay controls, "
                "pause/resume behavior or automatic recovery actions.",
            ),
            bg=PANEL,
        ).pack(side="right")
        tk.Label(
            context,
            text="F12 stops a running session",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
        ).pack(side="right", padx=(10, 8))

        self.break_bar = tk.Canvas(
            self.header,
            height=30,
            bg=SURFACE_ALT,
            highlightthickness=0,
            bd=0,
        )
        self.break_bar.pack(fill="x")
        self.break_bar.bind("<Configure>", lambda _e: self._draw_break_bar())
        tk.Frame(self.root, bg=BORDER, height=1).pack(side="top", fill="x")
        if self._preview_fixture is not None:
            self.preview_banner = tk.Label(
                self.root,
                text=(
                    "PREVIEW FIXTURE  ·  Simulated telemetry for UI review only — "
                    "not connected to RuneLite and no game actions can be started."
                ),
                bg=ACCENT_SURFACE,
                fg=ACCENT,
                font=(UI_FONT, 9, "bold"),
                anchor="w",
                padx=16,
                pady=5,
            )
            self.preview_banner.pack(side="top", fill="x")

    # ---------------------------------------------------------- activity rail
    def _build_activity_rail(self) -> None:
        """Compact vertical OSRS activity rail, fixed beside the workspace."""
        self.activity_rail = tk.Frame(
            self.workspace_shell,
            bg=SURFACE_ALT,
            width=68,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.activity_rail.pack(side="left", fill="y")
        self.activity_rail.pack_propagate(False)
        rail_inner = tk.Frame(self.activity_rail, bg=SURFACE_ALT)
        rail_inner.pack(fill="x", padx=6, pady=(8, 8))
        for spec in self.specs:
            label = ACTIVITY_RAIL_LABELS.get(spec.id, spec.id[:5].title())
            icon_name = ACTIVITY_RAIL_ICONS.get(spec.id)
            photo = None
            if icon_name:
                path = SKILL_ICON_DIR / f"{icon_name}.png"
                if path.is_file():
                    try:
                        source = tk.PhotoImage(file=str(path))
                        photo = tk.PhotoImage(width=25, height=25)
                        offset_x = max(0, (25 - source.width()) // 2)
                        offset_y = max(0, (25 - source.height()) // 2)
                        photo.tk.call(
                            photo,
                            "copy",
                            source,
                            "-from",
                            0,
                            0,
                            source.width(),
                            source.height(),
                            "-to",
                            offset_x,
                            offset_y,
                        )
                        self._rail_images[spec.id] = photo
                    except tk.TclError:
                        photo = None
            if photo is None:
                photo = tk.PhotoImage(width=25, height=25)
                self._rail_images[spec.id] = photo
            button = tk.Button(
                rail_inner,
                text=label,
                image=photo,
                compound="top",
                command=lambda activity_id=spec.id: self._on_rail_activity(activity_id),
                bg=SURFACE_ALT,
                fg=MUTED,
                activebackground=RAISED,
                activeforeground=FG,
                disabledforeground=MUTED,
                relief="flat",
                bd=0,
                highlightthickness=1,
                highlightbackground=SURFACE_ALT,
                highlightcolor=ACCENT,
                font=(UI_FONT, 8, "bold"),
                padx=3,
                pady=4,
                cursor="hand2",
                takefocus=1,
            )
            button.pack(fill="x", pady=(0, 5))
            button.bind(
                "<Return>",
                lambda _event, widget=button: (
                    widget.invoke() if widget["state"] != "disabled" else None
                ),
            )
            button.bind(
                "<space>",
                lambda _event, widget=button: (
                    widget.invoke() if widget["state"] != "disabled" else None
                ),
            )
            self.activity_rail_buttons[spec.id] = button
        self._update_activity_rail()

    def _update_activity_rail(self) -> None:
        spec = self.spec
        current_id = spec.id if spec is not None else ""
        locked = bool(
            self._session_active()
            or getattr(self, "_preview_fixture", None) is not None
            or getattr(self, "_rail_locked", False)
        )
        for activity_id, button in self.activity_rail_buttons.items():
            selected = activity_id == current_id
            state = "disabled" if locked else "normal"
            try:
                button.configure(
                    state=state,
                    bg=ACCENT_SURFACE if selected else SURFACE_ALT,
                    fg=ACCENT if selected else MUTED,
                    disabledforeground=ACCENT if selected else MUTED,
                    activebackground=RAISED if not selected else ACCENT_SURFACE,
                    highlightbackground=(BORDER_STRONG if selected else SURFACE_ALT),
                )
            except tk.TclError:
                pass

    def _on_rail_activity(self, activity_id: str) -> None:
        if getattr(self, "_preview_fixture", None) is not None:
            self._update_activity_rail()
            return
        if self._session_active():
            self._append_log(
                "Stop the current session before changing activity.",
                level="WARN",
                source="Session",
            )
            self._update_activity_rail()
            return
        spec = next((item for item in self.specs if item.id == activity_id), None)
        if spec is None or (self.spec is not None and spec.id == self.spec.id):
            return
        self._activity_var.set(self._activity_label_by_id.get(spec.id, spec.name))
        self._on_activity_selected()

    # -------------------------------------------------------------- dashboard
    def _build_dashboard(self) -> None:
        self.main_frame.pack(fill="both", expand=True)
        self.body_frame = tk.Frame(self.main_frame, bg=BG)
        self.body_frame.pack(fill="both", expand=True, padx=16, pady=(12, 16))
        self._build_setup_band()
        self.left_column = tk.Frame(self.body_frame, bg=BG)
        self.left_column.pack(fill="both", expand=True, pady=(12, 0))
        self._build_state_card()
        self._build_activity_card()
        self._build_review_card()
        self._build_workspace()
        self._apply_responsive_layout(1260)

    def _build_setup_band(self) -> None:
        """Top-of-page setup band: activity options and antiban settings."""
        self.setup_band = tk.Frame(self.body_frame, bg=BG)
        self.setup_band.pack(fill="x")
        header = tk.Frame(self.setup_band, bg=BG)
        header.pack(fill="x", pady=(0, 7))
        tk.Label(
            header,
            text="Session setup",
            bg=BG,
            fg=FG,
            font=(UI_FONT, 12, "bold"),
        ).pack(side="left")
        _info_button(
            header,
            lambda: self._show_help(
                "Session setup",
                "Activity options, antiban timing and the RuneLite client are "
                "kept at the top of the dashboard. Values save to "
                "gui_settings.json on change/focus loss and on Start; validation "
                "is unchanged. Use the RuneLite client button to choose a window "
                "or bind a process ID.",
            ),
            bg=BG,
        ).pack(side="left", padx=(6, 0))
        tk.Label(
            header,
            text="Activity, antiban and the RuneLite client live here before monitoring.",
            bg=BG,
            fg=MUTED,
            font=(UI_FONT, 9),
        ).pack(side="left", padx=(10, 0))
        self.setup_client_button = self._button(
            header,
            "RuneLite client…",
            self._open_client_dialog,
            bg=FIELD,
            active=FIELD_HOVER,
            font_size=9,
            padx=10,
            pady=4,
        )
        self.setup_client_button.pack(side="right")

        self.setup_grid = tk.Frame(self.setup_band, bg=BG)
        self.setup_grid.pack(fill="x")
        self.config_column = self.setup_grid
        self.options_section = CollapsibleSection(
            self.setup_grid,
            "Activity configuration",
            open=True,
            info_command=self._show_activity_info,
            on_change=self._schedule_canvas_sync,
        )
        self.options_content = tk.Frame(self.options_section.content, bg=PANEL)
        self.options_content.pack(fill="x")
        self.antiban_section = CollapsibleSection(
            self.setup_grid,
            "Antiban & timing",
            open=False,
            info_command=self._show_antiban_info,
            on_change=self._schedule_canvas_sync,
        )
        self.antiban_content = tk.Frame(self.antiban_section.content, bg=PANEL)
        self.antiban_content.pack(fill="x")

    def _apply_responsive_layout(self, width: int) -> None:
        if not hasattr(self, "setup_grid"):
            return
        effective = int(width or 0)
        if effective <= 0:
            effective = 1260
        stacked = effective < 1080
        if self._layout_stacked == stacked:
            return
        self._layout_stacked = stacked
        self.options_section.frame.grid_forget()
        self.antiban_section.frame.grid_forget()
        self.setup_grid.columnconfigure(0, weight=1, uniform="setup")
        if stacked:
            self.setup_grid.columnconfigure(1, weight=0, uniform="")
            self.options_section.frame.grid(
                row=0, column=0, sticky="ew", padx=0, pady=0
            )
            self.antiban_section.frame.grid(
                row=1, column=0, sticky="ew", padx=0, pady=(8, 0)
            )
        else:
            self.setup_grid.columnconfigure(1, weight=1, uniform="setup")
            self.options_section.frame.grid(
                row=0, column=0, sticky="new", padx=(0, 8), pady=0
            )
            self.antiban_section.frame.grid(
                row=0, column=1, sticky="new", padx=(8, 0), pady=0
            )

    def _build_state_card(self) -> None:
        card = self._panel(self.left_column)
        card.pack(fill="x", pady=(8, 0))
        title_row = tk.Frame(card, bg=PANEL)
        title_row.pack(fill="x", padx=16, pady=(8, 0))
        tk.Label(
            title_row,
            text="Session state",
            bg=PANEL,
            fg=FG,
            font=(UI_FONT, 10, "bold"),
        ).pack(side="left")
        _info_button(
            title_row,
            lambda: self._show_help(
                "Session state & runtime health",
                "Lifecycle, phase, current operation, state age and runtime "
                "health are shown independently. State age is the time since "
                "the latest runtime Telemetry state change (state_change / "
                "session_start in the session journal; fallback "
                "status.updated_epoch), not activity progress age. A fresh "
                "heartbeat never marks stalled progress, a stale feed or a "
                "disconnected client healthy.",
            ),
            bg=PANEL,
        ).pack(side="left", padx=(6, 0))
        self.stats_label = tk.Label(
            title_row,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="e",
            justify="right",
            wraplength=460,
        )
        self.stats_label.pack(side="right")
        grid = tk.Frame(card, bg=PANEL)
        grid.pack(fill="x", padx=16, pady=(5, 2))
        for column, weight in ((0, 1), (1, 1), (2, 2), (3, 1), (4, 1)):
            grid.columnconfigure(column, weight=weight)

        def field(column: int, label: str) -> tk.Label:
            box = tk.Frame(grid, bg=PANEL)
            box.grid(row=0, column=column, sticky="nw", padx=(0, 12))
            tk.Label(
                box,
                text=label,
                bg=PANEL,
                fg=MUTED,
                font=(UI_FONT, 8, "bold"),
            ).pack(anchor="w")
            value = tk.Label(
                box,
                text="—",
                bg=PANEL,
                fg=FG,
                font=(UI_FONT, 10, "bold"),
                anchor="w",
                justify="left",
                wraplength=190 if column == 2 else 150,
            )
            value.pack(anchor="w", pady=(1, 0))
            return value

        self.lifecycle_value = field(0, "LIFECYCLE")
        self.phase_value = field(1, "PHASE")
        self.operation_value = field(2, "CURRENT OPERATION")
        self.state_duration_value = field(3, "LIFECYCLE STATE AGE")
        self.health_value = field(4, "RUNTIME HEALTH")
        self.health_reason_label = tk.Label(
            card,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9),
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self._reason_visible = False

    def _build_activity_card(self) -> None:
        card = self._panel(self.left_column)
        card.pack(fill="x", pady=(8, 0))
        identity = tk.Frame(card, bg=PANEL)
        identity.pack(fill="x", padx=16, pady=(9, 0))
        self.activity_identity_name = tk.Label(
            identity,
            text="",
            bg=PANEL,
            fg=ACCENT,
            font=(UI_FONT, 11, "bold"),
            anchor="w",
        )
        self.activity_identity_name.pack(anchor="w")
        self.activity_identity_tagline = tk.Label(
            identity,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="w",
            justify="left",
        )
        self.activity_identity_tagline.pack(anchor="w", pady=(2, 0))
        header = tk.Frame(card, bg=PANEL)
        header.pack(fill="x", padx=16, pady=(7, 2))
        icon_box = tk.Frame(
            header,
            bg=SURFACE_ALT,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        icon_box.pack(side="left")
        self.skill_icon_label = tk.Label(
            icon_box,
            text="—",
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(UI_FONT, 9, "bold"),
            width=5,
            height=2,
            compound="center",
        )
        self.skill_icon_label.pack(padx=3, pady=3)
        names = tk.Frame(header, bg=PANEL)
        names.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.skill_name_label = tk.Label(
            names,
            text="Activity",
            bg=PANEL,
            fg=FG,
            font=(UI_FONT, 12, "bold"),
            anchor="w",
        )
        self.skill_name_label.pack(anchor="w")
        self.skill_level_label = tk.Label(
            names,
            text="Level unavailable",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="w",
        )
        self.skill_level_label.pack(anchor="w", pady=(1, 0))
        self.skill_pct_label = tk.Label(
            header,
            text="—",
            bg=PANEL,
            fg=ACCENT,
            font=(UI_FONT, 10, "bold"),
        )
        self.skill_pct_label.pack(side="right", anchor="e")
        self.xp_bar = tk.Canvas(
            card,
            height=8,
            bg=THEME["inactive_surface"],
            highlightthickness=0,
            bd=0,
        )
        self.xp_bar.pack(fill="x", padx=16, pady=(6, 3))
        self.xp_bar.bind("<Configure>", lambda _e: self._draw_xp_bar())
        self.xp_progress_label = tk.Label(
            card,
            text="XP telemetry unavailable",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.xp_progress_label.pack(fill="x", padx=16)
        stats = tk.Frame(card, bg=PANEL)
        stats.pack(fill="x", padx=16, pady=(5, 9))
        for column in range(3):
            stats.columnconfigure(column, weight=1, uniform="stat")

        def stat(
            column: int, title: str, help_title: str | None = None, help_text: str = ""
        ) -> tk.Label:
            box = tk.Frame(stats, bg=PANEL)
            box.grid(row=0, column=column, sticky="w", padx=(0, 12))
            title_row = tk.Frame(box, bg=PANEL)
            title_row.pack(anchor="w")
            title_label = tk.Label(
                title_row,
                text=title,
                bg=PANEL,
                fg=MUTED,
                font=(UI_FONT, 8),
            )
            title_label.pack(side="left")
            self._stat_title_labels = getattr(self, "_stat_title_labels", {})
            self._stat_title_labels[column] = title_label
            if help_title:
                _info_button(
                    title_row,
                    lambda t=help_title, m=help_text: self._show_help(t, m),
                    bg=PANEL,
                ).pack(side="left", padx=(4, 0))
            value = tk.Label(
                box,
                text="—",
                bg=PANEL,
                fg=FG,
                font=(UI_FONT, 12, "bold"),
            )
            value.pack(anchor="w", pady=(1, 0))
            return value

        self.xp_gain_value = stat(
            0,
            "SESSION XP",
            "Session XP",
            "Current skill XP minus the session-start baseline. If no "
            "baseline is supplied the value stays Unavailable rather than "
            "inventing a session total.",
        )
        self.xp_rate_value = stat(
            1,
            "XP / HR",
            "XP per hour",
            "Session XP divided by total elapsed time (including inactive "
            "and break time). This is not an active-only rate.",
        )
        self.count_value_label = stat(2, "KILLS")
        self.extra_skills_frame = tk.Frame(card, bg=PANEL)
        self.extra_skills_frame.pack(fill="x", padx=16, pady=(0, 8))

    def _build_review_card(self) -> None:
        self.review_card = self._panel(self.left_column)
        header = tk.Frame(self.review_card, bg=PANEL)
        header.pack(fill="x", padx=16, pady=(8, 0))
        self.review_title_label = tk.Label(
            header,
            text="SESSION REVIEW",
            bg=PANEL,
            fg=OK_COLOR,
            font=(UI_FONT, 10, "bold"),
            anchor="w",
        )
        self.review_title_label.pack(side="left")
        self.review_hint_label = tk.Label(
            header,
            text="Review final results, then configure or Start another session.",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="e",
        )
        self.review_hint_label.pack(side="right")
        metrics_row = tk.Frame(self.review_card, bg=PANEL)
        metrics_row.pack(fill="x", padx=16, pady=(5, 2))
        for column in range(6):
            metrics_row.columnconfigure(column, weight=1, uniform="review")
        self.review_metric_labels: list[tuple[tk.Label, tk.Label]] = []
        for column in range(6):
            box = tk.Frame(metrics_row, bg=PANEL)
            box.grid(row=0, column=column, sticky="w", padx=(0, 10))
            title = tk.Label(
                box,
                text="",
                bg=PANEL,
                fg=MUTED,
                font=(UI_FONT, 8),
                anchor="w",
            )
            title.pack(anchor="w")
            value = tk.Label(
                box,
                text="—",
                bg=PANEL,
                fg=FG,
                font=(UI_FONT, 10, "bold"),
                anchor="w",
                justify="left",
                wraplength=150,
            )
            value.pack(anchor="w", pady=(1, 0))
            self.review_metric_labels.append((title, value))
        self.review_detail_label = tk.Label(
            self.review_card,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.review_detail_label.pack(fill="x", padx=16, pady=(1, 8))

    def _render_review(self, view: SessionView) -> None:
        card = getattr(self, "review_card", None)
        if card is None:
            return
        show = view.flow_stage == "review"
        try:
            if show:
                metrics = review_metrics(view)
                self.review_title_label.configure(
                    text=f"SESSION REVIEW · {view.lifecycle_label.upper()}",
                    fg=OK_COLOR
                    if view.lifecycle == "completed"
                    else (DANGER if view.lifecycle == "error" else ACCENT),
                )
                for index, (title_label, value_label) in enumerate(
                    self.review_metric_labels
                ):
                    if index < len(metrics):
                        metric = metrics[index]
                        title_label.configure(text=metric.label.upper())
                        value_label.configure(
                            text=metric.value,
                            fg=TONE_COLORS.get(metric.tone, FG),
                        )
                    else:
                        title_label.configure(text="")
                        value_label.configure(text="")
                details: list[str] = []
                if view.progress_description or view.progress_note:
                    age_text = (
                        f" ({format_age(view.progress_age_s)} ago)"
                        if view.progress_age_s is not None
                        else ""
                    )
                    details.append(
                        "Last verified progress: "
                        f"{view.progress_description or view.progress_note}{age_text}"
                    )
                else:
                    details.append("No verified progress was recorded in this session.")
                if view.reason:
                    details.append(f"Reason: {view.reason}")
                elif view.last_error:
                    details.append(f"Last error: {view.last_error}")
                else:
                    details.append("No runtime errors recorded.")
                details.append(
                    "Existing session journal/status remain available in Diagnostics."
                )
                self.review_detail_label.configure(text=" · ".join(details))
                if not self._review_visible:
                    self.review_card.pack(
                        fill="x",
                        pady=(8, 0),
                        before=self.workspace_panel,
                    )
                    self._review_visible = True
                    self._schedule_canvas_sync()
            elif self._review_visible:
                self.review_card.pack_forget()
                self._review_visible = False
                self._schedule_canvas_sync()
        except tk.TclError:
            pass

    def _build_workspace(self) -> None:
        panel = self._panel(self.left_column)
        self.workspace_panel = panel
        panel.pack(fill="both", expand=True, pady=(8, 0))
        self.bottom_tabs = ttk.Notebook(panel, style="Dashboard.TNotebook")
        self.bottom_tabs.pack(fill="both", expand=True, padx=2, pady=2)
        log_tab = tk.Frame(self.bottom_tabs, bg=SURFACE_ALT)
        diag_tab = tk.Frame(self.bottom_tabs, bg=SURFACE_ALT)
        self.bottom_tabs.add(log_tab, text="Activity log")
        self.bottom_tabs.add(diag_tab, text="Diagnostics")
        self._build_log_tab(log_tab)
        self._build_diagnostics_tab(diag_tab)

    def _build_log_tab(self, parent: tk.Frame) -> None:
        toolbar = tk.Frame(parent, bg=SURFACE_ALT)
        toolbar.pack(fill="x", padx=10, pady=(8, 4))
        filters = tk.Frame(toolbar, bg=SURFACE_ALT)
        filters.pack(fill="x")
        tk.Label(
            filters, text="Severity", bg=SURFACE_ALT, fg=MUTED, font=(UI_FONT, 9)
        ).pack(side="left")
        self.log_level_combo = ttk.Combobox(
            filters,
            textvariable=self._log_level_var,
            values=("All levels", "INFO", "DEBUG", "WARN", "ERROR"),
            state="readonly",
            width=10,
            font=(UI_FONT, 9),
        )
        self.log_level_combo.pack(side="left", padx=(4, 10))
        self.log_level_combo.bind("<<ComboboxSelected>>", self._on_log_filter_changed)
        tk.Label(
            filters, text="Source", bg=SURFACE_ALT, fg=MUTED, font=(UI_FONT, 9)
        ).pack(side="left")
        self.log_source_combo = ttk.Combobox(
            filters,
            textvariable=self._log_source_var,
            values=("All sources",),
            state="readonly",
            width=12,
            font=(UI_FONT, 9),
        )
        self.log_source_combo.pack(side="left", padx=(4, 10))
        self.log_source_combo.bind("<<ComboboxSelected>>", self._on_log_filter_changed)
        tk.Label(
            filters, text="Search", bg=SURFACE_ALT, fg=MUTED, font=(UI_FONT, 9)
        ).pack(side="left")
        self.log_search_entry = tk.Entry(
            filters,
            textvariable=self._log_search_var,
            bg=FIELD,
            fg=FG,
            insertbackground=FG,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            font=(UI_FONT, 9),
        )
        self.log_search_entry.pack(side="left", fill="x", expand=True, padx=(4, 0))
        self._log_search_var.trace_add(
            "write", lambda *_a: self._schedule_log_refresh()
        )

        actions = tk.Frame(toolbar, bg=SURFACE_ALT)
        actions.pack(fill="x", pady=(6, 0))
        self.log_copy_button = self._button(
            actions,
            "Copy",
            self._copy_logs,
            bg=FIELD,
            active=RAISED,
            font_size=8,
            padx=8,
            pady=3,
        )
        self.log_copy_button.pack(side="left")
        self.log_export_button = self._button(
            actions,
            "Export JSON",
            self._export_logs_dialog,
            bg=FIELD,
            active=RAISED,
            font_size=8,
            padx=8,
            pady=3,
        )
        self.log_export_button.pack(side="left", padx=(6, 0))
        self.log_clear_button = self._button(
            actions,
            "Clear view",
            self._clear_log_view,
            bg=FIELD,
            active=RAISED,
            font_size=8,
            padx=8,
            pady=3,
        )
        self.log_clear_button.pack(side="left", padx=(6, 0))
        tk.Label(
            actions,
            textvariable=self._log_count_var,
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(UI_FONT, 8),
        ).pack(side="right")

        tree_frame = tk.Frame(parent, bg=SURFACE_ALT)
        tree_frame.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.log_tree = ttk.Treeview(
            tree_frame,
            columns=("time", "level", "source", "message"),
            show="headings",
            height=6,
            selectmode="browse",
            style="Dashboard.Treeview",
        )
        self.log_tree.heading("time", text="Time")
        self.log_tree.heading("level", text="Severity")
        self.log_tree.heading("source", text="Source")
        self.log_tree.heading("message", text="Message")
        self.log_tree.column("time", width=76, minwidth=70, anchor="w", stretch=False)
        self.log_tree.column("level", width=62, minwidth=56, anchor="w", stretch=False)
        self.log_tree.column(
            "source", width=104, minwidth=80, anchor="w", stretch=False
        )
        self.log_tree.column(
            "message", width=420, minwidth=160, anchor="w", stretch=True
        )
        self.log_tree.tag_configure("INFO", foreground=BLUE)
        self.log_tree.tag_configure("DEBUG", foreground=MUTED)
        self.log_tree.tag_configure("WARN", foreground=WARN)
        self.log_tree.tag_configure("ERROR", foreground=DANGER)
        log_scroll = ttk.Scrollbar(
            tree_frame, orient="vertical", command=self.log_tree.yview
        )
        self.log_tree.configure(yscrollcommand=log_scroll.set)
        self.log_tree.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")
        self.log_tree.bind("<<TreeviewSelect>>", self._on_log_selected)
        self.log_detail_var = tk.StringVar(
            value="Select an event for full timestamp, session and operation details."
        )
        tk.Label(
            parent,
            textvariable=self.log_detail_var,
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="w",
            justify="left",
            wraplength=760,
        ).pack(fill="x", padx=10, pady=(0, 6))

    def _build_diagnostics_tab(self, parent: tk.Frame) -> None:
        self.diag_source_label = tk.Label(
            parent,
            text="OpenCVBot observability + Target Lens feed",
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="w",
            justify="left",
            wraplength=700,
        )
        self.diag_source_label.pack(fill="x", padx=10, pady=(8, 2))
        self.diag_rows_frame = tk.Frame(parent, bg=SURFACE_ALT)
        self.diag_rows_frame.pack(fill="both", expand=True, padx=10, pady=(2, 4))
        self.diag_rows_frame.columnconfigure(0, weight=0, minsize=160)
        self.diag_rows_frame.columnconfigure(1, weight=1)
        controls = tk.Frame(parent, bg=SURFACE_ALT)
        controls.pack(fill="x", padx=10, pady=(0, 8))
        self.diag_copy_button = self._button(
            controls,
            "Copy summary",
            self._copy_diagnostics,
            bg=FIELD,
            active=RAISED,
            font_size=8,
            padx=8,
            pady=3,
        )
        self.diag_copy_button.pack(side="left")
        self.diag_export_button = self._button(
            controls,
            "Export diagnostics",
            self._export_diagnostics_dialog,
            bg=FIELD,
            active=RAISED,
            font_size=8,
            padx=10,
            pady=3,
        )
        self.diag_export_button.pack(side="left", padx=(6, 0))
        tk.Label(
            controls,
            text="Read-only diagnostics — no recovery actions",
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(UI_FONT, 8),
        ).pack(side="right")

    # -------------------------------------------------------- client dialog
    def _build_client_dialog(self) -> None:
        """Build the hidden RuneLite client dialog opened from the top bar."""
        dlg = tk.Toplevel(self.root)
        dlg.withdraw()
        self._client_dialog = dlg
        dlg.title("RuneLite client & connection")
        dlg.configure(bg=PANEL)
        dlg.resizable(False, False)
        dlg.protocol("WM_DELETE_WINDOW", self._close_client_dialog)
        dlg.bind("<Escape>", lambda _event: self._close_client_dialog())

        shell = tk.Frame(dlg, bg=PANEL)
        shell.pack(fill="both", expand=True, padx=16, pady=14)
        title_row = tk.Frame(shell, bg=PANEL)
        title_row.pack(fill="x")
        tk.Label(
            title_row,
            text="RuneLite client & connection",
            bg=PANEL,
            fg=ACCENT,
            font=(UI_FONT, 12, "bold"),
        ).pack(side="left")
        _info_button(
            title_row,
            self._show_client_info,
            bg=PANEL,
        ).pack(side="right")
        tk.Label(
            shell,
            text=(
                "Choose a visible RuneLite window or bind its PID. The bound "
                "client is saved and used for the Target Lens feed filter."
            ),
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9),
            anchor="w",
            justify="left",
            wraplength=560,
        ).pack(fill="x", pady=(4, 8))
        self.main_window_label = tk.Label(
            shell,
            text="Checking RuneLite…",
            bg=SURFACE_ALT,
            fg=FG,
            font=(UI_FONT, 9),
            anchor="w",
            justify="left",
            wraplength=544,
            padx=10,
            pady=8,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.main_window_label.pack(fill="x")
        self._window_labels.append(self.main_window_label)

        tk.Label(
            shell,
            text="Visible RuneLite windows",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8, "bold"),
        ).pack(anchor="w", pady=(12, 3))
        combo_row = tk.Frame(shell, bg=PANEL)
        combo_row.pack(fill="x")
        self.client_combo = ttk.Combobox(
            combo_row,
            textvariable=self._client_var,
            state="disabled",
            width=52,
            font=(UI_FONT, 9),
        )
        self.client_combo.pack(side="left", fill="x", expand=True)
        self.client_combo.bind("<<ComboboxSelected>>", self._on_client_selected)
        self.client_refresh_button = ttk.Button(
            combo_row,
            text="Refresh",
            style="Small.TButton",
            command=self._on_client_refresh,
        )
        self.client_refresh_button.pack(side="left", padx=(8, 0))

        tk.Label(
            shell,
            text="Bind by PID",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8, "bold"),
        ).pack(anchor="w", pady=(12, 3))
        pid_row = tk.Frame(shell, bg=PANEL)
        pid_row.pack(fill="x")
        self.client_pid_var = tk.StringVar(value="")
        self.client_pid_entry = tk.Entry(
            pid_row,
            textvariable=self.client_pid_var,
            width=16,
            bg=FIELD,
            fg=FG,
            disabledbackground=SURFACE_ALT,
            disabledforeground=MUTED,
            insertbackground=FG,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER_STRONG,
            highlightcolor=ACCENT,
            font=(MONO_FONT, 10),
        )
        self.client_pid_entry.pack(side="left")
        self.client_pid_entry.bind("<Return>", lambda _event: self._on_bind_pid())
        self.client_bind_button = self._button(
            pid_row,
            "Bind PID",
            self._on_bind_pid,
            bg=FIELD,
            active=FIELD_HOVER,
            font_size=9,
            padx=12,
            pady=4,
        )
        self.client_bind_button.pack(side="left", padx=(8, 0))
        tk.Label(
            pid_row,
            text="Use when more than one client is open.",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
        ).pack(side="left", padx=(10, 0))
        self._client_feedback_var = tk.StringVar(value="")
        self._client_feedback_label = tk.Label(
            shell,
            textvariable=self._client_feedback_var,
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9),
            anchor="w",
            justify="left",
            wraplength=560,
        )
        self._client_feedback_label.pack(fill="x", pady=(6, 0))

        tk.Frame(shell, bg=BORDER, height=1).pack(fill="x", pady=(12, 10))
        login_row = tk.Frame(shell, bg=PANEL)
        login_row.pack(fill="x")
        self.login_button = self._button(
            login_row,
            "Log in to game",
            self._on_login,
            bg=BLUE,
            active=BLUE,
            font_size=9,
            padx=12,
            pady=5,
        )
        self.login_button.pack(side="left")
        self.login_status_label = tk.Label(
            login_row,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="w",
            justify="left",
            wraplength=410,
        )
        self.login_status_label.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.assets_label = tk.Label(
            shell,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
            anchor="w",
            justify="left",
            wraplength=560,
        )
        self.assets_label.pack(fill="x", pady=(10, 0))
        footer = tk.Frame(shell, bg=PANEL)
        footer.pack(fill="x", pady=(12, 0))
        tk.Label(
            footer,
            text="Target Lens is read-only; opening the panel never launches RuneLite.",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 8),
        ).pack(side="left")
        close_button = self._button(
            footer,
            "Close",
            self._close_client_dialog,
            bg=FIELD,
            active=FIELD_HOVER,
            font_size=9,
            padx=14,
            pady=5,
        )
        close_button.pack(side="right")

    def _client_dialog_exists(self) -> bool:
        dlg = getattr(self, "_client_dialog", None)
        if dlg is None:
            return False
        try:
            return bool(dlg.winfo_exists())
        except tk.TclError:
            return False

    def _open_client_dialog(self) -> None:
        if not self._client_dialog_exists():
            self._build_client_dialog()
        dlg = self._client_dialog
        assert dlg is not None
        if self._preview_fixture is None:
            self._refresh_clients()
        else:
            self._refresh_clients_placeholder()
        self._refresh_status()
        self._refresh_assets_label()
        info = self.bound_client()
        if info is not None:
            self.client_pid_var.set(str(info["pid"]))
        self._set_client_feedback("", MUTED)
        try:
            visible_root = self.root.state() != "withdrawn"
            dlg.transient(self.root if visible_root else "")
        except tk.TclError:
            pass
        dlg.deiconify()
        dlg.lift()
        try:
            self.root.update_idletasks()
            x = self.root.winfo_rootx() + max(24, (self.root.winfo_width() - 620) // 2)
            y = self.root.winfo_rooty() + max(24, (self.root.winfo_height() - 420) // 3)
            dlg.geometry(f"+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            pass
        if self._preview_fixture is None:
            self.client_combo.focus_set()
        else:
            dlg.focus_set()

    def _close_client_dialog(self) -> None:
        dlg = getattr(self, "_client_dialog", None)
        if dlg is not None:
            try:
                dlg.withdraw()
            except tk.TclError:
                pass
        try:
            self.connection_label.focus_set()
        except (AttributeError, tk.TclError):
            pass

    def _set_client_feedback(self, text: str, color: str = MUTED) -> None:
        var = getattr(self, "_client_feedback_var", None)
        label = getattr(self, "_client_feedback_label", None)
        if var is None or label is None:
            return
        try:
            var.set(str(text or ""))
            label.configure(fg=color)
        except tk.TclError:
            pass

    def _on_bind_pid(self) -> None:
        self._bind_client_pid(self.client_pid_var.get())

    # ------------------------------------------------------------- bot switch
    def _update_activity_header_icon(self) -> None:
        label = getattr(self, "activity_header_icon", None)
        if label is None:
            return
        spec = self.spec
        icon_key = ACTIVITY_HEADER_ICONS.get(spec.id if spec is not None else "", "")
        path = SKILL_ICON_DIR / f"{icon_key}.png" if icon_key else None
        photo = None
        if path is not None and path.is_file():
            cache_key = f"{path}:header"
            photo = self._skill_images.get(cache_key)
            if photo is None:
                try:
                    photo = tk.PhotoImage(file=str(path))
                    self._skill_images[cache_key] = photo
                except tk.TclError:
                    photo = None
        if photo is not None:
            self._activity_header_photo = photo
            try:
                label.configure(image=photo, text="", width=25, height=25, fg=MUTED)
            except tk.TclError:
                pass
            return
        self._activity_header_photo = None
        initials = (
            ("TR" if spec is not None and spec.id == "travel" else "QU")
            if spec is not None
            else "—"
        )
        try:
            label.configure(image="", text=initials, width=3, height=1, fg=ACCENT)
        except tk.TclError:
            pass

    def _set_activity_locked(self, locked: bool) -> None:
        combo = getattr(self, "activity_combo", None)
        if combo is None:
            return
        try:
            combo.configure(
                state="disabled"
                if locked or self._preview_fixture is not None
                else "readonly"
            )
        except tk.TclError:
            pass
        self._rail_locked = bool(locked)
        self._update_activity_rail()

    def _on_activity_selected(self, _event: object = None) -> None:
        if self._preview_fixture is not None:
            if self.spec is not None:
                self._activity_var.set(
                    self._activity_label_by_id.get(self.spec.id, self.spec.name)
                )
            return
        if self._session_active():
            if self.spec is not None:
                self._activity_var.set(
                    self._activity_label_by_id.get(self.spec.id, self.spec.name)
                )
            self._append_log(
                "Stop the current session before changing activity.",
                level="WARN",
                source="Session",
            )
            return
        spec = self._activity_by_label.get(self._activity_var.get())
        if spec is None:
            return
        if self.spec is not None and spec.id == self.spec.id:
            return
        self._save_settings()
        self._select_bot(spec)

    def _select_bot(self, spec: BotSpec) -> None:
        if self._session_active() and self.spec is not None and spec.id != self.spec.id:
            messagebox.showinfo(
                "Session active", "Stop the session before switching activities."
            )
            return
        previous = self.spec
        self.spec = spec
        label = self._activity_label_by_id.get(spec.id, spec.name)
        self._activity_var.set(label)
        self._update_activity_header_icon()
        self._update_activity_rail()
        if hasattr(self, "options_content"):
            for child in self.options_content.winfo_children():
                child.destroy()
        self.option_vars = {}
        self.option_widgets = {}
        if hasattr(self, "options_content"):
            self._build_activity_options(spec)
        if hasattr(self, "antiban_content"):
            for child in self.antiban_content.winfo_children():
                child.destroy()
            self._build_antiban_content(spec)
        if (
            not self._initializing
            and self._preview_fixture is None
            and previous is not None
            and previous.id != spec.id
        ):
            self._append_log(
                f"Loaded activity: {spec.name}",
                level="INFO",
                source="Config",
            )
        if hasattr(self, "elapsed_label"):
            self._refresh_dashboard()

    def _build_activity_options(self, spec: BotSpec) -> None:
        parent = self.options_content
        for row, field in enumerate(spec.options):
            self._option_row(parent, row, field)
        if spec.id == "travel":
            self._recorder_button_row(
                parent,
                len(spec.options),
                "●  Record new route",
                "Record: walk from city A to city B using the minimap (real mouse); F9 stops",
                kind="route",
                refresh_key="route",
                accent=BLUE,
            )
        if spec.id in ("woodcutting", "travel"):
            tk.Button(
                parent,
                text="Refresh choices",
                command=self._refresh_option_choices,
                bg=FIELD,
                fg=FG,
                activebackground=RAISED,
                activeforeground=FG,
                relief="flat",
                font=(UI_FONT, 8),
                padx=8,
                pady=3,
                cursor="hand2",
                bd=0,
            ).pack(anchor="w", pady=(8, 0))

    def _option_row(self, parent: tk.Misc, row: int, field: OptionField) -> None:
        saved_options: dict[str, Any] = {}
        raw_options = self._settings.get("options")
        if isinstance(raw_options, dict) and self.spec is not None:
            entry = raw_options.get(self.spec.id)
            if isinstance(entry, dict):
                saved_options = entry
        saved_value = saved_options.get(field.key, field.default)
        line = tk.Frame(parent, bg=PANEL)
        line.pack(fill="x", pady=4)
        label_box = tk.Frame(line, bg=PANEL)
        label_box.pack(side="left", fill="x", expand=True)
        tk.Label(
            label_box,
            text=field.label,
            bg=PANEL,
            fg=FG,
            font=(UI_FONT, 9),
            anchor="w",
            justify="left",
            wraplength=190,
        ).pack(side="left", anchor="w")
        if field.help:
            _info_button(
                label_box,
                lambda title=field.label, body=field.help: self._show_help(title, body),
                bg=PANEL,
            ).pack(side="left", anchor="n", padx=(4, 0))
        if field.kind == "bool":
            var: tk.Variable = tk.BooleanVar(value=bool(saved_value))
            ttk.Checkbutton(line, variable=var).pack(side="right", anchor="e")
        elif field.kind == "choice":
            choices = field.resolved_choices()
            var = tk.StringVar()
            combo = ttk.Combobox(
                line,
                textvariable=var,
                state="readonly",
                width=16,
                values=choices,
                font=(UI_FONT, 9),
            )
            default = str(saved_value)
            if default and default in choices:
                var.set(default)
            elif choices:
                var.set(choices[0])
            combo.pack(side="right", anchor="e")
            combo.bind("<<ComboboxSelected>>", lambda _event: self._save_settings())
            self.option_widgets[field.key] = combo
        else:
            var = tk.StringVar(value=str(saved_value))
            entry = tk.Entry(
                line,
                textvariable=var,
                width=min(max(int(field.width or 16), 10), 20),
                bg=FIELD,
                fg=FG,
                insertbackground=FG,
                relief="flat",
                highlightthickness=1,
                highlightbackground=BORDER,
                highlightcolor=ACCENT,
                font=(UI_FONT, 9),
            )
            entry.pack(side="right", anchor="e")
            entry.bind("<FocusOut>", lambda _event: self._save_settings())
            entry.bind("<Return>", lambda _event: self._save_settings())
        self.option_vars[field.key] = var

    def _recorder_button_row(
        self,
        parent: tk.Misc,
        row: int,
        text: str,
        help_text: str,
        *,
        kind: str,
        refresh_key: str,
        accent: str,
    ) -> None:
        line = tk.Frame(parent, bg=PANEL)
        line.pack(fill="x", pady=(10, 0))
        self._button(
            line,
            text,
            lambda: self._open_recorder(kind, refresh_key),
            bg=accent,
            active=accent,
            font_size=8,
            padx=10,
            pady=4,
        ).pack(side="left")
        _info_button(
            line,
            lambda: self._show_help("Route recording", help_text),
            bg=PANEL,
        ).pack(side="left", padx=(6, 0))

    def _entry(
        self,
        parent: tk.Misc,
        var: tk.StringVar,
        width: int = 8,
    ) -> tk.Entry:
        entry = tk.Entry(
            parent,
            textvariable=var,
            width=width,
            bg=FIELD,
            fg=FG,
            insertbackground=FG,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            font=(UI_FONT, 9),
            justify="center",
        )
        entry.bind("<FocusOut>", lambda _event: self._save_settings())
        entry.bind("<Return>", lambda _event: self._save_settings())
        return entry

    def _build_antiban_content(self, spec: BotSpec) -> None:
        parent = self.antiban_content
        saved_run = self._settings.get("run")
        if not isinstance(saved_run, dict):
            saved_run = {}

        def _run_text(key: str, default: str) -> str:
            raw = saved_run.get(key, default)
            return raw if isinstance(raw, str) else str(raw)

        def _saved_break_range(key: str, default: tuple[str, str]) -> tuple[str, str]:
            raw = saved_run.get(key)
            if isinstance(raw, (int, float)):
                raw = str(raw)
            if not isinstance(raw, str) or not raw.strip():
                return default
            text = raw.strip()
            if "-" in text and not text.startswith("-"):
                low_text, _sep, high_text = text.partition("-")
                return low_text.strip() or "0", high_text.strip() or "0"
            try:
                value = float(text)
            except ValueError:
                return default
            if value <= 0:
                return "0", "0"
            return (
                f"{max(1.0, value - 30.0):g}",
                f"{value + 30.0:g}",
            )

        def _run_bool(key: str, default: bool) -> bool:
            raw = saved_run.get(key, default)
            if isinstance(raw, bool):
                return raw
            if isinstance(raw, str):
                return raw.strip().lower() not in {"", "0", "false", "no", "off"}
            return bool(raw)

        details_row = tk.Frame(parent, bg=PANEL)
        details_row.pack(fill="x", pady=(0, 6))
        tk.Label(
            details_row,
            text="Humanisation & break policy",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9, "bold"),
        ).pack(side="left")
        _info_button(
            details_row,
            lambda: self._show_help(
                "Antiban details",
                "\n".join(
                    [
                        *(
                            list(spec.antiban_details)
                            or [
                                "Humanised mouse movement and randomized timing are active for this bot.",
                                "PlayerSense per-account profile is loaded on START.",
                                "Short idle breaks and scheduled long breaks are active.",
                            ]
                        ),
                        "Break ranges are saved per session (after min-to-max minutes, for min-to-max minutes; both 0 = off) and each scheduled break picks a random value inside each range.",
                    ]
                ),
            ),
            bg=PANEL,
        ).pack(side="left", padx=(4, 0))

        mode_saved = _run_text("mode", "cursor")
        self.mode_var = tk.StringVar(
            value=mode_saved if mode_saved in {"cursor", "background"} else "cursor"
        )
        tk.Label(parent, text="Input mode", bg=PANEL, fg=MUTED, font=(UI_FONT, 9)).pack(
            anchor="w", pady=(4, 0)
        )
        ttk.Radiobutton(
            parent,
            text="Cursor — SendInput (moves real mouse)",
            variable=self.mode_var,
            value="cursor",
            command=self._save_settings,
        ).pack(anchor="w", pady=(3, 0))
        ttk.Radiobutton(
            parent,
            text="Background — posted window messages",
            variable=self.mode_var,
            value="background",
            command=self._save_settings,
        ).pack(anchor="w", pady=(1, 0))
        tk.Label(
            parent,
            text="Background mode frees your mouse but is not a lower-risk input method; keep the cursor off RuneLite while it runs.",
            bg=PANEL,
            fg=WARN,
            font=(UI_FONT, 8),
            wraplength=300,
            justify="left",
            anchor="w",
        ).pack(anchor="w", pady=(4, 0))

        after_low, after_high = _saved_break_range("break_after", ("30", "60"))
        for_low, for_high = _saved_break_range("break_for", ("5", "15"))
        self.break_after_min_var = tk.StringVar(value=after_low)
        self.break_after_max_var = tk.StringVar(value=after_high)
        self.break_for_min_var = tk.StringVar(value=for_low)
        self.break_for_max_var = tk.StringVar(value=for_high)
        break_title = tk.Frame(parent, bg=PANEL)
        break_title.pack(fill="x", pady=(10, 0))
        tk.Label(
            break_title,
            text="Scheduled long break",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9, "bold"),
        ).pack(side="left")
        _info_button(
            break_title,
            lambda: self._show_help(
                "Scheduled break",
                "After a random time between the after min/max minutes, the bot logs out for a random duration between the for min/max minutes and logs back in. Both 0 = off. The bot waits for the active fight to clear before logging out.",
            ),
            bg=PANEL,
        ).pack(side="left", padx=(4, 0))
        break_row = tk.Frame(parent, bg=PANEL)
        break_row.pack(fill="x", pady=(4, 0))
        tk.Label(break_row, text="After", bg=PANEL, fg=FG, font=(UI_FONT, 9)).pack(
            side="left"
        )
        self._entry(break_row, self.break_after_min_var, 4).pack(
            side="left", padx=(4, 2)
        )
        tk.Label(break_row, text="to", bg=PANEL, fg=MUTED, font=(UI_FONT, 9)).pack(
            side="left"
        )
        self._entry(break_row, self.break_after_max_var, 4).pack(
            side="left", padx=(2, 4)
        )
        tk.Label(break_row, text="min", bg=PANEL, fg=MUTED, font=(UI_FONT, 9)).pack(
            side="left"
        )
        break_row2 = tk.Frame(parent, bg=PANEL)
        break_row2.pack(fill="x", pady=(4, 0))
        tk.Label(break_row2, text="For", bg=PANEL, fg=FG, font=(UI_FONT, 9)).pack(
            side="left"
        )
        self._entry(break_row2, self.break_for_min_var, 4).pack(
            side="left", padx=(4, 2)
        )
        tk.Label(break_row2, text="to", bg=PANEL, fg=MUTED, font=(UI_FONT, 9)).pack(
            side="left"
        )
        self._entry(break_row2, self.break_for_max_var, 4).pack(
            side="left", padx=(2, 4)
        )
        tk.Label(
            break_row2,
            text="min (both 0 = off)",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9),
        ).pack(side="left")

        self.world_hop_after_break_var = tk.BooleanVar(
            value=_run_bool("world_hop_after_break", False)
        )
        self.world_hop_timer_var = tk.StringVar(value=_run_text("world_hop_timer", "0"))
        hop_title = tk.Frame(parent, bg=PANEL)
        hop_title.pack(fill="x", pady=(10, 0))
        tk.Label(
            hop_title,
            text="World hopping",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9, "bold"),
        ).pack(side="left")
        _info_button(
            hop_title,
            lambda: self._show_help(
                "World hopping",
                "Optionally hop to a different safe world after each scheduled "
                "long break and/or on a fixed timer (minutes, 0 = off). The bot "
                "uses the in-game logout panel world switcher and waits for "
                "combat/logout delay before hopping. Requires the updated "
                "Target Lens plugin jar (restart RuneLite after updating).",
            ),
            bg=PANEL,
        ).pack(side="left", padx=(4, 0))
        ttk.Checkbutton(
            parent,
            text="Hop to a new world after each scheduled break",
            variable=self.world_hop_after_break_var,
            command=self._save_settings,
        ).pack(anchor="w", pady=(4, 0))
        hop_row = tk.Frame(parent, bg=PANEL)
        hop_row.pack(fill="x", pady=(4, 0))
        tk.Label(
            hop_row,
            text="Hop timer: every",
            bg=PANEL,
            fg=FG,
            font=(UI_FONT, 9),
        ).pack(side="left")
        self._entry(hop_row, self.world_hop_timer_var, 5).pack(side="left", padx=(4, 2))
        tk.Label(
            hop_row,
            text="min (0 = off)",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9),
        ).pack(side="left")

        self.idle_after_var = tk.StringVar(value=_run_text("idle_after", "4"))
        self.idle_for_var = tk.StringVar(value=_run_text("idle_for", "15"))
        idle_title = tk.Frame(parent, bg=PANEL)
        idle_title.pack(fill="x", pady=(10, 0))
        tk.Label(
            idle_title,
            text="Short idle break",
            bg=PANEL,
            fg=MUTED,
            font=(UI_FONT, 9, "bold"),
        ).pack(side="left")
        _info_button(
            idle_title,
            lambda: self._show_help(
                "Idle break",
                "Short idle pauses between actions/targets, randomized +/-25% around the configured minutes/seconds (both 0 = off). PlayerSense short-break bias still applies.",
            ),
            bg=PANEL,
        ).pack(side="left", padx=(4, 0))
        idle_row = tk.Frame(parent, bg=PANEL)
        idle_row.pack(fill="x", pady=(4, 0))
        tk.Label(idle_row, text="After", bg=PANEL, fg=FG, font=(UI_FONT, 9)).pack(
            side="left"
        )
        self._entry(idle_row, self.idle_after_var, 4).pack(side="left", padx=(4, 2))
        tk.Label(idle_row, text="min, for", bg=PANEL, fg=MUTED, font=(UI_FONT, 9)).pack(
            side="left"
        )
        self._entry(idle_row, self.idle_for_var, 4).pack(side="left", padx=(2, 2))
        tk.Label(
            idle_row, text="s (0 = off)", bg=PANEL, fg=MUTED, font=(UI_FONT, 9)
        ).pack(side="left")

        self.camera_rotation_var = tk.BooleanVar(
            value=_run_bool("camera_rotation", True)
        )
        camera_row = tk.Frame(parent, bg=PANEL)
        camera_row.pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(
            camera_row,
            text="Occasional camera rotation",
            variable=self.camera_rotation_var,
            command=self._save_settings,
        ).pack(side="left")
        _info_button(
            camera_row,
            lambda: self._show_help(
                "Occasional camera rotation",
                "When not fighting, every ~1-2.5 minutes (random) turn the camera left or right by a random angle up to 180° using the LEFT/RIGHT arrow keys. No up/down pitch tilt. Uncheck to disable.",
            ),
            bg=PANEL,
        ).pack(side="left", padx=(4, 0))

        sense_card = tk.Frame(
            parent, bg=SURFACE_ALT, highlightbackground=BORDER, highlightthickness=1
        )
        sense_card.pack(fill="x", pady=(12, 0))
        sense = load_player_sense(self._current_account_name())
        self._sense_summary_var = tk.StringVar(value=sense.summary())
        tk.Label(
            sense_card,
            text="PLAYERSENSE",
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(UI_FONT, 8, "bold"),
        ).pack(anchor="w", padx=8, pady=(6, 0))
        tk.Label(
            sense_card,
            textvariable=self._sense_summary_var,
            bg=SURFACE_ALT,
            fg=FG,
            font=(UI_FONT, 8),
            wraplength=280,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=8, pady=(2, 0))
        tk.Label(
            sense_card,
            text="Per-account behavioural profile saved in player_sense.json.",
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(UI_FONT, 8),
            wraplength=280,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=8, pady=(2, 0))
        self._button(
            sense_card,
            "Edit PlayerSense...",
            self._open_playersense_dialog,
            font_size=8,
            padx=10,
            pady=4,
        ).pack(anchor="w", padx=8, pady=(6, 8))

    def _back_to_main(self) -> None:
        # Single-session dashboard: there is no separate bot-picker page.
        if self._session_active():
            messagebox.showinfo("Session active", "Stop the session before leaving it.")
            return
        self._save_settings()
        self._show_main()

    def _show_main(self) -> None:
        self.main_frame.pack(fill="both", expand=True)
        self._refresh_assets_label()
        self._refresh_status()
        if hasattr(self, "elapsed_label"):
            self._refresh_dashboard()

    def _refresh_assets_label(self) -> None:
        label = getattr(self, "assets_label", None)
        if label is None:
            return
        words = []
        if self.hover_dir.is_dir():
            words = sorted(
                p.stem
                for p in self.hover_dir.glob("*.png")
                if not p.stem.endswith("_mask") and not p.stem.startswith("_")
            )
        templates = 0
        tdir = self.templates_dir
        if tdir.is_dir():
            templates = sum(1 for p in tdir.glob("goblin_*.png"))
        icons = (
            len(list(SKILL_ICON_DIR.glob("*.png"))) if SKILL_ICON_DIR.is_dir() else 0
        )
        label.configure(
            text=f"Hover templates: {', '.join(words) or 'none'}  ·  "
            f"sprite templates: {templates}  ·  "
            f"skill icons: {icons}  ·  routes: {len(list_macros('route'))}"
        )

    # ------------------------------------------------------------- game clients
    def _refresh_clients_placeholder(self) -> None:
        """Clearly-labelled placeholder for preview mode (no live window scan)."""
        self._clients = []
        self._selected_hwnd = None
        self._target_feed.set_player_name(None)
        self._client_var.set("Preview fixture — simulated connection")
        combo = getattr(self, "client_combo", None)
        if combo is not None:
            try:
                combo.configure(values=("Preview fixture — simulated connection",))
                combo.configure(state="disabled")
            except tk.TclError:
                pass
        try:
            self.client_combo.configure(state="disabled")
            self.login_button.configure(state="disabled")
            self.login_status_label.configure(
                text="Preview fixture — live login disabled", fg=self.UI_WARN
            )
            self.client_pid_entry.configure(state="disabled")
            self.client_bind_button.configure(state="disabled")
            self.client_refresh_button.configure(state="disabled")
            self._set_client_feedback(
                "Preview fixture — client binding is disabled.", self.UI_WARN
            )
        except (AttributeError, tk.TclError):
            pass
        self._refresh_assets_label()

    def _refresh_status(self) -> None:
        if self._preview_fixture is not None:
            text = "Preview fixture — simulated telemetry, not connected to RuneLite"
            color = ACCENT
            short = "● Preview fixture"
            short_color = ACCENT
        else:
            hwnd = self._selected_hwnd
            if hwnd is not None and win32.get_client_rect(hwnd) is None:
                self._refresh_clients()
                hwnd = self._selected_hwnd
            if hwnd is None:
                if self._runelite_note:
                    text = self._runelite_note
                    color = DANGER if self._runelite_note_error else FG
                else:
                    text = (
                        "Game window: not found — start RuneLite and restore it "
                        "(not minimised)"
                    )
                    color = DANGER
                short = "● Disconnected"
                short_color = DANGER
            else:
                rect = win32.get_client_rect(hwnd)
                size = f"{rect[2]}×{rect[3]}" if rect else "?"
                fg = win32.is_foreground(hwnd)
                state = "foreground" if fg else "background"
                feed_health = inspect_target_feed(self._target_feed, now=time.time())
                pid = win32.get_window_pid(hwnd)
                title = win32.get_window_title(hwnd)
                if feed_health.active:
                    plugin = "Target Lens feed active"
                    color = OK_COLOR if fg else FG
                    short = f"● Connected · PID {pid} · Target Lens active"
                    short_color = OK_COLOR
                else:
                    plugin = (
                        "Target Lens feed "
                        f"{feed_health.label.lower()}"
                        " — enable Target Lens in RuneLite (close and reopen "
                        "RuneLite after plugin updates)"
                    )
                    color = WARN
                    short = (
                        f"● Connected · PID {pid} · Feed {feed_health.label.lower()}"
                    )
                    short_color = WARN
                if win32.is_minimized(hwnd):
                    state += " · minimised"
                text = (
                    f"Game window: {title}  ·  PID {pid}  ·  "
                    f"{size}  ·  {state}  ·  {plugin}"
                )
        for label in list(self._window_labels):
            try:
                label.configure(text=text, fg=color)
            except tk.TclError:
                self._window_labels.remove(label)
        header_label = getattr(self, "connection_label", None)
        if header_label is not None:
            try:
                header_label.configure(
                    text=f"{short}  ▾",
                    fg=short_color,
                    activeforeground=short_color,
                )
            except tk.TclError:
                pass

    def _render_timer_tick(
        self,
        elapsed: float,
        active: float,
        antiban: float,
        break_remaining: float | None = None,
    ) -> None:
        self._apply_timer_values(elapsed, active, antiban, break_remaining)

    def _after_timer_tick(self) -> None:
        view = getattr(self, "current_view", None)
        if (
            view is not None
            and view.state_entered_epoch is not None
            and hasattr(self, "state_duration_value")
        ):
            try:
                self.state_duration_value.configure(
                    text=format_hms(time.time() - view.state_entered_epoch)
                )
            except tk.TclError:
                pass

    def _apply_timer_values(
        self,
        elapsed: float,
        active: float,
        antiban: float,
        break_remaining: float | None = None,
    ) -> None:
        elapsed_label = getattr(self, "elapsed_label", None)
        if elapsed_label is None:
            return
        try:
            elapsed_label.configure(text=format_hms(elapsed))
            self.active_label.configure(
                text=format_hms(active), fg=OK_COLOR if active > 0 else MUTED
            )
            self.inactive_label.configure(
                text=format_hms(antiban), fg=FG if antiban > 0 else MUTED
            )
            self._update_break_bar()
        except tk.TclError:
            pass

    def _set_health_reason(self, reason: str, color: str) -> None:
        label = getattr(self, "health_reason_label", None)
        if label is None:
            return
        try:
            if reason:
                label.configure(text=f"Reason: {reason}", fg=color)
                if not self._reason_visible:
                    label.pack(fill="x", padx=16, pady=(0, 8))
                    self._reason_visible = True
                    self._schedule_canvas_sync()
            else:
                label.configure(text="", fg=MUTED)
                if self._reason_visible:
                    label.pack_forget()
                    self._reason_visible = False
                    self._schedule_canvas_sync()
        except tk.TclError:
            pass

    def _activity_config_summary(self) -> str:
        spec = self.spec
        if spec is None:
            return ""
        values = {}
        for field in spec.options:
            var = self.option_vars.get(field.key)
            if var is None:
                continue
            try:
                values[field.key] = var.get()
            except tk.TclError:
                continue
        if spec.id == "combat":
            target = str(values.get("monster", "") or "").strip() or "no target"
            radius = str(values.get("kill_radius", "") or "").strip()
            return f"Target: {target}" + (f" · radius {radius}" if radius else "")
        if spec.id == "woodcutting":
            tree = str(values.get("tree_word", "") or "").strip() or "any"
            radius = str(values.get("search_radius", "") or "").strip()
            return f"Trees: {tree}" + (f" · radius {radius}" if radius else "")
        if spec.id == "fishing":
            action = str(values.get("spot_action", "") or "").strip() or "any"
            return f"Spots: {action}"
        if spec.id == "travel":
            route = str(values.get("route", "") or "").strip()
            return f"Route: {route}" if route else "No route selected"
        if spec.id == "questing":
            quest = str(values.get("quest", "") or "").strip() or "Romeo & Juliet"
            return f"Quest: {quest}"
        return ""

    def _antiban_summary(self) -> str:
        mode = getattr(self, "mode_var", None)
        mode_text = "Cursor"
        try:
            if mode is not None and mode.get() == "background":
                mode_text = "Background"
        except tk.TclError:
            pass
        low = high = None
        try:
            low = float(self.break_after_min_var.get().strip() or "0")
            high = float(self.break_after_max_var.get().strip() or "0")
        except (AttributeError, tk.TclError, ValueError):
            pass
        if low and high and high > 0:
            return f"{mode_text} · breaks {low:g}-{high:g}m"
        return f"{mode_text} · breaks off"

    def _append_log(
        self,
        message: str,
        *,
        level: str | None = None,
        source: str = "GUI",
        operation: str | None = None,
    ) -> Any:
        telemetry = getattr(self, "telemetry", None)
        session_id = None
        try:
            session_id = telemetry.session_id if telemetry is not None else None
        except Exception:  # noqa: BLE001
            session_id = None
        record = self.log_store.append(
            str(message),
            level=level,
            source=source,
            session_id=session_id or None,
            operation=operation or self._current_operation or None,
        )
        if telemetry is not None:
            try:
                telemetry.log(
                    str(message),
                    level=record.level,
                    event="gui_log",
                    fields={"source": record.source},
                )
            except Exception:  # noqa: BLE001, S110 - logging must never break the UI
                pass
        self._schedule_log_refresh()
        return record

    def _load_preview_fixture(self) -> None:
        fixture = self._preview_fixture
        if not fixture:
            return
        for entry in fixture.get("logs", ()):
            self.log_store.append(
                str(entry.get("message", "")),
                level=entry.get("level"),
                source=str(entry.get("source", "Preview")),
                timestamp_epoch=float(entry.get("timestamp_epoch") or time.time()),
                session_id=entry.get("session_id"),
                operation=None,
            )
        if hasattr(self, "start_button"):
            self.start_button.configure(state="disabled")
            self.stop_button.configure(state="disabled")
            self.state_label.configure(text="Preview fixture", fg=ACCENT)
            self.stats_label.configure(
                text="Simulated telemetry — not connected to RuneLite"
            )
        self._set_activity_locked(True)
        self._activity_var.set(
            self._activity_label_by_id.get(
                str(fixture.get("activity_id") or ""), self._activity_var.get()
            )
        )
        self._refresh_log_view()

    def _compose_preview_view(self) -> SessionView:
        fixture = self._preview_fixture or {}
        return build_session_view(
            status=fixture.get("status"),
            now=float(fixture.get("now") or time.time()),
            elapsed_s=float(fixture.get("elapsed_s") or 0.0),
            active_s=float(fixture.get("active_s") or 0.0),
            inactive_s=float(fixture.get("inactive_s") or 0.0),
            break_remaining_s=fixture.get("break_remaining_s"),
            state_entered_epoch=fixture.get("state_entered_epoch"),
            feed=fixture.get("feed"),
            client=fixture.get("client"),
            expected_skill=fixture.get("expected_skill"),
            activity_id=str(fixture.get("activity_id") or ""),
            activity_name=str(fixture.get("activity_name") or ""),
            progress_fields=fixture.get("progress_fields") or {},
            preview=True,
            preview_label=str(fixture.get("preview_label") or ""),
        )

    def _compose_live_view(self) -> SessionView:
        telemetry = getattr(self, "telemetry", None)
        status = telemetry.current_status() if telemetry is not None else None
        now = time.time()
        if self.run_timer is not None:
            elapsed, active, antiban = self.run_timer.times()
            break_remaining = self.run_timer.break_remaining()
            self._last_timer_times = (elapsed, active, antiban)
            self._last_break_remaining = break_remaining
        else:
            elapsed, active, antiban = self._last_timer_times
            break_remaining = self._last_break_remaining
        if isinstance(status, dict):
            state_key = (
                str(status.get("state") or ""),
                str(status.get("phase") or ""),
            )
            outcome = ""
            details = status.get("details")
            if isinstance(details, dict):
                outcome = str(details.get("outcome") or "")
            if outcome:
                state_key = (state_key[0], f"{state_key[1]}:{outcome}")
            if state_key != self._last_status_state_key:
                self._last_status_state_key = state_key
                self._state_entered_epoch = self._resolve_state_entered_epoch(status)
        client_health = self._client_health()
        feed_health = inspect_target_feed(self._target_feed, now=now)
        spec = self.spec
        activity_id = spec.id if spec is not None else ""
        activity_name = ACTIVITY_NAMES.get(activity_id, spec.name if spec else "")
        expected_skill = ACTIVITY_SKILLS.get(activity_id)
        progress_fields = dict(self._last_progress_fields)
        if not progress_fields and isinstance(status, dict):
            details = status.get("details")
            if isinstance(details, dict):
                raw = details.get("progress_fields") or details.get(
                    "last_progress_fields"
                )
                if isinstance(raw, dict):
                    progress_fields = dict(raw)
        skill_observations = self._feed_skill_observations(status, now=now)
        return build_session_view(
            status=status,
            now=now,
            elapsed_s=elapsed,
            active_s=active,
            inactive_s=antiban,
            break_remaining_s=break_remaining,
            state_entered_epoch=self._state_entered_epoch,
            feed=feed_health,
            client=client_health,
            expected_skill=expected_skill,
            activity_id=activity_id,
            activity_name=activity_name,
            progress_fields=progress_fields,
            skill_observations=skill_observations or None,
        )

    def _feed_skill_observations(
        self, status: dict[str, Any] | None, *, now: float
    ) -> dict[str, dict[str, Any]]:
        """Read-only skill observations from the current Target Lens feed.

        Active sessions read the live feed. Once a session reaches its final
        review state, its last observation is frozen for that session so later
        manual gameplay cannot rewrite the completed session's final XP.
        """
        state = str(status.get("state") or "") if isinstance(status, dict) else ""
        details = (
            status.get("details")
            if isinstance(status, dict) and isinstance(status.get("details"), dict)
            else {}
        )
        outcome = str(details.get("outcome") or "")
        session_id = (
            str(status.get("session_id") or "") if isinstance(status, dict) else ""
        )
        review_state = state == "idle" and outcome in {
            "stopped",
            "completed",
            "error",
        }
        if (
            review_state
            and session_id
            and session_id == getattr(self, "_skill_final_session_id", None)
        ):
            return {
                key: dict(value)
                for key, value in getattr(self, "_skill_final_observations", {}).items()
            }

        try:
            snapshot = self._target_feed.read()
        except Exception:  # noqa: BLE001 - feed access must never break the UI
            snapshot = None
        fresh = False
        skills: tuple[Any, ...] = ()
        observed_at: float | None = None
        player_name = ""
        if snapshot is not None and getattr(snapshot, "skills_supported", False):
            raw_skills = tuple(getattr(snapshot, "skills", ()) or ())
            if raw_skills:
                raw_ts = getattr(snapshot, "skills_timestamp", None) or getattr(
                    snapshot, "timestamp", None
                )
                try:
                    observed_at = float(raw_ts) if raw_ts is not None else float(now)
                except (TypeError, ValueError):
                    observed_at = float(now)
                player = getattr(snapshot, "player", None)
                player_name = str(getattr(player, "name", "") or "").strip()
                skills = raw_skills
                fresh = True
                self._last_skill_snapshot = (skills, observed_at, player_name)
        if not skills and self._last_skill_snapshot is not None:
            # Keep last-known skill values while the feed is temporarily
            # missing/stale; the dashboard marks them stale explicitly.
            skills, observed_at, player_name = self._last_skill_snapshot
        if not skills or observed_at is None:
            if review_state and session_id:
                self._skill_final_session_id = session_id
                self._skill_final_observations = {}
            return {}

        active = state in {"starting", "running", "stopping", "logging_in"} or (
            review_state
        )
        if fresh and active and session_id:
            player_changed = bool(
                player_name
                and self._skill_baseline_player
                and player_name != self._skill_baseline_player
            )
            if session_id != self._skill_baseline_session_id or player_changed:
                self._skill_baseline_session_id = session_id
                self._skill_baseline_player = player_name or None
                self._skill_baseline_xp = {}
                self._skill_baseline_observed_at = None
                self._skill_final_session_id = None
                self._skill_final_observations = {}
            elif not self._skill_baseline_player and player_name:
                self._skill_baseline_player = player_name
            if not self._skill_baseline_xp:
                self._skill_baseline_xp = {
                    str(getattr(entry, "skill", "")).strip().lower(): int(entry.xp)
                    for entry in skills
                    if str(getattr(entry, "skill", "")).strip()
                    and isinstance(getattr(entry, "xp", None), (int, float))
                }
                self._skill_baseline_observed_at = observed_at
        same_session = bool(
            session_id
            and self._skill_baseline_session_id == session_id
            and (
                not player_name
                or not self._skill_baseline_player
                or player_name == self._skill_baseline_player
            )
        )
        baseline = self._skill_baseline_xp if same_session else {}
        observations: dict[str, dict[str, Any]] = {}
        for entry in skills:
            key = str(getattr(entry, "skill", "")).strip().lower()
            if not key:
                continue
            try:
                xp = int(getattr(entry, "xp", -1))
            except (TypeError, ValueError):
                continue
            if xp < 0:
                continue
            payload: dict[str, Any] = {
                "xp": xp,
                "level": getattr(entry, "level", 0),
                "boosted": getattr(entry, "boosted", None),
                "observed_at_epoch": observed_at,
            }
            if key in baseline:
                payload["session_start_xp"] = baseline[key]
            observations[key] = payload
        if review_state and session_id:
            self._skill_final_session_id = session_id
            self._skill_final_observations = {
                key: dict(value) for key, value in observations.items()
            }
            return {key: dict(value) for key, value in observations.items()}
        return observations

    def _resolve_state_entered_epoch(self, status: dict[str, Any]) -> float | None:
        telemetry = getattr(self, "telemetry", None)
        journal = getattr(telemetry, "journal_path", None) if telemetry else None
        if journal is not None:
            try:
                with open(journal, "rb") as handle:
                    handle.seek(0, os.SEEK_END)
                    size = handle.tell()
                    handle.seek(max(0, size - 65536))
                    tail = handle.read().decode("utf-8", errors="replace")
                for line in reversed(tail.splitlines()):
                    if not line.strip():
                        continue
                    try:
                        payload = json.loads(line)
                    except ValueError:
                        continue
                    if payload.get("event") in {
                        "state_change",
                        "session_start",
                        "session_end",
                    }:
                        epoch = payload.get("timestamp_epoch")
                        if isinstance(epoch, (int, float)):
                            return float(epoch)
            except OSError:
                pass
        candidate = status.get("updated_epoch") or status.get("started_epoch")
        if isinstance(candidate, (int, float)):
            return float(candidate)
        return None

    def _client_health(self) -> ClientHealth:
        hwnd = self._selected_hwnd
        if hwnd is None:
            return disconnected_client("No RuneLite client bound")
        entry = next((item for item in self._clients if item[0] == hwnd), None)
        if entry is None:
            return disconnected_client("Bound RuneLite client is no longer available")
        _hwnd, title, pid, rect = entry
        if rect is None:
            return disconnected_client("Bound RuneLite window has no client area")
        try:
            if win32.get_client_rect(hwnd) is None:
                return disconnected_client(
                    "Bound RuneLite window is no longer available"
                )
        except Exception:  # noqa: BLE001 - never break dashboard status
            return disconnected_client("Could not inspect RuneLite window")
        state = "foreground" if win32.is_foreground(hwnd) else "background"
        try:
            minimized = win32.is_minimized(hwnd)
        except Exception:  # noqa: BLE001
            minimized = False
        if minimized:
            state += " · minimised"
        detail = f"{title} · PID {pid} · {rect[2]}×{rect[3]} · {state}"
        return ClientHealth(
            connected=True,
            label="Connected",
            detail=detail,
            pid=pid,
            size=(rect[2], rect[3]),
            state=state,
            reason="",
        )

    def _refresh_dashboard(self) -> None:
        if not hasattr(self, "elapsed_label"):
            return
        view = (
            self._compose_preview_view()
            if self._preview_fixture is not None
            else self._compose_live_view()
        )
        self.current_view = view
        self._render_session_view(view)
        self._render_review(view)
        self._render_diagnostics(self._current_diagnostic_rows())
        diag_source = getattr(self, "diag_source_label", None)
        if diag_source is not None:
            try:
                diag_source.configure(
                    text=(
                        "PREVIEW FIXTURE · simulated telemetry — not connected to RuneLite"
                        if view.preview
                        else "OpenCVBot observability + Target Lens feed · heartbeat, progress and feed freshness shown independently"
                    ),
                    fg=ACCENT if view.preview else MUTED,
                )
            except tk.TclError:
                pass

    def _set_skill_icon(self, skill: SkillView | None) -> None:
        if skill is None:
            name = self.spec.name if self.spec is not None else "Activity"
            initials = "".join(part[0] for part in name.split()[:3]).upper() or "—"
            self._primary_icon_photo = None
            self.skill_icon_label.configure(
                image="", text=initials, width=5, height=2, fg=MUTED
            )
            return
        path = skill.icon_path
        if path is not None and path.is_file():
            key = str(path)
            photo = self._skill_images.get(key)
            if photo is None:
                try:
                    base = tk.PhotoImage(file=key)
                    # Nearest-neighbour integer zoom keeps the original OSRS
                    # sprite pixels crisp and is the only scaling Tk needs.
                    photo = base.zoom(2, 2)
                    self._skill_images[key] = photo
                except tk.TclError:
                    photo = None
            if photo is not None:
                self._primary_icon_photo = photo
                self.skill_icon_label.configure(
                    image=photo,
                    text="",
                    width=max(32, photo.width()),
                    height=max(32, photo.height()),
                )
                return
        self._primary_icon_photo = None
        initials = (skill.name[:3] if skill.name else "—").upper()
        self.skill_icon_label.configure(
            image="", text=initials, width=5, height=2, fg=MUTED
        )

    def _render_extra_skills(self, skills: tuple[SkillView, ...]) -> None:
        signature = tuple(
            (
                skill.name,
                skill.available,
                skill.xp,
                skill.session_xp,
                skill.stale,
                skill.status,
            )
            for skill in skills
        )
        if signature == self._extra_skills_signature:
            return
        self._extra_skills_signature = signature
        for child in self.extra_skills_frame.winfo_children():
            child.destroy()
        for skill in skills:
            row = tk.Frame(
                self.extra_skills_frame,
                bg=SURFACE_ALT,
                highlightbackground=BORDER,
                highlightthickness=1,
            )
            row.pack(fill="x", pady=(0, 4))
            icon_label = tk.Label(
                row, bg=SURFACE_ALT, fg=MUTED, font=(UI_FONT, 8, "bold")
            )
            icon_label.pack(side="left", padx=(6, 6), pady=4)
            photo = None
            if skill.icon_path is not None and skill.icon_path.is_file():
                key = str(skill.icon_path)
                photo = self._skill_images.get(key)
                if photo is None:
                    try:
                        photo = tk.PhotoImage(file=key)
                        self._skill_images[key] = photo
                    except tk.TclError:
                        photo = None
            if photo is not None:
                icon_label.configure(
                    image=photo,
                    text="",
                    width=max(24, photo.width()),
                    height=max(24, photo.height()),
                )
            else:
                icon_label.configure(text=skill.name[:3].upper())
            text = skill.name
            if skill.available and skill.level is not None:
                text += f" · Level {skill.level}"
                if skill.next_level:
                    text += f" → {skill.next_level} · {skill.progress_pct:.1f}%"
                else:
                    text += " (max)"
                if skill.session_xp is not None:
                    text += f" · {format_number(skill.session_xp)} session XP"
                if skill.stale:
                    text += " · STALE"
            else:
                text += f" · {skill.reason or 'XP unavailable'}"
            tk.Label(
                row,
                text=text,
                bg=SURFACE_ALT,
                fg=WARN if skill.stale else (FG if skill.available else MUTED),
                font=(UI_FONT, 8),
                anchor="w",
                justify="left",
                wraplength=460,
            ).pack(side="left", fill="x", expand=True, padx=(0, 6), pady=4)

    def _render_session_view(self, view: SessionView) -> None:
        self._apply_timer_values(
            view.elapsed_s, view.active_s, view.inactive_s, view.break_remaining_s
        )
        if hasattr(self, "activity_identity_name"):
            spec = self.spec
            self.activity_identity_name.configure(
                text=spec.name if spec is not None else view.activity_name,
                fg=ACCENT,
            )
            self.activity_identity_tagline.configure(
                text=spec.tagline if spec is not None else ""
            )
        flow_styles = {
            "configure": (BLUE, INFO_SURFACE),
            "monitor": (ACCENT, ACCENT_SURFACE),
            "review": (OK_COLOR, OK_SURFACE),
        }
        flow_fg, flow_bg = flow_styles.get(view.flow_stage, (MUTED, SURFACE_ALT))
        if hasattr(self, "flow_badge_label"):
            self.flow_badge_label.configure(
                text=view.flow_label.upper(), fg=flow_fg, bg=flow_bg
            )
        if view.flow_stage != self._last_flow_stage:
            try:
                if view.flow_stage == "monitor":
                    # During monitoring keep configuration accessible through
                    # summaries without letting it dominate the dashboard.
                    self.options_section.set_open(False)
                    self.antiban_section.set_open(False)
                elif self._last_flow_stage == "monitor":
                    # After a session, reopen configuration for the next run.
                    self.options_section.set_open(True)
            except (AttributeError, tk.TclError):
                pass
            self._last_flow_stage = view.flow_stage
        if hasattr(self, "state_label") and not view.preview:
            state_colors = {
                "healthy": OK_COLOR,
                "running": OK_COLOR,
                "stalled": DANGER,
                "disconnected": DANGER,
                "stale": WARN,
                "unavailable": MUTED,
                "starting": WARN,
                "stopping": WARN,
                "error": DANGER,
                "stopped": MUTED,
                "idle": MUTED,
                "completed": OK_COLOR,
            }
            try:
                self.state_label.configure(
                    text=(
                        f"{view.health_glyph} {view.lifecycle_label}"
                        if view.flow_stage == "monitor"
                        else view.lifecycle_label
                    ),
                    fg=state_colors.get(
                        view.health,
                        state_colors.get(view.lifecycle, MUTED),
                    ),
                )
            except tk.TclError:
                pass
        self.lifecycle_value.configure(
            text=view.lifecycle_label,
            fg=DANGER if view.lifecycle == "error" else FG,
        )
        self.phase_value.configure(
            text=view.phase_label, fg=FG if view.phase_label != "—" else MUTED
        )
        self.operation_value.configure(
            text=view.operation, fg=FG if view.operation != "—" else MUTED
        )
        self.state_duration_value.configure(
            text=format_hms(view.state_duration_s),
            fg=FG if view.state_duration_s is not None else MUTED,
        )
        health_color = TONE_COLORS.get(view.health_tone, FG)
        self.health_value.configure(
            text=f"{view.health_glyph} {view.health_label}", fg=health_color
        )
        self._set_health_reason(view.reason, health_color)
        if hasattr(self, "options_section"):
            self.options_section.set_summary(self._activity_config_summary())
        if hasattr(self, "antiban_section"):
            self.antiban_section.set_summary(self._antiban_summary())
        client_summary = view.client.label
        if view.client.pid:
            client_summary += f" · PID {view.client.pid}"
        if view.preview:
            client_summary = "Preview fixture"
        setup_client = getattr(self, "setup_client_button", None)
        if setup_client is not None:
            try:
                setup_client.configure(text=f"RuneLite client · {client_summary}…")
            except tk.TclError:
                pass

        skill = view.primary_skill
        self._set_skill_icon(skill)
        if skill is None:
            self.skill_name_label.configure(text=view.activity_name)
            self.skill_level_label.configure(text="No skill tracking for this activity")
            self.skill_pct_label.configure(text="—", fg=MUTED)
            self.xp_progress_label.configure(
                text="Travel routes do not train a skill; no XP is reported.",
                fg=MUTED,
            )
            self._xp_fraction = 0.0
            self._xp_fill_color = MUTED
            self._draw_xp_bar()
            self.xp_gain_value.configure(text="—", fg=MUTED)
            self.xp_rate_value.configure(text="—", fg=MUTED)
            self._stat_title_labels[2].configure(text=view.count_label)
            self.count_value_label.configure(
                text=str(view.count_value) if view.count_value is not None else "—",
                fg=FG if view.count_value is not None else MUTED,
            )
            self._extra_skills_signature = ("__none__",)
            for child in self.extra_skills_frame.winfo_children():
                child.destroy()
            return
        self.skill_name_label.configure(text=skill.name)
        if skill.available and skill.level is not None:
            if skill.next_level is not None:
                self.skill_level_label.configure(
                    text=f"Level {skill.level} → {skill.next_level}"
                )
            else:
                self.skill_level_label.configure(text=f"Level {skill.level} (max)")
            pct_text = (
                f"{skill.progress_pct:.1f}%" if skill.progress_pct is not None else "—"
            )
            self.skill_pct_label.configure(
                text=pct_text, fg=WARN if skill.stale else OK_COLOR
            )
            self._xp_fraction = max(0.0, min(1.0, (skill.progress_pct or 0.0) / 100.0))
            self._xp_fill_color = WARN if skill.stale else OK_COLOR
        else:
            self.skill_level_label.configure(text="Level unavailable")
            self.skill_pct_label.configure(text="—", fg=MUTED)
            self._xp_fraction = 0.0
            self._xp_fill_color = MUTED
        if not skill.available:
            progress_text = skill.reason or "Skill XP telemetry unavailable"
        elif skill.stale:
            progress_text = (
                f"Last known data (stale) · {skill.reason} · "
                f"{format_number(skill.xp_remaining)} XP remaining"
            )
        elif skill.next_level is not None:
            progress_text = (
                f"{skill.progress_pct:.1f}% · "
                f"{format_number(skill.xp_remaining)} XP remaining · "
                f"{format_number(skill.xp)} total XP"
            )
        else:
            progress_text = f"Level 99 · {format_number(skill.xp)} total XP (max level)"
        self.xp_progress_label.configure(
            text=progress_text,
            fg=WARN if skill.stale else MUTED,
        )
        self._draw_xp_bar()
        if skill.session_xp is not None:
            session_text = format_number(skill.session_xp)
            if skill.stale:
                session_text += " · stale"
            self.xp_gain_value.configure(
                text=session_text, fg=WARN if skill.stale else OK_COLOR
            )
        elif skill.available and skill.status == "no_baseline":
            self.xp_gain_value.configure(text="No baseline", fg=WARN)
        else:
            self.xp_gain_value.configure(text="—", fg=MUTED)
        if skill.xp_per_hour is not None:
            rate_text = format_number(skill.xp_per_hour)
            if skill.stale:
                rate_text += " · stale"
            self.xp_rate_value.configure(text=rate_text, fg=WARN if skill.stale else FG)
        else:
            self.xp_rate_value.configure(text="—", fg=MUTED)
        self._stat_title_labels[2].configure(text=view.count_label)
        self.count_value_label.configure(
            text=str(view.count_value) if view.count_value is not None else "—",
            fg=FG if view.count_value is not None else MUTED,
        )
        extras = tuple(
            skill
            for skill in view.skills
            if skill is not view.primary_skill
            and skill.available
            and (skill.session_xp or 0) > 0
        )
        self._render_extra_skills(extras)

    def _update_break_bar(self, *, now: float | None = None) -> None:
        """Update the Time until break bar from scheduler/runtime telemetry."""
        current = time.monotonic() if now is None else float(now)
        title = "Time until break"
        value = "—"
        fraction = 0.0
        muted = True
        fixture = getattr(self, "_preview_fixture", None)
        view = getattr(self, "current_view", None)
        if fixture is not None:
            if view is not None and view.flow_stage == "monitor":
                raw_next = fixture.get("break_next_in_s")
                raw_interval = fixture.get("break_interval_s")
                if raw_next is not None and raw_interval:
                    remaining = max(0.0, float(raw_next))
                    interval = max(1.0, float(raw_interval))
                    value = format_hms(remaining) if remaining > 0 else "Due now"
                    fraction = max(0.0, min(1.0, remaining / interval))
                    muted = False
        else:
            timer = getattr(self, "run_timer", None)
            if timer is not None:
                progress = timer.break_progress(now=current)
                if progress is not None:
                    remaining, total = progress
                    title = "On break"
                    value = (
                        f"{format_hms(max(0.0, remaining))} left"
                        if remaining > 0
                        else "Finishing"
                    )
                    fraction = (
                        max(0.0, min(1.0, remaining / total)) if total > 0 else 0.0
                    )
                    muted = False
                else:
                    enabled, received, _cycle_start, next_at, interval = (
                        self._get_break_schedule()
                    )
                    if not enabled:
                        value = "Off"
                    elif next_at is not None:
                        remaining = max(0.0, float(next_at) - current)
                        value = "Due now" if remaining <= 0 else format_hms(remaining)
                        if interval is not None and interval > 0:
                            fraction = max(0.0, min(1.0, remaining / float(interval)))
                        muted = False
                    elif self.spec is not None and self.spec.id == "questing":
                        value = "Not scheduled"
                    elif not received:
                        value = "Scheduling…"
        self._break_bar_title = title
        self._break_bar_value = value
        self._break_bar_fraction = max(0.0, min(1.0, fraction))
        self._break_bar_muted = muted
        self._draw_break_bar()

    def _draw_break_bar(self) -> None:
        canvas = getattr(self, "break_bar", None)
        if canvas is None:
            return
        try:
            width = max(1, int(canvas.winfo_width()))
            height = max(1, int(canvas.cget("height")))
            canvas.delete("all")
            canvas.create_rectangle(0, 0, width, height, fill=SURFACE_ALT, outline="")
            fill_width = int(width * self._break_bar_fraction)
            if fill_width > 0:
                canvas.create_rectangle(
                    0, 0, fill_width, height, fill=OK_COLOR, outline=""
                )
            canvas.create_line(0, 0, width, 0, fill=BORDER)
            canvas.create_line(0, height - 1, width, height - 1, fill=BORDER)
            center_y = height // 2
            left_color = BG if fill_width >= 120 else MUTED
            canvas.create_text(
                12,
                center_y,
                text=self._break_bar_title,
                anchor="w",
                fill=left_color,
                font=(UI_FONT, 9, "bold"),
            )
            is_time_value = any(ch.isdigit() for ch in self._break_bar_value)
            right_font = (
                (MONO_FONT, 11, "bold")
                if is_time_value and not self._break_bar_muted
                else (UI_FONT, 9, "bold")
            )
            if self._break_bar_muted:
                right_color = BG if fill_width >= max(0, width - 120) else MUTED
            else:
                right_color = BG if fill_width >= max(0, width - 120) else FG
            canvas.create_text(
                width - 12,
                center_y,
                text=self._break_bar_value,
                anchor="e",
                fill=right_color,
                font=right_font,
            )
        except tk.TclError:
            pass

    def _draw_xp_bar(self) -> None:
        canvas = getattr(self, "xp_bar", None)
        if canvas is None:
            return
        try:
            width = max(1, canvas.winfo_width())
            height = max(1, int(canvas.cget("height")))
            canvas.delete("all")
            if self._xp_fraction > 0:
                canvas.create_rectangle(
                    0,
                    0,
                    int(width * self._xp_fraction),
                    height,
                    fill=self._xp_fill_color,
                    outline="",
                )
        except tk.TclError:
            pass

    def _render_diagnostics(self, rows: list[DiagnosticRow]) -> None:
        if not self._diag_value_labels:
            grid_row = 0
            last_group = None
            for row in rows:
                group = str(getattr(row, "group", "") or "")
                if group and group != last_group:
                    tk.Label(
                        self.diag_rows_frame,
                        text=group.upper(),
                        bg=SURFACE_ALT,
                        fg=BLUE,
                        font=(UI_FONT, 8, "bold"),
                        anchor="w",
                    ).grid(
                        row=grid_row,
                        column=0,
                        columnspan=2,
                        sticky="w",
                        pady=(8 if grid_row else 0, 1),
                        padx=(0, 4),
                    )
                    grid_row += 1
                    last_group = group
                tk.Label(
                    self.diag_rows_frame,
                    text=row.label,
                    bg=SURFACE_ALT,
                    fg=MUTED,
                    font=(UI_FONT, 9),
                    anchor="w",
                    justify="left",
                ).grid(row=grid_row, column=0, sticky="w", pady=2, padx=(0, 10))
                value = tk.Label(
                    self.diag_rows_frame,
                    text="—",
                    bg=SURFACE_ALT,
                    fg=FG,
                    font=(UI_FONT, 9),
                    anchor="e",
                    justify="right",
                    wraplength=430,
                )
                value.grid(row=grid_row, column=1, sticky="e", pady=2)
                self._diag_value_labels[row.label] = value
                grid_row += 1
        for row in rows:
            value_label = self._diag_value_labels.get(row.label)
            if value_label is not None:
                try:
                    value_label.configure(
                        text=row.value, fg=TONE_COLORS.get(row.tone, FG)
                    )
                except tk.TclError:
                    pass

    # ---------------------------------------------------------- logs / exports
    def _current_diagnostic_rows(self) -> list[DiagnosticRow]:
        view = self.current_view
        if view is None:
            return []
        return diagnostic_rows(
            view,
            buffered_events=len(self.log_store),
            log_limit=LOG_BUFFER_LIMIT,
            source_label="OpenCVBot observability + Target Lens feed",
        )

    def _refresh_log_view(self) -> None:
        self._log_refresh_after = None
        tree = getattr(self, "log_tree", None)
        if tree is None:
            return
        records = self._filtered_logs()
        try:
            tree.delete(*tree.get_children())
            self._log_row_records = {}
            for record in reversed(records):
                local_time = datetime.fromtimestamp(record.timestamp_epoch).strftime(
                    "%H:%M:%S"
                )
                item_id = tree.insert(
                    "",
                    "end",
                    values=(local_time, record.level, record.source, record.message),
                    tags=(record.level,),
                )
                self._log_row_records[str(item_id)] = record
            self.log_detail_var.set(
                "Select an event for full timestamp, session and operation details."
            )
            sources = ["All sources", *self.log_store.sources()]
            current_source = self._log_source_var.get()
            if current_source not in sources:
                current_source = "All sources"
                self._log_source_var.set(current_source)
            self.log_source_combo.configure(values=sources)
            self._log_count_var.set(
                f"{len(records)} shown · {len(self.log_store)} buffered"
            )
        except tk.TclError:
            pass

    def _on_log_selected(self, _event: object = None) -> None:
        tree = getattr(self, "log_tree", None)
        detail = getattr(self, "log_detail_var", None)
        if tree is None or detail is None:
            return
        try:
            selection = tree.selection()
            if not selection:
                detail.set(
                    "Select an event for full timestamp, session and operation details."
                )
                return
            record = self._log_row_records.get(str(selection[0]))
            if record is None:
                detail.set("Event details unavailable for this row.")
                return
            detail.set(
                f"{record.timestamp} · {record.level} · {record.source} · "
                f"session {record.session_id or '—'} · "
                f"operation {record.operation or '—'}"
            )
        except tk.TclError:
            pass

    def _schedule_log_refresh(self) -> None:
        if self._log_refresh_after is not None:
            return
        try:
            self._log_refresh_after = self.root.after(
                LOG_REFRESH_MS, self._refresh_log_view
            )
        except tk.TclError:
            self._log_refresh_after = None

    def _on_log_filter_changed(self, _event: object = None) -> None:
        self._refresh_log_view()

    def _filtered_logs(self) -> list[Any]:
        return self.log_store.filtered(
            search=self._log_search_var.get(),
            level=self._log_level_var.get(),
            source=self._log_source_var.get(),
        )

    def _clear_log_view(self) -> None:
        # View-only: persisted app.log and session journals stay untouched.
        self.log_store.clear_view()
        self._refresh_log_view()
        self._refresh_dashboard()

    def _copy_logs(self) -> None:
        text = self.log_store.format_lines(self._filtered_logs())
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            pass

    def _account_names(self) -> list[str]:
        names: set[str] = set()
        try:
            snapshot = self._target_feed.read()
            if snapshot is not None and snapshot.player is not None:
                name = str(snapshot.player.name or "").strip()
                if name and name != "?":
                    names.add(name)
        except Exception:  # noqa: BLE001, S110
            pass
        if self._selected_hwnd is not None:
            try:
                title = win32.get_window_title(self._selected_hwnd)
                character = win32.game_window_character(title)
                if character:
                    names.add(character)
            except Exception:  # noqa: BLE001, S110
                pass
        if self._preview_fixture is not None:
            client = self._preview_fixture.get("client")
            detail = getattr(client, "detail", "")
            if " - " in detail:
                names.add(detail.split(" - ", 1)[1].split(" · ", 1)[0].strip())
        return sorted(name for name in names if len(name) >= 3)

    def export_logs(self, path: Path | str) -> Path:
        destination = Path(path)
        records = [record.to_export_dict() for record in self._filtered_logs()]
        records = redact_account_names(records, self._account_names())
        destination.write_text(
            json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return destination

    def _export_logs_dialog(self) -> None:
        default_name = "session-events.json"
        session_id = (
            self.current_view.session_id if self.current_view is not None else ""
        )
        if session_id:
            default_name = f"session-events-{session_id[:20]}.json"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export structured log view",
            defaultextension=".json",
            initialfile=default_name,
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            self.export_logs(path)
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc), parent=self.root)

    def build_diagnostics_bundle(self) -> dict[str, Any]:
        view = self.current_view
        if view is None:
            self._refresh_dashboard()
            view = self.current_view
        if view is None:
            raise RuntimeError("dashboard view unavailable")
        telemetry = getattr(self, "telemetry", None)
        if self._preview_fixture is not None:
            status = self._preview_fixture.get("status")
        else:
            status = telemetry.current_status() if telemetry is not None else None
        rows = self._current_diagnostic_rows()
        settings: dict[str, Any] = {
            "activity_id": self.spec.id if self.spec is not None else None,
            "preview": view.preview,
            "options": {},
            "run": self._settings.get("run", {}),
        }
        if self.spec is not None:
            for field in self.spec.options:
                var = self.option_vars.get(field.key)
                if var is None:
                    continue
                try:
                    value = var.get()
                except tk.TclError:
                    continue
                settings["options"][field.key] = (
                    bool(value) if field.kind == "bool" else str(value)
                )
        return build_diagnostic_bundle(
            view,
            status=status,
            logs=self.log_store.records,
            diagnostics=rows,
            settings=settings,
            account_names=self._account_names(),
            extra={"application": "OSRS Agent", "preview": view.preview},
        )

    def export_diagnostics(self, path: Path | str) -> Path:
        destination = Path(path)
        bundle = self.build_diagnostics_bundle()
        destination.write_text(
            json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return destination

    def _export_diagnostics_dialog(self) -> None:
        default_name = "osrs-agent-diagnostics.json"
        if self.current_view is not None and self.current_view.session_id:
            default_name = (
                f"osrs-agent-diagnostics-{self.current_view.session_id[:20]}.json"
            )
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export diagnostic bundle",
            defaultextension=".json",
            initialfile=default_name,
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            self.export_diagnostics(path)
        except (OSError, RuntimeError) as exc:
            messagebox.showerror("Export failed", str(exc), parent=self.root)

    def _copy_diagnostics(self) -> None:
        rows = self._current_diagnostic_rows()
        text = "\n".join(f"{row.label}: {row.value}" for row in rows)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------- help
    def _show_help(self, title: str, text: str) -> None:
        if self._help_dialog is not None:
            try:
                if self._help_dialog.winfo_exists():
                    self._help_dialog.destroy()
            except tk.TclError:
                pass
        dialog = tk.Toplevel(self.root)
        self._help_dialog = dialog
        dialog.title(str(title))
        dialog.configure(bg=PANEL)
        dialog.transient(self.root)
        dialog.resizable(False, False)
        tk.Label(
            dialog,
            text=str(title),
            bg=PANEL,
            fg=ACCENT,
            font=(UI_FONT, 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(
            dialog,
            text=str(text),
            bg=PANEL,
            fg=FG,
            font=(UI_FONT, 9),
            justify="left",
            anchor="w",
            wraplength=460,
        ).pack(fill="x", padx=14, pady=(0, 10))
        close = self._button(
            dialog, "Close", dialog.destroy, font_size=9, padx=14, pady=5
        )
        close.pack(anchor="e", padx=14, pady=(0, 12))
        close.focus_set()
        dialog.bind("<Escape>", lambda _e: dialog.destroy())

    def _show_activity_info(self) -> None:
        spec = self.spec
        if spec is None:
            self._show_help("Activity configuration", "No activity selected.")
            return
        self._show_help(
            spec.name,
            f"{spec.tagline}\n\n{spec.description}",
        )

    def _show_antiban_info(self) -> None:
        spec = self.spec
        lines = list(spec.antiban_details) if spec is not None else []
        if not lines:
            lines = [
                "Humanised mouse movement and randomized timing are active for this bot.",
                "PlayerSense per-account profile is loaded on START.",
                "Short idle breaks and scheduled long breaks are active.",
            ]
        lines.append(
            "Break ranges are saved per session (after min-to-max minutes, for min-to-max minutes; both 0 = off) and each scheduled break picks a random value inside each range."
        )
        self._show_help("Antiban details", "\n".join(lines))

    def _show_client_info(self) -> None:
        self._show_help(
            "RuneLite client & connection",
            "The selected RuneLite client is remembered in gui_settings.json and "
            "filters the shared Target Lens feed by character name when available. "
            "The Target Lens plugin is informational only; this panel never "
            "launches RuneLite automatically or changes gameplay behavior.",
        )

    # ------------------------------------------------------------ start / stop
    def _open_playersense_dialog(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            messagebox.showinfo(
                "Bot running", "Stop the bot before editing PlayerSense."
            )
            return
        if self._sense_dialog is not None:
            try:
                if self._sense_dialog.winfo_exists():
                    self._sense_dialog.lift()
                    return
            except tk.TclError:
                pass
        account = self._current_account_name()
        sense = load_player_sense(account)
        dlg = tk.Toplevel(self.root)
        self._sense_dialog = dlg
        dlg.title(f"PlayerSense - {sense.account}")
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        dlg.resizable(False, False)
        tk.Label(
            dlg,
            text=f"PlayerSense for {sense.account}",
            bg=BG,
            fg=FG,
            font=(UI_FONT, 12, "bold"),
        ).pack(anchor="w", padx=16, pady=(12, 2))
        info_var = tk.StringVar(
            value="Multipliers around 1.00 tune timing/mouse speed for this account. "
            "Values are clamped to each trait's range and saved to player_sense.json."
        )
        tk.Label(
            dlg,
            textvariable=info_var,
            bg=BG,
            fg=MUTED,
            font=(UI_FONT, 9),
            wraplength=520,
            justify="left",
        ).pack(anchor="w", padx=16, pady=(0, 8))
        trait_vars: dict[str, tk.DoubleVar] = {}
        for name, (low, high) in TRAIT_RANGES.items():
            row = tk.Frame(dlg, bg=BG)
            row.pack(fill="x", padx=16, pady=2)
            tk.Label(
                row,
                text=TRAIT_LABELS.get(name, name),
                width=20,
                anchor="w",
                bg=BG,
                fg=FG,
                font=(UI_FONT, 9),
            ).pack(side="left")
            var = tk.DoubleVar(value=sense.trait(name))
            trait_vars[name] = var
            tk.Scale(
                row,
                variable=var,
                from_=low,
                to=high,
                resolution=0.01,
                orient="horizontal",
                length=250,
                showvalue=True,
                bg=BG,
                fg=FG,
                troughcolor=FIELD,
                activebackground=ACCENT,
                highlightthickness=0,
                bd=0,
                sliderrelief="flat",
                font=(MONO_FONT, 8),
            ).pack(side="left", padx=(8, 0))
            tk.Label(
                row,
                text=f"{low:.2f}-{high:.2f}",
                bg=BG,
                fg=MUTED,
                font=(MONO_FONT, 8),
            ).pack(side="left", padx=(6, 0))

        def close() -> None:
            self._sense_dialog = None
            try:
                dlg.destroy()
            except tk.TclError:
                pass

        def save() -> None:
            values = {name: float(var.get()) for name, var in trait_vars.items()}
            updated = save_player_sense(account, values)
            self._refresh_playersense_summary(updated)
            self._append_log(
                f"PlayerSense saved for {updated.account}: {updated.summary()}"
            )
            close()

        def reroll() -> None:
            updated = reroll_player_sense(account)
            for name, var in trait_vars.items():
                var.set(updated.trait(name))
            self._refresh_playersense_summary(updated)
            info_var.set(
                f"Re-rolled a fresh random profile for {updated.account}. "
                "Adjust further and Save, or close to keep the new profile."
            )
            self._append_log(
                f"PlayerSense re-rolled for {updated.account}: {updated.summary()}"
            )

        btn_row = tk.Frame(dlg, bg=BG)
        btn_row.pack(fill="x", padx=16, pady=(10, 14))
        self._button(btn_row, "Save", save, font_size=9, padx=14, pady=5).pack(
            side="left"
        )
        self._button(
            btn_row,
            "Re-roll random",
            reroll,
            bg=BLUE,
            active=BLUE,
            font_size=9,
            padx=14,
            pady=5,
        ).pack(side="left", padx=(8, 0))
        tk.Button(
            btn_row,
            text="Cancel",
            command=close,
            bg=FIELD,
            fg=FG,
            activebackground=FIELD_HOVER,
            activeforeground=FG,
            relief="flat",
            font=(UI_FONT, 9),
            padx=12,
            pady=5,
            cursor="hand2",
            bd=0,
        ).pack(side="left", padx=(8, 0))
        dlg.protocol("WM_DELETE_WINDOW", close)

    def _open_recorder(self, kind: str, refresh_key: str) -> None:
        if self.worker is not None and self.worker.is_alive():
            messagebox.showinfo("Bot running", "Stop the bot before recording.")
            return
        hwnd = self._resolve_game_hwnd()
        if hwnd is None:
            messagebox.showwarning(
                "RuneLite not found",
                "Open RuneLite first: recording captures clicks on the game window.",
            )
            return
        if self._recorder is not None:
            return
        title = "Record new route (city travel)"
        dlg = tk.Toplevel(self.root)
        dlg.title(title)
        dlg.configure(bg=PANEL)
        dlg.attributes("-topmost", True)
        dlg.resizable(False, False)
        dlg.geometry("+30+70")
        self._record_dialog = dlg
        self._record_kind = kind
        self._record_refresh_key = refresh_key

        tk.Label(dlg, text=title, bg=PANEL, fg=FG, font=(UI_FONT, 12, "bold")).pack(
            anchor="w", padx=14, pady=(12, 4)
        )
        steps = (
            "1. Name the route, press Start recording.\n"
            "2. Walk from city A to city B in RuneLite with the real mouse\n"
            "   (click the minimap to walk; click doors/obstacles as needed).\n"
            "3. Press F9 (or Stop & save) when you arrive."
        )
        tk.Label(
            dlg, text=steps, bg=PANEL, fg=MUTED, font=(UI_FONT, 9), justify="left"
        ).pack(anchor="w", padx=14)
        name_row = tk.Frame(dlg, bg=PANEL)
        name_row.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(name_row, text="Name", bg=PANEL, fg=FG, font=(UI_FONT, 10)).pack(
            side="left"
        )
        default_name = "Lumbridge to Draynor"
        name_var = tk.StringVar(value=default_name)
        name_entry = tk.Entry(
            name_row,
            textvariable=name_var,
            width=32,
            bg=FIELD,
            fg=FG,
            insertbackground=FG,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            font=(UI_FONT, 10),
        )
        name_entry.pack(side="left", padx=(10, 0))
        count_label = tk.Label(
            dlg, text="0 clicks recorded", bg=PANEL, fg=MUTED, font=(MONO_FONT, 9)
        )
        count_label.pack(anchor="w", padx=14, pady=(6, 2))
        btn_row = tk.Frame(dlg, bg=PANEL)
        btn_row.pack(fill="x", padx=14, pady=(6, 12))

        def start() -> None:
            name = name_var.get().strip()
            if not name:
                messagebox.showerror(
                    "Name required", "Enter a name for the recording.", parent=dlg
                )
                return
            name_entry.configure(state="disabled")
            start_btn.configure(state="disabled")
            dlg.update_idletasks()
            x1 = dlg.winfo_rootx()
            y1 = dlg.winfo_rooty()
            rect = (x1, y1, x1 + dlg.winfo_width(), y1 + dlg.winfo_height())
            self._record_name = name
            self._recorder = MacroRecorder(
                hwnd, kind=kind, ignore_rect=rect, feed=self._target_feed
            )
            stop_btn.configure(state="normal")
            count_label.configure(
                text="● Recording… click in RuneLite. F9 stops.", fg=DANGER
            )
            win32.focus_window(hwnd)
            self._record_count = count_label
            self._record_after_id = self.root.after(RECORD_POLL_MS, self._record_poll)

        def cancel() -> None:
            self._cancel_recorder()

        start_btn = self._button(
            btn_row, "Start recording", start, font_size=9, padx=12, pady=5
        )
        start_btn.pack(side="left")
        stop_btn = self._button(
            btn_row,
            "Stop & save (F9)",
            self._finish_recording,
            bg=DANGER,
            active=DANGER_HOVER,
            font_size=9,
            padx=12,
            pady=5,
        )
        stop_btn.configure(state="disabled")
        stop_btn.pack(side="left", padx=(8, 0))
        cancel_btn = tk.Button(
            btn_row,
            text="Cancel",
            command=cancel,
            bg=FIELD,
            fg=FG,
            activebackground=FIELD_HOVER,
            activeforeground=FG,
            relief="flat",
            font=(UI_FONT, 9),
            padx=10,
            pady=5,
            cursor="hand2",
            bd=0,
        )
        cancel_btn.pack(side="left", padx=(8, 0))
        dlg.protocol("WM_DELETE_WINDOW", cancel)


def _preview_from_args(argv: list[str]) -> str | None:
    if "--preview" not in argv:
        return None
    index = argv.index("--preview")
    if index + 1 < len(argv) and not argv[index + 1].startswith("-"):
        scenario = argv[index + 1]
    else:
        scenario = "combat-running"
    if scenario not in PREVIEW_SCENARIOS:
        choices = ", ".join(PREVIEW_SCENARIOS)
        raise SystemExit(f"unknown --preview scenario {scenario!r}; choose: {choices}")
    return scenario


def _check_retired_args(argv: list[str] | tuple[str, ...]) -> None:
    for arg in argv:
        if arg == "--interface" or str(arg).startswith("--interface="):
            raise SystemExit(
                "--interface was retired: OSRS Agent now has one Rune slate UI."
            )


def main() -> None:
    argv = sys.argv[1:]
    _check_retired_args(argv)
    preview = _preview_from_args(argv)
    win32.enable_dpi_awareness()
    launch: RuneliteLaunch | None = None
    if preview is None:
        # Opening the bot only installs Target Lens + the launcher agent and
        # configures RuneLite's launcher settings. It never launches RuneLite.
        try:
            setup = prepare_launcher_integration()
            launch = RuneliteLaunch(
                "configured", setup.settings.message, launcher_configured=True
            )
        except Exception as exc:  # noqa: BLE001 - show failure in the panel, do not crash
            launch = RuneliteLaunch(
                "failed", f"Could not configure Target Lens for RuneLite: {exc}"
            )
    root = tk.Tk()
    app = BotApp(root, preview_scenario=preview)
    if launch is not None:
        app.set_runelite_launch(launch)
    root.mainloop()


if __name__ == "__main__":
    main()
