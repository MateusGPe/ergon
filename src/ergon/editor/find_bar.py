"""Collapsible inline Find & Replace bar for CodeEditor."""

from __future__ import annotations

import re
import tkinter as tk

import customtkinter as ctk

from ergon.editor.highlighting import PALETTES


class FindReplaceBar(ctk.CTkFrame):
    """Compact inline find/replace bar bound to a tk.Text widget."""

    def __init__(
        self,
        master: tk.Misc,
        text_widget: tk.Text,
        *,
        theme: str = "dark",
        read_only: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(
            master,
            corner_radius=0,
            fg_color=("#eef0f4", "#1e2127"),
            **kwargs,
        )
        self._text = text_widget
        self._theme = theme
        self._read_only = read_only
        self._matches: list[tuple[str, str]] = []
        self._current_idx = -1
        self._show_replace = False

        self.grid_columnconfigure(1, weight=1)

        self._find_var = tk.StringVar()
        self._replace_var = tk.StringVar()
        self._case_var = tk.BooleanVar(value=False)
        self._regex_var = tk.BooleanVar(value=False)

        self._find_entry = ctk.CTkEntry(
            self,
            textvariable=self._find_var,
            placeholder_text="Find...",
            height=24,
            font=ctk.CTkFont(size=12),
        )
        self._find_entry.grid(row=0, column=1, sticky="ew", padx=(4, 4), pady=4)
        self._find_entry.bind("<Return>", lambda _e: self.find_next())
        self._find_entry.bind("<Shift-Return>", lambda _e: self.find_prev())
        self._find_entry.bind("<Escape>", lambda _e: self.hide())
        self._find_var.trace_add("write", lambda *_: self.update_matches())

        self._toggle_rep_btn = ctk.CTkButton(
            self,
            text="▸",
            width=22,
            height=22,
            corner_radius=4,
            fg_color="transparent",
            hover_color=("#d8dde6", "#2c313c"),
            text_color=("#374151", "#d1d5db"),
            command=self._toggle_replace_row,
        )
        if not read_only:
            self._toggle_rep_btn.grid(row=0, column=0, padx=(4, 0), pady=4)

        self._count_label = ctk.CTkLabel(
            self,
            text="0 / 0",
            width=54,
            font=ctk.CTkFont(size=11),
            text_color=("#4b5563", "#9ca3af"),
        )
        self._count_label.grid(row=0, column=2, padx=2)

        btn_cfg = dict(
            width=28,
            height=22,
            corner_radius=4,
            fg_color=("#d8dde6", "#2c313c"),
            hover_color=("#cbd2de", "#3a404e"),
            text_color=("#1f2937", "#e5e7eb"),
            font=ctk.CTkFont(size=11),
        )
        ctk.CTkCheckBox(
            self,
            text="Aa",
            variable=self._case_var,
            width=40,
            checkbox_width=14,
            checkbox_height=14,
            font=ctk.CTkFont(size=11),
            command=self.update_matches,
        ).grid(row=0, column=3, padx=(2, 2))
        ctk.CTkCheckBox(
            self,
            text=".*",
            variable=self._regex_var,
            width=38,
            checkbox_width=14,
            checkbox_height=14,
            font=ctk.CTkFont(size=11),
            command=self.update_matches,
        ).grid(row=0, column=4, padx=(2, 4))

        ctk.CTkButton(self, text="↑", command=self.find_prev, **btn_cfg).grid(row=0, column=5, padx=1)
        ctk.CTkButton(self, text="↓", command=self.find_next, **btn_cfg).grid(row=0, column=6, padx=1)
        ctk.CTkButton(
            self,
            text="✕",
            width=24,
            height=22,
            corner_radius=4,
            fg_color="transparent",
            hover_color=("#d8dde6", "#2c313c"),
            text_color=("#4b5563", "#9ca3af"),
            font=ctk.CTkFont(size=11),
            command=self.hide,
        ).grid(row=0, column=7, padx=(2, 4))

        # Replace row
        self._rep_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._rep_frame.grid_columnconfigure(0, weight=1)
        self._replace_entry = ctk.CTkEntry(
            self._rep_frame,
            textvariable=self._replace_var,
            placeholder_text="Replace with...",
            height=24,
            font=ctk.CTkFont(size=12),
        )
        self._replace_entry.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._replace_entry.bind("<Return>", lambda _e: self.replace_current())
        self._replace_entry.bind("<Escape>", lambda _e: self.hide())
        ctk.CTkButton(
            self._rep_frame,
            text="Replace",
            width=62,
            height=22,
            corner_radius=4,
            fg_color=("#d8dde6", "#2c313c"),
            hover_color=("#cbd2de", "#3a404e"),
            text_color=("#1f2937", "#e5e7eb"),
            font=ctk.CTkFont(size=11),
            command=self.replace_current,
        ).grid(row=0, column=1, padx=2)
        ctk.CTkButton(
            self._rep_frame,
            text="All",
            width=38,
            height=22,
            corner_radius=4,
            fg_color=("#d8dde6", "#2c313c"),
            hover_color=("#cbd2de", "#3a404e"),
            text_color=("#1f2937", "#e5e7eb"),
            font=ctk.CTkFont(size=11),
            command=self.replace_all,
        ).grid(row=0, column=2, padx=(2, 0))

        self.set_theme(theme)

    def set_theme(self, theme: str) -> None:
        self._theme = theme if theme in PALETTES else "dark"
        pal = PALETTES[self._theme]
        self._text.tag_configure("search_match", background=pal["search_bg"])
        self._text.tag_configure("search_active", background=pal["search_active_bg"])
        self._text.tag_raise("search_active")

    def show(self, *, replace: bool = False) -> None:
        try:
            sel = self._text.get("sel.first", "sel.last")
            if sel and "\n" not in sel:
                self._find_var.set(sel)
        except tk.TclError:
            pass
        if replace and not self._read_only:
            self._show_replace = True
            self._rep_frame.grid(row=1, column=1, columnspan=7, sticky="ew", padx=(4, 4), pady=(0, 4))
            self._toggle_rep_btn.configure(text="▾")
        self.grid()
        self.update_matches()
        self._find_entry.focus_set()
        self._find_entry.select_range(0, "end")

    def hide(self) -> None:
        self.clear_highlights()
        self.grid_remove()
        self._text.focus_set()

    def _toggle_replace_row(self) -> None:
        self._show_replace = not self._show_replace
        if self._show_replace:
            self._rep_frame.grid(row=1, column=1, columnspan=7, sticky="ew", padx=(4, 4), pady=(0, 4))
            self._toggle_rep_btn.configure(text="▾")
        else:
            self._rep_frame.grid_remove()
            self._toggle_rep_btn.configure(text="▸")

    def clear_highlights(self) -> None:
        self._text.tag_remove("search_match", "1.0", "end")
        self._text.tag_remove("search_active", "1.0", "end")
        self._matches = []
        self._current_idx = -1

    def update_matches(self) -> None:
        self.clear_highlights()
        query = self._find_var.get()
        if not query:
            self._count_label.configure(text="0 / 0")
            return

        content = self._text.get("1.0", "end-1c")
        flags = 0 if self._case_var.get() else re.IGNORECASE
        try:
            pattern = re.compile(query if self._regex_var.get() else re.escape(query), flags)
        except re.error:
            self._count_label.configure(text="err")
            return

        for m in pattern.finditer(content):
            if m.end() == m.start():
                continue
            start_idx = f"1.0+{m.start()}c"
            end_idx = f"1.0+{m.end()}c"
            self._matches.append((start_idx, end_idx))
            self._text.tag_add("search_match", start_idx, end_idx)
            if len(self._matches) >= 2000:
                break

        if self._matches:
            self._current_idx = 0
            self._highlight_active()
        else:
            self._count_label.configure(text="0 / 0")

    def _highlight_active(self) -> None:
        self._text.tag_remove("search_active", "1.0", "end")
        if not self._matches or self._current_idx < 0:
            self._count_label.configure(text="0 / 0")
            return
        start, end = self._matches[self._current_idx]
        self._text.tag_add("search_active", start, end)
        self._text.see(start)
        self._count_label.configure(text=f"{self._current_idx + 1} / {len(self._matches)}")

    def find_next(self) -> None:
        if not self._matches:
            self.update_matches()
            return
        self._current_idx = (self._current_idx + 1) % len(self._matches)
        self._highlight_active()

    def find_prev(self) -> None:
        if not self._matches:
            self.update_matches()
            return
        self._current_idx = (self._current_idx - 1) % len(self._matches)
        self._highlight_active()

    def replace_current(self) -> None:
        if self._read_only or not self._matches or self._current_idx < 0:
            return
        start, end = self._matches[self._current_idx]
        rep = self._replace_var.get()
        self._text.delete(start, end)
        self._text.insert(start, rep)
        self.update_matches()

    def replace_all(self) -> None:
        if self._read_only:
            return
        query = self._find_var.get()
        if not query:
            return
        rep = self._replace_var.get()
        flags = 0 if self._case_var.get() else re.IGNORECASE
        try:
            pattern = re.compile(query if self._regex_var.get() else re.escape(query), flags)
        except re.error:
            return
        content = self._text.get("1.0", "end-1c")
        new_content, count = pattern.subn(rep, content)
        if count:
            self._text.delete("1.0", "end")
            self._text.insert("1.0", new_content)
        self.update_matches()
