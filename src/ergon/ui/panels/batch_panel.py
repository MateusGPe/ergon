"""Workspace-driven interactive Batch Runner workbench panel."""

from __future__ import annotations

import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable

import customtkinter as ctk

from ergon.engine import (
    BatchItemResult,
    RunConfig,
    classify_batch_item,
    compute_field_coverage,
    discover_folder_files,
    export_batch_results,
    format_json,
    run_batch,
)
from ergon.ui.theme import (
    ACCENT,
    ACCENT_HOVER,
    ACTIVE_TAB_BG,
    ACTIVE_TAB_FG,
    BORDER_COLOR,
    BTN_BG,
    BTN_HOVER,
    BTN_TEXT,
    ERR_COLOR,
    HEADER_BG,
    MUTED_COLOR,
    OK_COLOR,
    SURFACE_BG,
    WARN_COLOR,
)

_MAX_TABLE_ROWS = 2000


class BatchPanel(ctk.CTkFrame):
    """Run the active DSL/selector across the opened workspace folder with interactive inspection."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        theme: str = "dark",
        get_dsl_and_config: Callable[[], tuple[str, RunConfig]],
        on_inspect_result: Callable[[Path, BatchItemResult], None] | None = None,
        initial_glob: str = "*.html, *.htm, *.xhtml, *.xml",
        initial_recursive: bool = True,
        initial_exclude: str = "",
        on_settings_changed: Callable[[str, bool, str], None] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=SURFACE_BG, **kwargs)
        self._theme = theme
        self._get_dsl_and_config = get_dsl_and_config
        self._on_inspect_result = on_inspect_result
        self._on_settings_changed = on_settings_changed

        self._workspace_folder: Path | None = None
        self._target_folder: Path | None = None
        self._matched_files: list[Path] = []
        self._results: list[BatchItemResult] = []
        self._filtered_results: list[BatchItemResult] = []
        self._item_by_iid: dict[str, BatchItemResult] = {}
        self._status_filter: str = "all"  # "all" | "ok" | "empty" | "failed"
        self._cancel_event: threading.Event | None = None
        self._scan_after: str | None = None
        self._scan_seq = 0

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ---- Row 0: Target & Scope bar
        bar = ctk.CTkFrame(self, corner_radius=0, fg_color=HEADER_BG)
        bar.grid(row=0, column=0, sticky="ew")

        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.pack(side="left", padx=8, pady=5)

        self._folder_lbl = ctk.CTkLabel(
            left,
            text="No folder",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=MUTED_COLOR,
            width=120,
            anchor="w",
        )
        self._folder_lbl.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            left,
            text="Folder…",
            width=66,
            height=24,
            corner_radius=5,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            command=self._pick_folder,
        ).pack(side="left", padx=(0, 4))

        self._reset_ws_btn = ctk.CTkButton(
            left,
            text="Use Workspace",
            width=96,
            height=24,
            corner_radius=5,
            fg_color="transparent",
            hover_color=BTN_HOVER,
            text_color=MUTED_COLOR,
            font=ctk.CTkFont(size=10),
            command=self._use_workspace_folder,
        )

        ctk.CTkLabel(
            left, text="Glob:", font=ctk.CTkFont(size=10), text_color=MUTED_COLOR
        ).pack(side="left", padx=(8, 3))
        self._glob_var = tk.StringVar(value=initial_glob)
        ctk.CTkEntry(
            left,
            textvariable=self._glob_var,
            width=190,
            height=24,
            font=ctk.CTkFont(size=10),
            placeholder_text="*.html, *.xml",
        ).pack(side="left", padx=(0, 6))

        self._recursive_var = tk.BooleanVar(value=initial_recursive)
        ctk.CTkCheckBox(
            left,
            text="Recursive",
            variable=self._recursive_var,
            checkbox_width=13,
            checkbox_height=13,
            width=76,
            font=ctk.CTkFont(size=10),
            command=self._schedule_scan,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            left, text="Exclude:", font=ctk.CTkFont(size=10), text_color=MUTED_COLOR
        ).pack(side="left", padx=(2, 3))
        self._exclude_var = tk.StringVar(value=initial_exclude)
        ctk.CTkEntry(
            left,
            textvariable=self._exclude_var,
            width=105,
            height=24,
            font=ctk.CTkFont(size=10),
            placeholder_text="tmp_*, *.bak",
        ).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            left, text="Threads:", font=ctk.CTkFont(size=10), text_color=MUTED_COLOR
        ).pack(side="left", padx=(2, 3))
        self._threads_var = tk.StringVar(value=str(max(1, min(os.cpu_count() or 2, 4))))
        ctk.CTkEntry(
            left, textvariable=self._threads_var, width=36, height=24, font=ctk.CTkFont(size=10)
        ).pack(side="left", padx=(0, 8))

        self._match_count_lbl = ctk.CTkLabel(
            left,
            text="0 files",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=MUTED_COLOR,
        )
        self._match_count_lbl.pack(side="left")

        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=8, pady=5)

        self._export_btn = ctk.CTkButton(
            right,
            text="Export ▾",
            width=76,
            height=24,
            corner_radius=5,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            state="disabled",
            command=self._show_export_menu,
        )
        self._export_btn.pack(side="left", padx=(0, 4))

        self._cancel_btn = ctk.CTkButton(
            right,
            text="Cancel",
            width=58,
            height=24,
            corner_radius=5,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            state="disabled",
            command=self._cancel,
        )
        self._cancel_btn.pack(side="left", padx=(0, 4))

        self._run_btn = ctk.CTkButton(
            right,
            text="▶ Run Batch",
            width=96,
            height=24,
            corner_radius=5,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._run,
        )
        self._run_btn.pack(side="left")

        # ---- Row 1: Filter pills + Search + Progress
        filter_bar = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        filter_bar.grid(row=1, column=0, sticky="ew", padx=8, pady=(4, 2))
        filter_bar.grid_columnconfigure(5, weight=1)

        self._filter_btns: dict[str, ctk.CTkButton] = {}
        for col_idx, (fid, label) in enumerate((
            ("all", "All (0)"),
            ("ok", "OK (0)"),
            ("empty", "Empty (0)"),
            ("failed", "Failed (0)"),
        )):
            btn = ctk.CTkButton(
                filter_bar,
                text=label,
                height=22,
                width=74,
                corner_radius=5,
                font=ctk.CTkFont(size=10, weight="bold"),
                command=lambda f=fid: self._set_filter(f),
            )
            btn.grid(row=0, column=col_idx, padx=(0, 4), sticky="w")
            self._filter_btns[fid] = btn

        self._search_var = tk.StringVar()
        ctk.CTkEntry(
            filter_bar,
            textvariable=self._search_var,
            placeholder_text="Search filename…",
            width=180,
            height=22,
            font=ctk.CTkFont(size=10),
        ).grid(row=0, column=4, padx=(6, 10), sticky="w")

        prog_wrap = ctk.CTkFrame(filter_bar, fg_color="transparent")
        prog_wrap.grid(row=0, column=5, sticky="ew")
        prog_wrap.grid_columnconfigure(1, weight=1)

        self._status_lbl = ctk.CTkLabel(
            prog_wrap,
            text="Ready",
            font=ctk.CTkFont(size=10),
            text_color=MUTED_COLOR,
        )
        self._status_lbl.grid(row=0, column=0, padx=(0, 8), sticky="w")

        self._progress = ctk.CTkProgressBar(prog_wrap, height=7)
        self._progress.grid(row=0, column=1, sticky="ew")
        self._progress.set(0)

        # ---- Row 2: Field coverage summary strip
        self._coverage_lbl = ctk.CTkLabel(
            self,
            text="Coverage: —",
            anchor="w",
            font=ctk.CTkFont(size=10),
            text_color=MUTED_COLOR,
        )
        self._coverage_lbl.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 3))

        # ---- Row 3: Interactive results table
        table_wrap = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        table_wrap.grid(row=3, column=0, sticky="nsew", padx=4, pady=(0, 4))
        table_wrap.grid_rowconfigure(0, weight=1)
        table_wrap.grid_columnconfigure(0, weight=1)

        self._style = ttk.Style()
        self._tree = ttk.Treeview(
            table_wrap,
            columns=("status", "file", "ms", "preview"),
            show="headings",
            selectmode="browse",
        )
        self._tree.heading("status", text="Status", anchor="w")
        self._tree.heading("file", text="File", anchor="w")
        self._tree.heading("ms", text="Time", anchor="e")
        self._tree.heading("preview", text="Preview / Error", anchor="w")

        self._tree.column("status", width=72, minwidth=60, stretch=False, anchor="w")
        self._tree.column("file", width=260, minwidth=140, stretch=False, anchor="w")
        self._tree.column("ms", width=72, minwidth=54, stretch=False, anchor="e")
        self._tree.column("preview", width=520, minwidth=200, stretch=True, anchor="w")

        self._tree.grid(row=0, column=0, sticky="nsew")
        vsb = ctk.CTkScrollbar(table_wrap, orientation="vertical", command=self._tree.yview, width=11)
        vsb.grid(row=0, column=1, sticky="ns")
        self._tree.configure(yscrollcommand=vsb.set)

        self._tree.bind("<<TreeviewSelect>>", self._on_row_select)
        self._tree.bind("<Double-Button-1>", self._on_row_select)

        self._export_menu = tk.Menu(self, tearoff=0)
        self._export_menu.add_command(label="Export All as NDJSON…", command=lambda: self._export("ndjson", filtered=False))
        self._export_menu.add_command(label="Export All as JSON Array…", command=lambda: self._export("json_array", filtered=False))
        self._export_menu.add_command(label="Export All as JSON Object…", command=lambda: self._export("json_object", filtered=False))
        self._export_menu.add_command(label="Export All to Directory (out_dir)…", command=lambda: self._export("out_dir", filtered=False))
        self._export_menu.add_separator()
        self._export_menu.add_command(label="Export Filtered View as NDJSON…", command=lambda: self._export("ndjson", filtered=True))
        self._export_menu.add_command(label="Export Filtered View as JSON Array…", command=lambda: self._export("json_array", filtered=True))

        self._glob_var.trace_add("write", lambda *_: self._schedule_scan())
        self._exclude_var.trace_add("write", lambda *_: self._schedule_scan())
        self._search_var.trace_add("write", lambda *_: self._render_table())

        self.set_theme(theme)
        self._update_filter_buttons()

    # ------------------------------------------------------------------ Public API

    @property
    def target_folder(self) -> Path | None:
        return self._target_folder

    @property
    def matched_files(self) -> list[Path]:
        return list(self._matched_files)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        if theme == "dark":
            bg, fg, sel_bg = "#15171c", "#d1d5db", "#263147"
            h_bg, h_fg = "#1d2128", "#9aa3b2"
            ok_fg, empty_fg, fail_fg = "#4ade80", "#fbbf24", "#f87171"
        else:
            bg, fg, sel_bg = "#ffffff", "#1f2937", "#dbeafe"
            h_bg, h_fg = "#e9ecf1", "#4b5563"
            ok_fg, empty_fg, fail_fg = "#15803d", "#b45309", "#b91c1c"

        self._style.theme_use("clam")
        self._style.configure(
            "ErgonBatch.Treeview",
            background=bg,
            foreground=fg,
            fieldbackground=bg,
            borderwidth=0,
            rowheight=23,
            font=("DejaVu Sans Mono", 9),
        )
        self._style.configure(
            "ErgonBatch.Treeview.Heading",
            background=h_bg,
            foreground=h_fg,
            borderwidth=0,
            relief="flat",
            font=("DejaVu Sans", 9, "bold"),
        )
        self._style.map(
            "ErgonBatch.Treeview",
            background=[("selected", sel_bg)],
            foreground=[("selected", fg)],
        )
        self._tree.configure(style="ErgonBatch.Treeview")
        self._tree.tag_configure("ok", foreground=ok_fg)
        self._tree.tag_configure("empty", foreground=empty_fg)
        self._tree.tag_configure("failed", foreground=fail_fg)
        self._update_filter_buttons()

    def set_workspace_folder(
        self,
        folder: Path | None,
        *,
        is_subfolder_override: bool = False,
        auto_run: bool = False,
    ) -> None:
        if not is_subfolder_override:
            self._workspace_folder = folder.resolve() if folder and folder.is_dir() else None
        self._target_folder = folder.resolve() if folder and folder.is_dir() else None
        self._update_folder_label()
        self._scan_files_now(run_after=auto_run)

    def run_now(self) -> None:
        self._run()

    def get_scope_settings(self) -> tuple[str, bool, str]:
        return (
            self._glob_var.get().strip() or "*.html, *.htm, *.xhtml, *.xml",
            bool(self._recursive_var.get()),
            self._exclude_var.get().strip(),
        )

    # ------------------------------------------------------------------ Scope discovery

    def _update_folder_label(self) -> None:
        if self._target_folder is None:
            self._folder_lbl.configure(text="No folder", text_color=MUTED_COLOR)
            self._reset_ws_btn.pack_forget()
            return
        name = self._target_folder.name or str(self._target_folder)
        if len(name) > 22:
            name = name[:19] + "…"
        self._folder_lbl.configure(text=f"📁 {name}", text_color=BTN_TEXT)
        if (
            self._workspace_folder is not None
            and self._target_folder != self._workspace_folder
        ):
            self._reset_ws_btn.pack(side="left", padx=(0, 4))
        else:
            self._reset_ws_btn.pack_forget()

    def _pick_folder(self) -> None:
        initial = str(self._target_folder or self._workspace_folder or Path.cwd())
        chosen = filedialog.askdirectory(title="Select batch target folder", initialdir=initial)
        if not chosen:
            return
        self._target_folder = Path(chosen).resolve()
        self._update_folder_label()
        self._scan_files_now(run_after=False)

    def _use_workspace_folder(self) -> None:
        if self._workspace_folder is not None:
            self._target_folder = self._workspace_folder
            self._update_folder_label()
            self._scan_files_now(run_after=False)

    def _schedule_scan(self) -> None:
        if self._scan_after is not None:
            self.after_cancel(self._scan_after)
        self._scan_after = self.after(220, self._scan_files_now)

    def _scan_files_now(self, *, run_after: bool = False) -> None:
        self._scan_after = None
        glob_pat, recursive, exclude = self.get_scope_settings()
        if self._on_settings_changed is not None:
            self._on_settings_changed(glob_pat, recursive, exclude)

        target = self._target_folder
        if target is None or not target.is_dir():
            self._matched_files = []
            self._match_count_lbl.configure(text="0 files")
            return

        self._scan_seq += 1
        seq = self._scan_seq

        def worker() -> None:
            files = discover_folder_files(
                target,
                patterns=glob_pat,
                recursive=recursive,
                exclude=exclude,
            )
            self.after(0, lambda: self._finish_scan(seq, files, run_after=run_after))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_scan(self, seq: int, files: list[Path], *, run_after: bool) -> None:
        if seq != self._scan_seq:
            return
        self._matched_files = files
        n = len(files)
        self._match_count_lbl.configure(text=f"{n} file{'s' if n != 1 else ''}")
        if run_after and files:
            self._run()

    # ------------------------------------------------------------------ Execution

    def _cancel(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()

    def _run(self) -> None:
        if not self._target_folder or not self._target_folder.is_dir():
            self._status_lbl.configure(text="Open or choose a folder first", text_color=WARN_COLOR)
            return
        files = list(self._matched_files)
        if not files:
            glob_pat, recursive, exclude = self.get_scope_settings()
            files = discover_folder_files(
                self._target_folder,
                patterns=glob_pat,
                recursive=recursive,
                exclude=exclude,
            )
            self._matched_files = files
            self._match_count_lbl.configure(text=f"{len(files)} file{'s' if len(files) != 1 else ''}")
        if not files:
            self._status_lbl.configure(text="No files matched glob", text_color=WARN_COLOR)
            return

        try:
            workers = max(0, int(self._threads_var.get() or "0"))
        except ValueError:
            workers = 0

        dsl, cfg = self._get_dsl_and_config()
        self._cancel_event = threading.Event()
        self._run_btn.configure(state="disabled")
        self._cancel_btn.configure(state="normal")
        self._export_btn.configure(state="disabled")
        self._progress.set(0)
        self._status_lbl.configure(text=f"Running 0 / {len(files)}…", text_color=MUTED_COLOR)

        def on_prog(done: int, total: int, _item: BatchItemResult) -> None:
            self.after(0, lambda: self._update_progress(done, total))

        def worker() -> None:
            res = run_batch(
                dsl,
                files,
                cfg,
                max_workers=workers,
                output_path=None,
                on_progress=on_prog,
                cancel_event=self._cancel_event,
            )
            self.after(0, lambda: self._finish_run(res))

        threading.Thread(target=worker, daemon=True).start()

    def _update_progress(self, done: int, total: int) -> None:
        self._progress.set(done / max(1, total))
        self._status_lbl.configure(text=f"Processed {done} / {total}")

    def _finish_run(self, results: list[BatchItemResult]) -> None:
        self._run_btn.configure(state="normal")
        self._cancel_btn.configure(state="disabled")
        self._results = sorted(results, key=lambda r: r.path.lower())
        self._export_btn.configure(state="normal" if self._results else "disabled")
        self._progress.set(1.0 if self._results else 0.0)

        counts = {"ok": 0, "empty": 0, "failed": 0}
        total_ms = 0.0
        for r in self._results:
            counts[classify_batch_item(r)] += 1
            total_ms += r.elapsed_ms

        self._status_lbl.configure(
            text=f"{len(self._results)} done · {total_ms:.0f} ms total",
            text_color=ERR_COLOR if counts["failed"] else (WARN_COLOR if counts["empty"] else OK_COLOR),
        )
        self._update_filter_buttons(counts)
        self._update_coverage()
        self._render_table()

    # ------------------------------------------------------------------ Filtering & Coverage

    def _set_filter(self, filter_id: str) -> None:
        self._status_filter = filter_id
        self._update_filter_buttons()
        self._render_table()

    def _update_filter_buttons(self, counts: dict[str, int] | None = None) -> None:
        if counts is None:
            counts = {"ok": 0, "empty": 0, "failed": 0}
            for r in self._results:
                counts[classify_batch_item(r)] += 1
        total = len(self._results)
        labels = {
            "all": f"All ({total})",
            "ok": f"OK ({counts['ok']})",
            "empty": f"Empty ({counts['empty']})",
            "failed": f"Failed ({counts['failed']})",
        }
        for fid, btn in self._filter_btns.items():
            active = fid == self._status_filter
            btn.configure(
                text=labels[fid],
                fg_color=ACTIVE_TAB_BG if active else BTN_BG,
                hover_color=ACTIVE_TAB_BG if active else BTN_HOVER,
                text_color=ACTIVE_TAB_FG if active else MUTED_COLOR,
            )

    def _update_coverage(self) -> None:
        cov = compute_field_coverage(self._results)
        if not cov:
            self._coverage_lbl.configure(text="Coverage: —")
            return
        parts = [f"{field}: {round(pop * 100 / tot)}%" for field, pop, tot in cov[:10]]
        suffix = f"  (+{len(cov) - 10} more)" if len(cov) > 10 else ""
        self._coverage_lbl.configure(text="Coverage: " + "  ·  ".join(parts) + suffix)

    def _rel_display(self, path_str: str) -> str:
        p = Path(path_str)
        if self._target_folder is not None:
            try:
                return p.relative_to(self._target_folder).as_posix()
            except ValueError:
                pass
        return p.name

    def _preview_text(self, item: BatchItemResult, status: str) -> str:
        if status == "failed":
            return (item.error or "Error").replace("\n", " ")[:180]
        if status == "empty":
            return "(empty extraction)"
        try:
            raw = format_json(item.data, compact=True)
        except Exception:
            raw = str(item.data)
        return raw[:200]

    def _render_table(self) -> None:
        for iid in self._tree.get_children():
            self._tree.delete(iid)
        self._item_by_iid.clear()

        query = self._search_var.get().strip().lower()
        filtered: list[BatchItemResult] = []
        for r in self._results:
            st = classify_batch_item(r)
            if self._status_filter != "all" and st != self._status_filter:
                continue
            rel = self._rel_display(r.path)
            if query and query not in rel.lower():
                continue
            filtered.append(r)
        self._filtered_results = filtered

        for idx, r in enumerate(filtered[:_MAX_TABLE_ROWS]):
            st = classify_batch_item(r)
            badge = "OK" if st == "ok" else ("EMPTY" if st == "empty" else "FAIL")
            iid = f"row_{idx}"
            self._item_by_iid[iid] = r
            self._tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    badge,
                    self._rel_display(r.path),
                    f"{r.elapsed_ms:.1f}ms",
                    self._preview_text(r, st),
                ),
                tags=(st,),
            )

    def _on_row_select(self, _event: tk.Event) -> None:
        if self._on_inspect_result is None:
            return
        sel = self._tree.selection()
        if not sel:
            return
        item = self._item_by_iid.get(sel[0])
        if item is not None:
            self._on_inspect_result(Path(item.path), item)

    # ------------------------------------------------------------------ Export

    def _show_export_menu(self) -> None:
        try:
            x = self._export_btn.winfo_rootx()
            y = self._export_btn.winfo_rooty() + self._export_btn.winfo_height()
            self._export_menu.tk_popup(x, y)
        finally:
            self._export_menu.grab_release()

    def _export(self, fmt: str, *, filtered: bool) -> None:
        rows = self._filtered_results if filtered else self._results
        if not rows:
            return
        if fmt == "out_dir":
            chosen = filedialog.askdirectory(title="Choose output directory for per-file JSON")
            if not chosen:
                return
            dest = Path(chosen)
        else:
            ext = ".ndjson" if fmt == "ndjson" else ".json"
            chosen = filedialog.asksaveasfilename(
                title=f"Export batch results ({fmt})",
                defaultextension=ext,
                filetypes=[("NDJSON / JSON", "*.ndjson *.json"), ("All files", "*.*")],
            )
            if not chosen:
                return
            dest = Path(chosen)

        _, cfg = self._get_dsl_and_config()
        try:
            written = export_batch_results(
                rows,
                fmt,
                dest,
                compact=cfg.compact,
                indent=cfg.json_indent,
            )
            self._status_lbl.configure(
                text=f"Exported {written} rows → {dest.name}",
                text_color=OK_COLOR,
            )
        except Exception as exc:
            messagebox.showerror("Export Failed", str(exc))
