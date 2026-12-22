"""Collapsible Workspace File Explorer sidebar."""

from __future__ import annotations

import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Callable

import customtkinter as ctk

from ergon.ui.theme import BORDER_COLOR, BTN_BG, BTN_HOVER, BTN_TEXT, HEADER_BG, MUTED_COLOR, PANEL_BG

_IGNORED_NAMES = {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache", ".pytest_cache"}


class FileExplorer(ctk.CTkFrame):
    """Workspace file explorer with lazy tree loading, filter, and context menu."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        theme: str = "dark",
        on_open_file: Callable[[Path, str | None], None],
        on_workspace_changed: Callable[[Path], None] | None = None,
        on_batch_folder: Callable[[Path], None] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=PANEL_BG, **kwargs)
        self._theme = theme
        self._root_path: Path | None = None
        self._on_open_file = on_open_file
        self._on_workspace_changed = on_workspace_changed
        self._on_batch_folder = on_batch_folder
        self._node_paths: dict[str, Path] = {}

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        head = ctk.CTkFrame(self, corner_radius=0, height=34, fg_color=HEADER_BG)
        head.grid(row=0, column=0, sticky="ew")
        head.grid_propagate(False)
        ctk.CTkLabel(
            head,
            text="EXPLORER",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=MUTED_COLOR,
        ).pack(side="left", padx=10)

        for text, cmd in (
            ("↻", self.refresh),
            ("+", self._create_file),
            ("📁", self.pick_workspace),
        ):
            ctk.CTkButton(
                head,
                text=text,
                width=24,
                height=22,
                corner_radius=4,
                fg_color="transparent",
                hover_color=BTN_HOVER,
                text_color=BTN_TEXT,
                font=ctk.CTkFont(size=12),
                command=cmd,
            ).pack(side="right", padx=1, pady=5)

        self._ws_label = ctk.CTkLabel(
            self,
            text="No folder open",
            anchor="w",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=MUTED_COLOR,
        )
        self._ws_label.grid(row=1, column=0, sticky="ew", padx=10, pady=(4, 2))

        self._filter_var = tk.StringVar()
        self._filter_entry = ctk.CTkEntry(
            self,
            textvariable=self._filter_var,
            placeholder_text="Filter files...",
            height=24,
            font=ctk.CTkFont(size=11),
        )
        self._filter_entry.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 6))
        self._filter_var.trace_add("write", lambda *_: self.refresh())

        tree_container = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        tree_container.grid(row=3, column=0, sticky="nsew")
        tree_container.grid_rowconfigure(0, weight=1)
        tree_container.grid_columnconfigure(0, weight=1)

        self._style = ttk.Style()
        self._tree = ttk.Treeview(tree_container, show="tree", selectmode="browse")
        self._tree.grid(row=0, column=0, sticky="nsew")
        vsb = ctk.CTkScrollbar(tree_container, orientation="vertical", command=self._tree.yview, width=10)
        vsb.grid(row=0, column=1, sticky="ns")
        self._tree.configure(yscrollcommand=vsb.set)

        self._tree.bind("<<TreeviewOpen>>", self._on_expand)
        self._tree.bind("<Double-Button-1>", self._on_double_click)
        self._tree.bind("<Button-3>", self._on_right_click)

        self._menu = tk.Menu(self, tearoff=0)
        self._menu.add_command(label="Open (Auto)", command=lambda: self._open_selected(None))
        self._menu.add_command(label="Open in Source Pane", command=lambda: self._open_selected("source"))
        self._menu.add_command(label="Open in DSL Pane", command=lambda: self._open_selected("dsl"))
        self._menu.add_separator()
        self._menu.add_command(label="Batch Run Here", command=self._batch_selected_folder)
        self._menu.add_separator()
        self._menu.add_command(label="New File...", command=self._create_file)
        self._menu.add_command(label="New Folder...", command=self._create_folder)
        self._menu.add_command(label="Rename...", command=self._rename_selected)
        self._menu.add_command(label="Delete", command=self._delete_selected)
        self._menu.add_separator()
        self._menu.add_command(label="Copy Path", command=self._copy_selected_path)

        ctk.CTkFrame(self, height=1, fg_color=BORDER_COLOR).grid(row=4, column=0, sticky="ew")
        open_btn = ctk.CTkButton(
            self,
            text="Open Folder...",
            height=26,
            corner_radius=6,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            command=self.pick_workspace,
        )
        open_btn.grid(row=5, column=0, sticky="ew", padx=8, pady=6)

        self.set_theme(theme)

    @property
    def root_path(self) -> Path | None:
        return self._root_path

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        if theme == "dark":
            bg, fg, sel_bg = "#1b1e24", "#d1d5db", "#2c313c"
        else:
            bg, fg, sel_bg = "#f3f4f6", "#1f2937", "#dbeafe"
        self._style.theme_use("clam")
        self._style.configure(
            "Ergon.Treeview",
            background=bg,
            foreground=fg,
            fieldbackground=bg,
            borderwidth=0,
            rowheight=24,
            font=("DejaVu Sans", 9),
        )
        self._style.map(
            "Ergon.Treeview",
            background=[("selected", sel_bg)],
            foreground=[("selected", fg)],
        )
        self._tree.configure(style="Ergon.Treeview")

    def pick_workspace(self) -> None:
        folder = filedialog.askdirectory(title="Open Workspace Folder")
        if folder:
            self.set_workspace(Path(folder))

    def set_workspace(self, path: Path) -> None:
        if not path.is_dir():
            return
        self._root_path = path.resolve()
        self._ws_label.configure(text=self._root_path.name)
        self.refresh()
        if self._on_workspace_changed is not None:
            self._on_workspace_changed(self._root_path)

    def refresh(self) -> None:
        for item in self._tree.get_children():
            self._tree.delete(item)
        self._node_paths.clear()
        if self._root_path is None or not self._root_path.is_dir():
            return
        filt = self._filter_var.get().strip().lower()
        self._populate_dir("", self._root_path, filt, depth=0)

    def _populate_dir(self, parent_id: str, directory: Path, filt: str, depth: int) -> None:
        try:
            entries = sorted(
                directory.iterdir(),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return
        for p in entries:
            if p.name in _IGNORED_NAMES:
                continue
            if filt and p.is_file() and filt not in p.name.lower():
                continue
            if p.is_dir():
                if filt and depth < 2:
                    # Only include dir if it contains a matching descendant
                    try:
                        has_match = any(
                            filt in child.name.lower() for child in p.rglob("*") if child.is_file()
                        )
                    except OSError:
                        has_match = False
                    if not has_match:
                        continue
                nid = self._tree.insert(parent_id, "end", text=f"▸ {p.name}", open=False)
                self._node_paths[nid] = p
                self._tree.insert(nid, "end", text="...")
            else:
                icon = self._file_icon(p)
                nid = self._tree.insert(parent_id, "end", text=f"{icon} {p.name}")
                self._node_paths[nid] = p

    @staticmethod
    def _file_icon(path: Path) -> str:
        ext = path.suffix.lower()
        if ext == ".dsl":
            return "◈"
        if ext in (".html", ".htm", ".xhtml"):
            return "◇"
        if ext == ".xml":
            return "⟨⟩"
        if ext in (".json", ".ndjson"):
            return "{}"
        if ext in (".warc", ".gz", ".zst", ".wacz"):
            return "▤"
        return "·"

    def _on_expand(self, _event: tk.Event) -> None:
        sel = self._tree.focus()
        path = self._node_paths.get(sel)
        if path is None or not path.is_dir():
            return
        children = self._tree.get_children(sel)
        if len(children) == 1 and self._tree.item(children[0], "text") == "...":
            self._tree.delete(children[0])
            self._populate_dir(sel, path, self._filter_var.get().strip().lower(), depth=1)

    def _selected_path(self) -> Path | None:
        sel = self._tree.selection()
        if not sel:
            return self._root_path
        return self._node_paths.get(sel[0], self._root_path)

    def _on_double_click(self, _event: tk.Event) -> None:
        path = self._selected_path()
        if path is not None and path.is_file():
            self._on_open_file(path, None)

    def _on_right_click(self, event: tk.Event) -> None:
        row = self._tree.identify_row(event.y)
        if row:
            self._tree.selection_set(row)
            self._tree.focus(row)
        try:
            self._menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu.grab_release()

    def _open_selected(self, target_pane: str | None) -> None:
        path = self._selected_path()
        if path is not None and path.is_file():
            self._on_open_file(path, target_pane)

    def _batch_selected_folder(self) -> None:
        if self._on_batch_folder is None:
            return
        path = self._selected_path()
        if path is None:
            return
        folder = path if path.is_dir() else path.parent
        if folder.is_dir():
            self._on_batch_folder(folder)

    def _create_file(self) -> None:
        base = self._selected_path()
        if base is None:
            self.pick_workspace()
            return
        parent = base if base.is_dir() else base.parent
        name = simpledialog.askstring("New File", f"File name in {parent.name}:", parent=self)
        if not name:
            return
        dest = parent / name.strip()
        try:
            dest.touch(exist_ok=False)
        except OSError as exc:
            messagebox.showerror("Create File Failed", str(exc))
            return
        self.refresh()
        self._on_open_file(dest, None)

    def _create_folder(self) -> None:
        base = self._selected_path()
        if base is None:
            return
        parent = base if base.is_dir() else base.parent
        name = simpledialog.askstring("New Folder", f"Folder name in {parent.name}:", parent=self)
        if not name:
            return
        try:
            (parent / name.strip()).mkdir(parents=True, exist_ok=False)
        except OSError as exc:
            messagebox.showerror("Create Folder Failed", str(exc))
            return
        self.refresh()

    def _rename_selected(self) -> None:
        path = self._selected_path()
        if path is None or path == self._root_path:
            return
        new_name = simpledialog.askstring("Rename", "New name:", initialvalue=path.name, parent=self)
        if not new_name or new_name.strip() == path.name:
            return
        try:
            path.rename(path.parent / new_name.strip())
        except OSError as exc:
            messagebox.showerror("Rename Failed", str(exc))
            return
        self.refresh()

    def _delete_selected(self) -> None:
        path = self._selected_path()
        if path is None or path == self._root_path:
            return
        if not messagebox.askyesno("Delete", f"Delete '{path.name}' permanently?"):
            return
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            messagebox.showerror("Delete Failed", str(exc))
            return
        self.refresh()

    def _copy_selected_path(self) -> None:
        path = self._selected_path()
        if path is None:
            return
        self.clipboard_clear()
        self.clipboard_append(str(path))
