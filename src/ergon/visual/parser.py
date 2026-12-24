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
from ergon.visual.lexer import (
    find_arrow_output,
    find_matching_delim,
    iter_top_level,
    skip_comment,
    split_chain_steps,
    split_top_level,
    split_top_level_statements,
    unquote,
)

_LET_RE = re.compile(r"^let\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$", re.DOTALL)
_PIPE_HEADER_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*)\s*(:=|=|:)\s*(?:Scraper(?:Py)?\s*\([^)]*\)\s*(.*)|((?:\.\s*|\|\s*|\|>\s*|\$|select\s*\().*))$",
    re.DOTALL,
)
_STEP_CALL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$", re.DOTALL)
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_ATTR_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_INDEX_SHORTHAND_RE = re.compile(r"^\[\s*(-?\d+)\s*\]$")
_BARE_BLOCK_RE = re.compile(r"^(?:(?:\|>|\.|[|])\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\{")
_SCOPE_CALL_RE = re.compile(r"^(?:(?:\|>|\.|[|])\s*)?(\$|[A-Za-z_][A-Za-z0-9_]*)\s*\(")
_BARE_BLOCK_STEPS = frozenset({"finalize", "tee", "branch"})
_FIELD_START_STEPS = frozenset({"find", "find_all", "xpath", "xpath3", "text", "attr", "zip_keys"})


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
            items = [unquote(p.strip()) for p in split_top_level(inner, ",") if p.strip()]
            return ", ".join(items)
        return unquote(val)
    return unquote(val)


def _parse_step(raw_step: str) -> PipeStepNode:
    s = raw_step.strip()
    if not s:
        return PipeStepNode(step="custom", raw_args="")

    # Attribute shorthand: @href, @"data-sku", @'href', @("href")
    if s.startswith("@"):
        rest = s[1:].strip()
        if len(rest) >= 2 and rest[0] == rest[-1] and rest[0] in ('"', "'"):
            return PipeStepNode(step="attr", args={"attr_name": unquote(rest)})
        if rest.startswith("(") and rest.endswith(")"):
            inner = rest[1:-1].strip()
            if inner and len(split_top_level(inner, ",")) == 1:
                return PipeStepNode(step="attr", args={"attr_name": unquote(inner)})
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

    raw_items = [item.strip() for item in split_top_level(args_str, ",") if item.strip()]
    pos_idx = 0
    for item in raw_items:
        eq_parts = split_top_level(item, "=")
        if len(eq_parts) == 2 and _IDENT_RE.match(eq_parts[0].strip()):
            arg_key = eq_parts[0].strip()
            matching = next((a for a in spec.args if a.name == arg_key), None)
            if matching is None:
                return PipeStepNode(step="custom", raw_args=s)
            parsed_args[matching.name] = _coerce_arg_value(matching.type, eq_parts[1].strip())
            continue

        if pos_idx >= len(spec.args):
            return PipeStepNode(step="custom", raw_args=s)
        arg_spec = spec.args[pos_idx]
        parsed_args[arg_spec.name] = _coerce_arg_value(arg_spec.type, item)
        pos_idx += 1

    return PipeStepNode(step=canonical, args=parsed_args)


def _parse_pipe_chain(text: str) -> PipeChainNode | RawDslNode:
    s = text.strip()
    if not s or s.startswith(("#", "//", "/*")):
        return RawDslNode(text=s)
    if "\n" in s and '"""' in s:
        return RawDslNode(text=s)

    chain_part, output_key = find_arrow_output(s)
    if chain_part.startswith("|>"):
        chain_part = chain_part[2:].strip()
    elif chain_part.startswith("|"):
        chain_part = chain_part[1:].strip()
    step_items = split_chain_steps(chain_part)
    if not step_items:
        return RawDslNode(text=s)

    steps = [
        PipeStepNode(step="default", args={"default_value": unquote(st)})
        if is_default
        else _parse_step(st)
        for st, is_default in step_items
    ]
    return PipeChainNode(steps=steps, output_key=output_key)


def _match_scope_call(block: str, i: int) -> tuple[str, int, int, int] | None:
    """Match `select(...) {` starting at `i`.

    Returns (selector_step, open_paren, close_paren, open_brace) or None.
    """
    m = _SCOPE_CALL_RE.match(block[i:])
    if not m or m.group(1) not in SCOPE_SELECTOR_STEPS:
        return None
    open_paren = i + m.end() - 1
    close_paren = find_matching_delim(block, open_paren, "(", ")", skip_comments=False)
    if close_paren == -1:
        return None
    after = close_paren + 1
    n = len(block)
    while after < n and block[after] in " \t\r\n":
        after += 1
    if after < n and block[after] == "{":
        return m.group(1), open_paren, close_paren, after
    return None


def _is_scope_start_at(block: str, i: int) -> bool:
    """Return True if a scoped block (`select(...) {`, `finalize {`, etc.) starts at index i."""
    if _match_scope_call(block, i) is not None:
        return True
    m_bare = _BARE_BLOCK_RE.match(block[i:])
    return bool(m_bare and m_bare.group(1) in _BARE_BLOCK_STEPS)


def _consume_chain_end(block: str, stmt_start: int) -> int:
    """Scan forward from `stmt_start` to the end of one logical pipe chain."""
    n = len(block)
    for i in iter_top_level(block, start=stmt_start):
        if block[i] != "\n":
            continue
        k = i + 1
        while k < n and block[k] in " \t":
            k += 1
        if k < n:
            if block.startswith("->", k):
                continue
            prev_so_far = block[stmt_start:i].rstrip()
            _, prev_key = find_arrow_output(prev_so_far)
            m_next_step = re.match(r"(?:\|>|\|)\s*([A-Za-z_][A-Za-z0-9_]*)\b", block[k:])
            next_is_attr_start = bool(re.match(r"(?:\|>|\|)\s*@", block[k:]))
            next_is_field_start = next_is_attr_start or bool(
                m_next_step and m_next_step.group(1) in _FIELD_START_STEPS
            )
            if (
                block[k] == "|"
                and not prev_key
                and not next_is_field_start
                and not _is_scope_start_at(block, k)
            ):
                continue
        return i
    return n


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
        if not isinstance(parsed, RawDslNode) or parsed.text.strip():
            children.append(parsed)

    while i < n:
        while i < n and block[i] in " \t\r\n":
            i += 1
        if i >= n:
            break

        after_comment = skip_comment(block, i)
        if after_comment != i:
            flush_pending()
            comment = block[i:after_comment].rstrip()
            i = after_comment + (1 if after_comment < n and block[after_comment] == "\n" else 0)
            if comment.strip():
                children.append(RawDslNode(text=comment))
            continue

        # Bare block step: finalize { ... }, tee { ... }, branch { ... }
        m_bare = _BARE_BLOCK_RE.match(block[i:])
        if m_bare and m_bare.group(1) in _BARE_BLOCK_STEPS:
            open_brace = i + m_bare.end() - 1
            close_brace = find_matching_delim(block, open_brace, "{", "}")
            if close_brace != -1:
                flush_pending()
                children.append(
                    ScopeGroupNode(
                        selector_step=m_bare.group(1),
                        selector_arg="",
                        children=_parse_children_block(block[open_brace + 1 : close_brace]),
                    )
                )
                i = close_brace + 1
                continue

        # Scoped block with parens: .sel("...") { ... } or | $("...") { ... }
        scope_match = _match_scope_call(block, i)
        if scope_match is not None:
            sel_step, open_paren, close_paren, open_brace = scope_match
            close_brace = find_matching_delim(block, open_brace, "{", "}")
            if close_brace != -1:
                flush_pending()
                raw_sel_args = block[open_paren + 1 : close_paren].strip()
                sel_arg = (
                    unquote(raw_sel_args)
                    if len(split_top_level(raw_sel_args, ",")) == 1
                    else raw_sel_args
                )
                children.append(
                    ScopeGroupNode(
                        selector_step=sel_step,
                        selector_arg=sel_arg,
                        children=_parse_children_block(block[open_brace + 1 : close_brace]),
                    )
                )
                i = close_brace + 1
                continue

        # Otherwise collect one logical pipe chain (respecting quotes/parens/braces)
        end = _consume_chain_end(block, i)
        stmt = block[i:end].strip()
        i = end + (1 if end < n and block[end] == "\n" else 0)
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

    for raw_stmt, has_semi in split_top_level_statements(text):
        stripped = raw_stmt.strip()
        if not stripped:
            continue

        leading_comments: list[str] = []
        pos = 0
        sn = len(stripped)
        while pos < sn:
            while pos < sn and stripped[pos] in " \t\r\n":
                pos += 1
            after_c = skip_comment(stripped, pos)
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
            pipelines.append(
                XselPipelineAST(
                    pipeline_name=pname,
                    root_children=_parse_children_block(rest) if rest else [],
                    trailing_semicolon=has_semi,
                    assign_op=assign_op,
                )
            )
            continue

        prelude.append(RawDslNode(text=body + (";" if has_semi else "")))

    if not pipelines:
        pipelines.append(XselPipelineAST())

    return XselDocumentAST(
        variables=variables,
        prelude=prelude,
        pipelines=pipelines,
    )
