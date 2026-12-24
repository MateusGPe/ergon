"""Pure serialization, config-parsing, and geometry helpers for ApiBridge."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from ergon.engine import (
    BatchItemResult,
    EngineResult,
    JsMockEntry,
    RunConfig,
    classify_batch_item,
    format_json,
)


def try_call(fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Run a bridge action and normalize raised exceptions to `{"ok": False, "error": ...}`."""
    try:
        return fn()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def engine_result_to_dict(result: EngineResult, *, compact: bool = False) -> dict[str, Any]:
    return {
        "ok": result.ok,
        "output_data": result.output_data,
        "output_text": (
            format_json(result.output_data, compact=compact)
            if result.ok
            else (result.error_message or result.output_text)
        ),
        "elapsed_ms": result.elapsed_ms,
        "metrics": dict(result.metrics),
        "errors": list(result.errors),
        "js_debug_report": result.js_debug_report,
        "js_needed_mocks": list(result.js_needed_mocks),
        "js_shim_state": result.js_shim_state,
        "scraper_names": list(result.scraper_names),
        "error_message": result.error_message,
        "summary_label": result.summary_label,
    }


def batch_item_to_dict(item: BatchItemResult) -> dict[str, Any]:
    status = classify_batch_item(item)
    preview = item.error if not item.ok else format_json(item.data, compact=True)[:220]
    return {
        "path": item.path,
        "name": Path(item.path).name,
        "ok": item.ok,
        "status": status,
        "data": item.data,
        "error": item.error,
        "elapsed_ms": item.elapsed_ms,
        "preview": preview,
    }


def config_from_dict(data: dict[str, Any] | None, fallback: RunConfig) -> RunConfig:
    if not isinstance(data, dict):
        return fallback
    raw_mocks = data.get("js_mocks")
    if isinstance(raw_mocks, list):
        mocks = [JsMockEntry.from_dict(m) for m in raw_mocks if isinstance(m, dict)]
    else:
        mocks = list(fallback.js_mocks)
    return RunConfig.from_dict(data, mocks=mocks)


def parse_geometry(geometry: str) -> tuple[int, int]:
    try:
        size_part = geometry.split("+", 1)[0].split("-", 1)[0]
        w_str, h_str = size_part.lower().split("x", 1)
        w, h = int(w_str), int(h_str)
        if w >= 600 and h >= 400:
            return w, h
    except Exception:
        pass
    return 1520, 920
