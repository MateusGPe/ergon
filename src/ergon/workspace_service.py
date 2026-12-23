"""Pure-Python workspace filesystem service for Ergon."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

IGNORED_NAMES: frozenset[str] = frozenset(
    {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache", ".pytest_cache"}
)


def file_icon_kind(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".dsl":
        return "dsl"
    if ext in (".html", ".htm", ".xhtml"):
        return "html"
    if ext == ".xml":
        return "xml"
    if ext in (".json", ".ndjson"):
        return "json"
    if ext in (".warc", ".gz", ".zst", ".wacz"):
        return "warc"
    if ext == ".js":
        return "js"
    return "file"


def list_directory(
    directory: Path,
    *,
    filter_text: str = "",
    depth: int = 0,
    max_filter_depth: int = 2,
) -> list[dict[str, Any]]:
    """Return sorted directory entries suitable for a lazy tree view."""
    if not directory.is_dir():
        return []
    filt = filter_text.strip().lower()
    try:
        entries = sorted(
            directory.iterdir(),
            key=lambda p: (not p.is_dir(), p.name.lower()),
        )
    except OSError:
        return []

    result: list[dict[str, Any]] = []
    for p in entries:
        if p.name in IGNORED_NAMES:
            continue
        is_dir = p.is_dir()
        if filt and not is_dir and filt not in p.name.lower():
            continue
        if is_dir and filt and depth < max_filter_depth:
            try:
                has_match = any(
                    filt in child.name.lower() for child in p.rglob("*") if child.is_file()
                )
            except OSError:
                has_match = False
            if not has_match:
                continue
        item: dict[str, Any] = {
            "name": p.name,
            "path": str(p.resolve()),
            "is_dir": is_dir,
            "kind": "dir" if is_dir else file_icon_kind(p),
        }
        if is_dir and filt and depth < max_filter_depth:
            item["children"] = list_directory(
                p,
                filter_text=filt,
                depth=depth + 1,
                max_filter_depth=max_filter_depth,
            )
        result.append(item)
    return result


def read_text_file(path: Path) -> str:
    return path.resolve().read_text(encoding="utf-8", errors="replace")


def write_text_file(path: Path, content: str) -> None:
    resolved = path.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(content, encoding="utf-8")


def create_file(parent: Path, name: str) -> Path:
    clean = name.strip()
    if not clean or "/" in clean or "\\" in clean:
        raise ValueError(f"Invalid file name: {name!r}")
    dest = parent.resolve() / clean
    dest.touch(exist_ok=False)
    return dest


def create_folder(parent: Path, name: str) -> Path:
    clean = name.strip()
    if not clean or "/" in clean or "\\" in clean:
        raise ValueError(f"Invalid folder name: {name!r}")
    dest = parent.resolve() / clean
    dest.mkdir(parents=True, exist_ok=False)
    return dest


def rename_entry(path: Path, new_name: str) -> Path:
    clean = new_name.strip()
    if not clean or "/" in clean or "\\" in clean:
        raise ValueError(f"Invalid name: {new_name!r}")
    src = path.resolve()
    dest = src.parent / clean
    src.rename(dest)
    return dest


def delete_entry(path: Path) -> None:
    target = path.resolve()
    if target.is_dir():
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()
