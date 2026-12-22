"""Step Trace / Debugger panel (gated on scraperpy.HAS_DEBUG_TRACE)."""

from __future__ import annotations

import json
import tkinter as tk
from typing import Callable

import customtkinter as ctk
import scraperpy as sp

from ergon.editor import CodeEditor
from ergon.ui.theme import ACCENT, ACCENT_HOVER, CARD_BG, HEADER_BG, MUTED_COLOR


class TracePanel(ctk.CTkFrame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        theme: str = "dark",
        get_dsl_and_html: Callable[[], tuple[str, str, str | None]] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=("#fafafa", "#181a1f"), **kwargs)
        self._get_dsl_and_html = get_dsl_and_html

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        if not getattr(sp, "HAS_DEBUG_TRACE", False):
            card = ctk.CTkFrame(self, corner_radius=10, fg_color=CARD_BG)
            card.grid(row=0, column=0, rowspan=2, sticky="new", padx=18, pady=18)
            ctk.CTkLabel(
                card,
                text="Step-by-Step Debugger (DebugSession) Not Bundled",
                font=ctk.CTkFont(size=13, weight="bold"),
            ).pack(anchor="w", padx=16, pady=(14, 4))
            ctk.CTkLabel(
                card,
                text=(
                    f"The installed xsel2 wheel (v{sp.__version__}, {sp.DOM_BACKEND}) "
                    "does not include `_scraperpy_debug.DebugSession` "
                    "(HAS_DEBUG_TRACE = False).\n\n"
                    "When you install a debug-enabled build of xsel2 later, this panel will "
                    "automatically activate step-by-step tracing with values/dict/slot diffs.\n\n"
                    "In the meantime, use the QuickJS tab for JS call/DOM/mock tracing, "
                    "Metrics for extraction counters, and Problems for ErrorPolicy.CollectErrors output."
                ),
                font=ctk.CTkFont(size=12),
                text_color=MUTED_COLOR,
                justify="left",
                wraplength=760,
            ).pack(anchor="w", padx=16, pady=(0, 14))
            return

        bar = ctk.CTkFrame(self, corner_radius=0, height=30, fg_color=HEADER_BG)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)
        ctk.CTkLabel(
            bar,
            text="DebugSession Step Trace",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=MUTED_COLOR,
        ).pack(side="left", padx=10)
        ctk.CTkButton(
            bar,
            text="Capture Trace",
            width=102,
            height=22,
            corner_radius=5,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._run_trace,
        ).pack(side="right", padx=8, pady=4)

        self.editor = CodeEditor(self, lang="json", theme=theme, read_only=True)
        self.editor.grid(row=1, column=0, sticky="nsew")

    def set_theme(self, theme: str) -> None:
        if hasattr(self, "editor"):
            self.editor.set_theme(theme)

    def _run_trace(self) -> None:
        if self._get_dsl_and_html is None:
            return
        dsl, html, name = self._get_dsl_and_html()
        try:
            sess = sp.DebugSession()
            sess.set_config(enabled=True, capture_values_diff=True, capture_dict_diff=True, capture_timings=True)
            sess.run_dsl(dsl, html, name or "")
            self.editor.set_text(json.dumps(sess.report(), indent=2, ensure_ascii=False))
        except Exception as exc:
            self.editor.set_text(str(exc), is_error=True)
