"""Tabbed multi-document editor group widget with overflow scrolling."""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable

import customtkinter as ctk

from ergon.editor import CodeEditor, detect_lang
from ergon.ui.theme import (
    ACTIVE_TAB_BG,
    ACTIVE_TAB_FG,
    BORDER_COLOR,
    BTN_BG,
    BTN_HOVER,
    HEADER_BG,
    MUTED_COLOR,
    SURFACE_BG,
)


@dataclass
class EditorTab:
    id: str
    title: str
    path: Path | None
    lang: str
    content: str
    dirty: bool = False
    cursor_line: int = 1
    cursor_col: int = 1
    is_sample: bool = False


class EditorGroup(ctk.CTkFrame):
    """A tabbed editor pane backed by a single shared CodeEditor instance."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        group_label: str,
        default_lang: str,
        theme: str = "dark",
        on_run: Callable[[], None] | None = None,
        on_change: Callable[[str], None] | None = None,
        on_cursor_move: Callable[[int, int], None] | None = None,
        on_tab_change: Callable[[EditorTab | None], None] | None = None,
        on_file_saved: Callable[[Path], None] | None = None,
        on_highlight_state_change: Callable[[bool, str], None] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=SURFACE_BG, **kwargs)
        self._group_label = group_label
        self._default_lang = default_lang
        self._theme = theme
        self._on_tab_change = on_tab_change
        self._on_file_saved = on_file_saved
        self._on_change = on_change
        self._next_id = 1
        self._tabs: list[EditorTab] = []
        self._active_id: str | None = None
        self._tab_offset = 0
        self._last_strip_width = 0

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Header / tab bar
        self._header = ctk.CTkFrame(self, corner_radius=0, height=34, fg_color=HEADER_BG)
        self._header.grid(row=0, column=0, sticky="ew")
        self._header.grid_propagate(False)
        self._header.grid_columnconfigure(2, weight=1)

        self._label = ctk.CTkLabel(
            self._header,
            text=group_label,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=MUTED_COLOR,
        )
        self._label.grid(row=0, column=0, padx=(8, 6), pady=6, sticky="w")

        self._scroll_left_btn = ctk.CTkButton(
            self._header,
            text="‹",
            width=18,
            height=22,
            corner_radius=4,
            fg_color="transparent",
            hover_color=BTN_HOVER,
            text_color=MUTED_COLOR,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._scroll_tabs(-1),
        )

        self._tabs_strip = ctk.CTkFrame(self._header, fg_color="transparent")
        self._tabs_strip.grid(row=0, column=2, sticky="ew", pady=4)
        self._tabs_strip.bind("<Configure>", self._on_strip_configure)

        self._scroll_right_btn = ctk.CTkButton(
            self._header,
            text="›",
            width=18,
            height=22,
            corner_radius=4,
            fg_color="transparent",
            hover_color=BTN_HOVER,
            text_color=MUTED_COLOR,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._scroll_tabs(1),
        )

        self._right_controls = ctk.CTkFrame(self._header, fg_color="transparent")
        self._right_controls.grid(row=0, column=4, padx=(4, 6), pady=4, sticky="e")

        self._new_btn = ctk.CTkButton(
            self._right_controls,
            text="+",
            width=24,
            height=22,
            corner_radius=4,
            fg_color="transparent",
            hover_color=BTN_HOVER,
            text_color=MUTED_COLOR,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=lambda: self.new_tab(),
        )
        self._new_btn.pack(side="right", padx=(2, 0))

        # Optional sub-toolbar strip (hidden unless populated by caller)
        self.sub_bar = ctk.CTkFrame(self, corner_radius=0, height=28, fg_color=HEADER_BG)
        self.sub_bar.grid(row=1, column=0, sticky="ew")
        self.sub_bar.grid_remove()

        ctk.CTkFrame(self, height=1, fg_color=BORDER_COLOR).grid(row=2, column=0, sticky="ew")

        self.editor = CodeEditor(
            self,
            lang=default_lang,
            theme=theme,
            on_run=on_run,
            on_change=self._handle_editor_change,
            on_cursor_move=on_cursor_move,
            on_dirty_change=self._handle_dirty_change,
            on_highlight_state_change=on_highlight_state_change,
        )
        self.editor.grid(row=3, column=0, sticky="nsew")

    @property
    def right_controls(self) -> ctk.CTkFrame:
        return self._right_controls

    @property
    def tabs(self) -> list[EditorTab]:
        return list(self._tabs)

    @property
    def active_tab(self) -> EditorTab | None:
        if self._active_id is None:
            return None
        return next((t for t in self._tabs if t.id == self._active_id), None)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.editor.set_theme(theme)
        self._render_tabs()

    def get_text(self) -> str:
        return self.editor.get_text()

    def set_active_text(self, content: str, *, notify: bool = False, mark_clean: bool = False) -> None:
        tab = self.active_tab
        if tab is None:
            self.new_tab(content=content, title="untitled", mark_clean=mark_clean)
            return
        tab.content = content
        tab.dirty = not mark_clean
        self.editor.set_text(content, notify=notify, mark_clean=mark_clean)
        self._render_tabs()

    def new_tab(
        self,
        *,
        title: str | None = None,
        content: str = "",
        path: Path | None = None,
        lang: str | None = None,
        mark_clean: bool = True,
        is_sample: bool = False,
    ) -> EditorTab:
        self._stash_active()
        tid = f"tab_{self._next_id}"
        self._next_id += 1
        ext = ".dsl" if self._default_lang == "dsl" else ".html"
        tab_title = title or (path.name if path else f"untitled-{self._next_id - 1}{ext}")
        tab_lang = lang or detect_lang(path, self._default_lang)
        tab = EditorTab(
            id=tid,
            title=tab_title,
            path=path,
            lang=tab_lang,
            content=content,
            dirty=not mark_clean,
            is_sample=is_sample,
        )
        self._tabs.append(tab)
        self._activate(tab.id)
        return tab

    def open_file(self, path: Path) -> EditorTab | None:
        resolved = path.resolve()
        existing = next((t for t in self._tabs if t.path and t.path.resolve() == resolved), None)
        if existing is not None:
            self._stash_active()
            self._activate(existing.id)
            return existing
        try:
            content = resolved.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            messagebox.showerror("Open Failed", f"Could not read {resolved}:\n{exc}")
            return None
        return self.new_tab(
            title=resolved.name,
            content=content,
            path=resolved,
            lang=detect_lang(resolved, self._default_lang),
            mark_clean=True,
        )

    def open_sample_file(self, path: Path) -> EditorTab | None:
        """Open a folder sample file, reusing the active clean sample tab to avoid tab sprawl."""
        resolved = path.resolve()
        existing = next((t for t in self._tabs if t.path and t.path.resolve() == resolved), None)
        if existing is not None:
            self._stash_active()
            self._activate(existing.id)
            return existing
        try:
            content = resolved.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            messagebox.showerror("Open Failed", f"Could not read {resolved}:\n{exc}")
            return None

        self._stash_active()
        active = self.active_tab
        if active is not None and active.is_sample and not active.dirty:
            active.path = resolved
            active.title = resolved.name
            active.lang = detect_lang(resolved, self._default_lang)
            active.content = content
            active.dirty = False
            active.cursor_line = 1
            active.cursor_col = 1
            self._activate(active.id)
            return active

        return self.new_tab(
            title=resolved.name,
            content=content,
            path=resolved,
            lang=detect_lang(resolved, self._default_lang),
            mark_clean=True,
            is_sample=True,
        )

    def save_active(self, *, save_as: bool = False) -> Path | None:
        tab = self.active_tab
        if tab is None:
            return None
        self._stash_active()
        target = tab.path
        if save_as or target is None:
            if self._default_lang == "dsl":
                filetypes = [("xsel2 DSL", "*.dsl"), ("All files", "*.*")]
                defaultext = ".dsl"
            else:
                filetypes = [
                    ("HTML / XML", "*.html *.htm *.xhtml *.xml"),
                    ("JSON", "*.json"),
                    ("All files", "*.*"),
                ]
                defaultext = ".html"
            chosen = filedialog.asksaveasfilename(
                title=f"Save {tab.title}",
                defaultextension=defaultext,
                initialfile=tab.title,
                filetypes=filetypes,
            )
            if not chosen:
                return None
            target = Path(chosen)
        try:
            target.write_text(tab.content, encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Save Failed", f"Could not write {target}:\n{exc}")
            return None
        tab.path = target
        tab.title = target.name
        tab.lang = detect_lang(target, self._default_lang)
        tab.dirty = False
        self.editor.set_lang(tab.lang)
        self.editor.mark_saved()
        self._render_tabs()
        if self._on_file_saved is not None:
            self._on_file_saved(target)
        return target

    def save_all(self) -> None:
        current = self._active_id
        for tab in list(self._tabs):
            if tab.dirty and tab.path is not None:
                self._stash_active()
                self._activate(tab.id)
                self.save_active(save_as=False)
        if current and any(t.id == current for t in self._tabs):
            self._activate(current)

    def close_tab(self, tab_id: str | None = None) -> bool:
        tid = tab_id or self._active_id
        if tid is None:
            return False
        idx = next((i for i, t in enumerate(self._tabs) if t.id == tid), None)
        if idx is None:
            return False
        tab = self._tabs[idx]
        if tid == self._active_id:
            self._stash_active()
        if tab.dirty:
            ans = messagebox.askyesnocancel(
                "Unsaved Changes",
                f"Save changes to '{tab.title}' before closing?",
            )
            if ans is None:
                return False
            if ans is True:
                self._activate(tid)
                if self.save_active() is None:
                    return False
        self._tabs.pop(idx)
        if not self._tabs:
            self._active_id = None
            self.new_tab(content="")
            return True
        if tid == self._active_id:
            next_idx = min(idx, len(self._tabs) - 1)
            self._activate(self._tabs[next_idx].id)
        else:
            self._render_tabs()
        return True

    def has_unsaved_changes(self) -> bool:
        self._stash_active()
        return any(t.dirty for t in self._tabs)

    # ------------------------------------------------------------------ Internals

    def _stash_active(self) -> None:
        tab = self.active_tab
        if tab is not None:
            tab.content = self.editor.get_text()
            tab.dirty = self.editor.is_dirty
            tab.cursor_line, tab.cursor_col = self.editor.cursor_position()

    def _activate(self, tab_id: str) -> None:
        tab = next((t for t in self._tabs if t.id == tab_id), None)
        if tab is None:
            return
        self._active_id = tab.id
        idx = self._tabs.index(tab)
        if idx < self._tab_offset:
            self._tab_offset = idx
        self.editor.set_lang(tab.lang)
        self.editor.set_text(tab.content, notify=False, mark_clean=not tab.dirty)
        self.editor.go_to_line(tab.cursor_line)
        self._render_tabs()
        if self._on_tab_change is not None:
            self._on_tab_change(tab)

    def _switch_to(self, tab_id: str) -> None:
        if tab_id == self._active_id:
            return
        self._stash_active()
        self._activate(tab_id)

    def _scroll_tabs(self, delta: int) -> None:
        if not self._tabs:
            return
        self._tab_offset = max(0, min(len(self._tabs) - 1, self._tab_offset + delta))
        self._render_tabs()

    def _handle_editor_change(self, text: str) -> None:
        tab = self.active_tab
        if tab is not None:
            tab.content = text
        if self._on_change is not None:
            self._on_change(text)

    def _handle_dirty_change(self, dirty: bool) -> None:
        tab = self.active_tab
        if tab is not None and tab.dirty != dirty:
            tab.dirty = dirty
            self._render_tabs()

    def _tab_width_estimate(self, tab: EditorTab) -> int:
        title = f"• {tab.title}" if tab.dirty else tab.title
        if len(title) > 20:
            title = title[:17] + "…"
        return max(52, min(140, len(title) * 7 + 14)) + 26

    def _on_strip_configure(self, event: tk.Event) -> None:
        if event.widget is not self._tabs_strip:
            return
        if event.width == self._last_strip_width:
            return
        self._last_strip_width = event.width
        self._render_tabs()

    def _render_tabs(self) -> None:
        for child in self._tabs_strip.winfo_children():
            child.destroy()

        if not self._tabs:
            self._scroll_left_btn.grid_remove()
            self._scroll_right_btn.grid_remove()
            return

        avail = self._tabs_strip.winfo_width()
        if avail <= 40:
            avail = 460
        else:
            self._last_strip_width = avail

        self._tab_offset = max(0, min(self._tab_offset, max(0, len(self._tabs) - 1)))

        # Ensure active tab is visible within window when possible
        active_idx = next((i for i, t in enumerate(self._tabs) if t.id == self._active_id), 0)
        if active_idx < self._tab_offset:
            self._tab_offset = active_idx

        visible: list[EditorTab] = []
        used = 0
        for tab in self._tabs[self._tab_offset:]:
            w = self._tab_width_estimate(tab)
            if visible and used + w > avail:
                break
            visible.append(tab)
            used += w

        # If active tab fell off the right edge, slide window right
        if visible and active_idx >= self._tab_offset + len(visible):
            while self._tab_offset < active_idx:
                self._tab_offset += 1
                visible = []
                used = 0
                for tab in self._tabs[self._tab_offset:]:
                    w = self._tab_width_estimate(tab)
                    if visible and used + w > avail:
                        break
                    visible.append(tab)
                    used += w
                if active_idx < self._tab_offset + len(visible):
                    break

        overflow = self._tab_offset > 0 or (self._tab_offset + len(visible) < len(self._tabs))
        if overflow:
            self._scroll_left_btn.grid(row=0, column=1, padx=(0, 2), pady=4)
            self._scroll_right_btn.grid(row=0, column=3, padx=(2, 0), pady=4)
            self._scroll_left_btn.configure(state="normal" if self._tab_offset > 0 else "disabled")
            self._scroll_right_btn.configure(
                state="normal" if self._tab_offset + len(visible) < len(self._tabs) else "disabled"
            )
        else:
            self._scroll_left_btn.grid_remove()
            self._scroll_right_btn.grid_remove()

        for tab in visible:
            is_active = tab.id == self._active_id
            pill = ctk.CTkFrame(
                self._tabs_strip,
                corner_radius=6,
                fg_color=ACTIVE_TAB_BG if is_active else BTN_BG,
            )
            pill.pack(side="left", padx=(0, 3))

            title = f"• {tab.title}" if tab.dirty else tab.title
            if len(title) > 20:
                title = title[:17] + "…"

            btn = ctk.CTkButton(
                pill,
                text=title,
                height=22,
                width=max(48, min(136, len(title) * 7 + 12)),
                corner_radius=5,
                fg_color="transparent",
                hover_color=BTN_HOVER,
                text_color=ACTIVE_TAB_FG if is_active else MUTED_COLOR,
                font=ctk.CTkFont(size=11, weight="bold" if is_active else "normal"),
                command=lambda tid=tab.id: self._switch_to(tid),
            )
            btn.pack(side="left", padx=(2, 0))
            btn.bind("<Button-2>", lambda _e, tid=tab.id: self.close_tab(tid))

            close_btn = ctk.CTkButton(
                pill,
                text="×",
                width=18,
                height=20,
                corner_radius=4,
                fg_color="transparent",
                hover_color=BTN_HOVER,
                text_color=ACTIVE_TAB_FG if is_active else MUTED_COLOR,
                font=ctk.CTkFont(size=12),
                command=lambda tid=tab.id: self.close_tab(tid),
            )
            close_btn.pack(side="left", padx=(0, 2))
