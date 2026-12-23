"""Serialize XselDocumentAST to .dsl text and fluent scraperpy Python code."""

from __future__ import annotations

import re
from typing import Any

from ergon.visual.ast_model import (
    ChildNode,
    PipeChainNode,
    PipeStepNode,
    RawDslNode,
    STEP_REGISTRY,
    ScopeGroupNode,
    XselDocumentAST,
    XselPipelineAST,
)

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_BARE_BLOCK_STEPS = frozenset({"finalize", "tee", "branch"})


def _quote_dsl_str(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _format_var_value(raw: str) -> str:
    s = raw.strip()
    if not s:
        return '""'
    if (
        (s.startswith('"') and s.endswith('"') and len(s) >= 2)
        or (s.startswith("'") and s.endswith("'") and len(s) >= 2)
        or s in ("true", "false", "null")
        or (s.startswith("{") and s.endswith("}"))
        or (s.startswith("[") and s.endswith("]"))
    ):
        return s
    if re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        return s
    return _quote_dsl_str(s)


def _split_list_arg(raw: Any) -> list[str]:
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    text = str(raw or "").strip()
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def _format_step_arg(
    arg_type: str,
    value: Any,
    *,
    allow_ident: bool = False,
    var_names: set[str] | None = None,
) -> str | None:
    if arg_type == "bool":
        return "true" if bool(value) else "false"
    if arg_type == "int":
        text = str(value).strip()
        if not text:
            return None
        try:
            return str(int(text))
        except ValueError:
            return text
    if arg_type == "float":
        text = str(value).strip()
        if not text:
            return None
        try:
            return str(float(text))
        except ValueError:
            return text
    if arg_type == "raw":
        text = str(value if value is not None else "").strip()
        return text if text else None
    if arg_type == "list":
        items = _split_list_arg(value)
        if not items:
            return None
        return "[" + ", ".join(_quote_dsl_str(i) for i in items) + "]"
    if arg_type == "str":
        raw_s = "" if value is None else str(value)
        if raw_s == "":
            return None
        trimmed = raw_s.strip()
        if allow_ident and _IDENT_RE.match(trimmed):
            if var_names is None or trimmed in var_names or trimmed == "base":
                return trimmed
        return _quote_dsl_str(raw_s)
    text = str(value or "").strip()
    if not text:
        return None
    if allow_ident and _IDENT_RE.match(text):
        if var_names is None or text in var_names or text == "base":
            return text
    if arg_type == "enum":
        if text.startswith("Value."):
            return text
        return _quote_dsl_str(text)
    return _quote_dsl_str(text)


def _values_equal(arg_type: str, value: Any, default: Any) -> bool:
    if arg_type == "bool":
        return bool(value) == bool(default)
    if arg_type == "int":
        try:
            return int(str(value).strip()) == int(str(default).strip())
        except (ValueError, TypeError):
            return str(value) == str(default)
    if arg_type == "float":
        try:
            return float(str(value).strip()) == float(str(default).strip())
        except (ValueError, TypeError):
            return str(value) == str(default)
    if arg_type == "list":
        return _split_list_arg(value) == _split_list_arg(default)
    return str(value if value is not None else "").strip() == str(default if default is not None else "").strip()


def serialize_step_to_dsl(step: PipeStepNode, *, var_names: set[str] | None = None) -> str:
    if step.step == "custom":
        raw = step.raw_args.strip()
        return raw if raw else "noop()"

    spec = STEP_REGISTRY.get(step.step)
    if spec is None:
        return f"{step.step}({step.raw_args})" if step.raw_args.strip() else f"{step.step}()"

    if not spec.args:
        return spec.name if spec.no_parens_if_empty else f"{spec.name}()"

    # Find/find_all special handling: positional selector, optional mode/attr, named squish/required
    if step.step in ("find", "find_all"):
        formatted_args: list[str] = []
        sel = _format_step_arg("str", step.args.get("selector", ""))
        mode = str(step.args.get("mode", "Text") or "Text").strip()
        attrs = _split_list_arg(step.args.get("attr", ""))
        if sel is not None:
            formatted_args.append(sel)
        if mode and (mode != "Text" or attrs):
            formatted_args.append(mode)
        if attrs:
            formatted_args.append("[" + ", ".join(_quote_dsl_str(a) for a in attrs) + "]")
        default_squish = True if step.step == "find" else False
        squish = step.args.get("squish", default_squish)
        if bool(squish) != default_squish:
            formatted_args.append(f"squish={'true' if squish else 'false'}")
        required = bool(step.args.get("required", False))
        if required:
            formatted_args.append("required=true")
        return f"{spec.name}({', '.join(formatted_args)})"

    if step.step == "replace":
        from_val = str(step.args.get("from", "") or "").strip()
        if from_val.startswith("{") and from_val.endswith("}"):
            return f"replace({from_val})"

    formatted_args = []
    must_name_rest = False
    for arg_spec in spec.args:
        val = step.args.get(arg_spec.name, arg_spec.default)
        if arg_spec.omit_default and _values_equal(arg_spec.type, val, arg_spec.default):
            if not arg_spec.named:
                must_name_rest = True
            continue
        if arg_spec.type in ("str", "raw") and not str(val if val is not None else "").strip():
            continue
        if arg_spec.type == "list" and not _split_list_arg(val):
            continue
        rendered = _format_step_arg(
            arg_spec.type,
            val,
            allow_ident=arg_spec.allow_ident,
            var_names=var_names,
        )
        if rendered is None:
            continue
        if arg_spec.named or must_name_rest:
            formatted_args.append(f"{arg_spec.name}={rendered}")
        else:
            formatted_args.append(rendered)

    if not formatted_args and spec.no_parens_if_empty:
        return spec.name
    return f"{spec.name}({', '.join(formatted_args)})"


def _serialize_pipe_chain(chain: PipeChainNode, *, var_names: set[str] | None = None) -> str:
    parts = [serialize_step_to_dsl(s, var_names=var_names) for s in chain.steps if s.step]
    body = " | ".join(parts) if parts else "noop()"
    key = chain.output_key.strip()
    if key:
        return f"{body} -> {_quote_dsl_str(key)}"
    return body


def _indent_lines(text: str, prefix: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        if line.strip():
            out.append(f"{prefix}{line}")
        else:
            out.append("")
    return out


def _serialize_scope(
    scope: ScopeGroupNode,
    *,
    depth: int,
    is_root: bool,
    var_names: set[str] | None = None,
) -> list[str]:
    indent = "    " * depth
    sel_step = scope.selector_step or "$"
    raw_sel = scope.selector_arg.strip()
    if sel_step in _BARE_BLOCK_STEPS and not raw_sel:
        header_head = sel_step
    elif "," in raw_sel and ('"' in raw_sel or "'" in raw_sel):
        header_head = f"{sel_step}({raw_sel})"
    else:
        sel_arg = _quote_dsl_str(scope.selector_arg) if scope.selector_arg or sel_step != "$" else '""'
        header_head = f"{sel_step}({sel_arg})"
    header_prefix = f".{header_head}" if is_root else f"| {header_head}"
    lines = [f"{indent}{header_prefix} {{"]
    emitted_pipeline_child = False
    for child in scope.children:
        if isinstance(child, ScopeGroupNode):
            lines.extend(_serialize_scope(child, depth=depth + 1, is_root=False, var_names=var_names))
            emitted_pipeline_child = True
        elif isinstance(child, PipeChainNode):
            child_indent = "    " * (depth + 1)
            body = _serialize_pipe_chain(child, var_names=var_names)
            prefix = "| " if emitted_pipeline_child else ""
            lines.append(f"{child_indent}{prefix}{body}")
            emitted_pipeline_child = True
        elif isinstance(child, RawDslNode):
            if child.text.strip():
                lines.extend(_indent_lines(child.text.rstrip(), "    " * (depth + 1)))
    lines.append(f"{indent}}}")
    return lines


def _serialize_child(
    child: ChildNode,
    *,
    depth: int,
    is_root: bool,
    var_names: set[str] | None = None,
) -> list[str]:
    indent = "    " * depth
    if isinstance(child, ScopeGroupNode):
        return _serialize_scope(child, depth=depth, is_root=is_root, var_names=var_names)
    if isinstance(child, PipeChainNode):
        line = _serialize_pipe_chain(child, var_names=var_names)
        return [f"{indent}| {line}"] if is_root else [f"{indent}{line}"]
    if isinstance(child, RawDslNode):
        if not child.text.strip():
            return []
        return _indent_lines(child.text.rstrip(), indent)
    return []


def serialize_pipeline_to_dsl(
    pipeline: XselPipelineAST,
    *,
    var_names: set[str] | None = None,
) -> str:
    name = (pipeline.pipeline_name or "pipeline").strip()
    op = pipeline.assign_op if pipeline.assign_op in ("=", ":=") else "="
    lines = [f"{name} {op} Scraper()"]
    for child in pipeline.root_children:
        lines.extend(_serialize_child(child, depth=1, is_root=True, var_names=var_names))
    if pipeline.trailing_semicolon:
        if len(lines) == 1:
            lines[0] += ";"
        else:
            lines[-1] += ";"
    return "\n".join(lines)


def serialize_document_to_dsl(doc: XselDocumentAST) -> str:
    if doc.is_effectively_empty():
        return ""

    blocks: list[str] = []
    var_names = {k.strip() for k, _ in doc.variables if k.strip()}

    if doc.prelude:
        prelude_lines = [n.text.rstrip() for n in doc.prelude if n.text.strip()]
        if prelude_lines:
            blocks.append("\n".join(prelude_lines))

    if doc.variables:
        var_lines = [
            f"let {k.strip()} = {_format_var_value(v)};"
            for k, v in doc.variables
            if k.strip()
        ]
        if var_lines:
            blocks.append("\n".join(var_lines))

    for pipeline in doc.pipelines:
        blocks.append(serialize_pipeline_to_dsl(pipeline, var_names=var_names))

    return "\n\n".join(blocks) + ("\n" if blocks else "")


# ------------------------------------------------------------------ Python fluent codegen


def _step_to_py(step: PipeStepNode, var_names: set[str]) -> str:
    if step.step == "custom":
        return f"# custom: {step.raw_args.strip()}"
    if step.step == "clean":
        return ".trim().squish()"
    if step.step in ("find", "find_all"):
        sel = repr(str(step.args.get("selector", "")))
        mode = str(step.args.get("mode", "Text") or "Text").strip()
        attrs = _split_list_arg(step.args.get("attr", ""))
        args = [sel]
        if mode and (mode != "Text" or attrs):
            args.append(f"sp.Value.{mode}")
        if attrs:
            args.append(repr(attrs))
        return f".{step.step}({', '.join(args)})"
    if step.step == "url_join":
        raw = str(step.args.get("base", "") or "").strip()
        arg = raw if (_IDENT_RE.match(raw) and raw in var_names) else repr(raw)
        return f".resolve_url({arg})"
    if step.step == "to_number":
        key = str(step.args.get("key", "") or "").strip()
        return f".parse_number(key={key!r})" if key else ".parse_number()"

    spec = STEP_REGISTRY.get(step.step)
    if spec is None:
        return f".{step.step}({step.raw_args})"
    if not spec.args:
        return f".{spec.name}()"
    py_args: list[str] = []
    for arg_spec in spec.args:
        val = step.args.get(arg_spec.name, arg_spec.default)
        if arg_spec.omit_default and _values_equal(arg_spec.type, val, arg_spec.default):
            continue
        if arg_spec.type == "str":
            s = str(val or "").strip()
            if not s:
                continue
            rendered = s if (arg_spec.allow_ident and _IDENT_RE.match(s) and s in var_names) else repr(s)
        elif arg_spec.type == "raw":
            s = str(val if val is not None else "").strip()
            if not s:
                continue
            rendered = s
        elif arg_spec.type == "list":
            items = _split_list_arg(val)
            if not items:
                continue
            rendered = repr(items)
        elif arg_spec.type == "int":
            try:
                rendered = str(int(str(val).strip()))
            except ValueError:
                continue
        elif arg_spec.type == "float":
            try:
                rendered = str(float(str(val).strip()))
            except ValueError:
                continue
        elif arg_spec.type == "bool":
            rendered = "True" if bool(val) else "False"
        else:
            rendered = repr(str(val or ""))
        if arg_spec.named:
            py_args.append(f"{arg_spec.name}={rendered}")
        else:
            py_args.append(rendered)
    return f".{spec.name}({', '.join(py_args)})"


def _emit_children_py(
    children: list[ChildNode],
    lines: list[str],
    indent: str,
    var_names: set[str],
) -> None:
    for child in children:
        if isinstance(child, ScopeGroupNode):
            method = "select" if child.selector_step == "$" else child.selector_step
            if child.selector_step in _BARE_BLOCK_STEPS and not child.selector_arg.strip():
                lines.append(f"{indent}.{method}()")
            else:
                lines.append(f"{indent}.{method}({child.selector_arg!r})")
            _emit_children_py(child.children, lines, indent + "    ", var_names)
        elif isinstance(child, PipeChainNode):
            chain_expr = "".join(_step_to_py(s, var_names) for s in child.steps if s.step)
            if child.output_key.strip():
                chain_expr += f".set({child.output_key.strip()!r})"
            lines.append(f"{indent}{chain_expr}")
        elif isinstance(child, RawDslNode):
            for raw_line in child.text.splitlines():
                if raw_line.strip():
                    lines.append(f"{indent}# raw DSL: {raw_line.strip()}")


def serialize_document_to_python(doc: XselDocumentAST, active_index: int = 0) -> str:
    """Generate a clean fluent scraperpy Python snippet for the active pipeline."""
    lines = [
        "import json",
        "import scraperpy as sp",
        "",
    ]
    var_names = {k.strip() for k, _ in doc.variables if k.strip()}
    for k, v in doc.variables:
        k = k.strip()
        if not k:
            continue
        s = v.strip()
        if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
            lines.append(f"{k} = {s}")
        elif re.fullmatch(r"-?\d+(?:\.\d+)?", s):
            lines.append(f"{k} = {s}")
        elif s in ("true", "false"):
            lines.append(f"{k} = {'True' if s == 'true' else 'False'}")
        elif s == "null":
            lines.append(f"{k} = None")
        else:
            lines.append(f"{k} = {s!r}")
    if doc.variables:
        lines.append("")

    if not doc.pipelines:
        lines.append("scraper = sp.ScraperPy()")
    else:
        idx = max(0, min(active_index, len(doc.pipelines) - 1))
        pipe = doc.pipelines[idx]
        var_name = pipe.pipeline_name.strip() or "scraper"
        if not _IDENT_RE.match(var_name):
            var_name = "scraper"
        lines.append(f"{var_name} = (")
        lines.append("    sp.ScraperPy()")
        _emit_children_py(pipe.root_children, lines, "    ", var_names)
        lines.append(")")
        lines.append("")
        lines.append('html = "<html><body>...</body></html>"')
        lines.append(f"result = {var_name}.from_string(html)")
        lines.append("print(json.dumps(result, indent=2, ensure_ascii=False))")
        return "\n".join(lines) + "\n"

    lines.append("")
    lines.append('html = "<html><body>...</body></html>"')
    lines.append("result = scraper.from_string(html)")
    lines.append("print(json.dumps(result, indent=2, ensure_ascii=False))")
    return "\n".join(lines) + "\n"
