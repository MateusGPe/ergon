"""Best-effort bidirectional .dsl -> XselDocumentAST parser with RawDslNode fallback."""

from __future__ import annotations

import re

from ergon.visual.ast_model import (
    ChildNode,
    PipeChainNode,
    PipeStepNode,
    RawDslNode,
    SCOPE_SELECTOR_STEPS,
    STEP_REGISTRY,
    ScopeGroupNode,
    XselDocumentAST,
    XselPipelineAST,
    resolve_step_name,
)

_LET_RE = re.compile(r"^let\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$", re.DOTALL)
_PIPE_HEADER_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*)\s*(:=|=|:)\s*(?:Scraper(?:Py)?\s*\([^)]*\)\s*(.*)|((?:\.\s*|\|\s*|\|>\s*|\$|select\s*\().*))$",
    re.DOTALL,
)
_DECL_START_RE = re.compile(
    r"^(?:let\s+[A-Za-z_][A-Za-z0-9_]*\s*=|"
    r"pipe\s+[A-Za-z_][A-Za-z0-9_]*\s*=|"
    r"[A-Za-z_][A-Za-z0-9_]*\s*(?::=|=|:)\s*(?:Scraper(?:Py)?\s*\(|\.\s*[A-Za-z_$]|\|>?\s*[A-Za-z_$@]))"
)
_STEP_CALL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$", re.DOTALL)
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_ATTR_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_INDEX_SHORTHAND_RE = re.compile(r"^\[\s*(-?\d+)\s*\]$")
_BARE_BLOCK_STEPS = frozenset({"finalize", "tee", "branch"})


def _unquote(text: str) -> str:
    s = text.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        inner = s[1:-1]
        if s[0] == '"':
            return inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner.replace("\\'", "'").replace("\\\\", "\\")
    return s


def _skip_comment(text: str, i: int) -> int:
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


def _skip_ws_and_comments(text: str, i: int) -> int:
    n = len(text)
    while i < n:
        if text[i] in " \t\r\n":
            i += 1
            continue
        after = _skip_comment(text, i)
        if after != i:
            i = after
            continue
        break
    return i


def _split_top_level(text: str, sep: str) -> list[str]:
    """Split text by `sep` outside quotes, comments, and ()/[]/{}."""
    parts: list[str] = []
    start = 0
    i = 0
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
        after_comment = _skip_comment(text, i)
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
        elif (
            depth_paren == 0
            and depth_brack == 0
            and depth_brace == 0
            and text.startswith(sep, i)
        ):
            parts.append(text[start:i])
            i += len(sep)
            start = i
            continue
        i += 1

    parts.append(text[start:])
    return parts


def _split_top_level_statements(text: str) -> list[tuple[str, bool]]:
    """Split DSL source into top-level statements separated by ';' or new declarations."""
    stmts: list[tuple[str, bool]] = []
    start = 0
    i = 0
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
        after_comment = _skip_comment(text, i)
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
            if ch == ";":
                stmts.append((text[start:i], True))
                i += 1
                start = i
                continue
            if ch == "\n":
                next_pos = _skip_ws_and_comments(text, i + 1)
                if next_pos < n and _DECL_START_RE.match(text[next_pos:]):
                    chunk = text[start:i]
                    if chunk.strip():
                        stmts.append((chunk, False))
                    start = i + 1
                    i = start
                    continue
        i += 1

    if start < n:
        tail = text[start:]
        if tail.strip():
            stmts.append((tail, False))
    return stmts


def _find_matching_brace(text: str, open_idx: int) -> int:
    """Return index of matching '}' for '{' at open_idx, or -1."""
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
        after_comment = _skip_comment(text, i)
        if after_comment != i:
            i = after_comment
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _find_arrow_output(text: str) -> tuple[str, str]:
    """Split trailing `-> "key"`, `>> "key"`, or `as "key"` outside quotes/brackets."""
    quote: str | None = None
    depth_paren = depth_brack = depth_brace = 0
    last_arrow = -1
    last_len = 0
    j = 0
    n = len(text)
    while j < n:
        ch = text[j]
        if quote is not None:
            if ch == "\\" and j + 1 < n:
                j += 2
                continue
            if ch == quote:
                quote = None
            j += 1
            continue
        after_comment = _skip_comment(text, j)
        if after_comment != j:
            j = after_comment
            continue
        if ch in ('"', "'"):
            quote = ch
            j += 1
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
            if text.startswith("->", j) or text.startswith(">>", j):
                last_arrow = j
                last_len = 2
                j += 2
                continue
            if text.startswith("as", j):
                prev_ok = j == 0 or text[j - 1] in " \t\r\n|)"
                after_as = j + 2
                if prev_ok and after_as < n and text[after_as] in " \t":
                    k = after_as
                    while k < n and text[k] in " \t":
                        k += 1
                    if k < n and text[k] in ('"', "'"):
                        last_arrow = j
                        last_len = 2
                        j += 2
                        continue
        j += 1

    if last_arrow == -1:
        return text, ""
    left = text[:last_arrow].strip()
    right = _unquote(text[last_arrow + last_len :].strip())
    return left, right


def _parse_step(raw_step: str) -> PipeStepNode:
    s = raw_step.strip()
    if not s:
        return PipeStepNode(step="custom", raw_args="")

    # Attribute shorthand: @href, @"data-sku", @'href', @("href")
    if s.startswith("@"):
        rest = s[1:].strip()
        if (
            len(rest) >= 2
            and rest[0] == rest[-1]
            and rest[0] in ('"', "'")
        ):
            return PipeStepNode(step="attr", args={"attr_name": _unquote(rest)})
        if rest.startswith("(") and rest.endswith(")"):
            inner = rest[1:-1].strip()
            if inner and len(_split_top_level(inner, ",")) == 1:
                return PipeStepNode(step="attr", args={"attr_name": _unquote(inner)})
        if _ATTR_IDENT_RE.match(rest):
            return PipeStepNode(step="attr", args={"attr_name": rest})
        return PipeStepNode(step="custom", raw_args=s)

    # Index shorthand: [0], [2], [-1]
    m_idx = _INDEX_SHORTHAND_RE.match(s)
    if m_idx:
        idx = int(m_idx.group(1))
        if idx == -1:
            return PipeStepNode(step="last", args={"count": 1})
        if idx >= 0:
            return PipeStepNode(step="nth", args={"index": idx})
        return PipeStepNode(step="custom", raw_args=s)

    # Bare identifier shorthand (e.g. `clean`, `trim`, `strip`)
    if _IDENT_RE.match(s):
        canonical = resolve_step_name(s)
        if canonical is not None and canonical != "custom":
            spec = STEP_REGISTRY[canonical]
            return PipeStepNode(step=canonical, args={a.name: a.default for a in spec.args})

    m = _STEP_CALL_RE.match(s)
    if not m:
        return PipeStepNode(step="custom", raw_args=s)

    raw_name, args_str = m.group(1), m.group(2).strip()
    canonical = resolve_step_name(raw_name)
    if canonical is None or canonical == "custom":
        return PipeStepNode(step="custom", raw_args=s)

    spec = STEP_REGISTRY[canonical]
    parsed_args: dict[str, object] = {a.name: a.default for a in spec.args}
    if not args_str:
        return PipeStepNode(step=canonical, args=parsed_args)

    raw_items = [item.strip() for item in _split_top_level(args_str, ",") if item.strip()]
    pos_idx = 0
    for item in raw_items:
        # Check named arg: key=value (outside quotes/brackets)
        eq_parts = _split_top_level(item, "=")
        if len(eq_parts) == 2 and _IDENT_RE.match(eq_parts[0].strip()):
            arg_key = eq_parts[0].strip()
            arg_val = eq_parts[1].strip()
            matching = next((a for a in spec.args if a.name == arg_key), None)
            if matching is None:
                # Unknown named arg -> preserve verbatim
                return PipeStepNode(step="custom", raw_args=s)
            parsed_args[matching.name] = _coerce_arg_value(matching.type, arg_val)
            continue

        if pos_idx >= len(spec.args):
            return PipeStepNode(step="custom", raw_args=s)
        arg_spec = spec.args[pos_idx]
        parsed_args[arg_spec.name] = _coerce_arg_value(arg_spec.type, item)
        pos_idx += 1

    return PipeStepNode(step=canonical, args=parsed_args)


def _coerce_arg_value(arg_type: str, raw: str) -> object:
    val = raw.strip()
    if arg_type == "bool":
        return val.lower() == "true"
    if arg_type == "int":
        try:
            return int(val)
        except ValueError:
            return val
    if arg_type == "float":
        try:
            return float(val)
        except ValueError:
            return val
    if arg_type == "raw":
        return val
    if arg_type == "list":
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            items = [_unquote(p.strip()) for p in _split_top_level(inner, ",") if p.strip()]
            return ", ".join(items)
        return _unquote(val)
    return _unquote(val)


def _split_chain_steps(text: str) -> list[tuple[str, bool]]:
    """Split a pipe chain on `|>`, `|`, and `??` outside quotes/comments/brackets.

    Returns (segment_text, is_default_shorthand) tuples.
    """
    parts: list[tuple[str, bool]] = []
    start = 0
    is_default = False
    i = 0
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
        after_comment = _skip_comment(text, i)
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
            if text.startswith("|>", i):
                seg = text[start:i].strip()
                if seg:
                    parts.append((seg, is_default))
                is_default = False
                i += 2
                start = i
                continue
            if ch == "|":
                seg = text[start:i].strip()
                if seg:
                    parts.append((seg, is_default))
                is_default = False
                i += 1
                start = i
                continue
            if text.startswith("??", i):
                seg = text[start:i].strip()
                if seg:
                    parts.append((seg, is_default))
                is_default = True
                i += 2
                start = i
                continue
        i += 1

    seg = text[start:].strip()
    if seg:
        parts.append((seg, is_default))
    return parts


def _parse_pipe_chain(text: str) -> PipeChainNode | RawDslNode:
    s = text.strip()
    if not s:
        return RawDslNode(text="")
    if s.startswith("#") or s.startswith("//") or s.startswith("/*"):
        return RawDslNode(text=s)
    # Multiline raw expressions with triple quotes stay raw to stay lossless
    if "\n" in s and '"""' in s:
        return RawDslNode(text=s)

    chain_part, output_key = _find_arrow_output(s)
    if chain_part.startswith("|>"):
        chain_part = chain_part[2:].strip()
    elif chain_part.startswith("|"):
        chain_part = chain_part[1:].strip()
    step_items = _split_chain_steps(chain_part)
    if not step_items:
        return RawDslNode(text=s)
    steps: list[PipeStepNode] = []
    for st, is_default in step_items:
        if is_default:
            steps.append(PipeStepNode(step="default", args={"default_value": _unquote(st)}))
        else:
            steps.append(_parse_step(st))
    return PipeChainNode(steps=steps, output_key=output_key)


def _is_scope_start_at(block: str, i: int) -> bool:
    """Return True if a scoped block (`select(...) {`, `finalize {`, etc.) starts at index i."""
    remaining = block[i:]
    m_scope = re.match(
        r"^(?:(?:\|>|\.|[|])\s*)?(\$|[A-Za-z_][A-Za-z0-9_]*)\s*\(",
        remaining,
    )
    if m_scope and m_scope.group(1) in SCOPE_SELECTOR_STEPS:
        open_paren = i + m_scope.end() - 1
        j = open_paren
        n = len(block)
        dp = 0
        quote: str | None = None
        while j < n:
            ch = block[j]
            if quote is not None:
                if ch == "\\" and j + 1 < n:
                    j += 2
                    continue
                if ch == quote:
                    quote = None
                j += 1
                continue
            if ch in ('"', "'"):
                quote = ch
            elif ch == "(":
                dp += 1
            elif ch == ")":
                dp -= 1
                if dp == 0:
                    break
            j += 1
        if j < n and dp == 0:
            after_paren = j + 1
            while after_paren < n and block[after_paren] in " \t\r\n":
                after_paren += 1
            if after_paren < n and block[after_paren] == "{":
                return True

    m_bare = re.match(
        r"^(?:(?:\|>|\.|[|])\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\{",
        remaining,
    )
    if m_bare and m_bare.group(1) in _BARE_BLOCK_STEPS:
        return True

    return False


def _parse_children_block(block: str) -> list[ChildNode]:
    children: list[ChildNode] = []
    i = 0
    n = len(block)
    pending_lines: list[str] = []

    def flush_pending() -> None:
        raw = "\n".join(pending_lines).strip()
        pending_lines.clear()
        if not raw:
            return
        parsed = _parse_pipe_chain(raw)
        if isinstance(parsed, RawDslNode):
            if parsed.text.strip():
                children.append(parsed)
        else:
            children.append(parsed)

    while i < n:
        # Skip leading blank lines between blocks
        while i < n and block[i] in " \t\r\n":
            i += 1
        if i >= n:
            break

        # Comment line or block comment
        after_comment = _skip_comment(block, i)
        if after_comment != i:
            flush_pending()
            comment = block[i:after_comment].rstrip()
            i = after_comment
            if i < n and block[i] == "\n":
                i += 1
            if comment.strip():
                children.append(RawDslNode(text=comment))
            continue

        remaining = block[i:]

        # Bare block step: finalize { ... }, tee { ... }, branch { ... }
        m_bare = re.match(r"^(?:(?:\|>|\.|[|])\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\{", remaining)
        if m_bare and m_bare.group(1) in _BARE_BLOCK_STEPS:
            open_brace = i + m_bare.end() - 1
            close_brace = _find_matching_brace(block, open_brace)
            if close_brace != -1:
                flush_pending()
                inner_block = block[open_brace + 1 : close_brace]
                inner_children = _parse_children_block(inner_block)
                children.append(
                    ScopeGroupNode(
                        selector_step=m_bare.group(1),
                        selector_arg="",
                        children=inner_children,
                    )
                )
                i = close_brace + 1
                continue

        # Scoped block with parens: .sel("...") { ... } or | $("...") { ... }
        m_scope = re.match(
            r"^(?:(?:\|>|\.|[|])\s*)?(\$|[A-Za-z_][A-Za-z0-9_]*)\s*\(",
            remaining,
        )
        if m_scope and m_scope.group(1) in SCOPE_SELECTOR_STEPS:
            open_paren = i + m_scope.end() - 1
            j = open_paren
            dp = 0
            quote: str | None = None
            while j < n:
                ch = block[j]
                if quote is not None:
                    if ch == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if ch == quote:
                        quote = None
                    j += 1
                    continue
                if ch in ('"', "'"):
                    quote = ch
                elif ch == "(":
                    dp += 1
                elif ch == ")":
                    dp -= 1
                    if dp == 0:
                        break
                j += 1
            if j < n and dp == 0:
                after_paren = j + 1
                while after_paren < n and block[after_paren] in " \t\r\n":
                    after_paren += 1
                if after_paren < n and block[after_paren] == "{":
                    close_brace = _find_matching_brace(block, after_paren)
                    if close_brace != -1:
                        flush_pending()
                        sel_step = m_scope.group(1)
                        raw_sel_args = block[open_paren + 1 : j].strip()
                        # Preserve multi-arg selector expressions cleanly, unquote single strings
                        sel_arg = _unquote(raw_sel_args) if len(_split_top_level(raw_sel_args, ",")) == 1 else raw_sel_args
                        inner_block = block[after_paren + 1 : close_brace]
                        inner_children = _parse_children_block(inner_block)
                        children.append(
                            ScopeGroupNode(
                                selector_step=sel_step,
                                selector_arg=sel_arg,
                                children=inner_children,
                            )
                        )
                        i = close_brace + 1
                        continue

        # Otherwise collect one logical pipe chain (respecting quotes/parens/braces)
        stmt_start = i
        dp = db = dbr = 0
        quote = None
        while i < n:
            ch = block[i]
            if quote is not None:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == quote:
                    quote = None
                i += 1
                continue
            if ch in ('"', "'"):
                quote = ch
                i += 1
                continue
            if ch == "(":
                dp += 1
            elif ch == ")" and dp > 0:
                dp -= 1
            elif ch == "[":
                db += 1
            elif ch == "]" and db > 0:
                db -= 1
            elif ch == "{":
                dbr += 1
            elif ch == "}" and dbr > 0:
                dbr -= 1
            elif ch == "\n" and dp == 0 and db == 0 and dbr == 0:
                # Peek ahead at next non-space token
                k = i + 1
                while k < n and block[k] in " \t":
                    k += 1
                if k < n:
                    if block.startswith("->", k):
                        i += 1
                        continue
                    # Group continuation lines starting with `|` into the same chain
                    # unless the previous line ended with `-> "..."`, the next line starts a scope block,
                    # or the next line starts a new DOM extraction chain (find/find_all/xpath/text/attr).
                    prev_so_far = block[stmt_start:i].rstrip()
                    _, prev_key = _find_arrow_output(prev_so_far)
                    m_next_step = re.match(r"(?:\|>|\|)\s*([A-Za-z_][A-Za-z0-9_]*)\b", block[k:])
                    next_is_attr_start = bool(re.match(r"(?:\|>|\|)\s*@", block[k:]))
                    next_is_field_start = next_is_attr_start or bool(
                        m_next_step
                        and m_next_step.group(1) in {"find", "find_all", "xpath", "xpath3", "text", "attr", "zip_keys"}
                    )
                    if block[k] == "|" and not prev_key and not next_is_field_start and not _is_scope_start_at(block, k):
                        i += 1
                        continue
                break
            i += 1

        stmt = block[stmt_start:i].strip()
        if i < n and block[i] == "\n":
            i += 1
        if stmt:
            pending_lines.append(stmt)
            flush_pending()

    flush_pending()
    return children


def parse_dsl_to_ast(text: str) -> XselDocumentAST:
    """Parse xsel2 DSL text into an XselDocumentAST without dropping unrecognized code."""
    if not text or not text.strip():
        return XselDocumentAST()

    variables: list[tuple[str, str]] = []
    prelude: list[RawDslNode] = []
    pipelines: list[XselPipelineAST] = []

    raw_statements = _split_top_level_statements(text)
    for raw_stmt, has_semi in raw_statements:
        stripped = raw_stmt.strip()
        if not stripped:
            continue

        leading_comments: list[str] = []
        pos = 0
        sn = len(stripped)
        while pos < sn:
            while pos < sn and stripped[pos] in " \t\r\n":
                pos += 1
            after_c = _skip_comment(stripped, pos)
            if after_c != pos:
                comment_txt = stripped[pos:after_c].rstrip()
                if comment_txt.strip():
                    leading_comments.append(comment_txt)
                pos = after_c
                continue
            break
        if leading_comments:
            prelude.append(RawDslNode(text="\n".join(leading_comments)))
        body = stripped[pos:].strip()
        if not body:
            continue

        m_let = _LET_RE.match(body)
        if m_let:
            var_name = m_let.group(1).strip()
            var_val = m_let.group(2).strip()
            if (
                len(var_val) >= 2
                and var_val[0] == '"'
                and var_val[-1] == '"'
                and "\n" not in var_val
                and '\\"' not in var_val
            ):
                var_val = var_val[1:-1]
            variables.append((var_name, var_val))
            continue

        m_pipe = _PIPE_HEADER_RE.match(body)
        if m_pipe:
            pname = m_pipe.group(1)
            op = m_pipe.group(2)
            assign_op = op if op in ("=", ":=") else "="
            rest = (m_pipe.group(3) if m_pipe.group(3) is not None else (m_pipe.group(4) or "")).strip()
            root_children = _parse_children_block(rest) if rest else []
            pipelines.append(
                XselPipelineAST(
                    pipeline_name=pname,
                    root_children=root_children,
                    trailing_semicolon=has_semi,
                    assign_op=assign_op,
                )
            )
            continue

        suffix = ";" if has_semi else ""
        prelude.append(RawDslNode(text=body + suffix))

    if not pipelines:
        pipelines.append(XselPipelineAST())

    return XselDocumentAST(
        variables=variables,
        prelude=prelude,
        pipelines=pipelines,
    )
