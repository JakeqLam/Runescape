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

import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

from opencvbot import win32
from opencvbot.bots import BotSpec, OptionField
from opencvbot.bots.base import monster_word_choices, tree_word_choices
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
from opencvbot.storage import list_macros
from opencvbot.vision import DEFAULT_TEMPLATES_DIR

UI_FONT = "Segoe UI"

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


class LegacyBotApp(RuntimeControllerMixin):
    """Frozen Legacy V1 interface: original bot-picker and tabbed bot pages.

    Runtime, settings, clients, controllers, telemetry and observers are shared
    through RuntimeControllerMixin; modern dashboard features are not shown here.
    """

    UI_OK_COLOR = OK_COLOR
    UI_WARN = WARN
    UI_DANGER = DANGER
    UI_MUTED = MUTED

    def __init__(
        self,
        root: tk.Tk,
        templates_dir: Path | str = DEFAULT_TEMPLATES_DIR,
        hover_dir: Path | str = DEFAULT_HOVER_DIR,
    ) -> None:
        self._init_runtime_state(
            root,
            templates_dir,
            hover_dir,
            ui_mode="legacy",
            preview_scenario=None,
        )
        self._bot_frame: tk.Frame | None = None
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
            side="left"
        )
        self._make_interface_selector(
            header, bg=BG, fg=FG, muted=MUTED, font=(UI_FONT, 9)
        ).pack(side="right", anchor="e")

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
        self._make_interface_selector(
            top, bg=BG, fg=FG, muted=MUTED, font=(UI_FONT, 9)
        ).pack(side="right", anchor="e")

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

    def _append_log(
        self,
        message: str,
        *,
        level: str | None = None,
        source: str = "GUI",
        operation: str | None = None,
    ) -> None:
        _ = (source, operation)
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            try:
                telemetry.log(
                    str(message),
                    level=level or "INFO",
                    event="gui_log",
                )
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
    def _render_timer_tick(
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


__all__ = ["LegacyBotApp"]
