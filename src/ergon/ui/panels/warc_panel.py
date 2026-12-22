"""WARC / WACZ Archive Explorer & Packer panel (gated on scraperpy.HAS_WARC)."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable

import customtkinter as ctk
import scraperpy as sp

from ergon.editor import CodeEditor
from ergon.engine import (
    RunConfig,
    WarcRecordSummary,
    format_json,
    list_warc_records,
    pack_warc_files,
    read_warc_record_text,
    run_warc_scrape,
)
from ergon.ui.theme import ACCENT, ACCENT_HOVER, BTN_BG, BTN_HOVER, BTN_TEXT, MUTED_COLOR


class WarcPanel(ctk.CTkFrame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        theme: str = "dark",
        get_dsl_and_config: Callable[[], tuple[str, RunConfig]],
        on_load_html: Callable[[str, str], None],
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=("#fafafa", "#181a1f"), **kwargs)
        self._get_dsl_and_config = get_dsl_and_config
        self._on_load_html = on_load_html
        self._archive_path = ""
        self._records: list[WarcRecordSummary] = []

        if not getattr(sp, "HAS_WARC", False):
            ctk.CTkLabel(
                self,
                text="WARC/WACZ support is not available in this xsel2 build.",
                text_color=MUTED_COLOR,
            ).pack(padx=16, pady=16, anchor="w")
            return

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        tabs = ctk.CTkTabview(self, corner_radius=6)
        tabs.grid(row=0, column=0, sticky="nsew", padx=4, pady=(0, 4))
        browse_tab = tabs.add("Browse & Scrape")
        pack_tab = tabs.add("Pack Archive")

        # Browse tab
        browse_tab.grid_rowconfigure(2, weight=1)
        browse_tab.grid_columnconfigure((0, 1), weight=1)

        bar = ctk.CTkFrame(browse_tab, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=6, pady=4)
        ctk.CTkButton(
            bar, text="Open Archive...", width=108, height=26, fg_color=BTN_BG, hover_color=BTN_HOVER,
            text_color=BTN_TEXT, font=ctk.CTkFont(size=11), command=self._pick_archive,
        ).pack(side="left", padx=(0, 6))
        self._path_lbl = ctk.CTkLabel(bar, text="No archive loaded", font=ctk.CTkFont(size=11), text_color=MUTED_COLOR)
        self._path_lbl.pack(side="left", padx=4)
        ctk.CTkButton(
            bar, text="Scrape Archive", width=108, height=26, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=11, weight="bold"), command=self._scrape_archive,
        ).pack(side="right", padx=(4, 0))
        ctk.CTkButton(
            bar, text="Load Selected HTML", width=128, height=26, fg_color=BTN_BG, hover_color=BTN_HOVER,
            text_color=BTN_TEXT, font=ctk.CTkFont(size=11), command=self._load_selected,
        ).pack(side="right")

        flt = ctk.CTkFrame(browse_tab, fg_color="transparent")
        flt.grid(row=1, column=0, columnspan=2, sticky="ew", padx=6, pady=(0, 4))
        self._warc_type_var = tk.StringVar(value="response,resource")
        self._status_var = tk.StringVar(value="2xx")
        self._host_var = tk.StringVar()
        self._max_var = tk.StringVar(value="100")
        for lbl, var, w in (
            ("Type:", self._warc_type_var, 120),
            ("Status:", self._status_var, 70),
            ("Host:", self._host_var, 140),
            ("Max:", self._max_var, 52),
        ):
            ctk.CTkLabel(flt, text=lbl, font=ctk.CTkFont(size=11), text_color=MUTED_COLOR).pack(side="left", padx=(0, 3))
            ctk.CTkEntry(flt, textvariable=var, width=w, height=24).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            flt, text="Filter", width=56, height=24, fg_color=BTN_BG, hover_color=BTN_HOVER,
            text_color=BTN_TEXT, font=ctk.CTkFont(size=11), command=self._list_records,
        ).pack(side="left")

        self._listbox = tk.Listbox(
            browse_tab,
            bg="#181a1f" if theme == "dark" else "#ffffff",
            fg="#d1d5db" if theme == "dark" else "#1f2937",
            selectbackground="#1e3a8a",
            font=("DejaVu Sans Mono", 9),
            highlightthickness=0,
            bd=0,
        )
        self._listbox.grid(row=2, column=0, sticky="nsew", padx=(4, 2), pady=(0, 4))
        self._listbox.bind("<Double-Button-1>", lambda _e: self._load_selected())

        self._out_editor = CodeEditor(browse_tab, lang="json", theme=theme, read_only=True)
        self._out_editor.grid(row=2, column=1, sticky="nsew", padx=(2, 4), pady=(0, 4))

        # Pack tab
        self._pack_inputs: list[Path] = []
        pbar = ctk.CTkFrame(pack_tab, fg_color="transparent")
        pbar.pack(fill="x", padx=8, pady=8)
        ctk.CTkButton(
            pbar, text="Add Files...", width=92, height=26, fg_color=BTN_BG, hover_color=BTN_HOVER,
            text_color=BTN_TEXT, command=self._add_pack_files,
        ).pack(side="left", padx=(0, 6))
        self._pack_base_var = tk.StringVar(value="https://local.archive/")
        ctk.CTkLabel(pbar, text="Base URL:", font=ctk.CTkFont(size=11), text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
        ctk.CTkEntry(pbar, textvariable=self._pack_base_var, width=220, height=26).pack(side="left", padx=(0, 8))
        self._pack_gz_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(pbar, text="gzip", variable=self._pack_gz_var, checkbox_width=14, checkbox_height=14).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            pbar, text="Pack .warc.gz...", width=116, height=26, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=11, weight="bold"), command=self._pack_archive,
        ).pack(side="right")
        self._pack_status = ctk.CTkLabel(pack_tab, text="0 files selected", font=ctk.CTkFont(size=12), text_color=MUTED_COLOR)
        self._pack_status.pack(anchor="w", padx=10, pady=4)

    def set_theme(self, theme: str) -> None:
        if hasattr(self, "_out_editor"):
            self._out_editor.set_theme(theme)
        if hasattr(self, "_listbox"):
            self._listbox.configure(
                bg="#181a1f" if theme == "dark" else "#ffffff",
                fg="#d1d5db" if theme == "dark" else "#1f2937",
            )

    def open_archive(self, path: str) -> None:
        self._archive_path = path
        self._path_lbl.configure(text=Path(path).name)
        self._list_records()

    def _pick_archive(self) -> None:
        path = filedialog.askopenfilename(
            title="Open WARC / WACZ Archive",
            filetypes=[("WARC / WACZ", "*.warc *.warc.gz *.warc.zst *.wacz"), ("All files", "*.*")],
        )
        if path:
            self.open_archive(path)

    def _list_records(self) -> None:
        if not self._archive_path:
            return
        try:
            max_r = max(1, int(self._max_var.get() or "100"))
        except ValueError:
            max_r = 100
        try:
            self._records = list_warc_records(
                self._archive_path,
                warc_types=self._warc_type_var.get(),
                status_codes=self._status_var.get(),
                host=self._host_var.get(),
                max_records=max_r,
            )
            self._listbox.delete(0, "end")
            for r in self._records:
                self._listbox.insert("end", f"[{r.index:3d}] {r.status or '---'} {r.warc_type:8s} {r.url}")
        except Exception as exc:
            self._out_editor.set_text(str(exc), is_error=True)

    def _load_selected(self) -> None:
        if not self._archive_path:
            return
        sel = self._listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        try:
            url, text = read_warc_record_text(
                self._archive_path,
                idx,
                warc_types=self._warc_type_var.get(),
                status_codes=self._status_var.get(),
                host=self._host_var.get(),
            )
            self._on_load_html(url, text)
        except Exception as exc:
            self._out_editor.set_text(str(exc), is_error=True)

    def _scrape_archive(self) -> None:
        if not self._archive_path:
            return
        dsl, cfg = self._get_dsl_and_config()
        try:
            max_r = max(1, int(self._max_var.get() or "100"))
        except ValueError:
            max_r = 100

        def worker() -> None:
            try:
                rows = run_warc_scrape(
                    self._archive_path,
                    dsl,
                    cfg,
                    warc_types=self._warc_type_var.get(),
                    status_codes=self._status_var.get(),
                    host=self._host_var.get(),
                    max_records=max_r,
                )
                text = format_json(rows, compact=False, indent=2)
                self.after(0, lambda: self._out_editor.set_text(text, is_error=False))
            except Exception as exc:
                self.after(0, lambda: self._out_editor.set_text(str(exc), is_error=True))

        threading.Thread(target=worker, daemon=True).start()

    def _add_pack_files(self) -> None:
        paths = filedialog.askopenfilenames(title="Select files to pack into WARC")
        for p in paths:
            fp = Path(p)
            if fp not in self._pack_inputs:
                self._pack_inputs.append(fp)
        self._pack_status.configure(text=f"{len(self._pack_inputs)} files selected")

    def _pack_archive(self) -> None:
        if not self._pack_inputs:
            messagebox.showinfo("Pack WARC", "Add files first.")
            return
        dest = filedialog.asksaveasfilename(
            title="Save WARC Archive",
            defaultextension=".warc.gz" if self._pack_gz_var.get() else ".warc",
            filetypes=[("WARC gzip", "*.warc.gz"), ("WARC", "*.warc")],
        )
        if not dest:
            return
        try:
            n = pack_warc_files(
                dest,
                self._pack_inputs,
                base_url=self._pack_base_var.get(),
                gzip=self._pack_gz_var.get(),
            )
            self._pack_status.configure(text=f"Packed {n} records into {Path(dest).name}")
        except Exception as exc:
            messagebox.showerror("Pack Failed", str(exc))
