"""DSL scraper-name extraction helpers."""

from __future__ import annotations

import re

_SCRAPER_RE = re.compile(
    r"^[ \t]*([A-Za-z_][A-Za-z0-9_]*)[ \t]*:?=[ \t]*Scraper[ \t]*\(",
    re.MULTILINE,
)


def strip_comments_and_strings(dsl: str) -> str:
    """Replace comments and string literals with spaces, preserving newlines."""
    out: list[str] = []
    i = 0
    n = len(dsl)

    while i < n:
        ch = dsl[i]
        nxt = dsl[i + 1] if i + 1 < n else ""

        if ch == "/" and nxt == "*":
            out.extend((" ", " "))
            i += 2
            while i < n and not (dsl[i] == "*" and i + 1 < n and dsl[i + 1] == "/"):
                out.append("\n" if dsl[i] == "\n" else " ")
                i += 1
            if i < n:
                out.extend((" ", " "))
                i += 2
            continue

        if (ch == "/" and nxt == "/") or ch == "#":
            while i < n and dsl[i] != "\n":
                out.append(" ")
                i += 1
            continue

        if ch in ('"', "'"):
            is_triple = i + 2 < n and dsl[i + 1] == ch and dsl[i + 2] == ch
            delim = ch * 3 if is_triple else ch
            out.extend(" " * len(delim))
            i += len(delim)
            while i < n:
                if not is_triple and dsl[i] == "\\" and i + 1 < n:
                    out.append(" ")
                    out.append("\n" if dsl[i + 1] == "\n" else " ")
                    i += 2
                    continue
                if is_triple:
                    if dsl.startswith(delim, i):
                        out.extend(" " * len(delim))
                        i += len(delim)
                        break
                elif dsl[i] == ch:
                    out.append(" ")
                    i += 1
                    break
                elif dsl[i] == "\n":
                    break
                out.append("\n" if dsl[i] == "\n" else " ")
                i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def extract_scrapers(dsl: str) -> list[str]:
    """Extract unique top-level `<name> = Scraper(...)` identifiers in order."""
    cleaned = strip_comments_and_strings(dsl)
    seen: set[str] = set()
    scrapers: list[str] = []
    for match in _SCRAPER_RE.finditer(cleaned):
        name = match.group(1)
        if name not in seen:
            seen.add(name)
            scrapers.append(name)
    return scrapers
