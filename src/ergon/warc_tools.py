"""WARC / WACZ inspection, scraping, and packing helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import scraperpy as sp

DEFAULT_CONTENT_TYPES = "text/html,application/xhtml+xml,application/xml,text/xml"
_EXT_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".xhtml": "application/xhtml+xml; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


def _require_warc() -> None:
    if not sp.HAS_WARC:
        raise RuntimeError("WARC support is not available in this xsel2 build.")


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
    content_types: str = DEFAULT_CONTENT_TYPES,
    url_prefix: str = "",
    host: str = "",
    max_records: int = 200,
) -> list[WarcRecordSummary]:
    _require_warc()
    with sp.WarcReader(
        path,
        warc_types=warc_types,
        status_codes=status_codes,
        content_types=content_types,
        url_prefix=url_prefix,
        host=host,
        max_records=max_records,
    ) as reader:
        return [
            WarcRecordSummary(
                index=idx,
                warc_type=rec.warc_type,
                url=rec.url,
                status=rec.status,
                content_type=rec.content_type,
                content_length=rec.content_length,
                date=rec.date,
            )
            for idx, rec in enumerate(reader)
        ]


def read_warc_record_text(
    path: str,
    target_index: int,
    *,
    warc_types: str = "response,resource",
    status_codes: str = "2xx",
    content_types: str = DEFAULT_CONTENT_TYPES,
    url_prefix: str = "",
    host: str = "",
    max_records: int = 500,
) -> tuple[str, str]:
    _require_warc()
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
    config: Any,
    *,
    warc_types: str = "response,resource",
    status_codes: str = "2xx",
    content_types: str = DEFAULT_CONTENT_TYPES,
    url_prefix: str = "",
    host: str = "",
    max_records: int = 100,
    strict: bool = False,
) -> list[Any]:
    from ergon.engine import build_scrapers

    _require_warc()
    compiled, all_names = build_scrapers(dsl_text, config)
    if config.scraper_name and config.scraper_name in compiled:
        target: Any = compiled[config.scraper_name]
    elif len(all_names) == 1:
        target = compiled[all_names[0]]
    else:
        target = compiled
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
        return list(it)


def pack_warc_files(
    out_path: str,
    inputs: list[Path],
    *,
    base_url: str = "file://",
    gzip: bool | None = None,
) -> int:
    _require_warc()
    count = 0
    with sp.WarcWriter(out_path, gzip=gzip) as writer:
        for fpath in inputs:
            if not fpath.is_file():
                continue
            ctype = _EXT_CONTENT_TYPES.get(fpath.suffix.lower(), "application/octet-stream")
            url = f"{base_url.rstrip('/')}/{fpath.name}"
            writer.write_resource(url, ctype, fpath.read_bytes())
            count += 1
        writer.flush()
    return count
