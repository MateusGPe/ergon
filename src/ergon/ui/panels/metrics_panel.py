"""Extraction metrics workbench panel."""

from __future__ import annotations

import json
import tkinter as tk

import customtkinter as ctk

from ergon.editor import pick_mono_font
from ergon.engine import EngineResult
from ergon.ui.theme import BTN_BG, BTN_HOVER, BTN_TEXT, CARD_BG, ERR_COLOR, HEADER_BG, MUTED_COLOR, OK_COLOR


class MetricsPanel(ctk.CTkFrame):
    def __init__(self, master: tk.Misc, **kwargs) -> None:
        super().__init__(master, corner_radius=0, fg_color=("#fafafa", "#181a1f"), **kwargs)
        self._font = pick_mono_font()
        self._last_metrics: dict[str, int] = {}

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, corner_radius=0, height=30, fg_color=HEADER_BG)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)
        self._title_lbl = ctk.CTkLabel(
            bar, text="Extraction Metrics", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR
        )
        self._title_lbl.pack(side="left", padx=10)
        ctk.CTkButton(
            bar,
            text="Copy JSON",
            width=80,
            height=22,
            corner_radius=5,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            command=self._copy_json,
        ).pack(side="right", padx=8, pady=4)

        self._scroll = ctk.CTkScrollableFrame(self, corner_radius=0, fg_color="transparent")
        self._scroll.grid(row=1, column=0, sticky="nsew")
        self._scroll.grid_columnconfigure((0, 1), weight=1)

    def show_result(self, result: EngineResult) -> None:
        for child in self._scroll.winfo_children():
            child.destroy()

        self._last_metrics = dict(result.metrics)
        self._title_lbl.configure(
            text=f"Metrics · {'OK' if result.ok else 'ERROR'} · {result.elapsed_ms:.2f} ms"
        )

        if not result.metrics:
            ctk.CTkLabel(
                self._scroll,
                text="No metrics collected for this run.",
                font=ctk.CTkFont(size=12),
                text_color=MUTED_COLOR,
            ).grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=12)
            return

        active = sorted((k, v) for k, v in result.metrics.items() if v)
        zero = sorted((k, v) for k, v in result.metrics.items() if not v)

        def render_card(col: int, title: str, rows: list[tuple[str, int]], highlight: bool) -> None:
            card = ctk.CTkFrame(self._scroll, corner_radius=8, fg_color=CARD_BG)
            card.grid(row=0, column=col, sticky="new", padx=8, pady=8)
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card,
                text=f"{title} ({len(rows)})",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=OK_COLOR if highlight and result.ok else (ERR_COLOR if highlight and not result.ok else MUTED_COLOR),
            ).grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))
            for idx, (k, v) in enumerate(rows, start=1):
                ctk.CTkLabel(
                    card,
                    text=k,
                    font=ctk.CTkFont(family=self._font[0], size=11),
                    text_color=("#1f2937", "#e5e7eb") if highlight else MUTED_COLOR,
                ).grid(row=idx, column=0, sticky="w", padx=12, pady=1)
                ctk.CTkLabel(
                    card,
                    text=str(v),
                    font=ctk.CTkFont(family=self._font[0], size=11, weight="bold" if highlight else "normal"),
                    text_color=("#2563eb", "#61afef") if highlight else MUTED_COLOR,
                ).grid(row=idx, column=1, sticky="e", padx=12, pady=1)
            ctk.CTkFrame(card, height=8, fg_color="transparent").grid(row=len(rows) + 1, column=0)

        render_card(0, "Active Counters", active, True)
        render_card(1, "Zero Counters", zero, False)

    def _copy_json(self) -> None:
        if not self._last_metrics:
            return
        self.clipboard_clear()
        self.clipboard_append(json.dumps(self._last_metrics, indent=2))
