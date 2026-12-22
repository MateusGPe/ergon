"""In-process xsel2 (scraperpy) execution engine for Ergon IDE."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import scraperpy as sp

from ergon.cli_sync import extract_scrapers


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
    value: str = ""  # JSON text for value, JS code for fn, body for fetch
    status: int = 200  # fetch only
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


def format_json(data: Any, *, compact: bool = False, indent: int = 2) -> str:
    if compact:
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(data, ensure_ascii=False, indent=indent)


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

    if sp.HAS_QUICKJS:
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


@dataclass
class BatchItemResult:
    path: str
    ok: bool
    data: Any = None
    error: str = ""
    elapsed_ms: float = 0.0


_IGNORED_SCAN_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "node_modules",
    ".mypy_cache",
    ".pytest_cache",
}


def is_empty_extraction(data: Any) -> bool:
    """Return True when extracted data is null, blank, or recursively empty."""
    if data is None:
        return True
    if isinstance(data, str):
        return data.strip() == ""
    if isinstance(data, (list, tuple)):
        return len(data) == 0 or all(is_empty_extraction(v) for v in data)
    if isinstance(data, dict):
        return len(data) == 0 or all(is_empty_extraction(v) for v in data.values())
    return False


def classify_batch_item(item: BatchItemResult) -> str:
    """Classify a batch result as 'failed', 'empty', or 'ok'."""
    if not item.ok:
        return "failed"
    if is_empty_extraction(item.data):
        return "empty"
    return "ok"


def compute_field_coverage(results: list[BatchItemResult]) -> list[tuple[str, int, int]]:
    """Compute (field, populated_count, total_dict_items) across OK dict results."""
    dict_items = [r.data for r in results if r.ok and isinstance(r.data, dict)]
    total = len(dict_items)
    if total == 0:
        return []
    keys: set[str] = set()
    for d in dict_items:
        keys.update(str(k) for k in d.keys())
    counts: list[tuple[str, int, int]] = []
    for k in sorted(keys):
        populated = sum(1 for d in dict_items if k in d and not is_empty_extraction(d[k]))
        counts.append((k, populated, total))
    counts.sort(key=lambda t: (-t[1], t[0]))
    return counts


def _split_globs(raw: str) -> list[str]:
    return [tok for tok in re.split(r"[\s,;]+", raw.strip()) if tok]


def discover_folder_files(
    folder: Path,
    *,
    patterns: str = "*.html, *.htm, *.xhtml, *.xml",
    recursive: bool = True,
    exclude: str = "",
) -> list[Path]:
    """Discover matching files in a folder using glob patterns and exclusions."""
    if not folder.is_dir():
        return []
    pats = _split_globs(patterns) or ["*.html", "*.htm", "*.xhtml", "*.xml"]
    excl = _split_globs(exclude)
    root = folder.resolve()
    seen: set[Path] = set()
    found: list[Path] = []

    for pat in pats:
        it = root.rglob(pat) if recursive else root.glob(pat)
        for p in it:
            try:
                if not p.is_file():
                    continue
                rel = p.relative_to(root)
            except (OSError, ValueError):
                continue
            if any(part in _IGNORED_SCAN_DIRS for part in rel.parts[:-1]):
                continue
            rel_posix = rel.as_posix()
            if excl and any(
                fnmatch.fnmatch(p.name, ex) or fnmatch.fnmatch(rel_posix, ex)
                for ex in excl
            ):
                continue
            resolved = p.resolve()
            if resolved not in seen:
                seen.add(resolved)
                found.append(resolved)

    found.sort()
    return found


def export_batch_results(
    results: list[BatchItemResult],
    output_format: str,
    output_path: Path,
    *,
    compact: bool = False,
    indent: int = 2,
) -> int:
    """Export batch results as ndjson, json_array, json_object, or out_dir."""
    if output_format == "out_dir":
        output_path.mkdir(parents=True, exist_ok=True)
        used_names: dict[str, int] = {}
        written = 0
        for r in results:
            stem = Path(r.path).stem or "item"
            count = used_names.get(stem, 0)
            used_names[stem] = count + 1
            dest_name = f"{stem}.json" if count == 0 else f"{stem}_{count}.json"
            dest = output_path / dest_name
            payload = r.data if r.ok else {"_error": r.error, "file": r.path}
            dest.write_text(
                format_json(payload, compact=compact, indent=indent),
                encoding="utf-8",
            )
            written += 1
        return written

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_format == "ndjson":
        lines = [
            json.dumps(
                {
                    "file": r.path,
                    "ok": r.ok,
                    "status": classify_batch_item(r),
                    "data": r.data,
                    **({"error": r.error} if r.error else {}),
                },
                ensure_ascii=False,
            )
            for r in results
        ]
        output_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(results)

    if output_format == "json_array":
        payload = [
            {
                "file": r.path,
                "ok": r.ok,
                "status": classify_batch_item(r),
                "data": r.data,
                **({"error": r.error} if r.error else {}),
            }
            for r in results
        ]
        output_path.write_text(
            format_json(payload, compact=compact, indent=indent),
            encoding="utf-8",
        )
        return len(results)

    if output_format == "json_object":
        payload_obj = {
            r.path: (r.data if r.ok else {"_error": r.error})
            for r in results
        }
        output_path.write_text(
            format_json(payload_obj, compact=compact, indent=indent),
            encoding="utf-8",
        )
        return len(results)

    raise ValueError(f"Unsupported batch output format: {output_format}")


def run_batch(
    dsl_text: str,
    files: list[Path],
    config: RunConfig,
    *,
    max_workers: int = 0,
    output_format: str = "ndjson",  # "ndjson" | "json_array" | "json_object" | "out_dir"
    output_path: Path | None = None,
    on_progress: Callable[[int, int, BatchItemResult], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> list[BatchItemResult]:
    """Run DSL or quick selector across multiple HTML/XML files concurrently."""
    workers = max_workers if max_workers > 0 else max(1, min(os.cpu_count() or 2, 8))
    results: list[BatchItemResult] = []
    total = len(files)

    def process_one(fpath: Path) -> BatchItemResult:
        t0 = time.perf_counter()
        if cancel_event and cancel_event.is_set():
            return BatchItemResult(path=str(fpath), ok=False, error="Cancelled")
        try:
            html_text = fpath.read_text(encoding="utf-8", errors="replace")
            res = run_pipeline(dsl_text, html_text, config)
            if not res.ok:
                return BatchItemResult(
                    path=str(fpath),
                    ok=False,
                    error=res.error_message,
                    elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return BatchItemResult(
                path=str(fpath),
                ok=True,
                data=res.output_data,
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )
        except Exception as exc:
            return BatchItemResult(
                path=str(fpath),
                ok=False,
                error=str(exc),
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(process_one, p) for p in files]
        for fut in as_completed(futs):
            item = fut.result()
            results.append(item)
            done += 1
            if on_progress is not None:
                on_progress(done, total, item)
            if cancel_event and cancel_event.is_set():
                break

    if output_path is not None:
        export_batch_results(
            results,
            output_format,
            output_path,
            compact=config.compact,
            indent=config.json_indent,
        )

    return results


# ------------------------------------------------------------------ Query tools


def eval_query(
    mode: str,
    input_text: str,
    expression: str,
    *,
    is_json_input: bool = True,
) -> tuple[bool, str]:
    """Run JMESPath, JSONPath, JSON Schema validation, or Aho-Corasick search."""
    try:
        if mode == "jmespath":
            data = json.loads(input_text) if is_json_input else input_text
            res = sp.jmespath_eval(data, expression)
            return True, json.dumps(res, ensure_ascii=False, indent=2)
        if mode == "jsonpath":
            data = json.loads(input_text) if is_json_input else input_text
            res = sp.jsonpath_query(data, expression)
            return True, json.dumps(res, ensure_ascii=False, indent=2)
        if mode == "json_schema":
            data = json.loads(input_text)
            schema = json.loads(expression)
            valid, errs = sp.json_schema_validate(data, schema)
            return valid, json.dumps({"valid": valid, "errors": errs}, ensure_ascii=False, indent=2)
        if mode == "aho":
            ac = sp.AhoCorasick()
            patterns = [ln.strip() for ln in expression.splitlines() if ln.strip()]
            for p in patterns:
                ac.add_pattern(p)
            ac.build()
            matches = ac.search(input_text)
            formatted = [
                {"start": start, "end": end, "pattern": pat, "pattern_id": pid}
                for start, end, pat, pid in matches
            ]
            return True, json.dumps(
                {
                    "pattern_count": ac.pattern_count(),
                    "match_count": len(formatted),
                    "has_all": ac.has_all(input_text),
                    "matches": formatted,
                },
                ensure_ascii=False,
                indent=2,
            )
        if mode == "parse_js":
            res = sp.parse_js(input_text, simplify=True)
            return True, json.dumps(res, ensure_ascii=False, indent=2)
        return False, f"Unknown query mode: {mode}"
    except Exception as exc:
        return False, str(exc)


# ------------------------------------------------------------------ WARC / WACZ


@dataclass(frozen=True)
class WarcRecordSummary:
    index: int
    warc_type: str
    url: str
    status: int
    content_type: str
    content_length: int
    date: str


def list_warc_records(
    path: str,
    *,
    warc_types: str = "response,resource",
    status_codes: str = "2xx",
    content_types: str = "text/html,application/xhtml+xml,application/xml,text/xml",
    url_prefix: str = "",
    host: str = "",
    max_records: int = 200,
) -> list[WarcRecordSummary]:
    if not sp.HAS_WARC:
        raise RuntimeError("WARC support is not available in this xsel2 build.")
    summaries: list[WarcRecordSummary] = []
    with sp.WarcReader(
        path,
        warc_types=warc_types,
        status_codes=status_codes,
        content_types=content_types,
        url_prefix=url_prefix,
        host=host,
        max_records=max_records,
    ) as reader:
        for idx, rec in enumerate(reader):
            summaries.append(
                WarcRecordSummary(
                    index=idx,
                    warc_type=rec.warc_type,
                    url=rec.url,
                    status=rec.status,
                    content_type=rec.content_type,
                    content_length=rec.content_length,
                    date=rec.date,
                )
            )
    return summaries


def read_warc_record_text(
    path: str,
    target_index: int,
    *,
    warc_types: str = "response,resource",
    status_codes: str = "2xx",
    content_types: str = "text/html,application/xhtml+xml,application/xml,text/xml",
    url_prefix: str = "",
    host: str = "",
    max_records: int = 500,
) -> tuple[str, str]:
    if not sp.HAS_WARC:
        raise RuntimeError("WARC support is not available in this xsel2 build.")
    with sp.WarcReader(
        path,
        warc_types=warc_types,
        status_codes=status_codes,
        content_types=content_types,
        url_prefix=url_prefix,
        host=host,
        max_records=max_records,
    ) as reader:
        for idx, rec in enumerate(reader):
            if idx == target_index:
                return rec.url, rec.text
    raise IndexError(f"Record #{target_index} not found.")


def run_warc_scrape(
    path: str,
    dsl_text: str,
    config: RunConfig,
    *,
    warc_types: str = "response,resource",
    status_codes: str = "2xx",
    content_types: str = "text/html,application/xhtml+xml,application/xml,text/xml",
    url_prefix: str = "",
    host: str = "",
    max_records: int = 100,
    strict: bool = False,
) -> list[Any]:
    if not sp.HAS_WARC:
        raise RuntimeError("WARC support is not available in this xsel2 build.")
    compiled, all_names = build_scrapers(dsl_text, config)
    target: Any
    if config.scraper_name and config.scraper_name in compiled:
        target = compiled[config.scraper_name]
    elif len(all_names) == 1:
        target = compiled[all_names[0]]
    else:
        target = compiled
    results: list[Any] = []
    with sp.scrape_warc(
        path,
        target,
        warc_types=warc_types,
        status_codes=status_codes,
        content_types=content_types,
        url_prefix=url_prefix,
        host=host,
        max_records=max_records,
        strict=strict,
        include_metadata=True,
    ) as it:
        for row in it:
            results.append(row)
    return results


def pack_warc_files(
    out_path: str,
    inputs: list[Path],
    *,
    base_url: str = "file://",
    gzip: bool | None = None,
) -> int:
    if not sp.HAS_WARC:
        raise RuntimeError("WARC support is not available in this xsel2 build.")
    count = 0
    with sp.WarcWriter(out_path, gzip=gzip) as writer:
        for fpath in inputs:
            if not fpath.is_file():
                continue
            ext = fpath.suffix.lower()
            ctype = {
                ".html": "text/html; charset=utf-8",
                ".htm": "text/html; charset=utf-8",
                ".xml": "application/xml; charset=utf-8",
                ".xhtml": "application/xhtml+xml; charset=utf-8",
                ".json": "application/json; charset=utf-8",
            }.get(ext, "application/octet-stream")
            url = f"{base_url.rstrip('/')}/{fpath.name}"
            writer.write_resource(url, ctype, fpath.read_bytes())
            count += 1
        writer.flush()
    return count


# ------------------------------------------------------------------ Eidos Lab


def run_eidos_operation(
    operation: str,  # "fit" | "extract" | "distill"
    html_text: str,
    *,
    mode: str = "auto",
    top_k: int = 3,
    similarity: float = 0.65,
    normalize: bool = True,
    base_url: str = "",
    strict_eidos: bool = False,
    context_json: str = "",
    model_json: str = "",
    distill_format: str = "html",
    max_instances: int = 2,
    max_bytes: int = 16384,
) -> tuple[bool, Any, str, float]:
    if not sp.HAS_EIDOS:
        return False, None, "Eidos support is not available in this xsel2 build.", 0.0
    t0 = time.perf_counter()
    try:
        context: dict[str, Any] | None = None
        if context_json.strip():
            context = json.loads(context_json)
        s = sp.ScraperPy()
        s.set_strict_eidos(strict_eidos)
        s.set_error_policy(sp.ErrorPolicy.CollectErrors)
        if operation == "fit":
            s.eidos_fit(
                key="records",
                mode=mode,
                top_k=top_k,
                similarity=similarity,
                normalize=normalize,
                base_url=base_url,
                context=context,
                strict=strict_eidos,
                diag_key="diag",
                save_model_key="model",
            )
        elif operation == "extract":
            if not model_json.strip():
                raise ValueError("Provide a saved Eidos model JSON to run eidos_extract.")
            s.eidos_extract(
                model=model_json,
                key="records",
                normalize=normalize,
                base_url=base_url,
                strict=strict_eidos,
                diag_key="diag",
            )
        elif operation == "distill":
            s.eidos_distill(
                key="distilled",
                format=distill_format,
                top_k=top_k,
                max_instances=max_instances,
                max_bytes=max_bytes,
                context=context,
            )
        else:
            raise ValueError(f"Unknown Eidos operation: {operation}")
        data = s.from_string(html_text)
        elapsed = (time.perf_counter() - t0) * 1000.0
        return True, data, format_json(data, compact=False, indent=2), elapsed
    except Exception as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        return False, None, str(exc), elapsed
