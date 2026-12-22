"""Full-featured IDE CodeEditor widget for Ergon."""

from __future__ import annotations

from bisect import bisect_right
import re
import tkinter as tk
from typing import Callable

import customtkinter as ctk

from ergon.dsl_catalog import CompletionItem, lookup_symbol
from ergon.editor.autocomplete import AutocompletePopup
from ergon.editor.find_bar import FindReplaceBar
from ergon.editor.highlighting import PALETTES, REGEX_BY_LANG, SYNTAX_TAGS, pick_mono_font

_OPEN_TO_CLOSE = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
_BRACKETS_OPEN = {"(": ")", "[": "]", "{": "}"}
_BRACKETS_CLOSE = {")": "(", "]": "[", "}": "{"}
_WORD_CHAR_RE = re.compile(r"[A-Za-z0-9_]")

LARGE_FILE_BYTES = 200_000
LONG_LINE_CHARS = 4_000
HL_OVERSCAN_LINES = 60
HL_TAG_BATCH_ARGS = 4_000  # 2,000 (start, end) pairs per Tcl call


class CodeEditor(ctk.CTkFrame):
    """Line-numbered IDE code editor with highlighting, find/replace, and DSL autocomplete."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        lang: str = "text",
        theme: str = "dark",
        read_only: bool = False,
        on_change: Callable[[str], None] | None = None,
        on_run: Callable[[], None] | None = None,
        on_cursor_move: Callable[[int, int], None] | None = None,
        on_dirty_change: Callable[[bool], None] | None = None,
        on_highlight_state_change: Callable[[bool, str], None] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color="transparent", **kwargs)
        self._lang = lang
        self._theme = theme if theme in PALETTES else "dark"
        self._read_only = read_only
        self._is_error = False
        self._on_change = on_change
        self._on_run = on_run
        self._on_cursor_move = on_cursor_move
        self._on_dirty_change = on_dirty_change
        self._on_highlight_state_change = on_highlight_state_change
        self._force_highlight = False
        self._highlight_skipped_reason = ""
        self._highlight_after: str | None = None
        self._scroll_hl_after: str | None = None
        self._last_hl_range: tuple[int, int] | None = None
        self._change_after: str | None = None
        self._suppress_events = False
        self._dirty = False
        self._saved_snapshot = ""
        self._error_lines: set[int] = set()
        self._last_yview: tuple[str, str] | None = None
        self._font = pick_mono_font()

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        pal = PALETTES[self._theme]

        self.gutter = tk.Canvas(
            self,
            width=42,
            bg=pal["gutter_bg"],
            highlightthickness=0,
            bd=0,
        )
        self.gutter.grid(row=1, column=0, sticky="ns")

        self.text = tk.Text(
            self,
            wrap="none",
            undo=not read_only,
            maxundo=-1,
            font=self._font,
            bg=pal["bg"],
            fg=pal["fg"],
            insertbackground=pal["cursor"],
            selectbackground=pal["select_bg"],
            selectforeground=pal["fg"],
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            padx=8,
            pady=6,
            tabs=("1c",),
            spacing1=1,
            spacing3=1,
        )
        self.text.grid(row=1, column=1, sticky="nsew")

        self.vbar = ctk.CTkScrollbar(
            self,
            orientation="vertical",
            command=self._on_vscroll_command,
            width=12,
        )
        self.vbar.grid(row=1, column=2, sticky="ns")

        self.hbar = ctk.CTkScrollbar(
            self,
            orientation="horizontal",
            command=self.text.xview,
            height=12,
        )
        self.hbar.grid(row=2, column=0, columnspan=3, sticky="ew")

        self.find_bar = FindReplaceBar(self, self.text, theme=self._theme, read_only=read_only)
        self.find_bar.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.find_bar.grid_remove()

        # Subtle call-tip bar (shown only when inside a DSL step call)
        self._calltip_label = tk.Label(
            self,
            text="",
            anchor="w",
            bg=pal["gutter_bg"],
            fg=pal["function"],
            font=(self._font[0], 8),
            padx=8,
            pady=2,
        )

        self._autocomplete = AutocompletePopup(
            self.text,
            on_accept=self._insert_completion,
            theme=self._theme,
        )

        self.text.configure(
            yscrollcommand=self._on_yscroll_set,
            xscrollcommand=self.hbar.set,
        )

        self._configure_tags()

        if read_only:
            self.text.configure(state="disabled")

        self._bind_events()

    # ------------------------------------------------------------------ Binding

    def _bind_events(self) -> None:
        t = self.text
        t.bind("<KeyRelease>", self._on_key_release, add=True)
        t.bind("<ButtonRelease-1>", self._on_cursor_event, add=True)
        t.bind("<MouseWheel>", lambda _e: self.after_idle(self._redraw_gutter), add=True)
        t.bind("<Button-4>", lambda _e: self.after_idle(self._redraw_gutter), add=True)
        t.bind("<Button-5>", lambda _e: self.after_idle(self._redraw_gutter), add=True)
        t.bind("<Configure>", lambda _e: (self.after_idle(self._redraw_gutter), self._schedule_scroll_highlight()), add=True)
        t.bind("<FocusOut>", lambda _e: self._autocomplete.hide(), add=True)
        t.bind("<<Paste>>", lambda _e: self.after_idle(self._schedule_refresh), add=True)
        t.bind("<<Cut>>", lambda _e: self.after_idle(self._schedule_refresh), add=True)

        t.bind("<Control-f>", self._open_find)
        t.bind("<Control-F>", self._open_find)
        if not self._read_only:
            t.bind("<Control-h>", self._open_replace)
            t.bind("<Control-H>", self._open_replace)
            t.bind("<Tab>", self._on_tab)
            t.bind("<Shift-Tab>", self._on_shift_tab)
            t.bind("<ISO_Left_Tab>", self._on_shift_tab)
            t.bind("<Return>", self._on_return)
            t.bind("<Up>", self._on_up)
            t.bind("<Down>", self._on_down)
            t.bind("<Escape>", self._on_escape)
            t.bind("<Control-space>", self._trigger_autocomplete)
            t.bind("<Control-slash>", self._toggle_comment)
            t.bind("<Control-Shift-D>", self._duplicate_line)
            t.bind("<Control-Shift-d>", self._duplicate_line)
            t.bind("<Alt-Up>", lambda _e: self._move_line(-1))
            t.bind("<Alt-Down>", lambda _e: self._move_line(1))
            t.bind("<KeyPress>", self._on_keypress_pair, add=True)

        if self._on_run is not None:
            t.bind("<Control-Return>", self._handle_run)
            t.bind("<Control-KP_Enter>", self._handle_run)

    # ------------------------------------------------------------------ Public API

    @property
    def lang(self) -> str:
        return self._lang

    def set_lang(self, lang: str) -> None:
        self._lang = lang
        self._apply_highlighting(clear_all=True)

    @property
    def is_dirty(self) -> bool:
        return self._dirty

    @property
    def highlight_forced(self) -> bool:
        return self._force_highlight

    @property
    def highlight_skipped_reason(self) -> str:
        return self._highlight_skipped_reason

    def set_force_highlight(self, force: bool) -> None:
        self._force_highlight = force
        self._apply_highlighting(clear_all=True)

    def mark_saved(self) -> None:
        self._saved_snapshot = self.get_text()
        if self._dirty:
            self._dirty = False
            if self._on_dirty_change is not None:
                self._on_dirty_change(False)

    def set_error_lines(self, lines: set[int]) -> None:
        self._error_lines = set(lines)
        self.text.tag_remove("error_line", "1.0", "end")
        for ln in self._error_lines:
            self.text.tag_add("error_line", f"{ln}.0", f"{ln}.end+1c")
        self._redraw_gutter()

    def open_find(self, *, replace: bool = False) -> None:
        self.find_bar.show(replace=replace and not self._read_only)

    def set_theme(self, theme: str) -> None:
        self._theme = theme if theme in PALETTES else "dark"
        pal = PALETTES[self._theme]
        self.gutter.configure(bg=pal["gutter_bg"])
        self.text.configure(
            bg=pal["bg"],
            fg=pal["error"] if self._is_error else pal["fg"],
            insertbackground=pal["cursor"],
            selectbackground=pal["select_bg"],
            selectforeground=pal["fg"],
        )
        self._calltip_label.configure(bg=pal["gutter_bg"], fg=pal["function"])
        self.find_bar.set_theme(self._theme)
        self._autocomplete.set_theme(self._theme)
        self._configure_tags()
        self._update_current_line_and_brackets()
        self._redraw_gutter()

    def get_text(self) -> str:
        return self.text.get("1.0", "end-1c")

    def set_text(
        self,
        value: str,
        *,
        is_error: bool = False,
        notify: bool = False,
        mark_clean: bool = True,
        keep_force: bool = False,
    ) -> None:
        self._suppress_events = not notify
        self._is_error = is_error
        if not keep_force:
            self._force_highlight = False
        pal = PALETTES[self._theme]

        if self._read_only:
            self.text.configure(state="normal")

        self.text.delete("1.0", "end")
        self.text.insert("1.0", value)
        self.text.configure(fg=pal["error"] if is_error else pal["fg"])

        if not self._read_only:
            try:
                self.text.edit_reset()
            except tk.TclError:
                pass

        if self._read_only:
            self.text.configure(state="disabled")

        if mark_clean:
            self._saved_snapshot = value
            self._dirty = False

        self._apply_highlighting(clear_all=True)
        self._update_current_line_and_brackets()
        self._redraw_gutter()
        self._suppress_events = False

    def go_to_line(self, line: int) -> None:
        idx = f"{max(1, line)}.0"
        self.text.mark_set("insert", idx)
        self.text.see(idx)
        self._update_current_line_and_brackets()
        self._redraw_gutter()

    def cursor_position(self) -> tuple[int, int]:
        ln, col = self.text.index("insert").split(".")
        return int(ln), int(col) + 1

    # ------------------------------------------------------------------ Actions

    def _handle_run(self, _event: tk.Event | None = None) -> str:
        self._autocomplete.hide()
        if self._on_run is not None:
            self._on_run()
        return "break"

    def _open_find(self, _event: tk.Event | None = None) -> str:
        self.find_bar.show(replace=False)
        return "break"

    def _open_replace(self, _event: tk.Event | None = None) -> str:
        self.find_bar.show(replace=True)
        return "break"

    def _on_escape(self, _event: tk.Event | None = None) -> str | None:
        if self._autocomplete.is_visible:
            self._autocomplete.hide()
            return "break"
        if self.find_bar.winfo_ismapped():
            self.find_bar.hide()
            return "break"
        return None

    def _on_up(self, _event: tk.Event | None = None) -> str | None:
        if self._autocomplete.is_visible:
            self._autocomplete.move_selection(-1)
            return "break"
        return None

    def _on_down(self, _event: tk.Event | None = None) -> str | None:
        if self._autocomplete.is_visible:
            self._autocomplete.move_selection(1)
            return "break"
        return None

    def _on_tab(self, _event: tk.Event | None = None) -> str:
        if self._autocomplete.is_visible:
            self._autocomplete.accept_selected()
            return "break"
        try:
            start = self.text.index("sel.first linestart")
            end = self.text.index("sel.last lineend")
            block = self.text.get(start, end)
            indented = "\n".join(f"  {line}" for line in block.splitlines())
            self.text.delete(start, end)
            self.text.insert(start, indented)
            self.text.tag_add("sel", start, f"{start}+{len(indented)}c")
        except tk.TclError:
            self.text.insert("insert", "  ")
        self._schedule_refresh()
        return "break"

    def _on_shift_tab(self, _event: tk.Event | None = None) -> str:
        try:
            start = self.text.index("sel.first linestart")
            end = self.text.index("sel.last lineend")
        except tk.TclError:
            start = self.text.index("insert linestart")
            end = self.text.index("insert lineend")
        block = self.text.get(start, end)
        out_lines = []
        for line in block.splitlines():
            if line.startswith("  "):
                out_lines.append(line[2:])
            elif line.startswith("\t") or line.startswith(" "):
                out_lines.append(line[1:])
            else:
                out_lines.append(line)
        dedented = "\n".join(out_lines)
        self.text.delete(start, end)
        self.text.insert(start, dedented)
        self._schedule_refresh()
        return "break"

    def _on_return(self, _event: tk.Event | None = None) -> str:
        if self._autocomplete.is_visible:
            self._autocomplete.accept_selected()
            return "break"
        line_text = self.text.get("insert linestart", "insert")
        indent = re.match(r"^[ \t]*", line_text).group(0)  # type: ignore[union-attr]
        stripped = line_text.rstrip()
        if stripped.endswith(("{", "(", "[")):
            indent += "  "
        next_ch = self.text.get("insert", "insert+1c")
        if stripped.endswith("{") and next_ch == "}":
            outer_indent = re.match(r"^[ \t]*", line_text).group(0)  # type: ignore[union-attr]
            self.text.insert("insert", f"\n{indent}\n{outer_indent}")
            self.text.mark_set("insert", f"insert-{len(outer_indent) + 1}c")
        else:
            self.text.insert("insert", f"\n{indent}")
        self._schedule_refresh()
        return "break"

    def _on_keypress_pair(self, event: tk.Event) -> str | None:
        ch = event.char
        if not ch or (event.state & 0x4):  # ignore Ctrl combinations
            return None
        if ch in _OPEN_TO_CLOSE:
            try:
                sel_start = self.text.index("sel.first")
                sel_end = self.text.index("sel.last")
                selected = self.text.get(sel_start, sel_end)
                close = _OPEN_TO_CLOSE[ch]
                self.text.delete(sel_start, sel_end)
                self.text.insert(sel_start, f"{ch}{selected}{close}")
                self.text.tag_add("sel", f"{sel_start}+1c", f"{sel_start}+{1 + len(selected)}c")
                return "break"
            except tk.TclError:
                pass
            next_ch = self.text.get("insert", "insert+1c")
            if ch in ('"', "'") and next_ch == ch:
                self.text.mark_set("insert", "insert+1c")
                return "break"
            close = _OPEN_TO_CLOSE[ch]
            self.text.insert("insert", ch + close)
            self.text.mark_set("insert", "insert-1c")
            return "break"
        if ch in (")", "]", "}"):
            next_ch = self.text.get("insert", "insert+1c")
            if next_ch == ch:
                self.text.mark_set("insert", "insert+1c")
                return "break"
        return None

    def _toggle_comment(self, _event: tk.Event | None = None) -> str:
        try:
            start = self.text.index("sel.first linestart")
            end = self.text.index("sel.last lineend")
        except tk.TclError:
            start = self.text.index("insert linestart")
            end = self.text.index("insert lineend")
        block = self.text.get(start, end)
        lines = block.splitlines()
        if self._lang in ("html", "xml"):
            if all(l.strip().startswith("<!--") and l.strip().endswith("-->") for l in lines if l.strip()):
                new_lines = [
                    re.sub(r"<!--\s?(.*?)\s?-->", r"\1", l) for l in lines
                ]
            else:
                new_lines = [f"<!-- {l} -->" if l.strip() else l for l in lines]
        else:
            prefix = "// "
            non_empty = [l for l in lines if l.strip()]
            if non_empty and all(l.lstrip().startswith("//") for l in non_empty):
                new_lines = [re.sub(r"^(\s*)//\s?", r"\1", l) for l in lines]
            else:
                new_lines = [f"{prefix}{l}" if l.strip() else l for l in lines]
        updated = "\n".join(new_lines)
        self.text.delete(start, end)
        self.text.insert(start, updated)
        self._schedule_refresh()
        return "break"

    def _duplicate_line(self, _event: tk.Event | None = None) -> str:
        start = self.text.index("insert linestart")
        end = self.text.index("insert lineend")
        line = self.text.get(start, end)
        self.text.insert(end, f"\n{line}")
        self._schedule_refresh()
        return "break"

    def _move_line(self, delta: int) -> str:
        cur_line = int(self.text.index("insert").split(".")[0])
        last_line = int(self.text.index("end-1c").split(".")[0])
        target_line = cur_line + delta
        if target_line < 1 or target_line > last_line:
            return "break"
        cur_text = self.text.get(f"{cur_line}.0", f"{cur_line}.end")
        tgt_text = self.text.get(f"{target_line}.0", f"{target_line}.end")
        self.text.delete(f"{target_line}.0", f"{target_line}.end")
        self.text.insert(f"{target_line}.0", cur_text)
        self.text.delete(f"{cur_line}.0", f"{cur_line}.end")
        self.text.insert(f"{cur_line}.0", tgt_text)
        self.text.mark_set("insert", f"{target_line}.0")
        self._schedule_refresh()
        return "break"

    # ------------------------------------------------------------------ Autocomplete

    def _current_word_prefix(self) -> tuple[str, str]:
        before = self.text.get("insert linestart", "insert")
        m = re.search(r"([A-Za-z_][A-Za-z0-9_]*)$", before)
        if not m:
            return "", "insert"
        word = m.group(1)
        return word, f"insert-{len(word)}c"

    def _trigger_autocomplete(self, _event: tk.Event | None = None) -> str:
        if self._lang != "dsl" or self._read_only:
            return "break"
        prefix, _ = self._current_word_prefix()
        self._autocomplete.show(prefix)
        return "break"

    def _insert_completion(self, item: CompletionItem) -> None:
        _, start_idx = self._current_word_prefix()
        self.text.delete(start_idx, "insert")
        text = item.insert_text or item.name
        self.text.insert(start_idx, text)
        self._schedule_refresh()
        self._update_calltip()

    def _update_calltip(self) -> None:
        if self._lang != "dsl":
            self._calltip_label.grid_forget()
            return
        before = self.text.get("insert linestart", "insert")
        m = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\([^()]*$", before)
        if not m:
            self._calltip_label.grid_forget()
            return
        sym = lookup_symbol(m.group(1))
        if sym is None:
            self._calltip_label.grid_forget()
            return
        self._calltip_label.configure(text=f"{sym.signature}  —  {sym.doc}")
        self._calltip_label.grid(row=3, column=0, columnspan=3, sticky="ew")

    # ------------------------------------------------------------------ Events & rendering

    def _on_vscroll_command(self, *args: str) -> None:
        self.text.yview(*args)
        self._redraw_gutter()
        self._schedule_scroll_highlight()

    def _on_yscroll_set(self, first: str, last: str) -> None:
        pair = (first, last)
        if pair != self._last_yview:
            self._last_yview = pair
            self.vbar.set(first, last)
            self._schedule_scroll_highlight()
        self._redraw_gutter()

    def _on_cursor_event(self, _event: tk.Event | None = None) -> None:
        self._update_current_line_and_brackets()
        self._update_calltip()
        self._redraw_gutter()
        if self._on_cursor_move is not None:
            ln, col = self.cursor_position()
            self._on_cursor_move(ln, col)

    def _configure_tags(self) -> None:
        pal = PALETTES[self._theme]
        self.text.tag_configure("current_line", background=pal["line_highlight"])
        self.text.tag_configure("error_line", background=pal["error_line_bg"])
        self.text.tag_configure("bracket_match", background=pal["bracket_bg"])
        for tag in (*SYNTAX_TAGS, "error"):
            self.text.tag_configure(tag, foreground=pal[tag])
        self.text.tag_configure("comment", font=(self._font[0], self._font[1], "italic"))
        self.text.tag_configure("keyword", font=(self._font[0], self._font[1], "bold"))
        self.text.tag_lower("current_line")
        self.text.tag_lower("error_line")

    def _update_current_line_and_brackets(self) -> None:
        self.text.tag_remove("current_line", "1.0", "end")
        self.text.tag_remove("bracket_match", "1.0", "end")
        self.text.tag_add("current_line", "insert linestart", "insert lineend+1c")
        self._highlight_matching_bracket()

    def _highlight_matching_bracket(self) -> None:
        idx = self.text.index("insert")
        ch = self.text.get(idx, f"{idx}+1c")
        prev_idx = self.text.index(f"{idx}-1c")
        prev_ch = self.text.get(prev_idx, idx)

        target_idx = None
        if ch in _BRACKETS_OPEN:
            target_idx = idx
            opener, closer, direction = ch, _BRACKETS_OPEN[ch], 1
        elif prev_ch in _BRACKETS_CLOSE:
            target_idx = prev_idx
            closer, opener, direction = prev_ch, _BRACKETS_CLOSE[prev_ch], -1
        else:
            return

        depth = 0
        pos = target_idx
        steps = 0
        while steps < 2000:
            cur = self.text.get(pos, f"{pos}+1c")
            if direction == 1:
                if cur == opener:
                    depth += 1
                elif cur == closer:
                    depth -= 1
                    if depth == 0:
                        self.text.tag_add("bracket_match", target_idx, f"{target_idx}+1c")
                        self.text.tag_add("bracket_match", pos, f"{pos}+1c")
                        return
                nxt = self.text.index(f"{pos}+1c")
            else:
                if cur == closer:
                    depth += 1
                elif cur == opener:
                    depth -= 1
                    if depth == 0:
                        self.text.tag_add("bracket_match", target_idx, f"{target_idx}+1c")
                        self.text.tag_add("bracket_match", pos, f"{pos}+1c")
                        return
                nxt = self.text.index(f"{pos}-1c")
            if nxt == pos:
                break
            pos = nxt
            steps += 1

    def _on_key_release(self, event: tk.Event) -> None:
        if self._suppress_events or self._read_only:
            return
        self._update_current_line_and_brackets()
        self._update_calltip()
        if self._on_cursor_move is not None:
            ln, col = self.cursor_position()
            self._on_cursor_move(ln, col)

        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab", "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R"):
            return

        if self._lang == "dsl" and (event.char and (_WORD_CHAR_RE.match(event.char) or event.char == ".")):
            prefix, _ = self._current_word_prefix()
            if len(prefix) >= 2:
                self._autocomplete.show(prefix)
            elif self._autocomplete.is_visible:
                self._autocomplete.hide()
        elif self._autocomplete.is_visible:
            self._autocomplete.hide()

        self._schedule_refresh()

    def _schedule_refresh(self) -> None:
        if not self._read_only and not self._suppress_events:
            new_dirty = self.get_text() != self._saved_snapshot
            if new_dirty != self._dirty:
                self._dirty = new_dirty
                if self._on_dirty_change is not None:
                    self._on_dirty_change(new_dirty)

        if self._highlight_after is not None:
            self.after_cancel(self._highlight_after)
        self._highlight_after = self.after(60, self._do_highlight_and_gutter)

        if self._on_change is not None:
            if self._change_after is not None:
                self.after_cancel(self._change_after)
            self._change_after = self.after(100, self._emit_change)

    def _do_highlight_and_gutter(self) -> None:
        self._highlight_after = None
        self._apply_highlighting()
        self._redraw_gutter()

    def _emit_change(self) -> None:
        self._change_after = None
        if self._on_change is not None and not self._suppress_events:
            self._on_change(self.get_text())

    def _notify_highlight_state(self, skipped: bool, reason: str) -> None:
        changed = (reason != self._highlight_skipped_reason)
        self._highlight_skipped_reason = reason
        if self._on_highlight_state_change is not None and (changed or skipped or self._force_highlight):
            self._on_highlight_state_change(skipped, reason)

    def _schedule_scroll_highlight(self) -> None:
        if self._scroll_hl_after is not None:
            return
        self._scroll_hl_after = self.after(16, self._do_scroll_highlight)

    def _do_scroll_highlight(self) -> None:
        self._scroll_hl_after = None
        if self._lang not in REGEX_BY_LANG or self._is_error:
            return
        if self._visible_line_range() == self._last_hl_range:
            return
        self._apply_highlighting(clear_all=False)

    def _visible_line_range(self) -> tuple[int, int]:
        total_lines = max(1, int(self.text.index("end-1c").split(".")[0]))
        height = self.text.winfo_height()
        if height <= 1:
            return 1, min(total_lines, 120)
        first_line = int(self.text.index("@0,0").split(".")[0])
        last_line = int(self.text.index(f"@0,{height}").split(".")[0])
        start = max(1, first_line - HL_OVERSCAN_LINES)
        end = min(total_lines, last_line + HL_OVERSCAN_LINES)
        return start, end

    def _apply_highlighting(self, *, clear_all: bool = False) -> None:
        regex = REGEX_BY_LANG.get(self._lang)
        if regex is None or self._is_error:
            for tag in SYNTAX_TAGS:
                self.text.tag_remove(tag, "1.0", "end")
            self._last_hl_range = None
            self._notify_highlight_state(False, "")
            return

        start_line, end_line = self._visible_line_range()
        self._last_hl_range = (start_line, end_line)
        clear_start = "1.0" if clear_all else f"{start_line}.0"
        clear_end = "end" if clear_all else f"{end_line}.end+1c"
        for tag in SYNTAX_TAGS:
            self.text.tag_remove(tag, clear_start, clear_end)

        chunk = self.text.get(f"{start_line}.0", f"{end_line}.end")
        if not chunk:
            self._notify_highlight_state(False, "")
            return

        skipped_long = False
        if not self._force_highlight:
            lines = chunk.split("\n")
            if any(len(line) > LONG_LINE_CHARS for line in lines):
                skipped_long = True
                chunk = "\n".join(
                    "" if len(line) > LONG_LINE_CHARS else line for line in lines
                )

        if skipped_long:
            self._notify_highlight_state(True, "Long lines")
        else:
            self._notify_highlight_state(False, "")

        # Map character offsets within the visible chunk directly to line.col indices
        # (Tk resolves line.col directly instead of scanning from line 1 like 1.0+Nc).
        line_starts = [0]
        nl = chunk.find("\n")
        while nl != -1:
            line_starts.append(nl + 1)
            nl = chunk.find("\n", nl + 1)

        tag_ranges: dict[str, list[str]] = {}
        for match in regex.finditer(chunk):
            tag = match.lastgroup
            if not tag:
                continue
            s_off = match.start()
            e_off = match.end()
            s_li = bisect_right(line_starts, s_off) - 1
            e_li = bisect_right(line_starts, e_off) - 1
            s_idx = f"{start_line + s_li}.{s_off - line_starts[s_li]}"
            e_idx = f"{start_line + e_li}.{e_off - line_starts[e_li]}"
            bucket = tag_ranges.get(tag)
            if bucket is None:
                tag_ranges[tag] = [s_idx, e_idx]
            else:
                bucket.append(s_idx)
                bucket.append(e_idx)

        call = self.text.tk.call
        widget = self.text._w
        for tag, pairs in tag_ranges.items():
            for i in range(0, len(pairs), HL_TAG_BATCH_ARGS):
                call(widget, "tag", "add", tag, *pairs[i : i + HL_TAG_BATCH_ARGS])

    def _redraw_gutter(self) -> None:
        self.gutter.delete("all")
        pal = PALETTES[self._theme]

        total_lines = max(1, int(self.text.index("end-1c").split(".")[0]))
        digits = max(2, len(str(total_lines)))
        desired_width = digits * 8 + 18
        if int(float(self.gutter.cget("width"))) != desired_width:
            self.gutter.configure(width=desired_width)

        active_line = int(self.text.index("insert").split(".")[0])

        idx = self.text.index("@0,0")
        while True:
            dline = self.text.dlineinfo(idx)
            if dline is None:
                break
            y = dline[1]
            line_num = int(idx.split(".")[0])
            if line_num in self._error_lines:
                self.gutter.create_oval(
                    4, y + 4, 10, y + 10, fill=pal["error"], outline=""
                )
            fg = pal["gutter_active_fg"] if line_num == active_line else pal["gutter_fg"]
            self.gutter.create_text(
                desired_width - 6,
                y + 1,
                anchor="ne",
                text=str(line_num),
                fill=fg,
                font=self._font,
            )
            nxt = self.text.index(f"{idx}+1line")
            if nxt == idx:
                break
            idx = nxt
