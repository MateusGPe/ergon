"""Modal Ctrl+Shift+P Command Palette for Ergon IDE."""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from typing import Callable

import customtkinter as ctk


@dataclass(frozen=True)
class PaletteCommand:
    label: str
    category: str
    action: Callable[[], None]
    shortcut: str = ""


class CommandPalette(ctk.CTkToplevel):
    """Fuzzy-filtered quick command launcher."""

    def __init__(
        self,
        master: tk.Misc,
        commands: list[PaletteCommand],
        **kwargs,
    ) -> None:
        super().__init__(master, **kwargs)
        self._all_commands = commands
        self._filtered: list[PaletteCommand] = list(commands)

        self.title("Command Palette")
        self.geometry("540x360")
        self.resizable(False, False)
        self.transient(master)  # type: ignore[arg-type]
        self.grab_set()

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._query_var = tk.StringVar()
        self._entry = ctk.CTkEntry(
            self,
            textvariable=self._query_var,
            placeholder_text="Type a command...",
            height=34,
            font=ctk.CTkFont(size=13),
        )
        self._entry.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 8))
        self._query_var.trace_add("write", lambda *_: self._refilter())

        self._listbox = tk.Listbox(
            self,
            bg="#1e2127",
            fg="#e5e7eb",
            selectbackground="#1e3a8a",
            selectforeground="#ffffff",
            highlightthickness=0,
            bd=0,
            font=("DejaVu Sans", 10),
            activestyle="none",
        )
        self._listbox.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self._listbox.bind("<Double-Button-1>", lambda _e: self._execute())

        self._entry.bind("<Return>", lambda _e: self._execute())
        self._entry.bind("<Escape>", lambda _e: self.destroy())
        self._entry.bind("<Down>", lambda _e: self._move(1))
        self._entry.bind("<Up>", lambda _e: self._move(-1))
        self.bind("<Escape>", lambda _e: self.destroy())

        self._refilter()
        self.after(20, self._entry.focus_set)

    def _refilter(self) -> None:
        q = self._query_var.get().strip().lower()
        if not q:
            self._filtered = list(self._all_commands)
        else:
            terms = q.split()
            self._filtered = [
                c
                for c in self._all_commands
                if all(t in f"{c.category} {c.label}".lower() for t in terms)
            ]
        self._listbox.delete(0, "end")
        for c in self._filtered:
            sc = f"   [{c.shortcut}]" if c.shortcut else ""
            self._listbox.insert("end", f"{c.category}: {c.label}{sc}")
        if self._filtered:
            self._listbox.selection_set(0)
            self._listbox.activate(0)

    def _move(self, delta: int) -> None:
        if not self._filtered:
            return
        sel = self._listbox.curselection()
        cur = sel[0] if sel else 0
        nxt = max(0, min(len(self._filtered) - 1, cur + delta))
        self._listbox.selection_clear(0, "end")
        self._listbox.selection_set(nxt)
        self._listbox.activate(nxt)
        self._listbox.see(nxt)

    def _execute(self) -> None:
        sel = self._listbox.curselection()
        idx = sel[0] if sel else 0
        if 0 <= idx < len(self._filtered):
            cmd = self._filtered[idx]
            self.destroy()
            cmd.action()
