"""Persistent IDE session state stored in ~/.config/ergon/state.json."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ergon.engine import JsMockEntry, RunConfig


def get_state_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "ergon" / "state.json"


@dataclass
class AppState:
    theme: str = "dark"
    window_geometry: str = "1520x920"
    last_workspace: str = ""
    recent_workspaces: list[str] = field(default_factory=list)
    recent_files: list[str] = field(default_factory=list)
    open_dsl_tabs: list[str] = field(default_factory=list)
    active_dsl_tab: str = ""
    open_source_tabs: list[str] = field(default_factory=list)
    active_source_tab: str = ""
    sidebar_visible: bool = True
    sidebar_width: int = 230
    bottom_visible: bool = True
    bottom_height: int = 270
    bottom_tab: str = "batch"
    layout_mode: str = "three_col"  # "three_col" | "bottom_output"
    auto_run_mode: str = "on_save"  # "manual" | "on_save" | "live"
    output_width: int = 440
    batch_glob: str = "*.html, *.htm, *.xhtml, *.xml"
    batch_recursive: bool = True
    batch_exclude: str = ""
    open_secondary_panels: list[str] = field(default_factory=list)
    run_config: RunConfig = field(default_factory=RunConfig)
    eidos_context_json: str = ""

    def push_recent_workspace(self, path: str) -> None:
        if not path:
            return
        self.last_workspace = path
        self.recent_workspaces = [p for p in self.recent_workspaces if p != path]
        self.recent_workspaces.insert(0, path)
        self.recent_workspaces = self.recent_workspaces[:10]

    def push_recent_file(self, path: str) -> None:
        if not path:
            return
        self.recent_files = [p for p in self.recent_files if p != path]
        self.recent_files.insert(0, path)
        self.recent_files = self.recent_files[:20]

    def to_dict(self) -> dict[str, Any]:
        return {
            "theme": self.theme,
            "window_geometry": self.window_geometry,
            "last_workspace": self.last_workspace,
            "recent_workspaces": self.recent_workspaces,
            "recent_files": self.recent_files,
            "open_dsl_tabs": self.open_dsl_tabs,
            "active_dsl_tab": self.active_dsl_tab,
            "open_source_tabs": self.open_source_tabs,
            "active_source_tab": self.active_source_tab,
            "sidebar_visible": self.sidebar_visible,
            "sidebar_width": self.sidebar_width,
            "bottom_visible": self.bottom_visible,
            "bottom_height": self.bottom_height,
            "bottom_tab": self.bottom_tab,
            "layout_mode": self.layout_mode,
            "auto_run_mode": self.auto_run_mode,
            "output_width": self.output_width,
            "batch_glob": self.batch_glob,
            "batch_recursive": self.batch_recursive,
            "batch_exclude": self.batch_exclude,
            "open_secondary_panels": self.open_secondary_panels,
            "run_config": self.run_config.to_dict(),
            "js_mocks": [m.to_dict() for m in self.run_config.js_mocks],
            "eidos_context_json": self.eidos_context_json,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppState:
        raw_mocks = data.get("js_mocks", [])
        mocks = [
            JsMockEntry.from_dict(m)
            for m in raw_mocks
            if isinstance(m, dict)
        ]
        rc_data = data.get("run_config", {})
        rc = RunConfig.from_dict(rc_data if isinstance(rc_data, dict) else {}, mocks=mocks)
        layout_mode = str(data.get("layout_mode", "three_col"))
        if layout_mode not in ("three_col", "bottom_output"):
            layout_mode = "three_col"
        auto_run_mode = str(data.get("auto_run_mode", "on_save"))
        if auto_run_mode not in ("manual", "on_save", "live"):
            auto_run_mode = "on_save"
        default_btab = "output" if layout_mode == "bottom_output" else "batch"
        return cls(
            theme=str(data.get("theme", "dark")) if data.get("theme") in ("dark", "light") else "dark",
            window_geometry=str(data.get("window_geometry", "1520x920")),
            last_workspace=str(data.get("last_workspace", "")),
            recent_workspaces=[str(p) for p in data.get("recent_workspaces", []) if isinstance(p, str)],
            recent_files=[str(p) for p in data.get("recent_files", []) if isinstance(p, str)],
            open_dsl_tabs=[str(p) for p in data.get("open_dsl_tabs", []) if isinstance(p, str)],
            active_dsl_tab=str(data.get("active_dsl_tab", "")),
            open_source_tabs=[str(p) for p in data.get("open_source_tabs", []) if isinstance(p, str)],
            active_source_tab=str(data.get("active_source_tab", "")),
            sidebar_visible=bool(data.get("sidebar_visible", True)),
            sidebar_width=int(data.get("sidebar_width", 230)),
            bottom_visible=bool(data.get("bottom_visible", True)),
            bottom_height=int(data.get("bottom_height", 270)),
            bottom_tab=str(data.get("bottom_tab", default_btab)),
            layout_mode=layout_mode,
            auto_run_mode=auto_run_mode,
            output_width=int(data.get("output_width", 440)),
            batch_glob=str(data.get("batch_glob", "*.html, *.htm, *.xhtml, *.xml")),
            batch_recursive=bool(data.get("batch_recursive", True)),
            batch_exclude=str(data.get("batch_exclude", "")),
            open_secondary_panels=[
                str(p) for p in data.get("open_secondary_panels", []) if isinstance(p, str)
            ],
            run_config=rc,
            eidos_context_json=str(data.get("eidos_context_json", "")),
        )


def load_state(path: Path | None = None) -> AppState:
    target = path or get_state_path()
    if not target.is_file():
        return AppState()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return AppState.from_dict(raw)
    except Exception:
        pass
    return AppState()


def save_state(state: AppState, path: Path | None = None) -> None:
    target = path or get_state_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(target)
    except OSError:
        pass
