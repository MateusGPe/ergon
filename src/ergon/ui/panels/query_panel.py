"""Standalone Query Scratchpad (JMESPath, JSONPath, JSON Schema, Aho-Corasick, parse_js)."""

from __future__ import annotations

import tkinter as tk
from typing import Callable

import customtkinter as ctk

from ergon.editor import CodeEditor
from ergon.engine import eval_query
from ergon.ui.theme import ACCENT, ACCENT_HOVER, MUTED_COLOR


class QueryPanel(ctk.CTkFrame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        theme: str = "dark",
        get_output_json: Callable[[], str],
        get_source_text: Callable[[], str],
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=("#fafafa", "#181a1f"), **kwargs)
        self._get_output_json = get_output_json
        self._get_source_text = get_source_text

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure((0, 1), weight=1)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=6)

        self._mode_var = tk.StringVar(value="jmespath")
        self._target_var = tk.StringVar(value="output")

        ctk.CTkLabel(bar, text="Engine:", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
        ctk.CTkOptionMenu(
            bar,
            variable=self._mode_var,
            values=["jmespath", "jsonpath", "json_schema", "aho", "parse_js"],
            width=125,
            height=26,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkLabel(bar, text="Input:", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
        ctk.CTkOptionMenu(
            bar, variable=self._target_var, values=["output", "source"], width=90, height=26
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            bar,
            text="Evaluate",
            width=84,
            height=26,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._evaluate,
        ).pack(side="right")

        self._expr_editor = CodeEditor(self, lang="text", theme=theme, on_run=self._evaluate)
        self._expr_editor.grid(row=1, column=0, sticky="nsew", padx=(4, 2), pady=(0, 4))
        self._expr_editor.set_text("keys(@)", mark_clean=True)

        self._res_editor = CodeEditor(self, lang="json", theme=theme, read_only=True)
        self._res_editor.grid(row=1, column=1, sticky="nsew", padx=(2, 4), pady=(0, 4))

    def set_theme(self, theme: str) -> None:
        self._expr_editor.set_theme(theme)
        self._res_editor.set_theme(theme)

    def _evaluate(self) -> None:
        mode = self._mode_var.get()
        is_json = self._target_var.get() == "output" and mode != "aho" and mode != "parse_js"
        raw_input = self._get_output_json() if self._target_var.get() == "output" else self._get_source_text()
        expr = self._expr_editor.get_text().strip()
        ok, text = eval_query(mode, raw_input, expr, is_json_input=is_json)
        self._res_editor.set_text(text, is_error=not ok)
