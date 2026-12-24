"""Fluent scraperpy Python code generator for XselDocumentAST."""

from __future__ import annotations

import re

from ergon.visual.ast_model import (
    ChildNode,
    PipeChainNode,
    PipeStepNode,
    RawDslNode,
    STEP_REGISTRY,
    ScopeGroupNode,
    XselDocumentAST,
)
from ergon.visual.serializer import (
    _BARE_BLOCK_STEPS,
    _IDENT_RE,
    _split_list_arg,
    _values_equal,
)


def _format_var_py(raw: str) -> str:
    s = raw.strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s
    if re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        return s
    if s in ("true", "false"):
        return "True" if s == "true" else "False"
    if s == "null":
        return "None"
    return repr(s)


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
        py_args.append(f"{arg_spec.name}={rendered}" if arg_spec.named else rendered)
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
    lines = ["import json", "import scraperpy as sp", ""]
    var_names = {k.strip() for k, _ in doc.variables if k.strip()}
    for k, v in doc.variables:
        k = k.strip()
        if k:
            lines.append(f"{k} = {_format_var_py(v)}")
    if doc.variables:
        lines.append("")

    if not doc.pipelines:
        var_name = "scraper"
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

    lines.extend([
        "",
        'html = "<html><body>...</body></html>"',
        f"result = {var_name}.from_string(html)",
        "print(json.dumps(result, indent=2, ensure_ascii=False))",
    ])
    return "\n".join(lines) + "\n"
