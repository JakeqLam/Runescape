"""Tkinter control panel for the OpenCV OSRS bots (main screen + bot pages).

Launch from the repository root::

    uv run python -m opencvbot.gui

The main screen lists the available bots (combat, woodcutting, fishing, city
travel) from :mod:`opencvbot.bots`; opening one loads its options, shared run
settings and log.  "← All bots" returns to the main screen (when the bot is
stopped).  Routes for the travel bot are recorded in-game with the real mouse
from a button on its bot page; bank trips are automatic.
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
from opencvbot.bots import BotRunContext, BotSpec, OptionField, list_specs
from opencvbot.bots.base import (
    monster_word_choices,
    tree_word_choices,
)
from opencvbot.hover import DEFAULT_HOVER_DIR
from opencvbot.login import LoginHandler
from opencvbot.macro import MacroRecorder, record_summary
from opencvbot.observability import Telemetry
from opencvbot.playersense import (
    TRAIT_LABELS,
    TRAIT_RANGES,
    PlayerSense,
    load_player_sense,
    reroll_player_sense,
    save_player_sense,
)
from opencvbot.plugin_feed import TargetFeed, target_lens_inactive_warning
from opencvbot.runelite import RuneliteLaunch, prepare_launcher_integration
from opencvbot.storage import (
    list_macros,
    load_gui_settings,
    save_gui_settings,
    save_macro,
    user_data_dir,
)
from opencvbot.vision import DEFAULT_TEMPLATES_DIR

# Dark palette
BG = "#1f2125"
PANEL = "#2a2d33"
FIELD = "#343840"
FG = "#e8eaed"
MUTED = "#9aa0a6"
ACCENT = "#3f9d63"
ACCENT_HOVER = "#4bb173"
DANGER = "#c94b48"
DANGER_HOVER = "#dc5a57"
BORDER = "#3a3f47"
WARN = "#e0a13a"
OK_COLOR = "#6fcf8a"
BLUE = "#4c7fd0"

POLL_MS = 120
STATUS_MS = 800
TIMER_MS = 250
RECORD_POLL_MS = 15


def _format_duration(seconds: float) -> str:
    """Format elapsed seconds as ``MM:SS`` or ``H:MM:SS``."""
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


VK_F9 = 0x78


class BotApp:
    """Main window: bot picker, per-bot pages, worker management, recorder."""

    def __init__(
        self,
        root: tk.Tk,
        templates_dir: Path | str = DEFAULT_TEMPLATES_DIR,
        hover_dir: Path | str = DEFAULT_HOVER_DIR,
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
        self._recorder: MacroRecorder | None = None
        self._record_dialog: tk.Toplevel | None = None
        self._sense_dialog: tk.Toplevel | None = None
        self._record_name: str = ""
        self._record_kind: str = "route"
        self._record_count: tk.Label | None = None
        self._record_refresh_key: str = ""
        self._record_after_id: str | None = None
        self._window_labels: list[tk.Label] = []
        self._bot_frame: tk.Frame | None = None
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
        self.telemetry: Telemetry | None = None
        try:
            self.telemetry = Telemetry(
                user_data_dir(),
                component="opencvbot-gui",
                initial_state="idle",
                metadata={"application": "OSRS OpenCV Bot"},
            )
        except Exception:  # noqa: BLE001 - observability must never block the GUI
            self.telemetry = None

        root.title("OSRS OpenCV Bot")
        root.geometry("940x830")
        root.minsize(860, 720)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._setup_style()
        # Scrollable content area: the pages are taller than a small window
        # (the log used to be cut off), so everything lives on a Canvas with a
        # vertical scrollbar and mouse-wheel support.
        wrap = tk.Frame(root, bg=BG)
        wrap.pack(fill="both", expand=True)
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
        self.bot_frame = tk.Frame(self.content, bg=BG)
        self._build_main_page()
        self._refresh_clients(initial=True)
        self._show_main()
        self._refresh_status()
        self.root.after(POLL_MS, self._poll_queue)
        self.root.after(STATUS_MS, self._status_loop)
        self.root.after(TIMER_MS, self._timer_loop)

    # ------------------------------------------------------------- scrolling
    def _on_content_configure(self, _event: object = None) -> None:
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except tk.TclError:
            pass

    def _on_canvas_configure(self, event: tk.Event) -> None:
        try:
            self.canvas.itemconfigure(self._content_window, width=event.width)
        except tk.TclError:
            pass

    def _on_mousewheel(self, event: tk.Event) -> None:
        widget = getattr(event, "widget", None)
        if widget is getattr(self, "log_text", None):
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
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", PANEL), ("active", "#3f444d")],
            foreground=[("selected", FG), ("active", FG)],
        )
        style.configure(
            "TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 10)
        )
        style.configure(
            "Muted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9)
        )
        style.configure(
            "Header.TLabel", background=BG, foreground=FG, font=("Segoe UI", 18, "bold")
        )
        style.configure(
            "PageHeader.TLabel",
            background=BG,
            foreground=FG,
            font=("Segoe UI", 15, "bold"),
        )
        style.configure(
            "Sub.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 10)
        )
        style.configure(
            "Warning.TLabel", background=PANEL, foreground=WARN, font=("Segoe UI", 9)
        )
        style.configure("TLabelframe", background=PANEL, bordercolor=BORDER)
        style.configure(
            "TLabelframe.Label",
            background=PANEL,
            foreground=MUTED,
            font=("Segoe UI", 9, "bold"),
        )
        style.configure(
            "TRadiobutton", background=PANEL, foreground=FG, font=("Segoe UI", 10)
        )
        style.map(
            "TRadiobutton", background=[("active", PANEL)], foreground=[("active", FG)]
        )
        style.configure(
            "TCheckbutton", background=PANEL, foreground=FG, font=("Segoe UI", 10)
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
            fieldbackground=[("readonly", FIELD)],
            foreground=[("readonly", FG)],
        )
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        style.configure(
            "Small.TButton",
            background=FIELD,
            foreground=FG,
            bordercolor=BORDER,
            lightcolor=FIELD,
            darkcolor=FIELD,
            font=("Segoe UI", 9),
            padding=(8, 3),
        )
        style.map("Small.TButton", background=[("active", "#3f444d")])

    def _card(self, parent: tk.Widget, title: str, *, padx: int = 16) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=title, padding=(14, 8, 14, 10))
        frame.pack(fill="x", padx=padx, pady=(0, 10))
        return frame

    def _button(
        self,
        parent: tk.Widget,
        text: str,
        command: Any,
        *,
        bg: str = ACCENT,
        active: str = ACCENT_HOVER,
        font_size: int = 10,
        padx: int = 16,
        pady: int = 7,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg="#ffffff",
            activebackground=active,
            activeforeground="#ffffff",
            disabledforeground="#8a938d",
            relief="flat",
            font=("Segoe UI", font_size, "bold"),
            padx=padx,
            pady=pady,
            cursor="hand2",
            bd=0,
        )

    # ----------------------------------------------------------------- main page
    def _build_main_page(self) -> None:
        f = self.main_frame
        header = ttk.Frame(f, style="Bg.TFrame")
        header.pack(fill="x", padx=18, pady=(14, 10))
        ttk.Label(header, text="OSRS OpenCV Bot", style="Header.TLabel").pack(
            anchor="w"
        )

        status = self._card(f, "STATUS")
        self.main_window_label = tk.Label(
            status,
            text="Checking RuneLite…",
            bg=PANEL,
            fg=FG,
            font=("Segoe UI", 10),
            anchor="w",
            justify="left",
            wraplength=860,
        )
        self.main_window_label.pack(fill="x", anchor="w")
        self._window_labels.append(self.main_window_label)
        client_row = tk.Frame(status, bg=PANEL)
        client_row.pack(fill="x", anchor="w", pady=(8, 0))
        tk.Label(
            client_row,
            text="RuneLite client",
            bg=PANEL,
            fg=FG,
            font=("Segoe UI", 10),
        ).pack(side="left")
        self.client_combo = ttk.Combobox(
            client_row,
            textvariable=self._client_var,
            state="disabled",
            width=58,
            font=("Segoe UI", 9),
        )
        self.client_combo.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.client_combo.bind("<<ComboboxSelected>>", self._on_client_selected)
        self.client_refresh_button = ttk.Button(
            client_row,
            text="Refresh",
            style="Small.TButton",
            command=self._on_client_refresh,
        )
        self.client_refresh_button.pack(side="left", padx=(8, 0))
        self.assets_label = tk.Label(
            status,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=860,
        )
        self.assets_label.pack(fill="x", anchor="w", pady=(4, 0))
        login_row = tk.Frame(status, bg=PANEL)
        login_row.pack(fill="x", anchor="w", pady=(8, 0))
        self.login_button = self._button(
            login_row,
            "Log in to game",
            self._on_login,
            bg=BLUE,
            active=BLUE,
            font_size=9,
            padx=14,
            pady=5,
        )
        self.login_button.pack(side="left")
        self.login_status_label = tk.Label(
            login_row,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
        )
        self.login_status_label.pack(side="left", padx=(10, 0))

        ttk.Label(
            f,
            text="CHOOSE A BOT",
            background=BG,
            foreground=MUTED,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=20, pady=(2, 4))
        cards = tk.Frame(f, bg=BG)
        cards.pack(fill="x", padx=16, pady=(0, 8))
        for spec in self.specs:
            self._bot_card(cards, spec)

        ttk.Label(
            f,
            text="F12 stops a running bot.",
            background=BG,
            foreground=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=20, pady=(4, 0))

    def _bot_status_line(self, spec: BotSpec) -> str:
        if spec.id == "combat":
            return "monsters: " + (", ".join(monster_word_choices()) or "none captured")
        if spec.id == "woodcutting":
            return f"tree types: {', '.join(tree_word_choices()) or 'none'}"
        if spec.id == "travel":
            routes = list_macros("route")
            return f"routes recorded: {len(routes)}" + (
                f" ({', '.join(routes[:3])})" if routes else ""
            )
        return ""

    def _bot_card(self, parent: tk.Widget, spec: BotSpec) -> None:
        card = tk.Frame(
            parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1
        )
        card.pack(fill="x", pady=4)
        left = tk.Frame(card, bg=PANEL)
        left.pack(side="left", fill="x", expand=True, padx=(14, 8), pady=10)
        accent = spec.accent or ACCENT
        tk.Label(
            left, text=spec.name, bg=PANEL, fg=FG, font=("Segoe UI", 12, "bold")
        ).pack(anchor="w")
        tk.Label(
            left, text=spec.tagline, bg=PANEL, fg=accent, font=("Segoe UI", 9, "bold")
        ).pack(anchor="w")
        status_line = self._bot_status_line(spec)
        if status_line:
            tk.Label(
                left,
                text=status_line,
                bg=PANEL,
                fg="#c8cdd2",
                font=("Consolas", 9),
            ).pack(anchor="w", pady=(4, 0))
        btn = self._button(
            card,
            "Open  →",
            lambda s=spec: self._select_bot(s),
            bg=accent,
            active=accent,
            font_size=10,
            padx=18,
            pady=9,
        )
        btn.pack(side="right", padx=14)

    # ------------------------------------------------------------------ bot page
    def _select_bot(self, spec: BotSpec) -> None:
        if self.worker is not None and self.worker.is_alive():
            messagebox.showinfo("Bot running", "Stop the bot before switching bots.")
            return
        self.spec = spec
        if self._bot_frame is not None:
            self._bot_frame.destroy()
        self._bot_frame = tk.Frame(self.bot_frame, bg=BG)
        self._bot_frame.pack(fill="both", expand=True)
        self._build_bot_page(spec)
        self.main_frame.pack_forget()
        self.bot_frame.pack(fill="both", expand=True)
        self._refresh_status()
        try:
            self.canvas.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _build_bot_page(self, spec: BotSpec) -> None:
        f = self._bot_frame
        assert f is not None
        self.option_vars = {}
        self.option_widgets = {}

        top = tk.Frame(f, bg=BG)
        top.pack(fill="x", padx=16, pady=(12, 4))
        back = tk.Button(
            top,
            text="←  All bots",
            command=self._back_to_main,
            bg=FIELD,
            fg=FG,
            activebackground="#3f444d",
            activeforeground=FG,
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=5,
            cursor="hand2",
            bd=0,
        )
        back.pack(side="left")
        titles = tk.Frame(top, bg=BG)
        titles.pack(side="left", padx=(14, 0))
        tk.Label(
            titles, text=spec.name, bg=BG, fg=FG, font=("Segoe UI", 15, "bold")
        ).pack(anchor="w")
        tk.Label(
            titles,
            text=spec.tagline,
            bg=BG,
            fg=spec.accent,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        status = self._card(f, "STATUS")
        label = tk.Label(
            status,
            text="Checking RuneLite…",
            bg=PANEL,
            fg=FG,
            font=("Segoe UI", 10),
            anchor="w",
            justify="left",
        )
        label.pack(fill="x", anchor="w")
        self._window_labels.append(label)

        # ---- tabs: actual bot vs antiban
        self.bot_tabs = ttk.Notebook(f)
        self.bot_tabs.pack(fill="x", padx=16, pady=(0, 10))
        bot_tab = ttk.Frame(self.bot_tabs, style="Bg.TFrame", padding=(4, 8, 4, 0))
        antiban_tab = ttk.Frame(self.bot_tabs, style="Bg.TFrame", padding=(4, 8, 4, 0))
        self.bot_tabs.add(bot_tab, text="Bot")
        self.bot_tabs.add(antiban_tab, text="Antiban")

        # ---- options
        card = self._card(bot_tab, "BOT OPTIONS", padx=0)
        card.columnconfigure(2, weight=1)
        for row, field in enumerate(spec.options):
            self._option_row(card, row, field)
        extra_rows = len(spec.options)
        if spec.id == "travel":
            self._recorder_button_row(
                card,
                extra_rows,
                "●  Record new route",
                "Record: walk from city A to city B using the minimap (real mouse); F9 stops",
                kind="route",
                refresh_key="route",
                accent=BLUE,
            )
            extra_rows += 1
        if spec.id in ("woodcutting", "travel"):
            ttk.Button(
                card,
                text="Refresh choices",
                style="Small.TButton",
                command=self._refresh_option_choices,
            ).grid(row=extra_rows, column=0, sticky="w", pady=(8, 0))

        # ---- antiban tab: details + shared antiban options
        details = self._card(antiban_tab, "ANTIBAN DETAILS", padx=0)
        detail_lines = list(spec.antiban_details) or [
            "Humanised mouse movement and randomized timing are active for this bot.",
            "PlayerSense per-account profile is loaded on START.",
            "Short idle breaks and scheduled long breaks are active.",
        ]
        for line in detail_lines:
            ttk.Label(
                details,
                text=f"\u2022 {line}",
                style="Muted.TLabel",
                wraplength=860,
                justify="left",
            ).pack(anchor="w", pady=(3, 0))
        ttk.Label(
            details,
            text="\u2022 Break ranges are saved per session (after min-to-max minutes, for min-to-max minutes; both 0 = off) and each scheduled break picks a random value inside each range.",
            style="Muted.TLabel",
            wraplength=860,
            justify="left",
        ).pack(anchor="w", pady=(3, 0))

        inputs = self._card(antiban_tab, "ANTIBAN OPTIONS", padx=0)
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
            # Legacy single value meant "value randomized by +/- 1-30 min".
            return (
                f"{max(1.0, value - 30.0):g}",
                f"{value + 30.0:g}",
            )

        mode_saved = _run_text("mode", "cursor")
        self.mode_var = tk.StringVar(
            value=mode_saved if mode_saved in {"cursor", "background"} else "cursor"
        )
        ttk.Label(inputs, text="Input mode", style="Muted.TLabel").pack(anchor="w")
        ttk.Radiobutton(
            inputs,
            text="Cursor \u2014 SendInput (recommended; moves your real mouse while working)",
            variable=self.mode_var,
            value="cursor",
        ).pack(anchor="w", pady=(4, 0))
        ttk.Radiobutton(
            inputs,
            text="Background \u2014 posted window messages (your mouse stays free; experimental)",
            variable=self.mode_var,
            value="background",
        ).pack(anchor="w", pady=(3, 0))
        ttk.Label(
            inputs,
            text="Background mode is NOT a lower-risk input method than cursor mode \u2014 it only "
            "frees your mouse.  Keep the real cursor off the game window while it runs.",
            style="Warning.TLabel",
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

        after_low, after_high = _saved_break_range("break_after", ("30", "60"))
        for_low, for_high = _saved_break_range("break_for", ("5", "15"))
        self.break_after_min_var = tk.StringVar(value=after_low)
        self.break_after_max_var = tk.StringVar(value=after_high)
        self.break_for_min_var = tk.StringVar(value=for_low)
        self.break_for_max_var = tk.StringVar(value=for_high)

        def _entry(parent: tk.Misc, var: tk.StringVar, width: int = 8) -> tk.Entry:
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
                font=("Segoe UI", 10),
                justify="center",
            )
            entry.bind("<FocusOut>", lambda _event: self._save_settings())
            entry.bind("<Return>", lambda _event: self._save_settings())
            return entry

        # Scheduled break timing only; duration/max-attack/max-probe fields
        # were removed (the bot runs until stopped and finishes each kill).
        break_row = ttk.Frame(inputs)
        break_row.pack(fill="x", pady=(10, 0))
        ttk.Label(break_row, text="Scheduled break: after").pack(side="left")
        _entry(break_row, self.break_after_min_var, width=4).pack(
            side="left", padx=(5, 2)
        )
        ttk.Label(break_row, text="to").pack(side="left")
        _entry(break_row, self.break_after_max_var, width=4).pack(
            side="left", padx=(2, 5)
        )
        ttk.Label(break_row, text="minutes, for").pack(side="left")
        _entry(break_row, self.break_for_min_var, width=4).pack(
            side="left", padx=(5, 2)
        )
        ttk.Label(break_row, text="to").pack(side="left")
        _entry(break_row, self.break_for_max_var, width=4).pack(
            side="left", padx=(2, 5)
        )
        ttk.Label(break_row, text="minutes (both 0 = off)").pack(side="left")
        ttk.Label(
            inputs,
            text="Each break waits a random time between the after values and "
            "lasts a random time between the for values (re-rolled every break).  "
            "The bot logs out for each scheduled break and logs back in when it "
            "finishes.",
            style="Muted.TLabel",
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

        self.idle_after_var = tk.StringVar(value=_run_text("idle_after", "4"))
        self.idle_for_var = tk.StringVar(value=_run_text("idle_for", "15"))
        idle_row = ttk.Frame(inputs)
        idle_row.pack(fill="x", pady=(10, 0))
        ttk.Label(idle_row, text="Idle break: after").pack(side="left")
        _entry(idle_row, self.idle_after_var, width=5).pack(side="left", padx=(5, 5))
        ttk.Label(idle_row, text="minutes, for").pack(side="left")
        _entry(idle_row, self.idle_for_var, width=5).pack(side="left", padx=(5, 5))
        ttk.Label(idle_row, text="seconds (0 = off)").pack(side="left")
        ttk.Label(
            inputs,
            text="Short idle pauses between actions/targets, randomized +/-25% around "
            "these values (0 disables them).  PlayerSense short-break bias still applies.",
            style="Muted.TLabel",
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

        def _run_bool(key: str, default: bool) -> bool:
            raw = saved_run.get(key, default)
            if isinstance(raw, bool):
                return raw
            if isinstance(raw, str):
                return raw.strip().lower() not in {"", "0", "false", "no", "off"}
            return bool(raw)

        self.camera_rotation_var = tk.BooleanVar(
            value=_run_bool("camera_rotation", True)
        )
        ttk.Checkbutton(
            inputs,
            text="Occasional camera rotation (left/right arrow keys, up to 180 deg)",
            variable=self.camera_rotation_var,
            command=self._save_settings,
        ).pack(anchor="w", pady=(12, 0))
        ttk.Label(
            inputs,
            text="When not fighting, every ~1-2.5 minutes (random) turn the camera left or "
            "right by a random angle up to 180 deg using the LEFT/RIGHT arrow keys.  "
            "No up/down pitch tilt.  Uncheck to disable.",
            style="Muted.TLabel",
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(3, 0))

        sense_card = self._card(antiban_tab, "PLAYERSENSE", padx=0)
        sense = load_player_sense(self._current_account_name())
        self._sense_summary_var = tk.StringVar(value=sense.summary())
        ttk.Label(
            sense_card,
            textvariable=self._sense_summary_var,
            style="Muted.TLabel",
            wraplength=820,
            justify="left",
        ).pack(anchor="w")
        ttk.Label(
            sense_card,
            text="Per-account behavioural profile (player_sense.json).  Edit the "
            "multipliers to match how you play, or re-roll a fresh random profile.",
            style="Muted.TLabel",
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))
        self._button(
            sense_card,
            "Edit PlayerSense...",
            self._open_playersense_dialog,
            font_size=9,
            padx=12,
            pady=5,
        ).pack(anchor="w", pady=(8, 0))
        # ---- buttons / stats
        buttons = ttk.Frame(f, style="Bg.TFrame")
        buttons.pack(fill="x", padx=16, pady=(0, 6))
        self.start_button = self._button(
            buttons, "▶  START BOT", self._on_start, font_size=11, padx=22, pady=9
        )
        self.start_button.pack(side="left")
        self.stop_button = self._button(
            buttons,
            "■  STOP",
            self._on_stop,
            bg=DANGER,
            active=DANGER_HOVER,
            font_size=11,
            padx=22,
            pady=9,
        )
        self.stop_button.configure(state="disabled")
        self.stop_button.pack(side="left", padx=(10, 0))
        self.state_label = tk.Label(
            buttons, text="Idle", bg=BG, fg=MUTED, font=("Segoe UI", 10)
        )
        self.state_label.pack(side="right")
        self.stats_label = tk.Label(
            buttons, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9)
        )
        self.stats_label.pack(side="right", padx=(0, 14))
        self.timer_label = tk.Label(
            f,
            text="Active 00:00  |  Antiban time 00:00  |  Elapsed 00:00",
            bg=BG,
            fg=MUTED,
            font=("Consolas", 9),
            anchor="w",
        )
        self.timer_label.pack(fill="x", padx=16, pady=(0, 6))

        log_frame = ttk.LabelFrame(f, text="LOG", padding=(10, 6, 10, 8))
        log_frame.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.log_text = tk.Text(
            log_frame,
            bg="#17181b",
            fg="#d7dadd",
            insertbackground=FG,
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
            state="disabled",
            padx=8,
            pady=6,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        scroll = ttk.Scrollbar(
            log_frame, orient="vertical", command=self.log_text.yview
        )
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self._append_log(f"Loaded bot: {spec.name}. Configure options and press START.")

    def _option_row(self, parent: ttk.LabelFrame, row: int, field: OptionField) -> None:
        saved_options: dict[str, Any] = {}
        raw_options = self._settings.get("options")
        if isinstance(raw_options, dict) and self.spec is not None:
            entry = raw_options.get(self.spec.id)
            if isinstance(entry, dict):
                saved_options = entry
        saved_value = saved_options.get(field.key, field.default)
        ttk.Label(parent, text=field.label).grid(
            row=row, column=0, sticky="w", padx=(0, 10), pady=(6, 0)
        )
        if field.kind == "bool":
            var: tk.Variable = tk.BooleanVar(value=bool(saved_value))
            ttk.Checkbutton(parent, variable=var).grid(
                row=row, column=1, sticky="w", pady=(6, 0)
            )
        elif field.kind == "choice":
            choices = field.resolved_choices()
            var = tk.StringVar()
            combo = ttk.Combobox(
                parent,
                textvariable=var,
                state="readonly",
                width=34,
                values=choices,
                font=("Segoe UI", 10),
            )
            default = str(saved_value)
            if default and default in choices:
                var.set(default)
            elif choices:
                var.set(choices[0])
            combo.grid(row=row, column=1, sticky="w", pady=(6, 0))
            self.option_widgets[field.key] = combo
        else:
            var = tk.StringVar(value=str(saved_value))
            entry = tk.Entry(
                parent,
                textvariable=var,
                width=field.width,
                bg=FIELD,
                fg=FG,
                insertbackground=FG,
                relief="flat",
                highlightthickness=1,
                highlightbackground=BORDER,
                highlightcolor=ACCENT,
                font=("Segoe UI", 10),
            )
            entry.grid(row=row, column=1, sticky="w", pady=(6, 0))
            entry.bind("<FocusOut>", lambda _event: self._save_settings())
            entry.bind("<Return>", lambda _event: self._save_settings())
        self.option_vars[field.key] = var
        if field.help:
            ttk.Label(
                parent,
                text=field.help,
                style="Muted.TLabel",
                wraplength=360,
                justify="left",
            ).grid(row=row, column=2, sticky="w", padx=(12, 0), pady=(6, 0))

    def _recorder_button_row(
        self,
        parent: ttk.LabelFrame,
        row: int,
        text: str,
        help_text: str,
        *,
        kind: str,
        refresh_key: str,
        accent: str,
    ) -> None:
        btn = self._button(
            parent,
            text,
            lambda: self._open_recorder(kind, refresh_key),
            bg=accent,
            active=accent,
            font_size=9,
            padx=12,
            pady=5,
        )
        btn.grid(row=row, column=0, sticky="w", pady=(12, 0))
        ttk.Label(
            parent, text=help_text, style="Muted.TLabel", wraplength=540, justify="left"
        ).grid(row=row, column=1, columnspan=2, sticky="w", padx=(12, 0), pady=(12, 0))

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
        self._append_log("Refreshed option choices.")

    # --------------------------------------------------------------- main switch
    def _save_settings(self) -> None:
        """Persist run settings (input mode, break times) and bot options."""
        saved_run = self._settings.get("run")
        run: dict[str, Any] = dict(saved_run) if isinstance(saved_run, dict) else {}
        for key, attr in (
            ("mode", "mode_var"),
            ("idle_after", "idle_after_var"),
            ("idle_for", "idle_for_var"),
            ("camera_rotation", "camera_rotation_var"),
        ):
            var = getattr(self, attr, None)
            if var is None:
                # Client selection / login / close can save before a bot page
                # has created these controls: keep the previously saved values
                # (including scheduled break times) instead of wiping them.
                continue
            try:
                value = var.get()
            except tk.TclError:
                continue
            run[key] = value
        if hasattr(self, "break_after_min_var"):
            run["break_after"] = (
                f"{self.break_after_min_var.get().strip()}-"
                f"{self.break_after_max_var.get().strip()}"
            )
        if hasattr(self, "break_for_min_var"):
            run["break_for"] = (
                f"{self.break_for_min_var.get().strip()}-"
                f"{self.break_for_max_var.get().strip()}"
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
        settings: dict[str, Any] = {"version": 1, "run": run, "options": options}
        saved_client = self._settings.get("client")
        if isinstance(saved_client, dict) and saved_client:
            settings["client"] = dict(saved_client)
        self._settings = settings
        try:
            save_gui_settings(self._settings)
        except OSError:
            pass

    def _back_to_main(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            messagebox.showinfo(
                "Bot running", "Stop the bot before going back to the bot list."
            )
            return
        self._save_settings()
        self._show_main()

    def _show_main(self) -> None:
        self.bot_frame.pack_forget()
        self.main_frame.pack(fill="both", expand=True)
        self._refresh_assets_label()
        self._refresh_status()
        try:
            self.canvas.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _refresh_assets_label(self) -> None:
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
        self.assets_label.configure(
            text=f"Hover word templates: {', '.join(words) or 'none'}  ·  "
            f"sprite templates: {templates}  ·  "
            f"routes: {len(list_macros('route'))}"
        )

    # ------------------------------------------------------------- game clients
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

    def _refresh_status(self) -> None:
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
        else:
            rect = win32.get_client_rect(hwnd)
            size = f"{rect[2]}×{rect[3]}" if rect else "?"
            fg = win32.is_foreground(hwnd)
            state = "foreground" if fg else "background"
            feed_ok = self._target_feed.read() is not None
            if feed_ok:
                plugin = "Target Lens feed active"
                color = OK_COLOR if fg else FG
            else:
                plugin = (
                    "Target Lens plugin NOT active — enable Target Lens in "
                    "RuneLite (close and reopen RuneLite after plugin updates)"
                )
                color = WARN
            pid = win32.get_window_pid(hwnd)
            text = (
                f"Game window: {win32.get_window_title(hwnd)}  ·  PID {pid}  ·  "
                f"{size}  ·  {state}  ·  {plugin}"
            )
        for label in list(self._window_labels):
            try:
                label.configure(text=text, fg=color)
            except tk.TclError:
                self._window_labels.remove(label)

    def _status_loop(self) -> None:
        self._refresh_clients()
        self._refresh_status()
        self.root.after(STATUS_MS, self._status_loop)

    def _update_timer_label(
        self,
        elapsed: float,
        active: float,
        antiban: float,
        break_remaining: float | None = None,
    ) -> None:
        label = getattr(self, "timer_label", None)
        if label is None:
            return
        text = (
            f"Active {_format_duration(active)}  |  "
            f"Antiban time {_format_duration(antiban)}  |  "
            f"Elapsed {_format_duration(elapsed)}"
        )
        if break_remaining is not None:
            text += f"  |  Break {_format_duration(max(0.0, break_remaining))} left"
        try:
            if label.winfo_exists():
                label.configure(text=text)
        except tk.TclError:
            pass

    def _refresh_timer(self) -> None:
        timer = getattr(self, "run_timer", None)
        if timer is None:
            return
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

    def _timer_loop(self) -> None:
        self._refresh_timer()
        self.root.after(TIMER_MS, self._timer_loop)

    # ------------------------------------------------------------- queue / logs
    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self._append_log(str(payload))
                elif kind == "done":
                    self._on_worker_done(payload)
                elif kind == "login_done":
                    self._on_login_done(payload)
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self._poll_queue)

    def _append_log(self, message: str) -> None:
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            try:
                telemetry.log(str(message), event="gui_log")
            except Exception:  # noqa: BLE001, S110 - logging must never break the UI
                pass
        if not hasattr(self, "log_text"):
            return
        try:
            if not self.log_text.winfo_exists():
                return
        except tk.TclError:
            return
        stamp = time.strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{stamp}] {message}\n")
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > 900:
            self.log_text.delete("1.0", f"{lines - 900}.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    # ------------------------------------------------------------ start / stop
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
            font=("Segoe UI", 12, "bold"),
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
            font=("Segoe UI", 9),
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
                font=("Segoe UI", 9),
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
                font=("Consolas", 8),
            ).pack(side="left", padx=(8, 0))
            tk.Label(
                row,
                text=f"{low:.2f}-{high:.2f}",
                bg=BG,
                fg=MUTED,
                font=("Consolas", 8),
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
            activebackground="#3f444d",
            activeforeground=FG,
            relief="flat",
            font=("Segoe UI", 9),
            padx=12,
            pady=5,
            cursor="hand2",
            bd=0,
        ).pack(side="left", padx=(8, 0))
        dlg.protocol("WM_DELETE_WINDOW", close)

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
        self._update_timer_label(0.0, 0.0, 0.0)
        self._worker_had_error = False
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.new_session(
                state="starting",
                phase=self.spec.id if self.spec is not None else "bot",
                metadata={
                    "application": "OSRS OpenCV Bot",
                    "bot_id": self.spec.id if self.spec is not None else "",
                    "input_mode": "background" if background else "cursor",
                    "options": options,
                    "break_after_minutes": break_after[0],
                    "break_after_max_minutes": break_after[1],
                    "break_for_minutes": break_for[0],
                    "break_for_max_minutes": break_for[1],
                    "client_hwnd": hwnd,
                    "client_pid": win32.get_window_pid(hwnd),
                    "client_title": win32.get_window_title(hwnd),
                },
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
        self.state_label.configure(text="Running…", fg=OK_COLOR)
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
            f"mode={'background' if background else 'cursor'}"
        )
        self.worker = threading.Thread(
            target=self._worker_main,
            args=(self.spec, options, ctx),
            daemon=True,
        )
        self.worker.start()

    def _on_login(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            messagebox.showinfo("Bot running", "Stop the bot before logging in.")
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
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.new_session(
                state="logging_in",
                phase="login",
                metadata={
                    "application": "OSRS OpenCV Bot",
                    "action": "login",
                    "input_mode": "background" if background else "cursor",
                    "client_hwnd": hwnd,
                    "client_pid": win32.get_window_pid(hwnd),
                    "client_title": win32.get_window_title(hwnd),
                },
            )
        self._login_thread = threading.Thread(
            target=self._login_worker,
            args=(hwnd, background),
            daemon=True,
        )
        try:
            self.login_button.configure(state="disabled")
            self.login_status_label.configure(text="Logging in...", fg=WARN)
        except tk.TclError:
            pass
        if not background:
            win32.focus_window(hwnd)
        self._login_thread.start()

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
        try:
            self.login_button.configure(state="normal")
        except tk.TclError:
            pass
        if isinstance(payload, Exception):
            message = f"Login failed: {payload}"
            try:
                self.login_status_label.configure(text=message, fg=DANGER)
            except tk.TclError:
                pass
            self._append_log(message)
            telemetry = getattr(self, "telemetry", None)
            if telemetry is not None:
                telemetry.set_state(
                    "idle", phase="idle", details={"outcome": "login_error"}
                )
            return
        message = payload.summary()
        try:
            self.login_status_label.configure(
                text=message, fg=OK_COLOR if payload.ok else DANGER
            )
        except tk.TclError:
            pass
        self._append_log(message)
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.set_state(
                "idle",
                phase="idle",
                details={
                    "outcome": "login_ok" if payload.ok else "login_failed",
                    "summary": message,
                },
            )

    def _worker_main(
        self, spec: BotSpec, options: dict[str, Any], ctx: BotRunContext
    ) -> None:
        summary: str | None = None
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.set_state("running", phase=spec.id, details={"bot_id": spec.id})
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
        self.run_timer = None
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
            outcome = (
                "error" if had_error else ("stopped" if was_stopping else "completed")
            )
            telemetry.set_state(
                "idle",
                phase="idle",
                details={"outcome": outcome, "summary": summary or ""},
            )
        self.worker = None
        self.stop_event = None
        try:
            self.start_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self.state_label.configure(text="Idle", fg=MUTED)
            if summary:
                self.stats_label.configure(text=summary)
                self._append_log("done: " + summary)
        except tk.TclError:
            pass
        if getattr(self, "_minimised_for_run", False):
            self._minimised_for_run = False
            try:
                self.root.deiconify()
                self.root.lift()
            except tk.TclError:
                pass

    def _on_bot_progress(self, note: str, fields: dict[str, Any]) -> None:
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.progress(note, fields=fields)

    def _on_stop(self) -> None:
        self._save_settings()
        if self.stop_event is not None:
            self.stop_event.set()
            telemetry = getattr(self, "telemetry", None)
            if telemetry is not None:
                telemetry.set_state(
                    "stopping", phase="stopping", details={"stop_requested": True}
                )
            self._append_log("Stop requested by user…")
            try:
                self.stop_button.configure(state="disabled")
            except tk.TclError:
                pass

    # -------------------------------------------------------------- recording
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

        tk.Label(dlg, text=title, bg=PANEL, fg=FG, font=("Segoe UI", 12, "bold")).pack(
            anchor="w", padx=14, pady=(12, 4)
        )
        steps = (
            "1. Name the route, press Start recording.\n"
            "2. Walk from city A to city B in RuneLite with the real mouse\n"
            "   (click the minimap to walk; click doors/obstacles as needed).\n"
            "3. Press F9 (or Stop & save) when you arrive."
        )
        tk.Label(
            dlg, text=steps, bg=PANEL, fg=MUTED, font=("Segoe UI", 9), justify="left"
        ).pack(anchor="w", padx=14)
        name_row = tk.Frame(dlg, bg=PANEL)
        name_row.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(name_row, text="Name", bg=PANEL, fg=FG, font=("Segoe UI", 10)).pack(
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
            font=("Segoe UI", 10),
        )
        name_entry.pack(side="left", padx=(10, 0))
        count_label = tk.Label(
            dlg, text="0 clicks recorded", bg=PANEL, fg=MUTED, font=("Consolas", 9)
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
            activebackground="#3f444d",
            activeforeground=FG,
            relief="flat",
            font=("Segoe UI", 9),
            padx=10,
            pady=5,
            cursor="hand2",
            bd=0,
        )
        cancel_btn.pack(side="left", padx=(8, 0))
        dlg.protocol("WM_DELETE_WINDOW", cancel)

    def _record_poll(self) -> None:
        rec = self._recorder
        if rec is None:
            return
        try:
            count = rec.poll()
            if self._record_count is not None:
                self._record_count.configure(
                    text=f"● Recording… {count} click(s). F9 stops (or click Stop & save).",
                    fg=DANGER,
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
        if self._recorder is not None:
            self._cancel_recorder()
        if self._sense_dialog is not None:
            try:
                self._sense_dialog.destroy()
            except tk.TclError:
                pass
            self._sense_dialog = None
        if self.stop_event is not None:
            self.stop_event.set()
        if self._login_stop is not None:
            self._login_stop.set()
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.close(final_state="closed")
        self.root.destroy()


def main() -> None:
    win32.enable_dpi_awareness()
    # Opening the bot only installs Target Lens + the launcher agent and
    # configures RuneLite's launcher settings.  It never launches RuneLite.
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
    app = BotApp(root)
    app.set_runelite_launch(launch)
    root.mainloop()


if __name__ == "__main__":
    main()
