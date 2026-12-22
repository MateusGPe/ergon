"""Clean Welcome View shown when no workspace or files are open."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from typing import Callable

import customtkinter as ctk

from ergon.ui.theme import (
    ACCENT,
    ACCENT_HOVER,
    BORDER_COLOR,
    BTN_BG,
    BTN_HOVER,
    BTN_TEXT,
    CARD_BG,
    MUTED_COLOR,
    SURFACE_BG,
)


class WelcomeView(ctk.CTkFrame):
    """Startup landing view with Open Folder, Recent Workspaces, Recent Files, and Blank Tabs."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        on_open_folder: Callable[[], None],
        on_open_file: Callable[[], None],
        on_new_blank: Callable[[], None],
        on_select_workspace: Callable[[Path], None],
        on_select_file: Callable[[Path], None],
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=SURFACE_BG, **kwargs)
        self._on_select_workspace = on_select_workspace
        self._on_select_file = on_select_file

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=CARD_BG,
            border_width=1,
            border_color=BORDER_COLOR,
        )
        card.grid(row=0, column=0, padx=40, pady=40)
        card.grid_columnconfigure((0, 1), weight=1, minsize=260)

        # Header
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=32, pady=(28, 18))

        ctk.CTkLabel(
            header,
            text="Ergon",
            font=ctk.CTkFont(size=28, weight="bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="xsel2 / scraperpy workbench — open a folder to iterate on real HTML and run batch extractions",
            font=ctk.CTkFont(size=12),
            text_color=MUTED_COLOR,
        ).pack(anchor="w", pady=(2, 0))

        # Primary action buttons
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=1, column=0, columnspan=2, sticky="ew", padx=32, pady=(0, 22))

        ctk.CTkButton(
            actions,
            text="Open Folder…",
            width=136,
            height=34,
            corner_radius=7,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=on_open_folder,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions,
            text="Open File…",
            width=116,
            height=34,
            corner_radius=7,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=12),
            command=on_open_file,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions,
            text="New Blank Tabs",
            width=128,
            height=34,
            corner_radius=7,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=12),
            command=on_new_blank,
        ).pack(side="left")

        ctk.CTkFrame(card, height=1, fg_color=BORDER_COLOR).grid(
            row=2, column=0, columnspan=2, sticky="ew", padx=32, pady=(0, 18)
        )

        # Recent columns
        ws_col = ctk.CTkFrame(card, fg_color="transparent")
        ws_col.grid(row=3, column=0, sticky="nsew", padx=(32, 16), pady=(0, 26))
        ctk.CTkLabel(
            ws_col,
            text="RECENT WORKSPACES",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=MUTED_COLOR,
        ).pack(anchor="w", pady=(0, 8))
        self._ws_list = ctk.CTkFrame(ws_col, fg_color="transparent")
        self._ws_list.pack(fill="both", expand=True)

        file_col = ctk.CTkFrame(card, fg_color="transparent")
        file_col.grid(row=3, column=1, sticky="nsew", padx=(16, 32), pady=(0, 26))
        ctk.CTkLabel(
            file_col,
            text="RECENT FILES",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=MUTED_COLOR,
        ).pack(anchor="w", pady=(0, 8))
        self._file_list = ctk.CTkFrame(file_col, fg_color="transparent")
        self._file_list.pack(fill="both", expand=True)

    def refresh(self, recent_workspaces: list[str], recent_files: list[str]) -> None:
        for container in (self._ws_list, self._file_list):
            for child in container.winfo_children():
                child.destroy()

        valid_ws = [Path(p) for p in recent_workspaces if p and Path(p).is_dir()][:8]
        if not valid_ws:
            ctk.CTkLabel(
                self._ws_list,
                text="No recent workspaces yet.",
                font=ctk.CTkFont(size=11),
                text_color=MUTED_COLOR,
            ).pack(anchor="w", pady=4)
        else:
            for p in valid_ws:
                self._add_recent_row(
                    self._ws_list,
                    title=p.name or str(p),
                    subtitle=str(p.parent),
                    on_click=lambda path=p: self._on_select_workspace(path),
                )

        valid_files = [Path(p) for p in recent_files if p and Path(p).is_file()][:8]
        if not valid_files:
            ctk.CTkLabel(
                self._file_list,
                text="No recent files yet.",
                font=ctk.CTkFont(size=11),
                text_color=MUTED_COLOR,
            ).pack(anchor="w", pady=4)
        else:
            for p in valid_files:
                self._add_recent_row(
                    self._file_list,
                    title=p.name,
                    subtitle=str(p.parent),
                    on_click=lambda path=p: self._on_select_file(path),
                )

    def _add_recent_row(
        self,
        parent: ctk.CTkFrame,
        *,
        title: str,
        subtitle: str,
        on_click: Callable[[], None],
    ) -> None:
        short_sub = subtitle if len(subtitle) <= 44 else "…" + subtitle[-43:]
        row = ctk.CTkButton(
            parent,
            text=f"{title}\n{short_sub}",
            anchor="w",
            height=40,
            corner_radius=6,
            fg_color="transparent",
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            command=on_click,
        )
        row.pack(fill="x", pady=2)
