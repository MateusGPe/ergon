"""Floating DSL autocomplete popup for CodeEditor."""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from ergon.dsl_catalog import CompletionItem, filter_completions
from ergon.editor.highlighting import PALETTES, pick_mono_font


class AutocompletePopup:
    """Lightweight Toplevel autocomplete list anchored near the text cursor."""

    def __init__(
        self,
        text_widget: tk.Text,
        *,
        on_accept: Callable[[CompletionItem], None],
        theme: str = "dark",
    ) -> None:
        self._text = text_widget
        self._on_accept = on_accept
        self._theme = theme
        self._win: tk.Toplevel | None = None
        self._listbox: tk.Listbox | None = None
        self._doc_label: tk.Label | None = None
        self._items: list[CompletionItem] = []
        self._font = pick_mono_font()

    @property
    def is_visible(self) -> bool:
        return self._win is not None and self._win.winfo_exists()

    def set_theme(self, theme: str) -> None:
        self._theme = theme if theme in PALETTES else "dark"
        if self.is_visible:
            self.hide()

    def show(self, prefix: str) -> bool:
        items = filter_completions(prefix, limit=18)
        if not items:
            self.hide()
            return False

        self._items = items
        bbox = self._text.bbox("insert")
        if bbox is None:
            self.hide()
            return False

        x = self._text.winfo_rootx() + bbox[0]
        y = self._text.winfo_rooty() + bbox[1] + bbox[3] + 2
        pal = PALETTES[self._theme]

        if not self.is_visible:
            self._win = tk.Toplevel(self._text)
            self._win.wm_overrideredirect(True)
            self._win.wm_attributes("-topmost", True)
            frame = tk.Frame(self._win, bg=pal["border"], padx=1, pady=1)
            frame.pack(fill="both", expand=True)

            inner = tk.Frame(frame, bg=pal["gutter_bg"])
            inner.pack(fill="both", expand=True)

            self._listbox = tk.Listbox(
                inner,
                width=30,
                height=min(10, len(items)),
                font=self._font,
                bg=pal["gutter_bg"],
                fg=pal["fg"],
                selectbackground=pal["select_bg"],
                selectforeground=pal["function"],
                highlightthickness=0,
                bd=0,
                activestyle="none",
            )
            self._listbox.pack(fill="x")
            self._listbox.bind("<<ListboxSelect>>", lambda _e: self._update_doc())
            self._listbox.bind("<Double-Button-1>", lambda _e: self.accept_selected())

            self._doc_label = tk.Label(
                inner,
                text="",
                anchor="w",
                justify="left",
                wraplength=340,
                bg=pal["bg"],
                fg=pal["comment"],
                font=(self._font[0], 8),
                padx=6,
                pady=4,
            )
            self._doc_label.pack(fill="x")
        else:
            assert self._listbox is not None
            self._listbox.delete(0, "end")
            self._listbox.configure(height=min(10, len(items)))

        assert self._listbox is not None
        for item in items:
            tag = {"step": "fn", "keyword": "kw", "type": "tp", "enum": "en"}.get(item.kind, "  ")
            self._listbox.insert("end", f"[{tag}] {item.name}")
        self._listbox.selection_set(0)
        self._listbox.activate(0)
        self._update_doc()

        assert self._win is not None
        self._win.wm_geometry(f"+{x}+{y}")
        return True

    def _update_doc(self) -> None:
        if not self.is_visible or self._listbox is None or self._doc_label is None:
            return
        sel = self._listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self._items):
            item = self._items[idx]
            sig = item.signature
            if len(sig) > 88:
                sig = sig[:85] + "..."
            self._doc_label.configure(text=f"{sig}\n{item.doc}")

    def move_selection(self, delta: int) -> None:
        if not self.is_visible or self._listbox is None or not self._items:
            return
        sel = self._listbox.curselection()
        cur = sel[0] if sel else 0
        nxt = max(0, min(len(self._items) - 1, cur + delta))
        self._listbox.selection_clear(0, "end")
        self._listbox.selection_set(nxt)
        self._listbox.activate(nxt)
        self._listbox.see(nxt)
        self._update_doc()

    def accept_selected(self) -> bool:
        if not self.is_visible or self._listbox is None or not self._items:
            return False
        sel = self._listbox.curselection()
        idx = sel[0] if sel else 0
        if 0 <= idx < len(self._items):
            item = self._items[idx]
            self.hide()
            self._on_accept(item)
            return True
        return False

    def hide(self) -> None:
        if self._win is not None and self._win.winfo_exists():
            self._win.destroy()
        self._win = None
        self._listbox = None
        self._doc_label = None
        self._items = []
