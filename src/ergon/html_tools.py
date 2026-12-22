"""Lightweight real-world HTML helpers for Ergon IDE."""

from __future__ import annotations

import html
import re
import tempfile
import webbrowser
from html.parser import HTMLParser
from pathlib import Path

_VOID_TAGS = frozenset({
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
})
_RAW_TAGS = frozenset({"script", "style", "pre", "textarea"})
_OPEN_TAG_RE = re.compile(r"<[A-Za-z][A-Za-z0-9:-]*\b")
_SCRIPT_TAG_RE = re.compile(r"<script\b", re.IGNORECASE)
_RAW_BLOCK_RE = re.compile(r"(<(script|style|pre|textarea)\b[^>]*>[\s\S]*?</\2\s*>)", re.IGNORECASE)
_INTER_TAG_WS_RE = re.compile(r">\s+<")


def format_byte_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def html_stats(text: str) -> dict[str, int | str]:
    """Return lightweight size/tag/script/line stats for an HTML/XML buffer."""
    num_bytes = len(text.encode("utf-8", errors="ignore"))
    tags = len(_OPEN_TAG_RE.findall(text))
    scripts = len(_SCRIPT_TAG_RE.findall(text))
    lines = text.count("\n") + (1 if text else 0)
    return {
        "bytes": num_bytes,
        "size_label": format_byte_size(num_bytes),
        "tags": tags,
        "scripts": scripts,
        "lines": lines,
    }


def _format_attrs(attrs: list[tuple[str, str | None]]) -> str:
    if not attrs:
        return ""
    parts: list[str] = []
    for k, v in attrs:
        if v is None:
            parts.append(k)
        else:
            escaped = html.escape(v, quote=True)
            parts.append(f'{k}="{escaped}"')
    return " " + " ".join(parts)


class _PrettyHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.lines: list[str] = []
        self._depth = 0
        self._raw_tag: str | None = None
        self._raw_buf: list[str] = []

    def _indent(self) -> str:
        return "  " * self._depth

    def handle_decl(self, decl: str) -> None:
        self.lines.append(f"{self._indent()}<!{decl}>")

    def handle_comment(self, data: str) -> None:
        self.lines.append(f"{self._indent()}<!--{data}-->")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_low = tag.lower()
        rendered = f"<{tag}{_format_attrs(attrs)}>"
        if self._raw_tag is not None:
            self._raw_buf.append(rendered)
            return
        if tag_low in _RAW_TAGS:
            self._raw_tag = tag_low
            self._raw_buf = [f"{self._indent()}{rendered}"]
            return
        self.lines.append(f"{self._indent()}{rendered}")
        if tag_low not in _VOID_TAGS:
            self._depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        rendered = f"<{tag}{_format_attrs(attrs)} />"
        if self._raw_tag is not None:
            self._raw_buf.append(rendered)
            return
        self.lines.append(f"{self._indent()}{rendered}")

    def handle_endtag(self, tag: str) -> None:
        tag_low = tag.lower()
        if self._raw_tag is not None:
            self._raw_buf.append(f"</{tag}>")
            if tag_low == self._raw_tag:
                self.lines.append("".join(self._raw_buf))
                self._raw_tag = None
                self._raw_buf = []
            return
        if tag_low in _VOID_TAGS:
            return
        self._depth = max(0, self._depth - 1)
        self.lines.append(f"{self._indent()}</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._raw_tag is not None:
            self._raw_buf.append(data)
            return
        stripped = data.strip()
        if stripped:
            self.lines.append(f"{self._indent()}{stripped}")

    def handle_entityref(self, name: str) -> None:
        tok = f"&{name};"
        if self._raw_tag is not None:
            self._raw_buf.append(tok)
        elif self.lines:
            self.lines[-1] += tok
        else:
            self.lines.append(f"{self._indent()}{tok}")

    def handle_charref(self, name: str) -> None:
        tok = f"&#{name};"
        if self._raw_tag is not None:
            self._raw_buf.append(tok)
        elif self.lines:
            self.lines[-1] += tok
        else:
            self.lines.append(f"{self._indent()}{tok}")

    def get_output(self) -> str:
        if self._raw_buf:
            self.lines.append("".join(self._raw_buf))
            self._raw_buf = []
        return "\n".join(self.lines)


def format_html_pretty(text: str) -> str:
    """Pretty-print HTML with 2-space indentation while preserving raw tag bodies."""
    if not text.strip():
        return text
    parser = _PrettyHtmlParser()
    parser.feed(text)
    parser.close()
    return parser.get_output()


def minify_html(text: str) -> str:
    """Minify inter-tag whitespace while preserving <script>/<style>/<pre>/<textarea>."""
    if not text.strip():
        return ""
    raw_blocks: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        idx = len(raw_blocks)
        raw_blocks.append(match.group(1))
        return f"\x00RAW_{idx}\x00"

    stripped = _RAW_BLOCK_RE.sub(_stash, text)
    stripped = re.sub(r"[ \t\r\n]+", " ", stripped.strip())
    stripped = _INTER_TAG_WS_RE.sub("><", stripped)
    stripped = re.sub(r">\s+", ">", stripped)
    stripped = re.sub(r"\s+<", "<", stripped)

    for idx, block in enumerate(raw_blocks):
        stripped = stripped.replace(f"\x00RAW_{idx}\x00", block)
    return stripped


def open_html_in_browser(text: str, path: Path | None = None) -> Path:
    """Open HTML file directly if it exists on disk, else write a temp preview file."""
    if path is not None and path.is_file():
        target = path.resolve()
    else:
        target = Path(tempfile.gettempdir()) / "ergon_preview.html"
        target.write_text(text, encoding="utf-8")
    webbrowser.open(target.as_uri())
    return target
