"""Batch file discovery, classification, coverage metrics, export, and execution."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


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


def format_json(data: Any, *, compact: bool = False, indent: int = 2) -> str:
    if compact:
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(data, ensure_ascii=False, indent=indent)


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


def _batch_record_dict(item: BatchItemResult) -> dict[str, Any]:
    record: dict[str, Any] = {
        "file": item.path,
        "ok": item.ok,
        "status": classify_batch_item(item),
        "data": item.data,
    }
    if item.error:
        record["error"] = item.error
    return record


def compute_field_coverage(results: list[BatchItemResult]) -> list[tuple[str, int, int]]:
    """Compute (field, populated_count, total_dict_items) across OK dict results."""
    dict_items = [r.data for r in results if r.ok and isinstance(r.data, dict)]
    total = len(dict_items)
    if total == 0:
        return []
    keys: set[str] = set()
    for d in dict_items:
        keys.update(str(k) for k in d.keys())
    counts: list[tuple[str, int, int]] = [
        (k, sum(1 for d in dict_items if k in d and not is_empty_extraction(d[k])), total)
        for k in sorted(keys)
    ]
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
            payload = r.data if r.ok else {"_error": r.error, "file": r.path}
            (output_path / dest_name).write_text(
                format_json(payload, compact=compact, indent=indent),
                encoding="utf-8",
            )
            written += 1
        return written

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_format == "ndjson":
        lines = [json.dumps(_batch_record_dict(r), ensure_ascii=False) for r in results]
        output_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return len(results)

    if output_format == "json_array":
        payload = [_batch_record_dict(r) for r in results]
        output_path.write_text(format_json(payload, compact=compact, indent=indent), encoding="utf-8")
        return len(results)

    if output_format == "json_object":
        payload_obj = {r.path: (r.data if r.ok else {"_error": r.error}) for r in results}
        output_path.write_text(format_json(payload_obj, compact=compact, indent=indent), encoding="utf-8")
        return len(results)

    raise ValueError(f"Unsupported batch output format: {output_format}")


def run_batch(
    dsl_text: str,
    files: list[Path],
    config: Any,
    *,
    max_workers: int = 0,
    output_format: str = "ndjson",
    output_path: Path | None = None,
    on_progress: Callable[[int, int, BatchItemResult], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> list[BatchItemResult]:
    """Run DSL or quick selector across multiple HTML/XML files concurrently."""
    from ergon.engine import run_pipeline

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
            elapsed = (time.perf_counter() - t0) * 1000.0
            if not res.ok:
                return BatchItemResult(path=str(fpath), ok=False, error=res.error_message, elapsed_ms=elapsed)
            return BatchItemResult(path=str(fpath), ok=True, data=res.output_data, elapsed_ms=elapsed)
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
