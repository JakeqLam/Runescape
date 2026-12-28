"""Standalone Tkinter interface for the Tutorial Island Agent Lab."""

from __future__ import annotations

import base64
import json
import queue
import random
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

import cv2

from opencvbot.session import (
    GameClient,
    SessionState,
    list_game_clients,
    probe_window_session,
    target_feed_for_client,
)

from . import APP_NAME, APP_VERSION, data_dir
from .curriculum import (
    load_capture_plan,
    load_curriculum,
    load_simulation,
)
from .observations import (
    append_annotation,
    list_recordings,
    load_episode,
    observe_pixel_frame,
    record_frame_episode,
)
from .reasoning import (
    MODE_COMPARATIVE,
    MODE_INDEPENDENT_VISUAL,
    MODE_LABELS,
    MODE_REFERENCE_ASSISTED,
    TutorialIslandAgent,
)
from .reference import OptionalReferenceProvider
from .run import run_and_write
from .storage import load_settings, save_settings

BG = "#1f2125"
PANEL = "#2a2d33"
FIELD = "#343840"
FG = "#e8eaed"
MUTED = "#9aa0a6"
ACCENT = "#3f9d63"
WARN = "#e0a13a"
OK = "#6fcf8a"
ERROR = "#c94b48"
BLUE = "#4c7fd0"


class TutorialIslandApp:
    """Functional Agent Lab UI: viewport, curriculum, observations, reference, replay, benchmark."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.objective = load_curriculum()
        self.reference = OptionalReferenceProvider()
        self.mode_var = tk.StringVar(value=MODE_COMPARATIVE)
        self.client_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(
            value=(
                "Ready  -  read-only observation; login is explicit "
                "user-initiated only."
            )
        )
        self.session_var = tk.StringVar(value="Session: not checked")
        self.login_status_var = tk.StringVar(value="")
        self.agent = TutorialIslandAgent(
            self.objective, mode=self.mode_var.get(), reference_provider=self.reference
        )
        self._clients: list[GameClient] = []
        self._client_labels: dict[str, GameClient] = {}
        self._current_frame = None
        self._current_observation: dict[str, Any] | None = None
        self._current_perception: dict[str, Any] | None = None
        self._last_result = None
        self._last_session_state: SessionState | None = None
        self._episode: dict[str, Any] | None = None
        self._episode_index = 0
        self._episode_path: Path | None = None
        self._photo = None
        self.settings = load_settings()
        self.login_background_var = tk.BooleanVar(
            value=bool(self.settings.get("login_background", True))
        )
        self._login_thread: threading.Thread | None = None
        self._login_stop: threading.Event | None = None
        self._login_queue: queue.Queue[tuple[str, Any]] = queue.Queue()

        root.title(f"{APP_NAME} {APP_VERSION}")
        root.geometry("1280x860")
        root.minsize(1000, 700)
        root.configure(bg=BG)
        self._setup_style()
        saved_mode = self.settings.get("mode")
        if saved_mode in MODE_LABELS:
            self.mode_var.set(saved_mode)
        self._build_header()
        self._build_tabs()
        self._build_agent_tab()
        self._build_observation_tab()
        self._build_reference_tab()
        self._build_replay_benchmark_tab()
        self._refresh_clients(initial=True)
        self._refresh_curriculum()
        self._refresh_reference_panel()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=PANEL)
        style.configure("Bg.TFrame", background=BG)
        style.configure("TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 9))
        style.configure(
            "Muted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9)
        )
        style.configure(
            "Header.TLabel", background=BG, foreground=FG, font=("Segoe UI", 14, "bold")
        )
        style.configure("TButton", background=FIELD, foreground=FG, padding=(8, 4))
        style.configure(
            "Accent.TButton", background=ACCENT, foreground="white", padding=(10, 5)
        )
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=FIELD,
            foreground=MUTED,
            padding=(12, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", PANEL)],
            foreground=[("selected", FG)],
        )
        style.configure(
            "Treeview",
            background=FIELD,
            fieldbackground=FIELD,
            foreground=FG,
            rowheight=23,
        )
        style.configure("Treeview.Heading", background=PANEL, foreground=FG)

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(
            header,
            text=f"{APP_NAME}  {APP_VERSION}",
            bg=BG,
            fg=FG,
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")
        tk.Label(
            header, text=f"data: {data_dir()}", bg=BG, fg=MUTED, font=("Segoe UI", 8)
        ).pack(side="right")
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=12, pady=(0, 6))
        tk.Label(bar, text="Reasoning mode", bg=BG, fg=MUTED).pack(side="left")
        self.mode_combo = ttk.Combobox(
            bar,
            textvariable=self.mode_var,
            state="readonly",
            width=30,
            values=[
                MODE_LABELS[m]
                for m in (
                    MODE_COMPARATIVE,
                    MODE_REFERENCE_ASSISTED,
                    MODE_INDEPENDENT_VISUAL,
                )
            ],
        )
        self.mode_combo.pack(side="left", padx=(6, 16))
        self.mode_combo.bind("<<ComboboxSelected>>", self._on_mode_changed)
        tk.Label(bar, text="RuneLite window", bg=BG, fg=MUTED).pack(side="left")
        self.client_combo = ttk.Combobox(
            bar, textvariable=self.client_var, state="readonly", width=34
        )
        self.client_combo.pack(side="left", padx=(6, 6))
        ttk.Button(bar, text="Refresh", command=self._refresh_clients).pack(side="left")
        ttk.Button(bar, text="Capture", command=self.capture_live_frame).pack(
            side="left", padx=(6, 0)
        )
        ttk.Button(
            bar,
            text="Record + Observe",
            style="Accent.TButton",
            command=self.capture_and_record,
        ).pack(side="left", padx=(6, 0))
        session_row = tk.Frame(self.root, bg=BG)
        session_row.pack(fill="x", padx=12, pady=(0, 4))
        tk.Label(
            session_row,
            textvariable=self.session_var,
            bg=BG,
            fg=MUTED,
            anchor="w",
        ).pack(side="left")
        ttk.Button(
            session_row, text="Check session", command=self.refresh_session_state
        ).pack(side="right", padx=(6, 0))
        self.login_button = ttk.Button(
            session_row,
            text="Log in to game...",
            command=self.user_initiated_login,
        )
        self.login_button.pack(side="right", padx=(6, 0))
        tk.Checkbutton(
            session_row,
            text="Background input",
            variable=self.login_background_var,
            command=self._on_login_background_changed,
            bg=BG,
            fg=MUTED,
            activebackground=BG,
            activeforeground=FG,
            selectcolor=BG,
            highlightthickness=0,
        ).pack(side="right", padx=(6, 0))
        tk.Label(
            session_row,
            textvariable=self.login_status_var,
            bg=BG,
            fg=WARN,
            anchor="w",
        ).pack(side="left", padx=(12, 0))
        tk.Label(
            self.root, textvariable=self.status_var, bg=BG, fg=OK, anchor="w"
        ).pack(fill="x", padx=12, pady=(0, 4))

    def _build_tabs(self) -> None:
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.agent_tab = ttk.Frame(self.tabs)
        self.observation_tab = ttk.Frame(self.tabs)
        self.reference_tab = ttk.Frame(self.tabs)
        self.replay_tab = ttk.Frame(self.tabs)
        self.tabs.add(self.agent_tab, text="Agent Lab")
        self.tabs.add(self.observation_tab, text="Observation Inspector")
        self.tabs.add(self.reference_tab, text="Reference & Discrepancies")
        self.tabs.add(self.replay_tab, text="Replay & Benchmark")

    def _build_agent_tab(self) -> None:
        left = tk.Frame(self.agent_tab, bg=BG)
        left.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        tk.Label(
            left,
            text="Gameplay observation viewport (read-only)",
            bg=BG,
            fg=FG,
            anchor="w",
        ).pack(fill="x")
        self.viewport = tk.Canvas(
            left,
            bg="#111316",
            width=640,
            height=420,
            highlightthickness=1,
            highlightbackground="#3a3f47",
        )
        self.viewport.pack(fill="both", expand=True, pady=(4, 6))
        self.viewport_text = self.viewport.create_text(
            320,
            210,
            text="No frame captured.\nSelect RuneLite window and Capture, or replay an episode.",
            fill=MUTED,
            font=("Segoe UI", 10),
            justify="center",
        )
        controls = tk.Frame(left, bg=BG)
        controls.pack(fill="x")
        ttk.Button(controls, text="Reset agent", command=self.reset_agent).pack(
            side="left"
        )
        ttk.Button(
            controls, text="Load bundled simulation", command=self.load_bundled_replay
        ).pack(side="left", padx=6)
        ttk.Button(controls, text="Step replay", command=self.step_replay).pack(
            side="left"
        )
        ttk.Button(controls, text="Replay all", command=self.replay_all).pack(
            side="left", padx=6
        )
        ttk.Button(controls, text="Run benchmark", command=self.run_benchmark_ui).pack(
            side="left"
        )
        self.mode_explain_label = tk.Label(
            left,
            text="",
            bg=BG,
            fg=MUTED,
            justify="left",
            anchor="w",
            wraplength=640,
        )
        self.mode_explain_label.pack(fill="x", pady=(6, 0))
        self._update_mode_explanation()

        right = tk.Frame(self.agent_tab, bg=BG)
        right.pack(side="right", fill="y", padx=(0, 8), pady=8)
        tk.Label(
            right, text="Curriculum & objective progression", bg=BG, fg=FG, anchor="w"
        ).pack(fill="x")
        self.curriculum_tree = ttk.Treeview(
            right, columns=("step", "status"), show="headings", height=9
        )
        self.curriculum_tree.heading("step", text="Objective / step")
        self.curriculum_tree.heading("status", text="Verified status")
        self.curriculum_tree.column("step", width=300)
        self.curriculum_tree.column("status", width=120)
        self.curriculum_tree.pack(fill="x", pady=(4, 6))
        tk.Label(
            right,
            text="Reference guidance (optional, never completion evidence)",
            bg=BG,
            fg=WARN,
            anchor="w",
        ).pack(fill="x")
        self.guidance_text = tk.Text(
            right, height=8, width=54, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.guidance_text.pack(fill="x", pady=(4, 6))
        tk.Label(
            right,
            text="Reference-versus-observation discrepancies",
            bg=BG,
            fg=WARN,
            anchor="w",
        ).pack(fill="x")
        self.discrepancy_list = tk.Listbox(
            right, height=6, bg=FIELD, fg=FG, relief="flat"
        )
        self.discrepancy_list.pack(fill="x", pady=(4, 6))
        tk.Label(
            right,
            text="Independent agent inference / diagnostics",
            bg=BG,
            fg=BLUE,
            anchor="w",
        ).pack(fill="x")
        self.reasoning_text = tk.Text(
            right, height=10, width=54, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.reasoning_text.pack(fill="both", expand=True, pady=(4, 0))

    def _build_observation_tab(self) -> None:
        container = tk.Frame(self.observation_tab, bg=BG)
        container.pack(fill="both", expand=True, padx=8, pady=8)
        tk.Label(
            container,
            text="Semantic environment inspector  -  directly observed facts, confidence, evidence, uncertainty",
            bg=BG,
            fg=FG,
        ).pack(anchor="w")
        self.semantic_text = tk.Text(
            container, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.semantic_text.pack(fill="both", expand=True, pady=(4, 6))
        row = tk.Frame(container, bg=BG)
        row.pack(fill="x")
        tk.Label(row, text="Inventory observation", bg=BG, fg=FG).grid(
            row=0, column=0, sticky="w"
        )
        self.inventory_text = tk.Text(
            row, height=10, width=64, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.inventory_text.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(row, text="Dialogue observation", bg=BG, fg=FG).grid(
            row=0, column=1, sticky="w"
        )
        self.dialogue_text = tk.Text(
            row, height=10, width=64, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.dialogue_text.grid(row=1, column=1, sticky="nsew")
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)

    def _build_reference_tab(self) -> None:
        container = tk.Frame(self.reference_tab, bg=BG)
        container.pack(fill="both", expand=True, padx=8, pady=8)
        tk.Label(
            container,
            text="Reference knowledge (optional Quest Helper-style provider)",
            bg=BG,
            fg=WARN,
        ).pack(anchor="w")
        self.reference_status_text = tk.Text(
            container, height=12, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.reference_status_text.pack(fill="x", pady=(4, 8))
        tk.Label(
            container,
            text="Discrepancy details and provenance separation",
            bg=BG,
            fg=WARN,
        ).pack(anchor="w")
        self.reference_detail_text = tk.Text(
            container, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.reference_detail_text.pack(fill="both", expand=True, pady=(4, 0))

    def _build_replay_benchmark_tab(self) -> None:
        container = tk.Frame(self.replay_tab, bg=BG)
        container.pack(fill="both", expand=True, padx=8, pady=8)
        top = tk.Frame(container, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="Episode", bg=BG, fg=FG).pack(side="left")
        self.episode_var = tk.StringVar(value="")
        self.episode_combo = ttk.Combobox(
            top, textvariable=self.episode_var, state="readonly", width=42
        )
        self.episode_combo.pack(side="left", padx=6)
        ttk.Button(top, text="Load", command=self.load_selected_episode).pack(
            side="left"
        )
        ttk.Button(top, text="Step", command=self.step_replay).pack(side="left", padx=4)
        ttk.Button(top, text="Replay all", command=self.replay_all).pack(side="left")
        ttk.Button(
            top,
            text="Run benchmark",
            style="Accent.TButton",
            command=self.run_benchmark_ui,
        ).pack(side="left", padx=8)
        self.replay_status_var = tk.StringVar(value="No episode loaded.")
        tk.Label(container, textvariable=self.replay_status_var, bg=BG, fg=MUTED).pack(
            anchor="w", pady=(4, 4)
        )
        tk.Label(
            container,
            text="Benchmark results / objective progression / uncertainty",
            bg=BG,
            fg=FG,
        ).pack(anchor="w")
        self.benchmark_text = tk.Text(
            container, height=12, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.benchmark_text.pack(fill="x", pady=(4, 8))
        tk.Label(
            container,
            text="Manual annotation workflow (saved in independent data dir)",
            bg=BG,
            fg=FG,
        ).pack(anchor="w")
        ann = tk.Frame(container, bg=BG)
        ann.pack(fill="x", pady=(4, 4))
        self.ann_note_var = tk.StringVar(value="")
        self.ann_status_var = tk.StringVar(value="")
        self.ann_step_var = tk.StringVar(value="")
        tk.Label(ann, text="Note", bg=BG, fg=MUTED).pack(side="left")
        tk.Entry(
            ann,
            textvariable=self.ann_note_var,
            width=36,
            bg=FIELD,
            fg=FG,
            insertbackground=FG,
        ).pack(side="left", padx=4)
        tk.Label(ann, text="Expected status", bg=BG, fg=MUTED).pack(side="left")
        tk.Entry(
            ann,
            textvariable=self.ann_status_var,
            width=16,
            bg=FIELD,
            fg=FG,
            insertbackground=FG,
        ).pack(side="left", padx=4)
        tk.Label(ann, text="Expected step", bg=BG, fg=MUTED).pack(side="left")
        tk.Entry(
            ann,
            textvariable=self.ann_step_var,
            width=22,
            bg=FIELD,
            fg=FG,
            insertbackground=FG,
        ).pack(side="left", padx=4)
        ttk.Button(
            ann, text="Save annotation", command=self.save_current_annotation
        ).pack(side="left", padx=4)
        tk.Label(
            container,
            text="Capture plan / failures and uncertainty blockers",
            bg=BG,
            fg=FG,
        ).pack(anchor="w")
        self.capture_text = tk.Text(
            container, height=10, bg=FIELD, fg=FG, wrap="word", relief="flat"
        )
        self.capture_text.pack(fill="both", expand=True, pady=(4, 0))
        self._refresh_episode_list()
        self.capture_text.insert("1.0", json.dumps(load_capture_plan(), indent=2))

    # ------------------------------------------------------------------ state
    def _on_mode_changed(self, _event: object = None) -> None:
        label = self.mode_var.get()
        mode = next(key for key, value in MODE_LABELS.items() if value == label)
        self.agent.set_mode(mode)
        self.settings["mode"] = mode
        save_settings(self.settings)
        self._update_mode_explanation()
        self._refresh_curriculum()

    def _update_mode_explanation(self) -> None:
        mode = self.agent.mode
        explanations = {
            MODE_INDEPENDENT_VISUAL: "Independent visual reasoning: reference guidance is hidden; progression uses only grounded observations and QH-001 completion predicates.",
            MODE_REFERENCE_ASSISTED: "Reference-assisted reasoning: optional reference guidance is shown alongside observations; completion still uses independent QH-001 predicates only.",
            MODE_COMPARATIVE: "Comparative evaluation: runs independent progression plus compares optional reference expectations against observed evidence and flags agreement/uncertainty/contradiction.",
        }
        self.mode_explain_label.configure(text=explanations[mode])

    def _refresh_curriculum(self) -> None:
        for item in self.curriculum_tree.get_children():
            self.curriculum_tree.delete(item)
        decision = (
            self._last_result.decision_dict if self._last_result is not None else None
        )
        completed = set(decision.get("completed_steps", [])) if decision else set()
        active = decision.get("active_step") if decision else None
        for step in self.objective.steps:
            if step.id in completed:
                status = "VERIFIED COMPLETE"
            elif step.id == active:
                status = "ACTIVE / " + (decision.get("status", "") if decision else "")
            else:
                status = "UNKNOWN / NOT REACHED"
            self.curriculum_tree.insert(
                "", "end", iid=step.id, values=(step.title, status)
            )
        if decision and self.objective.completion:
            self.curriculum_tree.insert(
                "",
                "end",
                iid="__objective__",
                values=(
                    "OBJECTIVE COMPLETION (independent predicate)",
                    "VERIFIED" if decision.get("completion") else "NOT VERIFIED",
                ),
            )

    def _refresh_reference_panel(self) -> None:
        status = self.reference.status_dict()
        self.reference_status_text.delete("1.0", "end")
        self.reference_status_text.insert("1.0", json.dumps(status, indent=2))
        self.guidance_text.delete("1.0", "end")
        self.reasoning_text.delete("1.0", "end")
        self.discrepancy_list.delete(0, "end")
        self.semantic_text.delete("1.0", "end")

    def apply_result(self, result) -> None:
        self._last_result = result
        self._refresh_curriculum()
        decision = result.decision_dict
        guidance = result.reference.get("guidance")
        self.guidance_text.delete("1.0", "end")
        if guidance:
            self.guidance_text.insert(
                "1.0",
                f"[REFERENCE GUIDANCE]\nStep: {guidance['step_id']}\n{guidance['guidance']}\nConfidence: {guidance['confidence']} | source: {guidance['source']}\nReference never determines completion.",
            )
        elif result.mode == MODE_INDEPENDENT_VISUAL:
            self.guidance_text.insert(
                "1.0",
                "Reference guidance intentionally hidden in independent visual mode.",
            )
        else:
            self.guidance_text.insert(
                "1.0", "No optional reference guidance available for the active step."
            )
        self.discrepancy_list.delete(0, "end")
        for item in result.discrepancies:
            self.discrepancy_list.insert(
                "end",
                f"{item['kind']}  -  {item['step_id']} (observed predicate: {item['observed_predicate_status']})",
            )
        self.reasoning_text.delete("1.0", "end")
        self.reasoning_text.insert(
            "1.0",
            "[INDEPENDENT AGENT INFERENCE]\n"
            f"Mode: {result.mode}\nDecision status: {decision['status']}\n"
            f"Active step: {decision['active_step']}\nCompleted: {decision['completed_steps']}\n"
            f"Completion (independent): {decision['completion']}\n"
            f"Diagnostics: {result.diagnostic_codes}\nEvidence ids: {decision['evidence_ids']}",
        )
        self.semantic_text.delete("1.0", "end")
        self.semantic_text.insert("1.0", json.dumps(result.state_summary, indent=2))
        if result.to_dict()["discrepancies"] or result.mode == MODE_COMPARATIVE:
            self.reference_detail_text.delete("1.0", "end")
            self.reference_detail_text.insert(
                "1.0",
                json.dumps(
                    {
                        "labels": result.labels,
                        "reference": result.reference,
                        "discrepancies": result.discrepancies,
                    },
                    indent=2,
                ),
            )
        self.status_var.set(
            f"Observed {result.observation_id} | decision={decision['status']} | active={decision['active_step']} | completion={decision['completion']} | mode={result.mode}"
        )

    def _show_perception(self, perception: dict[str, Any] | None) -> None:
        self._current_perception = perception
        self.inventory_text.delete("1.0", "end")
        self.dialogue_text.delete("1.0", "end")
        if not perception:
            self.inventory_text.insert("1.0", "No pixel observation loaded.")
            self.dialogue_text.insert("1.0", "No pixel observation loaded.")
            return
        self.inventory_text.insert(
            "1.0", json.dumps(perception.get("inventory"), indent=2)
        )
        self.dialogue_text.insert(
            "1.0", json.dumps(perception.get("dialogue"), indent=2)
        )

    def _show_frame(self, frame) -> None:
        self._current_frame = frame
        if frame is None:
            return
        try:
            ok, encoded = cv2.imencode(".png", frame)
            if not ok:
                return
            payload = base64.b64encode(encoded.tobytes())
            self._photo = tk.PhotoImage(data=payload, format="png")
            self.viewport.delete("all")
            max_w = max(320, int(self.viewport.winfo_width() or 640))
            max_h = max(240, int(self.viewport.winfo_height() or 420))
            scale = min(max_w / frame.shape[1], max_h / frame.shape[0], 1.0)
            if scale < 1.0:
                self._photo = self._photo.subsample(max(1, round(1 / scale)))
            self.viewport.create_image(max_w // 2, max_h // 2, image=self._photo)
        except Exception:  # noqa: BLE001 - preview fallback must not crash app
            self.viewport.delete("all")
            self.viewport_text = self.viewport.create_text(
                10,
                10,
                text=f"Frame {frame.shape[1]}x{frame.shape[0]} (preview unavailable)",
                fill=FG,
                anchor="nw",
            )

    # ------------------------------------------------------------------ live capture
    def _refresh_clients(self, initial: bool = False) -> None:
        try:
            from opencvbot import win32

            win32.enable_dpi_awareness()
            self._clients = list(list_game_clients())
        except Exception:  # noqa: BLE001 - optional live window discovery
            self._clients = []
        labels = []
        label_map: dict[str, GameClient] = {}
        target_label = None
        saved_pid = self.settings.get("client_pid")
        saved_title = self.settings.get("client_title", "")
        try:
            saved_pid_int = int(saved_pid) if saved_pid is not None else None
        except (TypeError, ValueError):
            saved_pid_int = None
        for client in self._clients:
            label = client.label
            if label in label_map:
                label = f"{label} | hwnd {client.hwnd}"
            label_map[label] = client
            labels.append(label)
            if target_label is None and saved_pid_int and client.pid == saved_pid_int:
                target_label = label
            if (
                target_label is None
                and saved_title
                and client.title == saved_title
                and not saved_pid_int
            ):
                target_label = label
            if target_label is None and "SuperHehe" in client.title:
                target_label = label
        self._client_labels = label_map
        self.client_combo.configure(values=labels)
        if labels and (initial or self.client_var.get() not in label_map):
            if target_label is None:
                target_label = labels[0]
            self.client_var.set(target_label)
            selected = label_map[target_label]
            self.settings["client_pid"] = selected.pid
            self.settings["client_title"] = selected.title
            save_settings(self.settings)
        elif not labels:
            self.client_var.set("No RuneLite windows found")
        if not initial:
            self.status_var.set(f"Found {len(self._clients)} RuneLite window(s).")
        if initial and labels:
            self.refresh_session_state(silent=True)

    def _selected_client(self) -> GameClient | None:
        if not self._clients:
            self._refresh_clients()
        selected = self.client_var.get()
        client = self._client_labels.get(selected)
        if client is not None:
            return client
        return self._clients[0] if self._clients else None

    def _apply_session_state(self, state: SessionState) -> None:
        self._last_session_state = state
        self.session_var.set(f"Session: {state.label} | visual={state.visual_state}")
        if state.guidance:
            short = state.guidance.split(". ")[0].strip()
            self.login_status_var.set(short)

    def refresh_session_state(self, *, silent: bool = False) -> None:
        client = self._selected_client()
        if client is None:
            self.session_var.set("Session: no RuneLite window selected")
            return
        try:
            state = probe_window_session(
                client.hwnd, feed=target_feed_for_client(client)
            )
            self._apply_session_state(state)
            if not silent:
                self.status_var.set(
                    f"Session check ({client.title}): {state.label} | {state.guidance}"
                )
        except Exception as exc:  # noqa: BLE001 - read-only probe must not crash UI
            self.session_var.set(f"Session: check failed ({type(exc).__name__})")
            if not silent:
                self.status_var.set(f"Session check failed: {exc}")

    def _on_login_background_changed(self) -> None:
        self.settings["login_background"] = bool(self.login_background_var.get())
        save_settings(self.settings)

    def user_initiated_login(self) -> None:
        if self._login_thread is not None and self._login_thread.is_alive():
            return
        client = self._selected_client()
        if client is None:
            messagebox.showwarning(
                "RuneLite not found",
                "Open RuneLite (not minimised) and select its window first.",
            )
            return
        background = bool(self.login_background_var.get())
        if not messagebox.askyesno(
            "User-initiated login",
            "Use the shared OpenCVBot login assistant on the selected RuneLite "
            "window?\n\n"
            "This only clicks Play Now / Click Here To Play (or closes the "
            "logout panel) after your confirmation. It never enters account "
            "credentials or handles Jagex authentication; complete Jagex "
            "authentication manually first.",
        ):
            return
        stop = threading.Event()
        self._login_stop = stop
        self.login_button.configure(state="disabled")
        self.login_status_var.set("Logging in (user-initiated)...")
        self.status_var.set(
            f"User-initiated login started for {client.title} "
            f"({'background' if background else 'cursor'} input)."
        )

        def worker() -> None:
            from opencvbot.login import LoginHandler

            try:

                def guard() -> bool:
                    if stop.is_set():
                        return False
                    if not background:
                        from opencvbot import win32

                        return win32.is_foreground(client.hwnd)
                    return True

                with LoginHandler(
                    client.hwnd,
                    background=background,
                    feed=target_feed_for_client(client),
                    rng=random.Random(),
                    guard=guard,
                    stop_event=stop,
                ) as handler:
                    result = handler.login()
                self._login_queue.put(("done", result))
            except Exception as exc:  # noqa: BLE001 - report failure to UI thread
                self._login_queue.put(("done", exc))

        self._login_thread = threading.Thread(target=worker, daemon=True)
        self._login_thread.start()
        self.root.after(100, self._poll_login)

    def _poll_login(self) -> None:
        try:
            _kind, payload = self._login_queue.get_nowait()
        except queue.Empty:
            if self._login_thread is not None and self._login_thread.is_alive():
                self.root.after(100, self._poll_login)
            else:
                self._login_thread = None
                self._login_stop = None
                try:
                    self.login_button.configure(state="normal")
                except tk.TclError:
                    pass
            return
        self._login_thread = None
        self._login_stop = None
        try:
            self.login_button.configure(state="normal")
        except tk.TclError:
            pass
        if isinstance(payload, Exception):
            message = f"Login failed: {payload}"
            self.login_status_var.set(message)
            self.status_var.set(message)
        else:
            message = payload.summary()
            self.login_status_var.set(message)
            self.status_var.set(f"User-initiated login: {message}")
        self.refresh_session_state(silent=True)

    def _capture_selected(self):
        client = self._selected_client()
        if client is None:
            self.status_var.set(
                "No RuneLite window available  -  open RuneLite or use replay."
            )
            return None
        try:
            from .capture import capture_window_frame

            captured = capture_window_frame(
                hwnd=client.hwnd,
                full_client=False,
                redact_login_identity=True,
            )
            crop = captured["frame"]
            self._apply_session_state(captured["session_state"])
            self.settings["client_pid"] = client.pid
            self.settings["client_title"] = client.title
            save_settings(self.settings)
            redaction_note = (
                " (login character name redacted)" if captured["redacted"] else ""
            )
            self.status_var.set(
                f"Captured read-only frame from {client.title} "
                f"({crop.shape[1]}x{crop.shape[0]}){redaction_note}."
            )
            return crop
        except Exception as exc:  # noqa: BLE001 - optional live window capture
            self.status_var.set(f"Capture failed: {exc}")
            return None

    def capture_live_frame(self) -> None:
        frame = self._capture_selected()
        if frame is None:
            return
        self._show_frame(frame)
        captured_ms = int(time.time() * 1000)
        observed = observe_pixel_frame(
            frame,
            observation_id=f"live_obs_{captured_ms}",
            sequence=1,
            source_id="live_readonly_capture",
            captured_at_ms=captured_ms,
        )
        self._current_observation = observed["observation"]
        self._show_perception(observed["perception"])
        result = self.agent.step(observed["observation"])
        self.apply_result(result)

    def capture_and_record(self) -> None:
        frame = self._capture_selected()
        if frame is None:
            return
        self._show_frame(frame)
        client = self._selected_client()
        source_id = f"live:{client.title}" if client else "live"
        path = record_frame_episode(
            frame, source_id=source_id, notes="Captured from read-only Agent Lab."
        )
        self._episode_path = path
        self._episode = load_episode(path)
        self._episode_index = 0
        self.episode_var.set(path.name)
        self._refresh_episode_list(selected=path.name)
        observation = self._episode["frames"][0]["observation"]
        self._current_observation = observation
        self._show_perception(self._episode["frames"][0].get("perception"))
        self.apply_result(self.agent.step(observation))
        self.status_var.set(f"Recorded real observation episode: {path}")

    # ------------------------------------------------------------------ replay
    def _refresh_episode_list(self, selected: str | None = None) -> None:
        choices = []
        for episode in load_simulation().get("episodes", []):
            choices.append(f"sim:{episode['id']}")
        for path in list_recordings():
            choices.append(f"file:{path.name}")
        self.episode_combo.configure(values=choices)
        if selected and selected in choices:
            self.episode_var.set(selected)
        elif choices and not self.episode_var.get():
            self.episode_var.set(choices[0])

    def load_selected_episode(self) -> None:
        choice = self.episode_var.get().strip()
        if not choice:
            return
        if choice.startswith("sim:"):
            episode_id = choice.split(":", 1)[1]
            episode = next(
                e for e in load_simulation()["episodes"] if e["id"] == episode_id
            )
            self._episode = episode
            self._episode_path = None
            self._episode_index = 0
            self.agent.reset()
            self._last_result = None
            self._refresh_curriculum()
            self.replay_status_var.set(
                f"Loaded AUTHORIZED SIMULATION episode {episode_id} ({len(episode['observations'])} observations)  -  not real perception evidence."
            )
            self.benchmark_text.delete("1.0", "end")
            self.benchmark_text.insert(
                "1.0",
                f"Episode: {episode['title']}\n{episode['description']}\nProvenance: {json.dumps(episode.get('provenance', {}))}",
            )
        else:
            path = next(
                (p for p in list_recordings() if p.name == choice.split(":", 1)[1]),
                None,
            )
            if path is None:
                self.replay_status_var.set("Recording not found.")
                return
            self._episode_path = path
            self._episode = load_episode(path)
            self._episode_index = 0
            self.agent.reset()
            self._last_result = None
            self._refresh_curriculum()
            self.replay_status_var.set(
                f"Loaded real recorded episode {path.name} ({len(self._episode['frames'])} frame(s))."
            )
            frame_path = path.parent / self._episode["frames"][0]["image_path"]
            frame = cv2.imread(str(frame_path), cv2.IMREAD_COLOR)
            if frame is not None:
                self._show_frame(frame)
            self._show_perception(self._episode["frames"][0].get("perception"))
        self.status_var.set(self.replay_status_var.get())

    def load_bundled_replay(self) -> None:
        self.episode_var.set("sim:guide_full_success")
        self.load_selected_episode()
        self.tabs.select(self.agent_tab)

    def reset_agent(self) -> None:
        self.agent.reset()
        self._last_result = None
        self._episode_index = 0
        self._refresh_curriculum()
        self.guidance_text.delete("1.0", "end")
        self.discrepancy_list.delete(0, "end")
        self.reasoning_text.delete("1.0", "end")
        self.semantic_text.delete("1.0", "end")
        self.status_var.set(
            "Agent session reset; completed-step persistence cleared for replay."
        )

    def _next_observation(self) -> dict[str, Any] | None:
        if self._episode is None:
            self.load_bundled_replay()
        if self._episode is None:
            return None
        if "observations" in self._episode:
            obs_list = self._episode["observations"]
            if self._episode_index >= len(obs_list):
                return None
            obs = obs_list[self._episode_index]
        else:
            frames = self._episode.get("frames", [])
            if self._episode_index >= len(frames):
                return None
            obs = frames[self._episode_index]["observation"]
        return obs

    def step_replay(self) -> None:
        obs = self._next_observation()
        if obs is None:
            self.status_var.set("Replay finished.")
            return
        if self._episode and "frames" in self._episode:
            frame_info = self._episode["frames"][self._episode_index]
            if self._episode_path is not None:
                frame = cv2.imread(
                    str(self._episode_path.parent / frame_info["image_path"]),
                    cv2.IMREAD_COLOR,
                )
                if frame is not None:
                    self._show_frame(frame)
            self._show_perception(frame_info.get("perception"))
            self._current_observation = obs
        self._episode_index += 1
        result = self.agent.step(obs)
        self.apply_result(result)
        self.replay_status_var.set(
            f"{self._episode.get('episode_id', 'episode')}: step {self._episode_index}/{len(self._episode.get('observations', self._episode.get('frames', [])))} observed."
        )

    def replay_all(self) -> None:
        if self._episode is None:
            self.load_bundled_replay()
        self.agent.reset()
        self._last_result = None
        self._episode_index = 0
        count = (
            len(self._episode.get("observations", self._episode.get("frames", [])))
            if self._episode
            else 0
        )
        for _ in range(count):
            self.step_replay()
        if self._last_result is not None:
            self.status_var.set(
                f"Replayed {count} observations | final decision={self._last_result.decision_dict['status']} "
                f"| completion={self._last_result.decision_dict['completion']}"
            )

    def run_benchmark_ui(self) -> None:
        try:
            from .ti003 import run_and_write as run_ti003_and_write

            result = run_and_write()
            ti003 = run_ti003_and_write()
            self.benchmark_text.delete("1.0", "end")
            self.benchmark_text.insert(
                "1.0",
                json.dumps(
                    {
                        "ti001_aggregate": result["aggregate"],
                        "ti003_aggregate": ti003["aggregate"],
                    },
                    indent=2,
                ),
            )
            self.tabs.select(self.replay_tab)
            self.status_var.set(
                f"Benchmark complete: TI-001 independent accuracy={result['aggregate']['independent_decision_accuracy']}, "
                f"TI-003 session accuracy={ti003['aggregate']['real_session_logged_in_accuracy']}, "
                f"simulated transitions={ti003['aggregate']['authorized_simulated_transitions_passed']}/{ti003['aggregate']['authorized_simulated_transition_count']}, "
                f"panel IoU={ti003['aggregate']['panel_bbox_iou']}"
            )
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"Benchmark failed: {exc}")

    def save_current_annotation(self) -> None:
        if self._episode_path is None or self._episode is None:
            self.status_var.set(
                "Load or record a real episode before saving an annotation."
            )
            return
        path = append_annotation(
            self._episode_path,
            note=self.ann_note_var.get().strip(),
            expected_status=self.ann_status_var.get().strip(),
            expected_active_step=self.ann_step_var.get().strip(),
            frame_index=max(0, self._episode_index - 1),
        )
        self.status_var.set(f"Saved manual annotation to {path}")

    def _on_close(self) -> None:
        if self._login_stop is not None:
            self._login_stop.set()
        self.settings["mode"] = self.agent.mode
        self.settings["login_background"] = bool(self.login_background_var.get())
        save_settings(self.settings)
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    TutorialIslandApp(root)
    root.mainloop()
    return 0
