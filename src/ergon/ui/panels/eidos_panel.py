"""Eidos Zero-Selector Lab panel (gated on scraperpy.HAS_EIDOS)."""

from __future__ import annotations

import json
import threading
import tkinter as tk
from typing import Callable

import customtkinter as ctk
import scraperpy as sp

from ergon.editor import CodeEditor
from ergon.engine import run_eidos_operation
from ergon.ui.theme import ACCENT, ACCENT_HOVER, BTN_BG, BTN_HOVER, BTN_TEXT, MUTED_COLOR


class EidosPanel(ctk.CTkFrame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        theme: str = "dark",
        initial_context_json: str = "",
        get_html: Callable[[], str],
        on_context_changed: Callable[[str], None] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=("#fafafa", "#181a1f"), **kwargs)
        self._get_html = get_html
        self._on_context_changed = on_context_changed
        self._last_model_json = ""

        if not getattr(sp, "HAS_EIDOS", False):
            ctk.CTkLabel(
                self,
                text="Eidos support is not available in this xsel2 build.",
                text_color=MUTED_COLOR,
            ).pack(padx=16, pady=16, anchor="w")
            return

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure((0, 1), weight=1)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=6)

        self._op_var = tk.StringVar(value="fit")
        self._mode_var = tk.StringVar(value="auto")
        self._fmt_var = tk.StringVar(value="html")
        self._strict_var = tk.BooleanVar(value=False)

        ctk.CTkLabel(bar, text="Op:", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR).pack(side="left", padx=(0, 3))
        ctk.CTkOptionMenu(bar, variable=self._op_var, values=["fit", "extract", "distill"], width=86, height=26).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(bar, text="Mode:", font=ctk.CTkFont(size=11), text_color=MUTED_COLOR).pack(side="left", padx=(0, 3))
        ctk.CTkOptionMenu(bar, variable=self._mode_var, values=["auto", "list", "kv"], width=74, height=26).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(bar, text="Distill:", font=ctk.CTkFont(size=11), text_color=MUTED_COLOR).pack(side="left", padx=(0, 3))
        ctk.CTkOptionMenu(bar, variable=self._fmt_var, values=["html", "json"], width=72, height=26).pack(side="left", padx=(0, 8))
        ctk.CTkCheckBox(bar, text="Strict Eidos", variable=self._strict_var, checkbox_width=14, checkbox_height=14, font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 8))

        self._status_lbl = ctk.CTkLabel(bar, text="", font=ctk.CTkFont(size=11), text_color=MUTED_COLOR)
        self._status_lbl.pack(side="left", padx=6)

        ctk.CTkButton(
            bar, text="Run Eidos", width=88, height=26, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=11, weight="bold"), command=self._run,
        ).pack(side="right")
        ctk.CTkButton(
            bar, text="Use Saved Model", width=116, height=26, fg_color=BTN_BG, hover_color=BTN_HOVER,
            text_color=BTN_TEXT, font=ctk.CTkFont(size=11), command=self._use_saved_model,
        ).pack(side="right", padx=(0, 6))

        left_tabs = ctk.CTkTabview(self, corner_radius=6)
        left_tabs.grid(row=1, column=0, sticky="nsew", padx=(4, 2), pady=(0, 4))
        model_tab = left_tabs.add("Model JSON")
        ctx_tab = left_tabs.add("RuntimeContext")

        self._model_editor = CodeEditor(model_tab, lang="json", theme=theme)
        self._model_editor.pack(fill="both", expand=True)
        self._ctx_editor = CodeEditor(
            ctx_tab,
            lang="json",
            theme=theme,
            on_change=lambda t: self._on_context_changed(t) if self._on_context_changed else None,
        )
        self._ctx_editor.pack(fill="both", expand=True)
        self._ctx_editor.set_text(initial_context_json, mark_clean=True)

        self._out_editor = CodeEditor(self, lang="json", theme=theme, read_only=True)
        self._out_editor.grid(row=1, column=1, sticky="nsew", padx=(2, 4), pady=(0, 4))

    def set_theme(self, theme: str) -> None:
        if hasattr(self, "_model_editor"):
            self._model_editor.set_theme(theme)
            self._ctx_editor.set_theme(theme)
            self._out_editor.set_theme(theme)

    def _use_saved_model(self) -> None:
        if self._last_model_json:
            self._model_editor.set_text(self._last_model_json, mark_clean=True)
            self._op_var.set("extract")

    def _run(self) -> None:
        html = self._get_html()
        op = self._op_var.get()
        mode = self._mode_var.get()
        distill_fmt = self._fmt_var.get()
        strict = self._strict_var.get()
        ctx_json = self._ctx_editor.get_text()
        model_json = self._model_editor.get_text()
        self._status_lbl.configure(text="Running...")

        def worker() -> None:
            ok, data, text, elapsed = run_eidos_operation(
                op,
                html,
                mode=mode,
                strict_eidos=strict,
                context_json=ctx_json,
                model_json=model_json,
                distill_format=distill_fmt,
            )
            self.after(0, lambda: self._finish(ok, data, text, elapsed))

        threading.Thread(target=worker, daemon=True).start()

    def _finish(self, ok: bool, data, text: str, elapsed: float) -> None:
        self._out_editor.set_text(text, is_error=not ok)
        self._status_lbl.configure(text=f"{'OK' if ok else 'ERR'} · {elapsed:.2f} ms")
        if ok and isinstance(data, dict) and data.get("model"):
            model_val = data["model"]
            self._last_model_json = (
                model_val if isinstance(model_val, str) else json.dumps(model_val, indent=2, ensure_ascii=False)
            )
            self._model_editor.set_text(self._last_model_json, mark_clean=True)
