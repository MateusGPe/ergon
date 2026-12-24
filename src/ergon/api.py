"""PyWebView JS-API bridge exposing Ergon backend services to the web frontend."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any

import scraperpy as sp

from ergon.api_helpers import (
    batch_item_to_dict,
    config_from_dict,
    engine_result_to_dict,
    parse_geometry,
    try_call,
)
from ergon.cli_sync import extract_scrapers
from ergon.codegen import dsl_to_python_snippet
from ergon.dsl_catalog import get_catalog
from ergon.editor.highlighting import PALETTES, detect_lang
from ergon.engine import (
    BatchItemResult,
    classify_batch_item,
    compute_field_coverage,
    discover_folder_files,
    eval_query,
    export_batch_results,
    format_json,
    get_feature_flags,
    list_warc_records,
    pack_warc_files,
    read_warc_record_text,
    run_batch,
    run_eidos_operation,
    run_pipeline,
    run_warc_scrape,
)
from ergon.html_tools import format_html_pretty, html_stats, minify_html, open_html_in_browser
from ergon.state import AppState, load_state, save_state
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


class ApiBridge:
    """Thread-safe JS API bridge passed to `webview.create_window(..., js_api=api)`."""

    def __init__(self, *, initial_path: Path | None = None) -> None:
        self._window: Any = None
        self._eval_lock = threading.Lock()
        self._initial_path = initial_path
        self._state: AppState = load_state()
        self._features = get_feature_flags()
        self._batch_cancel: threading.Event | None = None
        self._last_batch_results: list[BatchItemResult] = []
        self._run_seq = 0
        self._seq_lock = threading.Lock()

    def attach_window(self, window: Any) -> None:
        self._window = window

    def emit(self, event: str, payload: Any) -> None:
        """Push an asynchronous event to the web frontend without blocking."""
        win = self._window
        if win is None:
            return
        try:
            ev_json = json.dumps(event)
            data_json = json.dumps(payload, ensure_ascii=False, default=str)
            js = f"window.__ergonDispatch && window.__ergonDispatch({ev_json}, {data_json})"
            with self._eval_lock:
                win.evaluate_js(js)
        except Exception:
            pass

    # ------------------------------------------------------------------ Session & Config

    def get_initial_state(self) -> dict[str, Any]:
        initial = str(self._initial_path.resolve()) if self._initial_path else ""
        initial_is_dir = bool(self._initial_path and self._initial_path.is_dir())
        initial_is_file = bool(self._initial_path and self._initial_path.is_file())
        return {
            "state": self._state.to_dict(),
            "features": {
                "version": self._features.version,
                "dom_backend": self._features.dom_backend,
                "has_quickjs": self._features.has_quickjs,
                "has_eidos": self._features.has_eidos,
                "has_warc": self._features.has_warc,
                "has_debug_trace": self._features.has_debug_trace,
                "summary": self._features.summary,
            },
            "initial_path": initial,
            "initial_is_dir": initial_is_dir,
            "initial_is_file": initial_is_file,
            "palettes": PALETTES,
        }

    def save_state(self, patch: dict[str, Any] | None = None) -> dict[str, Any]:
        if isinstance(patch, dict):
            merged = self._state.to_dict()
            for key, val in patch.items():
                if key == "run_config" and isinstance(val, dict):
                    merged["run_config"] = val
                    if "js_mocks" in val:
                        merged["js_mocks"] = val["js_mocks"]
                else:
                    merged[key] = val
            self._state = AppState.from_dict(merged)
        save_state(self._state)
        return {"ok": True}

    def get_window_size(self) -> tuple[int, int]:
        return parse_geometry(self._state.window_geometry)

    def get_theme(self) -> str:
        return self._state.theme

    def get_dsl_catalog(self) -> list[dict[str, str]]:
        return [asdict(item) for item in get_catalog()]

    # ------------------------------------------------------------------ Native Dialogs

    def dialog_open_folder(self) -> str | None:
        if self._window is None:
            return None
        import webview

        res = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if res and len(res) > 0:
            return str(res[0])
        return None

    def dialog_open_file(self, file_types: list[str] | None = None) -> str | None:
        if self._window is None:
            return None
        import webview

        ft = tuple(file_types) if file_types else (
            "xsel2 and Web (*.dsl;*.html;*.htm;*.xhtml;*.xml;*.json;*.warc;*.gz;*.zst;*.wacz)",
            "All files (*.*)",
        )
        res = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=False,
            file_types=ft,
        )
        if res and len(res) > 0:
            return str(res[0])
        return None

    def dialog_open_files(self) -> list[str]:
        if self._window is None:
            return []
        import webview

        res = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=True,
        )
        return [str(p) for p in res] if res else []

    def dialog_save_file(self, default_ext: str = ".json", filename: str = "") -> str | None:
        if self._window is None:
            return None
        import webview

        save_name = filename or f"output{default_ext}"
        res = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=save_name,
        )
        if isinstance(res, (list, tuple)):
            return str(res[0]) if res else None
        return str(res) if res else None

    # ------------------------------------------------------------------ Workspace & Files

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
        return try_call(lambda: (lambda d: {"ok": True, "path": str(d), "name": d.name})(create_file(Path(parent_path), name)))

    def create_folder(self, parent_path: str, name: str) -> dict[str, Any]:
        return try_call(lambda: (lambda d: {"ok": True, "path": str(d), "name": d.name})(create_folder(Path(parent_path), name)))

    def rename_entry(self, entry_path: str, new_name: str) -> dict[str, Any]:
        return try_call(lambda: (lambda d: {"ok": True, "path": str(d), "name": d.name})(rename_entry(Path(entry_path), new_name)))

    def delete_entry(self, entry_path: str) -> dict[str, Any]:
        return try_call(lambda: (delete_entry(Path(entry_path)), {"ok": True})[1])

    # ------------------------------------------------------------------ HTML & Codegen

    def get_html_stats(self, text: str) -> dict[str, Any]:
        if not text:
            return {"size_label": "0 B", "tags": 0, "scripts": 0, "bytes": 0}
        return html_stats(text)

    def format_html(self, text: str, minify: bool = False) -> dict[str, Any]:
        if not text.strip():
            return {"ok": True, "text": text}
        try:
            out = minify_html(text) if minify else format_html_pretty(text)
            return {"ok": True, "text": out}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_in_browser(self, html_text: str, file_path: str | None = None) -> dict[str, Any]:
        try:
            p = Path(file_path) if file_path else None
            open_html_in_browser(html_text, p)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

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

    # ------------------------------------------------------------------ Pipeline Execution

    def run_pipeline_async(
        self,
        seq: int,
        dsl_text: str,
        html_text: str,
        config_dict: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        cfg = config_from_dict(config_dict, self._state.run_config)
        self._state.run_config = cfg
        with self._seq_lock:
            self._run_seq = max(self._run_seq, int(seq))

        def worker() -> None:
            result = run_pipeline(dsl_text, html_text, cfg)
            with self._seq_lock:
                if seq < self._run_seq:
                    return
            self.emit(
                "pipeline:result",
                {"seq": seq, "result": engine_result_to_dict(result, compact=cfg.compact)},
            )

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True, "seq": seq}

    def run_pipeline_sync(
        self,
        dsl_text: str,
        html_text: str,
        config_dict: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        cfg = config_from_dict(config_dict, self._state.run_config)
        result = run_pipeline(dsl_text, html_text, cfg)
        return engine_result_to_dict(result, compact=cfg.compact)

    # ------------------------------------------------------------------ Batch Runner

    def discover_batch_files(
        self,
        folder: str,
        glob_pat: str = "*.html, *.htm, *.xhtml, *.xml",
        recursive: bool = True,
        exclude: str = "",
    ) -> dict[str, Any]:
        p = Path(folder)
        if not p.is_dir():
            return {"ok": False, "files": [], "count": 0}
        files = discover_folder_files(p, patterns=glob_pat, recursive=recursive, exclude=exclude)
        return {
            "ok": True,
            "files": [str(f) for f in files],
            "count": len(files),
        }

    def run_batch_async(
        self,
        folder: str,
        dsl_text: str,
        config_dict: dict[str, Any] | None = None,
        glob_pat: str = "*.html, *.htm, *.xhtml, *.xml",
        recursive: bool = True,
        exclude: str = "",
        threads: int = 0,
    ) -> dict[str, Any]:
        p = Path(folder)
        if not p.is_dir():
            return {"ok": False, "error": f"Folder not found: {folder}"}
        files = discover_folder_files(p, patterns=glob_pat, recursive=recursive, exclude=exclude)
        if not files:
            return {"ok": False, "error": "No files matched the current glob/exclude filters."}

        cfg = config_from_dict(config_dict, self._state.run_config)
        cancel_ev = threading.Event()
        self._batch_cancel = cancel_ev
        self._last_batch_results = []

        def worker() -> None:
            def on_progress(done: int, total: int, item: BatchItemResult) -> None:
                self.emit(
                    "batch:progress",
                    {
                        "done": done,
                        "total": total,
                        "item": batch_item_to_dict(item),
                    },
                )

            results = run_batch(
                dsl_text,
                files,
                cfg,
                max_workers=max(0, int(threads)),
                on_progress=on_progress,
                cancel_event=cancel_ev,
            )
            self._last_batch_results = results
            coverage = [
                {"field": field, "present": present, "total": total}
                for field, present, total in compute_field_coverage(results)
            ]
            self.emit(
                "batch:done",
                {
                    "cancelled": cancel_ev.is_set(),
                    "total": len(files),
                    "done": len(results),
                    "coverage": coverage,
                },
            )

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True, "total": len(files)}

    def cancel_batch(self) -> dict[str, Any]:
        if self._batch_cancel is not None:
            self._batch_cancel.set()
        return {"ok": True}

    def export_batch(
        self,
        fmt: str,
        dest_path: str,
        status_filter: str = "all",
        search: str = "",
        compact: bool = False,
    ) -> dict[str, Any]:
        if not self._last_batch_results:
            return {"ok": False, "error": "No batch results to export."}
        items = self._last_batch_results
        if status_filter and status_filter != "all":
            items = [r for r in items if classify_batch_item(r) == status_filter]
        q = search.strip().lower()
        if q:
            items = [r for r in items if q in Path(r.path).name.lower()]
        try:
            count = export_batch_results(items, fmt, Path(dest_path), compact=compact)
            return {"ok": True, "count": count, "dest": dest_path}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------ Query / Trace / WARC / Eidos

    def eval_query(
        self,
        mode: str,
        raw_input: str,
        expr: str,
        is_json_input: bool = True,
    ) -> dict[str, Any]:
        ok, text = eval_query(mode, raw_input, expr, is_json_input=is_json_input)
        return {"ok": ok, "text": text}

    def run_trace(
        self,
        dsl_text: str,
        html_text: str,
        scraper_name: str | None = None,
    ) -> dict[str, Any]:
        if not getattr(sp, "HAS_DEBUG_TRACE", False):
            return {
                "ok": False,
                "error": "DebugSession (HAS_DEBUG_TRACE) is not available in this xsel2 build.",
            }
        try:
            sess = sp.DebugSession()
            sess.set_config(
                enabled=True,
                capture_values_diff=True,
                capture_dict_diff=True,
                capture_slots_diff=True,
                capture_node_summary=True,
                capture_timings=True,
            )
            sess.run_dsl(dsl_text, html_text, scraper_name or "")
            report = sess.report()
            return {
                "ok": True,
                "report": report,
                "text": json.dumps(report, indent=2, ensure_ascii=False),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def list_warc(
        self,
        path: str,
        warc_types: str = "response,resource",
        status_codes: str = "2xx",
        host: str = "",
        max_records: int = 100,
    ) -> dict[str, Any]:
        try:
            recs = list_warc_records(
                path,
                warc_types=warc_types,
                status_codes=status_codes,
                host=host,
                max_records=max(1, int(max_records)),
            )
            return {"ok": True, "records": [asdict(r) for r in recs]}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def read_warc_record(
        self,
        path: str,
        index: int,
        warc_types: str = "response,resource",
        status_codes: str = "2xx",
        host: str = "",
    ) -> dict[str, Any]:
        try:
            url, text = read_warc_record_text(
                path,
                int(index),
                warc_types=warc_types,
                status_codes=status_codes,
                host=host,
            )
            return {"ok": True, "url": url, "text": text}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def scrape_warc_async(
        self,
        path: str,
        dsl_text: str,
        config_dict: dict[str, Any] | None = None,
        warc_types: str = "response,resource",
        status_codes: str = "2xx",
        host: str = "",
        max_records: int = 100,
    ) -> dict[str, Any]:
        cfg = config_from_dict(config_dict, self._state.run_config)

        def worker() -> None:
            try:
                rows = run_warc_scrape(
                    path,
                    dsl_text,
                    cfg,
                    warc_types=warc_types,
                    status_codes=status_codes,
                    host=host,
                    max_records=max(1, int(max_records)),
                )
                self.emit("warc:result", {"ok": True, "text": format_json(rows, compact=False, indent=2)})
            except Exception as exc:
                self.emit("warc:result", {"ok": False, "text": str(exc)})

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True}

    def pack_warc(
        self,
        dest_path: str,
        file_paths: list[str],
        base_url: str = "https://local.archive/",
        gzip: bool = True,
    ) -> dict[str, Any]:
        try:
            count = pack_warc_files(
                dest_path,
                [Path(p) for p in file_paths],
                base_url=base_url,
                gzip=gzip,
            )
            return {"ok": True, "count": count, "dest": dest_path}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def run_eidos_async(
        self,
        op: str,
        html_text: str,
        mode: str = "auto",
        strict_eidos: bool = False,
        context_json: str = "",
        model_json: str = "",
        distill_format: str = "html",
    ) -> dict[str, Any]:
        def worker() -> None:
            ok, data, text, elapsed = run_eidos_operation(
                op,
                html_text,
                mode=mode,
                strict_eidos=strict_eidos,
                context_json=context_json,
                model_json=model_json,
                distill_format=distill_format,
            )
            model_val = data.get("model") if ok and isinstance(data, dict) else None
            model_str = (
                model_val
                if isinstance(model_val, str)
                else (json.dumps(model_val, indent=2, ensure_ascii=False) if model_val else "")
            )
            self.emit(
                "eidos:result",
                {"ok": ok, "text": text, "elapsed_ms": elapsed, "model": model_str},
            )

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True}
