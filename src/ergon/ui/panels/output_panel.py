"""JSON Output workbench panel."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from typing import Callable

import customtkinter as ctk

from ergon.editor import CodeEditor
from ergon.engine import EngineResult, format_json
from ergon.ui.theme import BTN_BG, BTN_HOVER, BTN_TEXT, HEADER_BG, MUTED_COLOR


class OutputPanel(ctk.CTkFrame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        theme: str = "dark",
        on_run: Callable[[], None] | None = None,
        on_toggle_compact: Callable[[bool], None] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=("#fafafa", "#181a1f"), **kwargs)
        self._last_result: EngineResult | None = None
        self._on_toggle_compact = on_toggle_compact

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, corner_radius=0, height=30, fg_color=HEADER_BG)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)

        self._summary_lbl = ctk.CTkLabel(
            bar,
            text="Run a pipeline (Ctrl+Enter) to view output",
            font=ctk.CTkFont(size=11),
            text_color=MUTED_COLOR,
        )
        self._summary_lbl.pack(side="left", padx=10)

        self._save_btn = ctk.CTkButton(
            bar,
            text="Save JSON...",
            width=84,
            height=22,
            corner_radius=5,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            command=self._save_json,
        )
        self._save_btn.pack(side="right", padx=(4, 8), pady=4)

        self._copy_btn = ctk.CTkButton(
            bar,
            text="Copy",
            width=58,
            height=22,
            corner_radius=5,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            command=self._copy,
        )
        self._copy_btn.pack(side="right", padx=2, pady=4)

        self._compact_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            bar,
            text="Compact",
            variable=self._compact_var,
            checkbox_width=14,
            checkbox_height=14,
            font=ctk.CTkFont(size=11),
            command=self._on_compact_changed,
        ).pack(side="right", padx=8)

        self.editor = CodeEditor(self, lang="json", theme=theme, read_only=True, on_run=on_run)
        self.editor.grid(row=1, column=0, sticky="nsew")

    def set_theme(self, theme: str) -> None:
        self.editor.set_theme(theme)

    def set_compact(self, compact: bool) -> None:
        self._compact_var.set(compact)

    def show_result(self, result: EngineResult) -> None:
        self._last_result = result
        if result.ok:
            text = format_json(result.output_data, compact=self._compact_var.get())
            self.editor.set_text(text, is_error=False)
            self._summary_lbl.configure(
                text=f"OK · {result.summary_label} · {result.elapsed_ms:.2f} ms · {len(text)} bytes"
            )
        else:
            self.editor.set_text(result.error_message or result.output_text, is_error=True)
            self._summary_lbl.configure(
                text=f"ERROR · {result.summary_label} · {result.elapsed_ms:.2f} ms"
            )

    def get_text(self) -> str:
        return self.editor.get_text()

    def _on_compact_changed(self) -> None:
        val = self._compact_var.get()
        if self._on_toggle_compact is not None:
            self._on_toggle_compact(val)
        if self._last_result is not None and self._last_result.ok:
            self.editor.set_text(
                format_json(self._last_result.output_data, compact=val),
                is_error=False,
            )

    def _copy(self) -> None:
        payload = self.editor.get_text()
        if not payload:
            return
        self.clipboard_clear()
        self.clipboard_append(payload)
        self._copy_btn.configure(text="Copied!")
        self.after(1100, lambda: self._copy_btn.configure(text="Copy"))

    def _save_json(self) -> None:
        payload = self.editor.get_text()
        if not payload:
            return
        dest = filedialog.asksaveasfilename(
            title="Save JSON Output",
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
        )
        if dest:
            Path(dest).write_text(payload, encoding="utf-8")
