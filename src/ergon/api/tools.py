"""Query, Debug Trace, WARC, and Eidos tool methods for ApiBridge."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any

import scraperpy as sp

from ergon.api_helpers import config_from_dict
from ergon.engine import (
    eval_query,
    format_json,
    list_warc_records,
    pack_warc_files,
    read_warc_record_text,
    run_eidos_operation,
    run_warc_scrape,
)


class ToolsMixin:
    """Secondary workbench panels: Query, Step Trace, WARC, and Eidos."""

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
