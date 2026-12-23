"""Syntax highlighting palettes and regex tokenizers for Ergon IDE."""

from __future__ import annotations

import re
from pathlib import Path

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#15171c",
        "fg": "#c8cdd6",
        "gutter_bg": "#191c22",
        "gutter_fg": "#5c6473",
        "gutter_active_fg": "#e2e6ee",
        "cursor": "#60a5fa",
        "select_bg": "#2b3240",
        "line_highlight": "#1d2128",
        "bracket_bg": "#384152",
        "search_bg": "#5a4618",
        "search_active_bg": "#9a6700",
        "error_line_bg": "#3a1e22",
        "border": "#2a2f3a",
        "comment": "#5c6370",
        "string": "#98c379",
        "keyword": "#c678dd",
        "type": "#e5c07b",
        "function": "#61afef",
        "number": "#d19a66",
        "operator": "#56b6c2",
        "atom": "#d19a66",
        "tag": "#e06c75",
        "attr": "#d19a66",
        "key": "#e06c75",
        "error": "#ff6b6b",
    },
    "light": {
        "bg": "#ffffff",
        "fg": "#1f2937",
        "gutter_bg": "#f4f5f7",
        "gutter_fg": "#8a919e",
        "gutter_active_fg": "#111827",
        "cursor": "#2563eb",
        "select_bg": "#dbeafe",
        "line_highlight": "#f5f7fa",
        "bracket_bg": "#d1fae5",
        "search_bg": "#fef08a",
        "search_active_bg": "#f59e0b",
        "error_line_bg": "#fee2e2",
        "border": "#d4d8df",
        "comment": "#6a737d",
        "string": "#22863a",
        "keyword": "#a626a4",
        "type": "#986801",
        "function": "#005cc5",
        "number": "#b76b01",
        "operator": "#0184bc",
        "atom": "#b76b01",
        "tag": "#d73a49",
        "attr": "#6f42c1",
        "key": "#005cc5",
        "error": "#cf222e",
    },
}

_DSL_KEYWORDS = (
    r"\b(?:let|pipe|use|include|finalize|tee|branch|each|when_exists|"
    r"unless_exists|when_match|skip_if_exists|skip_if_empty|abort_if_exists|"
    r"as)\b"
)
_DSL_ATOMS = r"\b(?:true|false|null)\b"
_DSL_TYPES = (
    r"\b(?:Scraper|ScraperPy|Value|InsertMode|Text|OwnText|Attribute|"
    r"ElementExists|AttributeExists|Adjacent|Default|Overwrite|"
    r"AppendToList|UniqueSuffix|Merge)\b"
)

_DSL_TOKEN_RE = re.compile(
    rf"""
    (?P<comment>/\*[\s\S]*?\*/|//[^\n]*|\#[^\n]*)
    | (?P<string>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')
    | (?P<keyword>{_DSL_KEYWORDS})
    | (?P<atom>{_DSL_ATOMS})
    | (?P<type>{_DSL_TYPES})
    | (?P<number>\b-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\b)
    | (?P<operator>->|>>|\?\?|:=|\||\$|@)
    | (?P<function>\b[A-Za-z_][A-Za-z0-9_]*(?=\s*\())
    """,
    re.VERBOSE,
)

_HTML_TOKEN_RE = re.compile(
    r"""
    (?P<comment><!--[\s\S]*?-->)
    | (?P<tag></?[A-Za-z][A-Za-z0-9:-]*|/?>)
    | (?P<string>"[^"]*"|'[^']*')
    | (?P<attr>\b[A-Za-z_:][A-Za-z0-9_.:-]*(?=\s*=))
    | (?P<atom>&[A-Za-z0-9#]+;)
    """,
    re.VERBOSE,
)

_JSON_TOKEN_RE = re.compile(
    r"""
    (?P<key>"(?:\\.|[^"\\])*"(?=\s*:))
    | (?P<string>"(?:\\.|[^"\\])*")
    | (?P<atom>\b(?:true|false|null)\b)
    | (?P<number>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
    """,
    re.VERBOSE,
)

_JS_TOKEN_RE = re.compile(
    r"""
    (?P<comment>//[^\n]*|/\*[\s\S]*?\*/)
    | (?P<string>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)
    | (?P<keyword>\b(?:const|let|var|function|return|if|else|for|while|new|try|catch|throw|async|await|typeof|in|of)\b)
    | (?P<atom>\b(?:true|false|null|undefined|NaN)\b)
    | (?P<function>[A-Za-z_$][A-Za-z0-9_$]*(?=\s*\())
    | (?P<number>-?\d+(?:\.\d+)?)
    """,
    re.VERBOSE,
)

REGEX_BY_LANG: dict[str, re.Pattern[str]] = {
    "dsl": _DSL_TOKEN_RE,
    "html": _HTML_TOKEN_RE,
    "xml": _HTML_TOKEN_RE,
    "json": _JSON_TOKEN_RE,
    "js": _JS_TOKEN_RE,
}

SYNTAX_TAGS = (
    "comment",
    "string",
    "keyword",
    "type",
    "function",
    "number",
    "operator",
    "atom",
    "tag",
    "attr",
    "key",
)


def pick_mono_font() -> tuple[str, int]:
    """Pick a crisp monospace font available on Linux."""
    return ("DejaVu Sans Mono", 10)


def detect_lang(path: Path | None, fallback: str = "text") -> str:
    if path is None:
        return fallback
    ext = path.suffix.lower()
    if ext == ".dsl":
        return "dsl"
    if ext in (".html", ".htm", ".xhtml"):
        return "html"
    if ext in (".xml", ".svg", ".rss", ".atom"):
        return "xml"
    if ext in (".json", ".ndjson", ".jsonl"):
        return "json"
    if ext in (".js", ".mjs", ".cjs"):
        return "js"
    return fallback
