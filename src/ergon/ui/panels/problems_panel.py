"""Problems / Errors / Log workbench panel."""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from ergon.editor import pick_mono_font
from ergon.engine import EngineResult
from ergon.ui.theme import CARD_BG, ERR_COLOR, HEADER_BG, MUTED_COLOR, OK_COLOR


class ProblemsPanel(ctk.CTkFrame):
    def __init__(self, master: tk.Misc, **kwargs) -> None:
        super().__init__(master, corner_radius=0, fg_color=("#fafafa", "#181a1f"), **kwargs)
        self._font = pick_mono_font()

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, corner_radius=0, height=30, fg_color=HEADER_BG)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)
        self._lbl = ctk.CTkLabel(
            bar, text="Problems (0)", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR
        )
        self._lbl.pack(side="left", padx=10)

        self._scroll = ctk.CTkScrollableFrame(self, corner_radius=0, fg_color="transparent")
        self._scroll.grid(row=1, column=0, sticky="nsew")
        self._scroll.grid_columnconfigure(0, weight=1)

    def show_result(self, result: EngineResult) -> None:
        for child in self._scroll.winfo_children():
            child.destroy()

        items = list(result.errors)
        if not result.ok and result.error_message and result.error_message not in items:
            items.insert(0, result.error_message)

        self._lbl.configure(text=f"Problems ({len(items)})")
        if not items:
            ctk.CTkLabel(
                self._scroll,
                text="✓ No errors or warnings reported by xsel2.",
                font=ctk.CTkFont(size=12),
                text_color=OK_COLOR,
            ).grid(row=0, column=0, sticky="w", padx=12, pady=12)
            return

        for idx, msg in enumerate(items):
            card = ctk.CTkFrame(self._scroll, corner_radius=6, fg_color=CARD_BG)
            card.grid(row=idx, column=0, sticky="ew", padx=8, pady=(6, 0))
            card.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(
                card,
                text="✖",
                text_color=ERR_COLOR,
                font=ctk.CTkFont(size=12, weight="bold"),
            ).grid(row=0, column=0, padx=(10, 6), pady=6, sticky="n")
            ctk.CTkLabel(
                card,
                text=msg,
                font=ctk.CTkFont(family=self._font[0], size=11),
                anchor="w",
                justify="left",
                wraplength=920,
            ).grid(row=0, column=1, sticky="ew", padx=(0, 10), pady=6)
