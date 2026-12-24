"""Pipeline execution and batch runner methods for ApiBridge."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from ergon.api_helpers import batch_item_to_dict, config_from_dict, engine_result_to_dict
from ergon.engine import (
    BatchItemResult,
    classify_batch_item,
    compute_field_coverage,
    discover_folder_files,
    export_batch_results,
    run_batch,
    run_pipeline,
)


class ExecutionMixin:
    """Async/sync pipeline execution and batch processing API."""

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
        return {"ok": True, "files": [str(f) for f in files], "count": len(files)}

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
                    {"done": done, "total": total, "item": batch_item_to_dict(item)},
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
