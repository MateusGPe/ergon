"""Workspace file CRUD, HTML utilities, codegen, and Visual DSL codec methods."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ergon.api_helpers import config_from_dict, try_call
from ergon.cli_sync import extract_scrapers
from ergon.codegen import dsl_to_python_snippet
from ergon.editor.highlighting import detect_lang
from ergon.html_tools import format_html_pretty, html_stats, minify_html, open_html_in_browser
from ergon.state import save_state
from ergon.visual.codec import (
    ast_to_python,
    get_example_ast_json,
    get_step_catalog_json,
    parse_dsl_json,
    serialize_ast_json,
)
from ergon.workspace_service import (
    create_file,
    create_folder,
    delete_entry,
    list_directory,
    read_text_file,
    rename_entry,
    write_text_file,
)


def _entry_result(fn: Callable[[], Path]) -> dict[str, Any]:
    def run() -> dict[str, Any]:
        dest = fn()
        return {"ok": True, "path": str(dest), "name": dest.name}

    return try_call(run)


class WorkspaceAndToolsMixin:
    """Workspace browsing/CRUD, HTML formatting/stats, and Visual DSL codec API."""

    def set_workspace(self, folder_path: str) -> dict[str, Any]:
        p = Path(folder_path).resolve()
        if not p.is_dir():
            return {"ok": False, "error": f"Not a directory: {folder_path}"}
        self._state.push_recent_workspace(str(p))
        save_state(self._state)
        return {
            "ok": True,
            "path": str(p),
            "name": p.name or str(p),
            "entries": list_directory(p),
            "recent_workspaces": self._state.recent_workspaces,
        }

    def list_dir(self, dir_path: str, filter_text: str = "") -> dict[str, Any]:
        p = Path(dir_path)
        if not p.is_dir():
            return {"ok": False, "entries": []}
        return {"ok": True, "entries": list_directory(p, filter_text=filter_text)}

    def read_file(self, file_path: str, default_lang: str = "html") -> dict[str, Any]:
        p = Path(file_path).resolve()
        try:
            content = read_text_file(p)
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        self._state.push_recent_file(str(p))
        save_state(self._state)
        return {
            "ok": True,
            "path": str(p),
            "name": p.name,
            "lang": detect_lang(p, default_lang),
            "content": content,
            "recent_files": self._state.recent_files,
        }

    def write_file(self, file_path: str, content: str) -> dict[str, Any]:
        p = Path(file_path).resolve()
        try:
            write_text_file(p, content)
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        self._state.push_recent_file(str(p))
        save_state(self._state)
        return {
            "ok": True,
            "path": str(p),
            "name": p.name,
            "lang": detect_lang(p, "html"),
            "recent_files": self._state.recent_files,
        }

    def create_file(self, parent_path: str, name: str) -> dict[str, Any]:
        return _entry_result(lambda: create_file(Path(parent_path), name))

    def create_folder(self, parent_path: str, name: str) -> dict[str, Any]:
        return _entry_result(lambda: create_folder(Path(parent_path), name))

    def rename_entry(self, entry_path: str, new_name: str) -> dict[str, Any]:
        return _entry_result(lambda: rename_entry(Path(entry_path), new_name))

    def delete_entry(self, entry_path: str) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            delete_entry(Path(entry_path))
            return {"ok": True}

        return try_call(run)

    # ------------------------------------------------------------------ HTML & Codegen

    def get_html_stats(self, text: str) -> dict[str, Any]:
        if not text:
            return {"size_label": "0 B", "tags": 0, "scripts": 0, "bytes": 0}
        return html_stats(text)

    def format_html(self, text: str, minify: bool = False) -> dict[str, Any]:
        if not text.strip():
            return {"ok": True, "text": text}
        return try_call(lambda: {"ok": True, "text": minify_html(text) if minify else format_html_pretty(text)})

    def open_in_browser(self, html_text: str, file_path: str | None = None) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            open_html_in_browser(html_text, Path(file_path) if file_path else None)
            return {"ok": True}

        return try_call(run)

    def extract_scrapers(self, dsl_text: str) -> list[str]:
        return extract_scrapers(dsl_text)

    def to_python_snippet(
        self,
        dsl_text: str,
        config_dict: dict[str, Any] | None = None,
        html_path: str | None = None,
    ) -> str:
        cfg = config_from_dict(config_dict, self._state.run_config)
        return dsl_to_python_snippet(dsl_text, cfg, html_path=html_path)

    # ------------------------------------------------------------------ Visual DSL Builder

    def get_visual_step_catalog(self) -> dict[str, Any]:
        return get_step_catalog_json()

    def parse_dsl_to_ast(self, dsl_text: str) -> dict[str, Any]:
        return try_call(lambda: {"ok": True, "ast": parse_dsl_json(dsl_text)})

    def serialize_ast_to_dsl(self, doc_dict: dict[str, Any]) -> dict[str, Any]:
        return try_call(lambda: {"ok": True, "dsl": serialize_ast_json(doc_dict)})

    def get_example_visual_ast(self) -> dict[str, Any]:
        return get_example_ast_json()

    def visual_ast_to_python(self, doc_dict: dict[str, Any]) -> dict[str, Any]:
        return try_call(lambda: {"ok": True, "code": ast_to_python(doc_dict)})
