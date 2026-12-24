"""In-process xsel2 (scraperpy) execution engine for Ergon IDE.

Batch, query/Eidos, and WARC helpers live in dedicated modules and are
re-exported here for backwards compatibility.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

import scraperpy as sp

from ergon.batch import (
    BatchItemResult,
    classify_batch_item,
    compute_field_coverage,
    discover_folder_files,
    export_batch_results,
    format_json,
    is_empty_extraction,
    run_batch,
)
from ergon.cli_sync import extract_scrapers
from ergon.query_tools import eval_query, run_eidos_operation
from ergon.warc_tools import (
    WarcRecordSummary,
    list_warc_records,
    pack_warc_files,
    read_warc_record_text,
    run_warc_scrape,
)

__all__ = [
    "BatchItemResult",
    "EngineResult",
    "FeatureFlags",
    "JsMockEntry",
    "RunConfig",
    "WarcRecordSummary",
    "build_scrapers",
    "classify_batch_item",
    "compute_field_coverage",
    "configure_scraper",
    "discover_folder_files",
    "eval_query",
    "export_batch_results",
    "format_json",
    "get_feature_flags",
    "is_empty_extraction",
    "list_warc_records",
    "pack_warc_files",
    "read_warc_record_text",
    "run_batch",
    "run_eidos_operation",
    "run_pipeline",
    "run_warc_scrape",
]


@dataclass(frozen=True)
class FeatureFlags:
    version: str
    dom_backend: str
    has_quickjs: bool
    has_eidos: bool
    has_warc: bool
    has_debug_trace: bool

    @property
    def summary(self) -> str:
        parts = [f"xsel2 {self.version} ({self.dom_backend})"]
        badges = []
        if self.has_quickjs:
            badges.append("QuickJS")
        if self.has_eidos:
            badges.append("Eidos")
        if self.has_warc:
            badges.append("WARC")
        badges.append("Debug" if self.has_debug_trace else "Debug: off")
        return f"{parts[0]}  [{' · '.join(badges)}]"


def get_feature_flags() -> FeatureFlags:
    """Return runtime feature flags reported by the installed scraperpy wheel."""
    return FeatureFlags(
        version=str(getattr(sp, "__version__", "unknown")),
        dom_backend=str(getattr(sp, "DOM_BACKEND", "unknown")),
        has_quickjs=bool(getattr(sp, "HAS_QUICKJS", False)),
        has_eidos=bool(getattr(sp, "HAS_EIDOS", False)),
        has_warc=bool(getattr(sp, "HAS_WARC", False)),
        has_debug_trace=bool(getattr(sp, "HAS_DEBUG_TRACE", False)),
    )


@dataclass
class JsMockEntry:
    kind: str  # "value" | "fn" | "fetch" | "spy"
    path: str
    value: str = ""
    status: int = 200
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "path": self.path,
            "value": self.value,
            "status": self.status,
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> JsMockEntry:
        return cls(
            kind=str(data.get("kind", "value")),
            path=str(data.get("path", "")),
            value=str(data.get("value", "")),
            status=int(data.get("status", 200)),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class RunConfig:
    mode: str = "dsl"  # "dsl" | "css" | "xpath"
    selector: str = ""
    scraper_name: str | None = None
    compact: bool = False
    json_indent: int = 2
    error_policy: str = "collect"  # "collect" | "log" | "throw"
    collect_metrics: bool = True
    strict_js: bool = False
    strict_eidos: bool = False
    max_scan_bytes: int = 0
    max_digger_tokens: int = 0
    js_timeout_ms: int = 5000
    js_memory_mb: int = 64
    js_url: str = ""
    js_browser_shims: bool = True
    js_debug_enabled: bool = False
    missing_access_mode: str = "log"  # "log" | "throw" | "auto_stub"
    js_mocks: list[JsMockEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "selector": self.selector,
            "scraper_name": self.scraper_name,
            "compact": self.compact,
            "json_indent": self.json_indent,
            "error_policy": self.error_policy,
            "collect_metrics": self.collect_metrics,
            "strict_js": self.strict_js,
            "strict_eidos": self.strict_eidos,
            "max_scan_bytes": self.max_scan_bytes,
            "max_digger_tokens": self.max_digger_tokens,
            "js_timeout_ms": self.js_timeout_ms,
            "js_memory_mb": self.js_memory_mb,
            "js_url": self.js_url,
            "js_browser_shims": self.js_browser_shims,
            "js_debug_enabled": self.js_debug_enabled,
            "missing_access_mode": self.missing_access_mode,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], mocks: list[JsMockEntry] | None = None) -> RunConfig:
        return cls(
            mode=str(data.get("mode", "dsl")),
            selector=str(data.get("selector", "")),
            scraper_name=data.get("scraper_name") or None,
            compact=bool(data.get("compact", False)),
            json_indent=int(data.get("json_indent", 2)),
            error_policy=str(data.get("error_policy", "collect")),
            collect_metrics=bool(data.get("collect_metrics", True)),
            strict_js=bool(data.get("strict_js", False)),
            strict_eidos=bool(data.get("strict_eidos", False)),
            max_scan_bytes=int(data.get("max_scan_bytes", 0)),
            max_digger_tokens=int(data.get("max_digger_tokens", 0)),
            js_timeout_ms=int(data.get("js_timeout_ms", 5000)),
            js_memory_mb=int(data.get("js_memory_mb", 64)),
            js_url=str(data.get("js_url", "")),
            js_browser_shims=bool(data.get("js_browser_shims", True)),
            js_debug_enabled=bool(data.get("js_debug_enabled", False)),
            missing_access_mode=str(data.get("missing_access_mode", "log")),
            js_mocks=list(mocks) if mocks is not None else [],
        )


@dataclass(frozen=True)
class EngineResult:
    ok: bool
    output_data: Any
    output_text: str
    elapsed_ms: float
    metrics: dict[str, int]
    errors: list[str]
    js_debug_report: dict[str, Any] | None
    js_needed_mocks: list[dict[str, Any]]
    js_shim_state: Any
    scraper_names: list[str]
    error_message: str = ""
    summary_label: str = ""


def _resolve_error_policy(name: str) -> sp.ErrorPolicy:
    if name == "throw":
        return sp.ErrorPolicy.ThrowOnError
    if name == "log":
        return sp.ErrorPolicy.LogAndContinue
    return sp.ErrorPolicy.CollectErrors


def configure_scraper(scraper: sp.ScraperPy, config: RunConfig) -> None:
    """Apply RunConfig options (policy, limits, QuickJS, Eidos) to a ScraperPy."""
    scraper.set_error_policy(_resolve_error_policy(config.error_policy))
    scraper.set_strict_js(config.strict_js)
    if config.max_scan_bytes > 0:
        scraper.set_max_scan_bytes(config.max_scan_bytes)
    if config.max_digger_tokens > 0:
        scraper.set_max_digger_tokens(config.max_digger_tokens)
    if sp.HAS_EIDOS:
        scraper.set_strict_eidos(config.strict_eidos)

    if not sp.HAS_QUICKJS:
        return

    if config.js_timeout_ms > 0:
        scraper.set_js_timeout_ms(config.js_timeout_ms)
    if config.js_memory_mb > 0:
        scraper.set_js_memory_limit(config.js_memory_mb * 1024 * 1024)
    if config.js_url.strip():
        scraper.set_js_url(config.js_url.strip())
    scraper.set_js_browser_shims(config.js_browser_shims)
    if config.js_debug_enabled or config.missing_access_mode != "log":
        scraper.set_js_debug(
            enabled=True,
            trace_calls=config.js_debug_enabled,
            trace_dom_mutations=config.js_debug_enabled,
            trace_missing_access=True,
            capture_console=config.js_debug_enabled,
            echo_console_stderr=False,
            missing_access_mode=config.missing_access_mode,
        )
    for mock in config.js_mocks:
        if not mock.enabled or not mock.path.strip():
            continue
        path = mock.path.strip()
        if mock.kind == "value":
            try:
                parsed = json.loads(mock.value) if mock.value.strip() else None
            except json.JSONDecodeError:
                parsed = mock.value
            scraper.js_mock_value(path, parsed)
        elif mock.kind == "fn":
            scraper.js_mock_fn(path, mock.value)
        elif mock.kind == "fetch":
            scraper.js_mock_fetch(path, status=mock.status, body=mock.value)
        elif mock.kind == "spy":
            scraper.add_js_spy(path)


def _merge_metrics(scrapers: dict[str, sp.ScraperPy]) -> dict[str, int]:
    merged: dict[str, int] = {}
    for s in scrapers.values():
        try:
            for k, v in s.metrics().items():
                merged[k] = merged.get(k, 0) + int(v)
        except Exception:
            continue
    return merged


def _collect_errors(scrapers: dict[str, sp.ScraperPy]) -> list[str]:
    out: list[str] = []
    for name, s in scrapers.items():
        try:
            for err in s.errors():
                out.append(f"[{name}] {err}" if len(scrapers) > 1 else str(err))
        except Exception:
            continue
    return out


def _collect_js_telemetry(
    scraper: sp.ScraperPy, config: RunConfig
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], Any]:
    if not sp.HAS_QUICKJS:
        return None, [], None
    debug_report: dict[str, Any] | None = None
    needed_mocks: list[dict[str, Any]] = []
    shim_state: Any = None
    if config.js_debug_enabled or config.missing_access_mode != "log":
        try:
            debug_report = scraper.js_debug_report()
        except Exception:
            debug_report = None
        try:
            needed_mocks = list(scraper.js_needed_mocks() or [])
        except Exception:
            needed_mocks = []
    try:
        shim_state = scraper.js_shim_state()
    except Exception:
        shim_state = None
    return debug_report, needed_mocks, shim_state


def build_scrapers(dsl_text: str, config: RunConfig) -> tuple[dict[str, sp.ScraperPy], list[str]]:
    """Compile DSL or quick selector into ScraperPy instance(s)."""
    if config.mode in ("css", "xpath"):
        sel = config.selector.strip()
        if not sel:
            raise ValueError(f"Enter a {config.mode.upper()} selector to run.")
        s = sp.ScraperPy()
        if config.mode == "css":
            s.select(sel).text().squish().set("matches")
        else:
            s.xpath(sel).squish().set("matches")
        configure_scraper(s, config)
        return {"selector": s}, ["selector"]

    if not dsl_text.strip():
        raise ValueError("DSL buffer is empty.")
    compiled = sp.parse_dsl_string(dsl_text)
    if not compiled:
        raise ValueError("No scrapers defined in DSL buffer.")
    all_names = list(compiled.keys())
    for s in compiled.values():
        configure_scraper(s, config)
    return compiled, all_names


def run_pipeline(dsl_text: str, html_text: str, config: RunConfig) -> EngineResult:
    """Execute the active DSL or quick selector against HTML text in-process."""
    t0 = time.perf_counter()
    try:
        compiled, all_names = build_scrapers(dsl_text, config)
    except Exception as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        msg = str(exc)
        return EngineResult(
            ok=False,
            output_data=None,
            output_text=msg,
            elapsed_ms=elapsed,
            metrics={},
            errors=[msg],
            js_debug_report=None,
            js_needed_mocks=[],
            js_shim_state=None,
            scraper_names=extract_scrapers(dsl_text),
            error_message=msg,
            summary_label="Parse / Compile Error",
        )

    target_name = config.scraper_name if config.scraper_name in compiled else None
    if target_name is None and len(compiled) == 1:
        target_name = all_names[0]

    active_scrapers = {target_name: compiled[target_name]} if target_name else compiled

    try:
        doc = sp.Document.from_string(html_text)
        if len(active_scrapers) == 1:
            only_name, only_scraper = next(iter(active_scrapers.items()))
            data = only_scraper.from_document(doc)
            label = f"scraper: {only_name}"
        else:
            data = {name: s.from_document(doc) for name, s in active_scrapers.items()}
            label = f"{len(active_scrapers)} scrapers"
    except Exception as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        msg = str(exc)
        metrics = _merge_metrics(active_scrapers) if config.collect_metrics else {}
        errors = _collect_errors(active_scrapers)
        if msg not in errors:
            errors.insert(0, msg)
        primary = next(iter(active_scrapers.values()))
        dbg, needed, shim = _collect_js_telemetry(primary, config)
        return EngineResult(
            ok=False,
            output_data=None,
            output_text=msg,
            elapsed_ms=elapsed,
            metrics=metrics,
            errors=errors,
            js_debug_report=dbg,
            js_needed_mocks=needed,
            js_shim_state=shim,
            scraper_names=all_names,
            error_message=msg,
            summary_label="Runtime Error",
        )

    elapsed = (time.perf_counter() - t0) * 1000.0
    metrics = _merge_metrics(active_scrapers) if config.collect_metrics else {}
    errors = _collect_errors(active_scrapers)
    primary = next(iter(active_scrapers.values()))
    dbg, needed, shim = _collect_js_telemetry(primary, config)
    out_text = format_json(data, compact=config.compact, indent=config.json_indent)
    return EngineResult(
        ok=True,
        output_data=data,
        output_text=out_text,
        elapsed_ms=elapsed,
        metrics=metrics,
        errors=errors,
        js_debug_report=dbg,
        js_needed_mocks=needed,
        js_shim_state=shim,
        scraper_names=all_names,
        summary_label=label,
    )
