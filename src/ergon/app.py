"""Ergon IDE — Real-world desktop workbench for xsel2 (scraperpy)."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import ctk_boost
import customtkinter as ctk

from ergon.cli_sync import extract_scrapers
from ergon.codegen import dsl_to_python_snippet
from ergon.editor import PALETTES, pick_mono_font
from ergon.engine import (
    BatchItemResult,
    EngineResult,
    RunConfig,
    discover_folder_files,
    format_json,
    get_feature_flags,
    run_pipeline,
)
from ergon.html_tools import format_html_pretty, html_stats, minify_html, open_html_in_browser
from ergon.state import AppState, load_state, save_state
from ergon.ui.command_palette import CommandPalette, PaletteCommand
from ergon.ui.panels import (
    BatchPanel,
    EidosPanel,
    MetricsPanel,
    OutputPanel,
    ProblemsPanel,
    QueryPanel,
    QuickJsPanel,
    TracePanel,
    WarcPanel,
)
from ergon.ui.sidebar import FileExplorer
from ergon.ui.tab_bar import EditorGroup, EditorTab
from ergon.ui.theme import (
    ACCENT,
    ACCENT_HOVER,
    ACTIVE_TAB_BG,
    ACTIVE_TAB_FG,
    BADGE_BG,
    BADGE_FG,
    BORDER_COLOR,
    BTN_BG,
    BTN_HOVER,
    BTN_TEXT,
    BUSY_COLOR,
    ERR_COLOR,
    HEADER_BG,
    MUTED_COLOR,
    OK_COLOR,
    PANEL_BG,
    SURFACE_BG,
)
from ergon.ui.welcome import WelcomeView

_PRIMARY_BOTTOM_TABS: tuple[tuple[str, str], ...] = (
    ("batch", "Batch"),
    ("problems", "Problems"),
    ("metrics", "Metrics"),
)
_SECONDARY_BOTTOM_TABS: tuple[tuple[str, str], ...] = (
    ("quickjs", "QuickJS"),
    ("trace", "Step Trace"),
    ("query", "Query"),
    ("warc", "WARC"),
    ("eidos", "Eidos"),
)
_ALL_PANEL_LABELS: dict[str, str] = {
    "output": "Output",
    **dict(_PRIMARY_BOTTOM_TABS),
    **dict(_SECONDARY_BOTTOM_TABS),
}


class ErgonApp(ctk.CTk):
    """IDE-style desktop workbench for xsel2 pipelines powered by scraperpy."""

    def __init__(
        self,
        *,
        initial_path: Path | None = None,
        boost_report: ctk_boost.CompatibilityReport | None = None,
    ) -> None:
        super().__init__()

        self._boost_report = boost_report
        self._features = get_feature_flags()
        self._state: AppState = load_state()
        self._config = self._state.run_config
        self._theme = self._state.theme
        self._font = pick_mono_font()

        ctk.set_appearance_mode(self._theme)
        ctk.set_default_color_theme("blue")

        self._run_seq = 0
        self._live_run_after: str | None = None
        self._stats_after: str | None = None
        self._layout_mode: str = self._state.layout_mode
        self._auto_run_mode: str = self._state.auto_run_mode
        self._open_secondary: list[str] = [
            tid for tid in self._state.open_secondary_panels
            if tid in dict(_SECONDARY_BOTTOM_TABS)
        ]
        self._active_bottom_tab: str = (
            self._state.bottom_tab
            if self._state.bottom_tab in _ALL_PANEL_LABELS
            else ("output" if self._layout_mode == "bottom_output" else "batch")
        )
        self._sidebar_visible = self._state.sidebar_visible
        self._bottom_visible = self._state.bottom_visible
        self._last_result: EngineResult | None = None
        self._active_editor_pane = "dsl"
        self._html_minified = False
        self._sample_files: list[Path] = []
        self._sample_index = -1
        self._welcome_visible = False

        self.title("Ergon — xsel2 Workbench")
        self.geometry(self._state.window_geometry or "1520x920")
        self.minsize(1060, 640)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_menu()
        self._build_toolbar()
        self._build_workspace()
        self._build_status_bar()
        self._bind_shortcuts()

        self._restore_session(initial_path=initial_path)
        self._apply_layout_mode(self._layout_mode, initial=True)
        self._rebuild_bottom_tab_bar()
        self._select_bottom_tab(self._active_bottom_tab)
        if not self._sidebar_visible:
            self._outer_paned.forget(self._sidebar)
        if not self._bottom_visible:
            self._v_paned.forget(self._bottom_panel)

    # ------------------------------------------------------------------ Menus & Toolbar

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="New DSL Tab", accelerator="Ctrl+N", command=self._new_dsl_tab)
        file_menu.add_command(label="New Source Tab", command=self._new_source_tab)
        file_menu.add_separator()
        file_menu.add_command(label="Open File...", accelerator="Ctrl+O", command=self._open_file_dialog)
        file_menu.add_command(label="Open Workspace Folder...", accelerator="Ctrl+Shift+O", command=self._sidebar_open_folder)
        file_menu.add_separator()
        file_menu.add_command(label="Save Active", accelerator="Ctrl+S", command=lambda: self._active_group().save_active())
        file_menu.add_command(label="Save Active As...", accelerator="Ctrl+Shift+S", command=lambda: self._active_group().save_active(save_as=True))
        file_menu.add_command(label="Save All", command=self._save_all)
        file_menu.add_separator()
        file_menu.add_command(label="Close Active Tab", accelerator="Ctrl+W", command=lambda: self._active_group().close_tab())
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Find...", accelerator="Ctrl+F", command=lambda: self._active_group().editor.open_find(replace=False))
        edit_menu.add_command(label="Replace...", accelerator="Ctrl+H", command=lambda: self._active_group().editor.open_find(replace=True))
        edit_menu.add_command(label="DSL Autocomplete", accelerator="Ctrl+Space", command=lambda: self._dsl_group.editor._trigger_autocomplete())
        edit_menu.add_command(label="Toggle Comment", accelerator="Ctrl+/", command=lambda: self._active_group().editor._toggle_comment())
        edit_menu.add_separator()
        edit_menu.add_command(label="Format HTML (Pretty)", command=lambda: self._format_source_html(minify=False))
        edit_menu.add_command(label="Minify HTML", command=lambda: self._format_source_html(minify=True))
        edit_menu.add_command(label="Open Source in Browser", command=self._open_source_in_browser)
        menubar.add_cascade(label="Edit", menu=edit_menu)

        run_menu = tk.Menu(menubar, tearoff=0)
        run_menu.add_command(label="Run Pipeline", accelerator="Ctrl+Enter", command=self._on_run)
        run_menu.add_command(label="Run Batch on Workspace", command=self._open_and_run_batch)
        run_menu.add_separator()
        run_menu.add_command(label="Previous Sample", accelerator="Alt+Left", command=lambda: self._step_sample(-1))
        run_menu.add_command(label="Next Sample", accelerator="Alt+Right", command=lambda: self._step_sample(1))
        run_menu.add_separator()
        run_menu.add_command(label="Copy as Python (scraperpy)", command=self._copy_as_python)
        menubar.add_cascade(label="Run", menu=run_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_command(label="Toggle Explorer", accelerator="Ctrl+B", command=self._toggle_sidebar)
        view_menu.add_command(label="Toggle Bottom Panel", accelerator="Ctrl+J", command=self._toggle_bottom)
        view_menu.add_command(label="Toggle Layout (3-Col / Bottom Output)", command=self._toggle_layout_mode)
        view_menu.add_command(label="Command Palette...", accelerator="Ctrl+Shift+P", command=self._open_command_palette)
        view_menu.add_separator()
        for tab_id, label in _PRIMARY_BOTTOM_TABS:
            view_menu.add_command(label=f"Panel: {label}", command=lambda t=tab_id: self._show_bottom_tab(t))
        view_menu.add_separator()
        for tab_id, label in _SECONDARY_BOTTOM_TABS:
            view_menu.add_command(label=f"Tool: {label}", command=lambda t=tab_id: self._open_secondary_panel(t))
        view_menu.add_separator()
        view_menu.add_command(label="Toggle Dark / Light Theme", command=self._toggle_theme)
        menubar.add_cascade(label="View", menu=view_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="About Ergon & xsel2", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.configure(menu=menubar)

    def _build_toolbar(self) -> None:
        bar = ctk.CTkFrame(self, corner_radius=0, height=42, fg_color=PANEL_BG)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_columnconfigure(2, weight=1)

        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.grid(row=0, column=0, padx=(10, 6), pady=7, sticky="w")

        ctk.CTkButton(
            left, text="▤", width=28, height=26, corner_radius=5,
            fg_color=BTN_BG, hover_color=BTN_HOVER, text_color=BTN_TEXT,
            command=self._toggle_sidebar,
        ).pack(side="left", padx=(0, 3))
        ctk.CTkButton(
            left, text="⬓", width=28, height=26, corner_radius=5,
            fg_color=BTN_BG, hover_color=BTN_HOVER, text_color=BTN_TEXT,
            command=self._toggle_bottom,
        ).pack(side="left", padx=(0, 3))
        self._layout_btn = ctk.CTkButton(
            left,
            text="◫ 3-Col" if self._layout_mode == "three_col" else "⬓ 2-Col",
            width=64,
            height=26,
            corner_radius=5,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=10, weight="bold"),
            command=self._toggle_layout_mode,
        )
        self._layout_btn.pack(side="left", padx=(0, 8))

        self._mode_var = tk.StringVar(value=self._config.mode)
        self._mode_menu = ctk.CTkOptionMenu(
            left,
            variable=self._mode_var,
            values=["dsl", "css", "xpath"],
            width=72,
            height=26,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._on_mode_changed,
        )
        self._mode_menu.pack(side="left", padx=(0, 6))

        # Dynamic scraper / selector control
        self._scraper_frame = ctk.CTkFrame(bar, fg_color="transparent")
        self._scraper_frame.grid(row=0, column=1, padx=4, pady=7, sticky="w")

        ctk.CTkLabel(
            self._scraper_frame, text="-n",
            font=ctk.CTkFont(family=self._font[0], size=11, weight="bold"),
            text_color=MUTED_COLOR,
        ).pack(side="left", padx=(0, 4))
        self._scraper_var = tk.StringVar(value=self._config.scraper_name or "(all)")
        self._scraper_menu = ctk.CTkOptionMenu(
            self._scraper_frame,
            variable=self._scraper_var,
            values=["(all)"],
            width=145,
            height=26,
            font=ctk.CTkFont(family=self._font[0], size=11),
            command=self._on_scraper_selected,
        )
        self._scraper_menu.pack(side="left")

        self._selector_var = tk.StringVar(value=self._config.selector)
        self._selector_entry = ctk.CTkEntry(
            bar,
            textvariable=self._selector_var,
            placeholder_text="Enter CSS or XPath selector…",
            height=26,
            width=320,
            font=ctk.CTkFont(family=self._font[0], size=11),
        )
        self._selector_entry.bind("<Return>", lambda _e: self._on_run())
        self._selector_var.trace_add("write", lambda *_: self._maybe_schedule_live_run())

        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.grid(row=0, column=3, padx=(6, 10), pady=7, sticky="e")

        self._status_lbl = ctk.CTkLabel(
            right, text="Ready", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR
        )
        self._status_lbl.pack(side="left", padx=(0, 10))

        self._autorun_var = tk.StringVar(value=self._autorun_label(self._auto_run_mode))
        self._autorun_menu = ctk.CTkOptionMenu(
            right,
            variable=self._autorun_var,
            values=["Manual", "On Save", "Live"],
            width=86,
            height=26,
            font=ctk.CTkFont(size=11),
            command=self._on_autorun_changed,
        )
        self._autorun_menu.pack(side="left", padx=(0, 6))

        self._theme_btn = ctk.CTkButton(
            right,
            text="Light" if self._theme == "dark" else "Dark",
            width=50,
            height=26,
            corner_radius=6,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11),
            command=self._toggle_theme,
        )
        self._theme_btn.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            right,
            text="Batch",
            width=60,
            height=26,
            corner_radius=6,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self._show_bottom_tab("batch"),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            right,
            text="▶ Run",
            width=82,
            height=28,
            corner_radius=7,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._on_run,
        ).pack(side="left")

        ctk.CTkFrame(bar, height=1, fg_color=BORDER_COLOR).grid(row=1, column=0, columnspan=4, sticky="ew")
        self._sync_mode_ui()

    def _build_workspace(self) -> None:
        pal = PALETTES[self._theme]
        self._outer_paned = tk.PanedWindow(
            self, orient="horizontal", sashwidth=5, sashrelief="flat", bg=pal["border"], bd=0, opaqueresize=True
        )
        self._outer_paned.grid(row=1, column=0, sticky="nsew")

        # Left sidebar
        self._sidebar = FileExplorer(
            self._outer_paned,
            theme=self._theme,
            on_open_file=self._open_path_from_explorer,
            on_workspace_changed=self._on_workspace_changed,
            on_batch_folder=self._batch_run_folder_from_explorer,
        )

        # Right area: vertical split between Editors/Welcome and Bottom Panel
        self._v_paned = tk.PanedWindow(
            self._outer_paned, orient="vertical", sashwidth=5, sashrelief="flat", bg=pal["border"], bd=0, opaqueresize=True
        )

        # Container holding either the WelcomeView or the 3-column/2-column editor PanedWindow
        self._top_host = ctk.CTkFrame(self._v_paned, corner_radius=0, fg_color=SURFACE_BG)
        self._top_host.grid_rowconfigure(0, weight=1)
        self._top_host.grid_columnconfigure(0, weight=1)

        self._welcome = WelcomeView(
            self._top_host,
            on_open_folder=self._sidebar_open_folder,
            on_open_file=self._open_file_dialog,
            on_new_blank=self._start_blank_workspace,
            on_select_workspace=self._open_workspace_path,
            on_select_file=lambda p: self._open_path_from_explorer(p, None),
        )

        self._editor_paned = tk.PanedWindow(
            self._top_host, orient="horizontal", sashwidth=5, sashrelief="flat", bg=pal["border"], bd=0, opaqueresize=True
        )
        self._editor_paned.grid(row=0, column=0, sticky="nsew")

        self._source_group = EditorGroup(
            self._editor_paned,
            group_label="SOURCE",
            default_lang="html",
            theme=self._theme,
            on_run=self._on_run,
            on_change=self._on_source_changed,
            on_cursor_move=lambda ln, col: self._update_cursor_label("source", ln, col),
            on_tab_change=lambda tab: self._on_tab_changed("source", tab),
            on_file_saved=self._on_file_saved,
            on_highlight_state_change=self._on_source_highlight_state,
        )
        self._build_source_sub_bar()

        self._dsl_group = EditorGroup(
            self._editor_paned,
            group_label="DSL",
            default_lang="dsl",
            theme=self._theme,
            on_run=self._on_run,
            on_change=self._on_dsl_changed,
            on_cursor_move=lambda ln, col: self._update_cursor_label("dsl", ln, col),
            on_tab_change=lambda tab: self._on_tab_changed("dsl", tab),
            on_file_saved=self._on_file_saved,
        )

        self._right_output = OutputPanel(
            self._editor_paned,
            theme=self._theme,
            on_run=self._on_run,
            on_toggle_compact=self._on_output_compact_toggled,
        )
        self._right_output.set_compact(self._config.compact)

        self._source_group.editor.text.bind("<FocusIn>", lambda _e: self._set_active_pane("source"), add=True)
        self._dsl_group.editor.text.bind("<FocusIn>", lambda _e: self._set_active_pane("dsl"), add=True)

        self._editor_paned.add(self._source_group, minsize=240, width=420)
        self._editor_paned.add(self._dsl_group, minsize=240, width=420)
        self._editor_paned.add(self._right_output, minsize=220, width=self._state.output_width)

        # Bottom workbench panel
        self._bottom_panel = ctk.CTkFrame(self._v_paned, corner_radius=0, fg_color=SURFACE_BG)
        self._bottom_panel.grid_rowconfigure(1, weight=1)
        self._bottom_panel.grid_columnconfigure(0, weight=1)

        self._bottom_tab_bar = ctk.CTkFrame(self._bottom_panel, corner_radius=0, height=32, fg_color=HEADER_BG)
        self._bottom_tab_bar.grid(row=0, column=0, sticky="ew")
        self._bottom_tab_bar.grid_propagate(False)

        self._bottom_tab_strip = ctk.CTkFrame(self._bottom_tab_bar, fg_color="transparent")
        self._bottom_tab_strip.pack(side="left", fill="y", padx=4)

        self._more_tools_btn = ctk.CTkButton(
            self._bottom_tab_bar,
            text="More Tools ▾",
            height=22,
            width=92,
            corner_radius=5,
            fg_color=BTN_BG,
            hover_color=BTN_HOVER,
            text_color=BTN_TEXT,
            font=ctk.CTkFont(size=10, weight="bold"),
            command=self._show_more_tools_menu,
        )
        self._more_tools_btn.pack(side="left", padx=(6, 0), pady=5)

        ctk.CTkButton(
            self._bottom_tab_bar, text="✕", width=24, height=22, fg_color="transparent",
            hover_color=BTN_HOVER, text_color=MUTED_COLOR, command=self._toggle_bottom,
        ).pack(side="right", padx=6)

        self._more_tools_menu = tk.Menu(self, tearoff=0)
        for tid, label in _SECONDARY_BOTTOM_TABS:
            self._more_tools_menu.add_command(
                label=label,
                command=lambda t=tid: self._open_secondary_panel(t),
            )

        # Bottom panels
        self._bottom_output = OutputPanel(
            self._bottom_panel,
            theme=self._theme,
            on_run=self._on_run,
            on_toggle_compact=self._on_output_compact_toggled,
        )
        self._bottom_output.set_compact(self._config.compact)

        self._batch_panel = BatchPanel(
            self._bottom_panel,
            theme=self._theme,
            get_dsl_and_config=self._snapshot_dsl_and_config,
            on_inspect_result=self._on_inspect_batch_result,
            initial_glob=self._state.batch_glob,
            initial_recursive=self._state.batch_recursive,
            initial_exclude=self._state.batch_exclude,
            on_settings_changed=self._on_batch_settings_changed,
        )
        self._problems_panel = ProblemsPanel(self._bottom_panel)
        self._metrics_panel = MetricsPanel(self._bottom_panel)
        self._quickjs_panel = QuickJsPanel(
            self._bottom_panel,
            config=self._config,
            theme=self._theme,
            on_config_changed=self._on_quickjs_config_changed,
        )
        self._trace_panel = TracePanel(
            self._bottom_panel,
            theme=self._theme,
            get_dsl_and_html=lambda: (
                self._dsl_group.get_text(),
                self._source_group.get_text(),
                self._config.scraper_name,
            ),
        )
        self._query_panel = QueryPanel(
            self._bottom_panel,
            theme=self._theme,
            get_output_json=lambda: self._active_output_panel().get_text(),
            get_source_text=self._source_group.get_text,
        )
        self._warc_panel = WarcPanel(
            self._bottom_panel,
            theme=self._theme,
            get_dsl_and_config=self._snapshot_dsl_and_config,
            on_load_html=self._load_warc_html,
        )
        self._eidos_panel = EidosPanel(
            self._bottom_panel,
            theme=self._theme,
            initial_context_json=self._state.eidos_context_json,
            get_html=self._source_group.get_text,
            on_context_changed=lambda txt: setattr(self._state, "eidos_context_json", txt),
        )

        self._panels_by_id: dict[str, tk.Widget] = {
            "output": self._bottom_output,
            "batch": self._batch_panel,
            "problems": self._problems_panel,
            "metrics": self._metrics_panel,
            "quickjs": self._quickjs_panel,
            "trace": self._trace_panel,
            "query": self._query_panel,
            "warc": self._warc_panel,
            "eidos": self._eidos_panel,
        }
        self._bottom_tab_btns: dict[str, ctk.CTkButton] = {}

        self._v_paned.add(self._top_host, minsize=240, height=560)
        self._v_paned.add(self._bottom_panel, minsize=170, height=self._state.bottom_height)

        self._outer_paned.add(self._sidebar, minsize=160, width=self._state.sidebar_width)
        self._outer_paned.add(self._v_paned, minsize=600)

    def _build_source_sub_bar(self) -> None:
        sb = self._source_group.sub_bar
        sb.grid()

        left = ctk.CTkFrame(sb, fg_color="transparent")
        left.pack(side="left", padx=6, pady=3)

        self._prev_sample_btn = ctk.CTkButton(
            left, text="◀", width=22, height=20, corner_radius=4,
            fg_color=BTN_BG, hover_color=BTN_HOVER, text_color=BTN_TEXT,
            font=ctk.CTkFont(size=9), command=lambda: self._step_sample(-1),
            state="disabled",
        )
        self._prev_sample_btn.pack(side="left", padx=(0, 2))

        self._sample_lbl = ctk.CTkLabel(
            left, text="0 / 0", width=48,
            font=ctk.CTkFont(family=self._font[0], size=9), text_color=MUTED_COLOR,
        )
        self._sample_lbl.pack(side="left", padx=2)

        self._next_sample_btn = ctk.CTkButton(
            left, text="▶", width=22, height=20, corner_radius=4,
            fg_color=BTN_BG, hover_color=BTN_HOVER, text_color=BTN_TEXT,
            font=ctk.CTkFont(size=9), command=lambda: self._step_sample(1),
            state="disabled",
        )
        self._next_sample_btn.pack(side="left", padx=(2, 8))

        self._format_btn = ctk.CTkButton(
            left, text="Pretty", width=48, height=20, corner_radius=4,
            fg_color=BTN_BG, hover_color=BTN_HOVER, text_color=BTN_TEXT,
            font=ctk.CTkFont(size=10), command=self._toggle_format_source_html,
        )
        self._format_btn.pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            left, text="Browser", width=56, height=20, corner_radius=4,
            fg_color=BTN_BG, hover_color=BTN_HOVER, text_color=BTN_TEXT,
            font=ctk.CTkFont(size=10), command=self._open_source_in_browser,
        ).pack(side="left", padx=(0, 6))

        right = ctk.CTkFrame(sb, fg_color="transparent")
        right.pack(side="right", padx=6, pady=3)

        self._hl_badge_btn = ctk.CTkButton(
            right,
            text="",
            height=20,
            corner_radius=4,
            fg_color=BADGE_BG,
            hover_color=BTN_HOVER,
            text_color=BADGE_FG,
            font=ctk.CTkFont(size=9, weight="bold"),
            command=self._force_enable_source_highlight,
        )

        self._dom_stats_lbl = ctk.CTkLabel(
            right,
            text="",
            font=ctk.CTkFont(family=self._font[0], size=9),
            text_color=MUTED_COLOR,
        )
        self._dom_stats_lbl.pack(side="right", padx=(6, 0))

    def _build_status_bar(self) -> None:
        sb = ctk.CTkFrame(self, corner_radius=0, height=24, fg_color=PANEL_BG)
        sb.grid(row=2, column=0, sticky="ew")
        sb.grid_propagate(False)

        self._cursor_lbl = ctk.CTkLabel(
            sb, text="Ln 1, Col 1", font=ctk.CTkFont(family=self._font[0], size=10), text_color=MUTED_COLOR
        )
        self._cursor_lbl.pack(side="left", padx=12)

        self._file_lbl = ctk.CTkLabel(
            sb, text="", font=ctk.CTkFont(size=10), text_color=MUTED_COLOR
        )
        self._file_lbl.pack(side="left", padx=10)

        boost_text = (
            f"ctk_boost ({len(self._boost_report.patched_hooks)} hooks)"
            if self._boost_report and ctk_boost.is_patched()
            else "ctk_boost off"
        )
        ctk.CTkLabel(
            sb, text=boost_text, font=ctk.CTkFont(size=10),
            text_color=OK_COLOR if self._boost_report and ctk_boost.is_patched() else MUTED_COLOR,
        ).pack(side="right", padx=12)

        ctk.CTkLabel(
            sb, text=self._features.summary, font=ctk.CTkFont(size=10), text_color=MUTED_COLOR
        ).pack(side="right", padx=10)

    def _bind_shortcuts(self) -> None:
        self.bind_all("<Control-Return>", lambda _e: self._on_run())
        self.bind_all("<Control-KP_Enter>", lambda _e: self._on_run())
        self.bind_all("<Control-n>", lambda _e: self._new_dsl_tab())
        self.bind_all("<Control-o>", lambda _e: self._open_file_dialog())
        self.bind_all("<Control-Shift-O>", lambda _e: self._sidebar_open_folder())
        self.bind_all("<Control-s>", lambda _e: self._active_group().save_active())
        self.bind_all("<Control-Shift-S>", lambda _e: self._active_group().save_active(save_as=True))
        self.bind_all("<Control-w>", lambda _e: self._active_group().close_tab())
        self.bind_all("<Control-b>", lambda _e: self._toggle_sidebar())
        self.bind_all("<Control-j>", lambda _e: self._toggle_bottom())
        self.bind_all("<Control-Shift-P>", lambda _e: self._open_command_palette())
        self.bind_all("<Control-Shift-p>", lambda _e: self._open_command_palette())
        self.bind_all("<Alt-Left>", lambda _e: self._step_sample(-1))
        self.bind_all("<Alt-Right>", lambda _e: self._step_sample(1))

    # ------------------------------------------------------------------ Session & Welcome View

    def _show_welcome(self) -> None:
        self._welcome_visible = True
        self._editor_paned.grid_remove()
        self._welcome.refresh(self._state.recent_workspaces, self._state.recent_files)
        self._welcome.grid(row=0, column=0, sticky="nsew")

    def _hide_welcome(self) -> None:
        if not self._welcome_visible:
            return
        self._welcome_visible = False
        self._welcome.grid_remove()
        self._editor_paned.grid(row=0, column=0, sticky="nsew")

    def _ensure_blank_tabs(self) -> None:
        if not self._source_group.tabs:
            self._source_group.new_tab(title="untitled.html", content="", lang="html", mark_clean=True)
        if not self._dsl_group.tabs:
            self._dsl_group.new_tab(title="untitled.dsl", content="", lang="dsl", mark_clean=True)

    def _start_blank_workspace(self) -> None:
        self._hide_welcome()
        self._ensure_blank_tabs()

    def _new_dsl_tab(self) -> None:
        self._hide_welcome()
        self._dsl_group.new_tab()

    def _new_source_tab(self) -> None:
        self._hide_welcome()
        self._source_group.new_tab()

    def _restore_session(self, *, initial_path: Path | None) -> None:
        has_ws = False
        if self._state.last_workspace and Path(self._state.last_workspace).is_dir():
            ws = Path(self._state.last_workspace)
            self._sidebar.set_workspace(ws)
            has_ws = True

        for p_str in self._state.open_source_tabs:
            p = Path(p_str)
            if p.is_file():
                self._source_group.open_file(p)
        for p_str in self._state.open_dsl_tabs:
            p = Path(p_str)
            if p.is_file():
                self._dsl_group.open_file(p)

        if initial_path is not None:
            if initial_path.is_dir():
                self._sidebar.set_workspace(initial_path)
                has_ws = True
            elif initial_path.is_file():
                self._open_path_from_explorer(initial_path, None)

        has_tabs = bool(self._source_group.tabs or self._dsl_group.tabs)
        if not has_ws and not has_tabs:
            self._show_welcome()
            return

        self._hide_welcome()
        self._ensure_blank_tabs()
        self._sync_scraper_dropdown(self._dsl_group.get_text())
        self._update_source_dom_stats()
        if self._dsl_group.get_text().strip() and self._source_group.get_text().strip():
            self._on_run()

    def _persist_state(self) -> None:
        self._state.theme = self._theme
        self._state.window_geometry = self.geometry()
        self._state.sidebar_visible = self._sidebar_visible
        self._state.bottom_visible = self._bottom_visible
        self._state.bottom_tab = self._active_bottom_tab
        self._state.layout_mode = self._layout_mode
        self._state.auto_run_mode = self._auto_run_mode
        self._state.open_secondary_panels = list(self._open_secondary)
        glob_pat, recursive, exclude = self._batch_panel.get_scope_settings()
        self._state.batch_glob = glob_pat
        self._state.batch_recursive = recursive
        self._state.batch_exclude = exclude
        self._state.open_source_tabs = [str(t.path) for t in self._source_group.tabs if t.path]
        self._state.open_dsl_tabs = [str(t.path) for t in self._dsl_group.tabs if t.path]
        if self._source_group.active_tab and self._source_group.active_tab.path:
            self._state.active_source_tab = str(self._source_group.active_tab.path)
        if self._dsl_group.active_tab and self._dsl_group.active_tab.path:
            self._state.active_dsl_tab = str(self._dsl_group.active_tab.path)
        self._state.run_config = self._config
        save_state(self._state)

    def _on_close(self) -> None:
        if self._source_group.has_unsaved_changes() or self._dsl_group.has_unsaved_changes():
            if not messagebox.askyesno("Unsaved Changes", "You have unsaved tabs. Exit anyway?"):
                return
        self._persist_state()
        self.destroy()

    # ------------------------------------------------------------------ Layout & Bottom Drawer

    def _active_output_panel(self) -> OutputPanel:
        return self._right_output if self._layout_mode == "three_col" else self._bottom_output

    def _apply_layout_mode(self, mode: str, *, initial: bool = False) -> None:
        self._layout_mode = mode
        if mode == "three_col":
            self._layout_btn.configure(text="◫ 3-Col")
            if self._right_output not in [self.nametowidget(w) for w in self._editor_paned.panes()]:
                self._editor_paned.add(self._right_output, minsize=220, width=self._state.output_width)
            if not initial and self._active_bottom_tab == "output":
                self._active_bottom_tab = "batch"
        else:
            self._layout_btn.configure(text="⬓ 2-Col")
            if self._right_output in [self.nametowidget(w) for w in self._editor_paned.panes()]:
                self._editor_paned.forget(self._right_output)

        # Sync last result to active output panel
        if self._last_result is not None:
            self._right_output.show_result(self._last_result)
            self._bottom_output.show_result(self._last_result)
        self._right_output.set_compact(self._config.compact)
        self._bottom_output.set_compact(self._config.compact)

    def _toggle_layout_mode(self) -> None:
        new_mode = "bottom_output" if self._layout_mode == "three_col" else "three_col"
        self._apply_layout_mode(new_mode)
        if new_mode == "bottom_output":
            self._active_bottom_tab = "output"
        self._rebuild_bottom_tab_bar()
        self._select_bottom_tab(self._active_bottom_tab)
        self._persist_state()

    def _visible_bottom_tabs(self) -> list[tuple[str, str]]:
        tabs: list[tuple[str, str]] = []
        if self._layout_mode == "bottom_output":
            tabs.append(("output", "Output"))
        tabs.extend(_PRIMARY_BOTTOM_TABS)
        sec_map = dict(_SECONDARY_BOTTOM_TABS)
        for tid in self._open_secondary:
            if tid in sec_map:
                tabs.append((tid, sec_map[tid]))
        return tabs

    def _rebuild_bottom_tab_bar(self) -> None:
        for child in self._bottom_tab_strip.winfo_children():
            child.destroy()
        self._bottom_tab_btns.clear()

        sec_ids = set(dict(_SECONDARY_BOTTOM_TABS))
        for tid, label in self._visible_bottom_tabs():
            wrap = ctk.CTkFrame(self._bottom_tab_strip, fg_color="transparent")
            wrap.pack(side="left", padx=(0, 2), pady=4)
            btn = ctk.CTkButton(
                wrap,
                text=label,
                height=24,
                width=max(56, len(label) * 7 + 16),
                corner_radius=5,
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda t=tid: self._select_bottom_tab(t),
            )
            btn.pack(side="left")
            self._bottom_tab_btns[tid] = btn
            if tid in sec_ids:
                ctk.CTkButton(
                    wrap,
                    text="×",
                    width=18,
                    height=22,
                    corner_radius=4,
                    fg_color="transparent",
                    hover_color=BTN_HOVER,
                    text_color=MUTED_COLOR,
                    font=ctk.CTkFont(size=11),
                    command=lambda t=tid: self._close_secondary_panel(t),
                ).pack(side="left", padx=(1, 0))

    def _show_more_tools_menu(self) -> None:
        try:
            x = self._more_tools_btn.winfo_rootx()
            y = self._more_tools_btn.winfo_rooty() + self._more_tools_btn.winfo_height()
            self._more_tools_menu.tk_popup(x, y)
        finally:
            self._more_tools_menu.grab_release()

    def _open_secondary_panel(self, tab_id: str) -> None:
        if tab_id not in self._open_secondary:
            self._open_secondary.append(tab_id)
        self._rebuild_bottom_tab_bar()
        self._show_bottom_tab(tab_id)

    def _close_secondary_panel(self, tab_id: str) -> None:
        if tab_id in self._open_secondary:
            self._open_secondary.remove(tab_id)
        self._rebuild_bottom_tab_bar()
        if self._active_bottom_tab == tab_id:
            fallback = "output" if self._layout_mode == "bottom_output" else "batch"
            self._select_bottom_tab(fallback)

    # ------------------------------------------------------------------ Actions

    def _active_group(self) -> EditorGroup:
        return self._source_group if self._active_editor_pane == "source" else self._dsl_group

    def _set_active_pane(self, pane: str) -> None:
        self._active_editor_pane = pane
        tab = self._active_group().active_tab
        if tab:
            self._file_lbl.configure(text=str(tab.path) if tab.path else tab.title)

    def _on_tab_changed(self, pane: str, tab: EditorTab | None) -> None:
        if pane == "dsl" and tab is not None:
            self._sync_scraper_dropdown(tab.content)
        if pane == "source":
            self._update_source_dom_stats()
            if tab is not None and tab.path is not None:
                self._sync_sample_index_for_path(tab.path)
        if pane == self._active_editor_pane and tab is not None:
            self._file_lbl.configure(text=str(tab.path) if tab.path else tab.title)

    def _update_cursor_label(self, pane: str, ln: int, col: int) -> None:
        self._active_editor_pane = pane
        self._cursor_lbl.configure(text=f"Ln {ln}, Col {col}")

    def _on_file_saved(self, path: Path) -> None:
        self._state.push_recent_file(str(path))
        self._sidebar.refresh()
        self._file_lbl.configure(text=str(path))
        if self._auto_run_mode in ("on_save", "live"):
            self._on_run()

    def _on_workspace_changed(self, path: Path) -> None:
        self._hide_welcome()
        self._ensure_blank_tabs()
        self._state.push_recent_workspace(str(path))
        self._batch_panel.set_workspace_folder(path, is_subfolder_override=False, auto_run=False)
        self._refresh_sample_files(path)
        self._persist_state()

    def _open_workspace_path(self, path: Path) -> None:
        if path.is_dir():
            self._sidebar.set_workspace(path)

    def _sidebar_open_folder(self) -> None:
        if not self._sidebar_visible:
            self._toggle_sidebar()
        self._sidebar.pick_workspace()

    def _open_file_dialog(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Open File",
            filetypes=[
                ("xsel2 & Web", "*.dsl *.html *.htm *.xhtml *.xml *.json *.warc *.gz *.zst *.wacz"),
                ("All files", "*.*"),
            ],
        )
        if chosen:
            self._open_path_from_explorer(Path(chosen), None)

    def _open_path_from_explorer(self, path: Path, target_pane: str | None) -> None:
        self._hide_welcome()
        name_low = path.name.lower()
        if name_low.endswith((".warc", ".warc.gz", ".warc.zst", ".wacz")) and target_pane is None:
            self._open_secondary_panel("warc")
            self._warc_panel.open_archive(str(path))
            return
        if target_pane == "dsl" or (target_pane is None and path.suffix.lower() == ".dsl"):
            self._dsl_group.open_file(path)
            self._set_active_pane("dsl")
        else:
            self._source_group.open_file(path)
            self._set_active_pane("source")
            self._sync_sample_index_for_path(path)
        self._ensure_blank_tabs()
        self._state.push_recent_file(str(path))

    def _save_all(self) -> None:
        self._source_group.save_all()
        self._dsl_group.save_all()

    def _load_warc_html(self, url: str, html: str) -> None:
        self._hide_welcome()
        title = url.rsplit("/", 1)[-1] or "warc-record.html"
        self._source_group.new_tab(title=title[:28], content=html, lang="html", mark_clean=True)

    # ------------------------------------------------------------------ Auto-run & DSL/Source Changes

    @staticmethod
    def _autorun_label(mode: str) -> str:
        return {"manual": "Manual", "on_save": "On Save", "live": "Live"}.get(mode, "On Save")

    def _on_autorun_changed(self, label: str) -> None:
        mapping = {"Manual": "manual", "On Save": "on_save", "Live": "live"}
        self._auto_run_mode = mapping.get(label, "on_save")
        self._persist_state()

    def _on_dsl_changed(self, text: str) -> None:
        self._sync_scraper_dropdown(text)
        self._maybe_schedule_live_run()

    def _on_source_changed(self, _text: str) -> None:
        if self._stats_after is not None:
            self.after_cancel(self._stats_after)
        self._stats_after = self.after(300, self._update_source_dom_stats)
        self._maybe_schedule_live_run()

    def _maybe_schedule_live_run(self) -> None:
        if self._auto_run_mode != "live":
            return
        if self._live_run_after is not None:
            self.after_cancel(self._live_run_after)
        self._live_run_after = self.after(400, self._on_run)

    # ------------------------------------------------------------------ Sample Cycling & HTML Tools

    def _on_batch_settings_changed(self, glob_pat: str, recursive: bool, exclude: str) -> None:
        self._state.batch_glob = glob_pat
        self._state.batch_recursive = recursive
        self._state.batch_exclude = exclude
        if self._sidebar.root_path is not None:
            self._refresh_sample_files(self._sidebar.root_path)

    def _refresh_sample_files(self, folder: Path) -> None:
        glob_pat, recursive, exclude = self._batch_panel.get_scope_settings()
        files = discover_folder_files(folder, patterns=glob_pat, recursive=recursive, exclude=exclude)
        self._sample_files = files
        tab = self._source_group.active_tab
        if tab and tab.path:
            self._sync_sample_index_for_path(tab.path)
        else:
            self._sample_index = -1
        self._update_sample_controls()

    def _sync_sample_index_for_path(self, path: Path) -> None:
        resolved = path.resolve()
        try:
            self._sample_index = self._sample_files.index(resolved)
        except ValueError:
            pass
        self._update_sample_controls()

    def _update_sample_controls(self) -> None:
        total = len(self._sample_files)
        enabled = total > 0
        self._prev_sample_btn.configure(state="normal" if enabled else "disabled")
        self._next_sample_btn.configure(state="normal" if enabled else "disabled")
        if total == 0:
            self._sample_lbl.configure(text="0 / 0")
        elif self._sample_index < 0:
            self._sample_lbl.configure(text=f"— / {total}")
        else:
            self._sample_lbl.configure(text=f"{self._sample_index + 1} / {total}")

    def _step_sample(self, delta: int) -> None:
        if not self._sample_files:
            return
        self._hide_welcome()
        if self._sample_index < 0:
            self._sample_index = 0 if delta > 0 else len(self._sample_files) - 1
        else:
            self._sample_index = (self._sample_index + delta) % len(self._sample_files)
        target = self._sample_files[self._sample_index]
        self._source_group.open_sample_file(target)
        self._update_sample_controls()
        self._on_run()

    def _update_source_dom_stats(self) -> None:
        self._stats_after = None
        text = self._source_group.get_text()
        if not text:
            self._dom_stats_lbl.configure(text="0 B")
            return
        st = html_stats(text)
        self._dom_stats_lbl.configure(
            text=f"{st['size_label']} · {st['tags']} tags · {st['scripts']} scripts"
        )

    def _on_source_highlight_state(self, skipped: bool, reason: str) -> None:
        if skipped:
            self._hl_badge_btn.configure(text=f"{reason} · HL off (Enable)")
            self._hl_badge_btn.pack(side="right", padx=(6, 0))
        elif self._source_group.editor.highlight_forced:
            self._hl_badge_btn.configure(text="HL forced")
            self._hl_badge_btn.pack(side="right", padx=(6, 0))
        else:
            self._hl_badge_btn.pack_forget()

    def _force_enable_source_highlight(self) -> None:
        if self._source_group.editor.highlight_forced:
            self._source_group.editor.set_force_highlight(False)
        else:
            self._source_group.editor.set_force_highlight(True)

    def _toggle_format_source_html(self) -> None:
        if self._html_minified:
            self._format_source_html(minify=False)
        else:
            self._format_source_html(minify=True)

    def _format_source_html(self, *, minify: bool) -> None:
        text = self._source_group.get_text()
        if not text.strip():
            return
        try:
            updated = minify_html(text) if minify else format_html_pretty(text)
        except Exception as exc:
            messagebox.showerror("Format Failed", str(exc))
            return
        self._html_minified = minify
        self._format_btn.configure(text="Pretty" if minify else "Minify")
        self._source_group.set_active_text(updated, notify=False, mark_clean=False)
        self._update_source_dom_stats()

    def _open_source_in_browser(self) -> None:
        tab = self._source_group.active_tab
        text = self._source_group.get_text()
        if not text.strip() and (tab is None or tab.path is None):
            return
        path = tab.path if (tab and tab.path and not tab.dirty) else None
        open_html_in_browser(text, path)

    # ------------------------------------------------------------------ Batch Integration

    def _batch_run_folder_from_explorer(self, folder: Path) -> None:
        self._hide_welcome()
        self._ensure_blank_tabs()
        self._show_bottom_tab("batch")
        self._batch_panel.set_workspace_folder(
            folder,
            is_subfolder_override=(self._sidebar.root_path is not None and folder.resolve() != self._sidebar.root_path.resolve()),
            auto_run=True,
        )

    def _open_and_run_batch(self) -> None:
        self._show_bottom_tab("batch")
        self._batch_panel.run_now()

    def _on_inspect_batch_result(self, path: Path, item: BatchItemResult) -> None:
        self._hide_welcome()
        if path.is_file():
            self._source_group.open_sample_file(path)
            self._sync_sample_index_for_path(path)
        synthetic = EngineResult(
            ok=item.ok,
            output_data=item.data,
            output_text=format_json(item.data, compact=self._config.compact) if item.ok else item.error,
            elapsed_ms=item.elapsed_ms,
            metrics={},
            errors=[] if item.ok else [item.error],
            js_debug_report=None,
            js_needed_mocks=[],
            js_shim_state=None,
            scraper_names=[],
            error_message=item.error,
            summary_label=f"batch: {path.name}",
        )
        self._last_result = synthetic
        self._active_output_panel().show_result(synthetic)

    # ------------------------------------------------------------------ Mode / Config / Panels

    def _on_mode_changed(self, mode: str) -> None:
        self._config.mode = mode
        self._sync_mode_ui()
        self._on_run()

    def _sync_mode_ui(self) -> None:
        if self._config.mode == "dsl":
            self._selector_entry.grid_forget()
            self._scraper_frame.grid(row=0, column=1, padx=4, pady=7, sticky="w")
        else:
            self._scraper_frame.grid_forget()
            self._selector_entry.grid(row=0, column=1, padx=4, pady=7, sticky="w")

    def _on_output_compact_toggled(self, compact: bool) -> None:
        self._config.compact = compact
        self._right_output.set_compact(compact)
        self._bottom_output.set_compact(compact)

    def _on_quickjs_config_changed(self) -> None:
        self._persist_state()

    def _on_scraper_selected(self, value: str) -> None:
        self._config.scraper_name = None if value == "(all)" else value
        self._on_run()

    def _sync_scraper_dropdown(self, dsl_text: str | None = None) -> None:
        if dsl_text is None:
            dsl_text = self._dsl_group.get_text()
        scrapers = extract_scrapers(dsl_text)
        options = ["(all)", *scrapers] if len(scrapers) > 1 else (scrapers or ["(all)"])
        self._scraper_menu.configure(values=options)
        if self._config.scraper_name in options:
            self._scraper_var.set(self._config.scraper_name)  # type: ignore[arg-type]
        elif scrapers:
            self._config.scraper_name = scrapers[0] if len(scrapers) == 1 else self._config.scraper_name
            self._scraper_var.set(self._config.scraper_name or "(all)")
        else:
            self._scraper_var.set("(all)")

    def _snapshot_dsl_and_config(self) -> tuple[str, RunConfig]:
        self._config.selector = self._selector_var.get()
        return self._dsl_group.get_text(), self._config

    def _toggle_sidebar(self) -> None:
        if self._sidebar_visible:
            self._outer_paned.forget(self._sidebar)
            self._sidebar_visible = False
        else:
            self._outer_paned.add(self._sidebar, before=self._v_paned, minsize=160, width=self._state.sidebar_width)
            self._sidebar_visible = True

    def _toggle_bottom(self) -> None:
        if self._bottom_visible:
            self._v_paned.forget(self._bottom_panel)
            self._bottom_visible = False
        else:
            self._v_paned.add(self._bottom_panel, minsize=170, height=self._state.bottom_height)
            self._bottom_visible = True

    def _show_bottom_tab(self, tab_id: str) -> None:
        if tab_id in dict(_SECONDARY_BOTTOM_TABS) and tab_id not in self._open_secondary:
            self._open_secondary.append(tab_id)
            self._rebuild_bottom_tab_bar()
        if not self._bottom_visible:
            self._toggle_bottom()
        self._select_bottom_tab(tab_id)

    def _select_bottom_tab(self, tab_id: str) -> None:
        if tab_id == "output" and self._layout_mode != "bottom_output":
            tab_id = "batch"
        self._active_bottom_tab = tab_id
        for tid, widget in self._panels_by_id.items():
            if tid == tab_id:
                widget.grid(row=1, column=0, sticky="nsew")
            else:
                widget.grid_remove()
        for tid, btn in self._bottom_tab_btns.items():
            active = tid == tab_id
            btn.configure(
                fg_color=ACTIVE_TAB_BG if active else "transparent",
                hover_color=ACTIVE_TAB_BG if active else BTN_HOVER,
                text_color=ACTIVE_TAB_FG if active else MUTED_COLOR,
            )

    def _toggle_theme(self) -> None:
        self._theme = "light" if self._theme == "dark" else "dark"
        ctk.set_appearance_mode(self._theme)
        self._theme_btn.configure(text="Light" if self._theme == "dark" else "Dark")
        border = PALETTES[self._theme]["border"]
        for pw in (self._outer_paned, self._v_paned, self._editor_paned):
            pw.configure(bg=border)
        self._sidebar.set_theme(self._theme)
        self._source_group.set_theme(self._theme)
        self._dsl_group.set_theme(self._theme)
        self._right_output.set_theme(self._theme)
        self._bottom_output.set_theme(self._theme)
        self._quickjs_panel.set_theme(self._theme)
        self._trace_panel.set_theme(self._theme)
        self._query_panel.set_theme(self._theme)
        self._batch_panel.set_theme(self._theme)
        self._warc_panel.set_theme(self._theme)
        self._eidos_panel.set_theme(self._theme)
        self._select_bottom_tab(self._active_bottom_tab)

    def _copy_as_python(self) -> None:
        html_tab = self._source_group.active_tab
        html_path = str(html_tab.path) if html_tab and html_tab.path else None
        self._config.selector = self._selector_var.get()
        snippet = dsl_to_python_snippet(self._dsl_group.get_text(), self._config, html_path=html_path)
        self.clipboard_clear()
        self.clipboard_append(snippet)
        self._status_lbl.configure(text="Copied Python snippet", text_color=OK_COLOR)

    def _open_command_palette(self) -> None:
        commands: list[PaletteCommand] = [
            PaletteCommand("Run Pipeline", "Run", self._on_run, "Ctrl+Enter"),
            PaletteCommand("Run Batch on Workspace", "Run", self._open_and_run_batch),
            PaletteCommand("Previous Sample HTML", "Run", lambda: self._step_sample(-1), "Alt+Left"),
            PaletteCommand("Next Sample HTML", "Run", lambda: self._step_sample(1), "Alt+Right"),
            PaletteCommand("Copy as Python (scraperpy)", "Run", self._copy_as_python),
            PaletteCommand("New DSL Tab", "File", self._new_dsl_tab, "Ctrl+N"),
            PaletteCommand("New Source Tab", "File", self._new_source_tab),
            PaletteCommand("Open File...", "File", self._open_file_dialog, "Ctrl+O"),
            PaletteCommand("Open Workspace Folder...", "File", self._sidebar_open_folder, "Ctrl+Shift+O"),
            PaletteCommand("Save Active", "File", lambda: self._active_group().save_active(), "Ctrl+S"),
            PaletteCommand("Save All", "File", self._save_all),
            PaletteCommand("Close Active Tab", "File", lambda: self._active_group().close_tab(), "Ctrl+W"),
            PaletteCommand("Format HTML (Pretty)", "Edit", lambda: self._format_source_html(minify=False)),
            PaletteCommand("Minify HTML", "Edit", lambda: self._format_source_html(minify=True)),
            PaletteCommand("Open Source in Browser", "Edit", self._open_source_in_browser),
            PaletteCommand("Find in Active Buffer", "Edit", lambda: self._active_group().editor.open_find(replace=False), "Ctrl+F"),
            PaletteCommand("Replace in Active Buffer", "Edit", lambda: self._active_group().editor.open_find(replace=True), "Ctrl+H"),
            PaletteCommand("Toggle Explorer Sidebar", "View", self._toggle_sidebar, "Ctrl+B"),
            PaletteCommand("Toggle Bottom Panel", "View", self._toggle_bottom, "Ctrl+J"),
            PaletteCommand("Toggle Layout (3-Col / Bottom Output)", "View", self._toggle_layout_mode),
            PaletteCommand("Toggle Dark / Light Theme", "View", self._toggle_theme),
        ]
        for tid, label in _PRIMARY_BOTTOM_TABS:
            commands.append(PaletteCommand(f"Show {label}", "Panel", lambda t=tid: self._show_bottom_tab(t)))
        for tid, label in _SECONDARY_BOTTOM_TABS:
            commands.append(PaletteCommand(f"Open Tool: {label}", "Tool", lambda t=tid: self._open_secondary_panel(t)))
        CommandPalette(self, commands)

    def _show_about(self) -> None:
        messagebox.showinfo(
            "About Ergon",
            f"Ergon — xsel2 Workbench\n\n"
            f"Engine: scraperpy (xsel2 v{self._features.version}, {self._features.dom_backend})\n"
            f"QuickJS: {self._features.has_quickjs}\n"
            f"Eidos: {self._features.has_eidos}\n"
            f"WARC/WACZ: {self._features.has_warc}\n"
            f"Debug Trace: {self._features.has_debug_trace}\n",
        )

    # ------------------------------------------------------------------ Execution

    def _on_run(self) -> None:
        self._live_run_after = None
        self._config.selector = self._selector_var.get()
        dsl_text = self._dsl_group.get_text()
        html_text = self._source_group.get_text()

        self._run_seq += 1
        seq = self._run_seq
        self._status_lbl.configure(text="Running…", text_color=BUSY_COLOR)

        def worker() -> None:
            result = run_pipeline(dsl_text, html_text, self._config)
            self.after(0, lambda: self._finish_run(seq, result))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_run(self, seq: int, result: EngineResult) -> None:
        if seq != self._run_seq:
            return
        self._last_result = result
        self._active_output_panel().show_result(result)
        self._metrics_panel.show_result(result)
        self._problems_panel.show_result(result)
        self._quickjs_panel.show_result(result)

        if result.ok:
            self._status_lbl.configure(text=f"OK · {result.elapsed_ms:.2f} ms", text_color=OK_COLOR)
        else:
            self._status_lbl.configure(text=f"Error · {result.elapsed_ms:.2f} ms", text_color=ERR_COLOR)
