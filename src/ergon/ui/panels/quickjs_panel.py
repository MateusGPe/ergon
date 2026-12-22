"""QuickJS Sandbox, Mocks, Debug Trace, Needed Mocks, and Shim State panel."""

from __future__ import annotations

import json
import tkinter as tk
from typing import Callable

import customtkinter as ctk

from ergon.editor import CodeEditor, pick_mono_font
from ergon.engine import EngineResult, JsMockEntry, RunConfig
from ergon.ui.theme import ACCENT, ACCENT_HOVER, BTN_BG, BTN_HOVER, BTN_TEXT, CARD_BG, MUTED_COLOR


class QuickJsPanel(ctk.CTkFrame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        config: RunConfig,
        theme: str = "dark",
        on_config_changed: Callable[[], None] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(master, corner_radius=0, fg_color=("#fafafa", "#181a1f"), **kwargs)
        self._config = config
        self._on_config_changed = on_config_changed
        self._font = pick_mono_font()
        self._needed_mocks: list[dict] = []

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._tabs = ctk.CTkTabview(self, corner_radius=6)
        self._tabs.grid(row=0, column=0, sticky="nsew", padx=4, pady=(0, 4))

        self._cfg_tab = self._tabs.add("Config & Limits")
        self._mocks_tab = self._tabs.add("Mocks & Spies")
        self._dbg_tab = self._tabs.add("Debug Report")
        self._needed_tab = self._tabs.add("Needed Mocks")
        self._shim_tab = self._tabs.add("Shim State")

        self._build_config_tab()
        self._build_mocks_tab()
        self._dbg_editor = CodeEditor(self._dbg_tab, lang="json", theme=theme, read_only=True)
        self._dbg_editor.pack(fill="both", expand=True)
        self._shim_editor = CodeEditor(self._shim_tab, lang="json", theme=theme, read_only=True)
        self._shim_editor.pack(fill="both", expand=True)
        self._build_needed_tab()

    def set_theme(self, theme: str) -> None:
        self._dbg_editor.set_theme(theme)
        self._shim_editor.set_theme(theme)

    # ------------------------------------------------------------------ Config tab

    def _build_config_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(self._cfg_tab, fg_color="transparent")
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure((1, 3), weight=1)

        self._err_policy_var = tk.StringVar(value=self._config.error_policy)
        self._missing_var = tk.StringVar(value=self._config.missing_access_mode)
        self._strict_js_var = tk.BooleanVar(value=self._config.strict_js)
        self._strict_eidos_var = tk.BooleanVar(value=self._config.strict_eidos)
        self._js_debug_var = tk.BooleanVar(value=self._config.js_debug_enabled)
        self._shims_var = tk.BooleanVar(value=self._config.js_browser_shims)
        self._metrics_var = tk.BooleanVar(value=self._config.collect_metrics)
        self._timeout_var = tk.StringVar(value=str(self._config.js_timeout_ms))
        self._mem_var = tk.StringVar(value=str(self._config.js_memory_mb))
        self._url_var = tk.StringVar(value=self._config.js_url)
        self._scan_var = tk.StringVar(value=str(self._config.max_scan_bytes))
        self._tok_var = tk.StringVar(value=str(self._config.max_digger_tokens))

        def lbl(r: int, c: int, txt: str) -> None:
            ctk.CTkLabel(scroll, text=txt, font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR).grid(
                row=r, column=c, sticky="w", padx=(10, 6), pady=4
            )

        lbl(0, 0, "Error Policy")
        ctk.CTkOptionMenu(
            scroll, variable=self._err_policy_var, values=["collect", "log", "throw"], height=26, command=lambda _: self._apply()
        ).grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=4)

        lbl(0, 2, "Missing JS Access")
        ctk.CTkOptionMenu(
            scroll, variable=self._missing_var, values=["log", "throw", "auto_stub"], height=26, command=lambda _: self._apply()
        ).grid(row=0, column=3, sticky="ew", padx=(0, 12), pady=4)

        lbl(1, 0, "JS Timeout (ms)")
        e_to = ctk.CTkEntry(scroll, textvariable=self._timeout_var, height=26)
        e_to.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=4)
        e_to.bind("<FocusOut>", lambda _e: self._apply())

        lbl(1, 2, "JS Memory (MB)")
        e_mem = ctk.CTkEntry(scroll, textvariable=self._mem_var, height=26)
        e_mem.grid(row=1, column=3, sticky="ew", padx=(0, 12), pady=4)
        e_mem.bind("<FocusOut>", lambda _e: self._apply())

        lbl(2, 0, "Max Scan Bytes")
        e_scan = ctk.CTkEntry(scroll, textvariable=self._scan_var, height=26)
        e_scan.grid(row=2, column=1, sticky="ew", padx=(0, 12), pady=4)
        e_scan.bind("<FocusOut>", lambda _e: self._apply())

        lbl(2, 2, "Max Digger Tokens")
        e_tok = ctk.CTkEntry(scroll, textvariable=self._tok_var, height=26)
        e_tok.grid(row=2, column=3, sticky="ew", padx=(0, 12), pady=4)
        e_tok.bind("<FocusOut>", lambda _e: self._apply())

        lbl(3, 0, "JS Base URL")
        e_url = ctk.CTkEntry(scroll, textvariable=self._url_var, placeholder_text="https://example.com/page", height=26)
        e_url.grid(row=3, column=1, columnspan=3, sticky="ew", padx=(0, 12), pady=4)
        e_url.bind("<FocusOut>", lambda _e: self._apply())

        checks = ctk.CTkFrame(scroll, fg_color="transparent")
        checks.grid(row=4, column=0, columnspan=4, sticky="w", padx=10, pady=(8, 4))
        for txt, var in (
            ("JS Debug Trace", self._js_debug_var),
            ("Browser Shims", self._shims_var),
            ("Strict JS", self._strict_js_var),
            ("Strict Eidos", self._strict_eidos_var),
            ("Collect Metrics", self._metrics_var),
        ):
            ctk.CTkCheckBox(
                checks, text=txt, variable=var, checkbox_width=15, checkbox_height=15,
                font=ctk.CTkFont(size=12), command=self._apply,
            ).pack(side="left", padx=(0, 14))

    def sync_from_config(self) -> None:
        self._strict_js_var.set(self._config.strict_js)
        self._strict_eidos_var.set(self._config.strict_eidos)
        self._js_debug_var.set(self._config.js_debug_enabled)
        self._metrics_var.set(self._config.collect_metrics)
        self._render_mocks()

    def _apply(self) -> None:
        self._config.error_policy = self._err_policy_var.get()
        self._config.missing_access_mode = self._missing_var.get()
        self._config.strict_js = self._strict_js_var.get()
        self._config.strict_eidos = self._strict_eidos_var.get()
        self._config.js_debug_enabled = self._js_debug_var.get()
        self._config.js_browser_shims = self._shims_var.get()
        self._config.collect_metrics = self._metrics_var.get()
        self._config.js_url = self._url_var.get()
        for attr, var in (
            ("js_timeout_ms", self._timeout_var),
            ("js_memory_mb", self._mem_var),
            ("max_scan_bytes", self._scan_var),
            ("max_digger_tokens", self._tok_var),
        ):
            try:
                setattr(self._config, attr, max(0, int(var.get() or "0")))
            except ValueError:
                pass
        if self._on_config_changed is not None:
            self._on_config_changed()

    # ------------------------------------------------------------------ Mocks tab

    def _build_mocks_tab(self) -> None:
        self._mocks_tab.grid_rowconfigure(1, weight=1)
        self._mocks_tab.grid_columnconfigure(0, weight=1)

        add_bar = ctk.CTkFrame(self._mocks_tab, fg_color="transparent")
        add_bar.grid(row=0, column=0, sticky="ew", padx=6, pady=4)
        add_bar.grid_columnconfigure(2, weight=1)

        self._mk_kind = tk.StringVar(value="value")
        self._mk_path = tk.StringVar()
        self._mk_val = tk.StringVar()

        ctk.CTkOptionMenu(
            add_bar, variable=self._mk_kind, values=["value", "fn", "fetch", "spy"], width=82, height=26
        ).grid(row=0, column=0, padx=(0, 4))
        ctk.CTkEntry(
            add_bar, textvariable=self._mk_path, placeholder_text="window.foo or URL pattern", width=210, height=26
        ).grid(row=0, column=1, padx=(0, 4))
        ctk.CTkEntry(
            add_bar, textvariable=self._mk_val, placeholder_text='JSON value / JS fn body / fetch body', height=26
        ).grid(row=0, column=2, sticky="ew", padx=(0, 4))
        ctk.CTkButton(
            add_bar, text="Add Mock", width=78, height=26, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=11, weight="bold"), command=self._add_mock,
        ).grid(row=0, column=3)

        self._mocks_scroll = ctk.CTkScrollableFrame(self._mocks_tab, fg_color="transparent")
        self._mocks_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=2)
        self._mocks_scroll.grid_columnconfigure(2, weight=1)
        self._render_mocks()

    def _add_mock(self) -> None:
        path = self._mk_path.get().strip()
        if not path:
            return
        self._config.js_mocks.append(
            JsMockEntry(kind=self._mk_kind.get(), path=path, value=self._mk_val.get(), enabled=True)
        )
        self._mk_path.set("")
        self._mk_val.set("")
        self._render_mocks()
        if self._on_config_changed is not None:
            self._on_config_changed()

    def _render_mocks(self) -> None:
        for child in self._mocks_scroll.winfo_children():
            child.destroy()
        if not self._config.js_mocks:
            ctk.CTkLabel(
                self._mocks_scroll,
                text="No QuickJS mocks or spies configured.",
                font=ctk.CTkFont(size=12),
                text_color=MUTED_COLOR,
            ).grid(row=0, column=0, columnspan=4, sticky="w", padx=8, pady=8)
            return
        for idx, mock in enumerate(self._config.js_mocks):
            row = ctk.CTkFrame(self._mocks_scroll, corner_radius=6, fg_color=CARD_BG)
            row.grid(row=idx, column=0, columnspan=4, sticky="ew", padx=4, pady=2)
            row.grid_columnconfigure(2, weight=1)

            en_var = tk.BooleanVar(value=mock.enabled)
            ctk.CTkCheckBox(
                row, text=mock.kind, variable=en_var, width=68, checkbox_width=14, checkbox_height=14,
                font=ctk.CTkFont(family=self._font[0], size=11, weight="bold"),
                command=lambda m=mock, v=en_var: self._toggle_mock(m, v.get()),
            ).grid(row=0, column=0, padx=8, pady=4)
            ctk.CTkLabel(
                row, text=mock.path, font=ctk.CTkFont(family=self._font[0], size=11)
            ).grid(row=0, column=1, sticky="w", padx=6)
            ctk.CTkLabel(
                row, text=mock.value[:80], font=ctk.CTkFont(family=self._font[0], size=10), text_color=MUTED_COLOR
            ).grid(row=0, column=2, sticky="w", padx=6)
            ctk.CTkButton(
                row, text="✕", width=24, height=22, fg_color="transparent", hover_color=BTN_HOVER,
                text_color=BTN_TEXT, command=lambda i=idx: self._remove_mock(i),
            ).grid(row=0, column=3, padx=4)

    def _toggle_mock(self, mock: JsMockEntry, enabled: bool) -> None:
        mock.enabled = enabled
        if self._on_config_changed is not None:
            self._on_config_changed()

    def _remove_mock(self, idx: int) -> None:
        if 0 <= idx < len(self._config.js_mocks):
            self._config.js_mocks.pop(idx)
            self._render_mocks()
            if self._on_config_changed is not None:
                self._on_config_changed()

    # ------------------------------------------------------------------ Needed mocks

    def _build_needed_tab(self) -> None:
        self._needed_scroll = ctk.CTkScrollableFrame(self._needed_tab, fg_color="transparent")
        self._needed_scroll.pack(fill="both", expand=True)
        self._needed_scroll.grid_columnconfigure(0, weight=1)

    def show_result(self, result: EngineResult) -> None:
        dbg_text = (
            json.dumps(result.js_debug_report, indent=2, ensure_ascii=False)
            if result.js_debug_report is not None
            else '{\n  "note": "Enable JS Debug Trace in Config & Limits to capture calls, DOM mutations, and console logs."\n}'
        )
        self._dbg_editor.set_text(dbg_text)

        shim_text = (
            json.dumps(result.js_shim_state, indent=2, ensure_ascii=False)
            if result.js_shim_state is not None
            else "{}"
        )
        self._shim_editor.set_text(shim_text)

        for child in self._needed_scroll.winfo_children():
            child.destroy()
        self._needed_mocks = list(result.js_needed_mocks)
        if not self._needed_mocks:
            ctk.CTkLabel(
                self._needed_scroll,
                text="No missing JS mocks detected (enable JS Debug Trace to inspect).",
                font=ctk.CTkFont(size=12),
                text_color=MUTED_COLOR,
            ).grid(row=0, column=0, sticky="w", padx=10, pady=10)
            return
        for idx, item in enumerate(self._needed_mocks):
            card = ctk.CTkFrame(self._needed_scroll, corner_radius=6, fg_color=CARD_BG)
            card.grid(row=idx, column=0, sticky="ew", padx=6, pady=3)
            card.grid_columnconfigure(0, weight=1)
            path = str(item.get("path", item.get("name", str(item))))
            ctk.CTkLabel(
                card,
                text=json.dumps(item, ensure_ascii=False),
                font=ctk.CTkFont(family=self._font[0], size=11),
                anchor="w",
                justify="left",
            ).grid(row=0, column=0, sticky="w", padx=10, pady=5)
            ctk.CTkButton(
                card,
                text="Add Mock",
                width=74,
                height=22,
                fg_color=BTN_BG,
                hover_color=BTN_HOVER,
                text_color=BTN_TEXT,
                font=ctk.CTkFont(size=11),
                command=lambda p=path: self._add_needed_mock(p),
            ).grid(row=0, column=1, padx=8, pady=4)

    def _add_needed_mock(self, path: str) -> None:
        self._config.js_mocks.append(JsMockEntry(kind="value", path=path, value="null", enabled=True))
        self._render_mocks()
        self._tabs.set("Mocks & Spies")
        if self._on_config_changed is not None:
            self._on_config_changed()
