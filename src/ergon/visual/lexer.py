"""Low-level DSL lexical scanning helpers shared by the visual parser."""

from __future__ import annotations

import re
from typing import Iterator

DECL_START_RE = re.compile(
    r"^(?:let\s+[A-Za-z_][A-Za-z0-9_]*\s*=|"
    r"pipe\s+[A-Za-z_][A-Za-z0-9_]*\s*=|"
    r"[A-Za-z_][A-Za-z0-9_]*\s*(?::=|=|:)\s*(?:Scraper(?:Py)?\s*\(|\.\s*[A-Za-z_$]|\|>?\s*[A-Za-z_$@]))"
)


def unquote(text: str) -> str:
    """Strip matching surrounding single/double quotes and unescape inner quotes."""
    s = text.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        inner = s[1:-1]
        if s[0] == '"':
            return inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner.replace("\\'", "'").replace("\\\\", "\\")
    return s


def skip_comment(text: str, i: int) -> int:
    """If a comment starts at index i, return index right after it; otherwise return i."""
    n = len(text)
    if i >= n:
        return i
    if text[i] == "#" or (text[i] == "/" and i + 1 < n and text[i + 1] == "/"):
        eol = text.find("\n", i)
        return n if eol == -1 else eol
    if text[i] == "/" and i + 1 < n and text[i + 1] == "*":
        end = text.find("*/", i + 2)
        return n if end == -1 else end + 2
    return i


def skip_ws_and_comments(text: str, i: int) -> int:
    """Advance past ASCII whitespace and line/block comments starting at index i."""
    n = len(text)
    while i < n:
        if text[i] in " \t\r\n":
            i += 1
            continue
        after = skip_comment(text, i)
        if after != i:
            i = after
            continue
        break
    return i


def iter_top_level(text: str, start: int = 0) -> Iterator[int]:
    """Yield indices in `text` at depth 0, outside quotes and comments."""
    i = start
    n = len(text)
    depth_paren = depth_brack = depth_brace = 0
    quote: str | None = None

    while i < n:
        ch = text[i]
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        after_comment = skip_comment(text, i)
        if after_comment != i:
            i = after_comment
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            continue
        if ch == "(":
            depth_paren += 1
        elif ch == ")" and depth_paren > 0:
            depth_paren -= 1
        elif ch == "[":
            depth_brack += 1
        elif ch == "]" and depth_brack > 0:
            depth_brack -= 1
        elif ch == "{":
            depth_brace += 1
        elif ch == "}" and depth_brace > 0:
            depth_brace -= 1
        elif depth_paren == 0 and depth_brack == 0 and depth_brace == 0:
            yield i
        i += 1


def find_matching_delim(
    text: str,
    open_idx: int,
    open_ch: str,
    close_ch: str,
    *,
    skip_comments: bool = True,
) -> int:
    """Return index of matching `close_ch` for `open_ch` at `open_idx`, or -1."""
    i = open_idx
    n = len(text)
    depth = 0
    quote: str | None = None

    while i < n:
        ch = text[i]
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if skip_comments:
            after_comment = skip_comment(text, i)
            if after_comment != i:
                i = after_comment
                continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def split_top_level(text: str, sep: str) -> list[str]:
    """Split text by `sep` outside quotes, comments, and ()/[]/{}."""
    parts: list[str] = []
    start = 0
    skip_until = 0
    sep_len = len(sep)
    for i in iter_top_level(text):
        if i < skip_until:
            continue
        if text.startswith(sep, i):
            parts.append(text[start:i])
            skip_until = i + sep_len
            start = skip_until
    parts.append(text[start:])
    return parts


def split_top_level_statements(text: str) -> list[tuple[str, bool]]:
    """Split DSL source into top-level statements separated by ';' or new declarations."""
    stmts: list[tuple[str, bool]] = []
    start = 0
    n = len(text)
    skip_until = 0

    for i in iter_top_level(text):
        if i < skip_until:
            continue
        ch = text[i]
        if ch == ";":
            stmts.append((text[start:i], True))
            skip_until = i + 1
            start = skip_until
        elif ch == "\n":
            next_pos = skip_ws_and_comments(text, i + 1)
            if next_pos < n and DECL_START_RE.match(text[next_pos:]):
                chunk = text[start:i]
                if chunk.strip():
                    stmts.append((chunk, False))
                skip_until = i + 1
                start = skip_until

    if start < n:
        tail = text[start:]
        if tail.strip():
            stmts.append((tail, False))
    return stmts


def find_arrow_output(text: str) -> tuple[str, str]:
    """Split trailing `-> "key"`, `>> "key"`, or `as "key"` outside quotes/brackets."""
    n = len(text)
    last_arrow = -1
    last_len = 0
    skip_until = 0

    for j in iter_top_level(text):
        if j < skip_until:
            continue
        if text.startswith("->", j) or text.startswith(">>", j):
            last_arrow = j
            last_len = 2
            skip_until = j + 2
        elif text.startswith("as", j):
            prev_ok = j == 0 or text[j - 1] in " \t\r\n|)"
            after_as = j + 2
            if prev_ok and after_as < n and text[after_as] in " \t":
                k = after_as
                while k < n and text[k] in " \t":
                    k += 1
                if k < n and text[k] in ('"', "'"):
                    last_arrow = j
                    last_len = 2
                    skip_until = j + 2

    if last_arrow == -1:
        return text, ""
    left = text[:last_arrow].strip()
    right = unquote(text[last_arrow + last_len :].strip())
    return left, right


def split_chain_steps(text: str) -> list[tuple[str, bool]]:
    """Split a pipe chain on `|>`, `|`, and `??` outside quotes/comments/brackets.

    Returns (segment_text, is_default_shorthand) tuples.
    """
    parts: list[tuple[str, bool]] = []
    start = 0
    is_default = False
    skip_until = 0

    for i in iter_top_level(text):
        if i < skip_until:
            continue
        if text.startswith("|>", i):
            seg = text[start:i].strip()
            if seg:
                parts.append((seg, is_default))
            is_default = False
            skip_until = i + 2
            start = skip_until
        elif text[i] == "|":
            seg = text[start:i].strip()
            if seg:
                parts.append((seg, is_default))
            is_default = False
            skip_until = i + 1
            start = skip_until
        elif text.startswith("??", i):
            seg = text[start:i].strip()
            if seg:
                parts.append((seg, is_default))
            is_default = True
            skip_until = i + 2
            start = skip_until

    seg = text[start:].strip()
    if seg:
        parts.append((seg, is_default))
    return parts
