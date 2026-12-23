"""JSON-serializable codec for the Visual DSL AST and step registry."""

from __future__ import annotations

from typing import Any

from ergon.visual.ast_model import (
    ChildNode,
    PipeChainNode,
    PipeStepNode,
    RawDslNode,
    SCOPE_SELECTOR_STEPS,
    STEP_ALIASES,
    STEP_CATEGORIES,
    STEP_REGISTRY,
    ScopeGroupNode,
    XselDocumentAST,
    XselPipelineAST,
    build_example_document,
    new_id,
)
from ergon.visual.parser import parse_dsl_to_ast
from ergon.visual.serializer import (
    serialize_document_to_dsl,
    serialize_document_to_python,
)


def _step_to_dict(step: PipeStepNode) -> dict[str, Any]:
    return {
        "kind": "step",
        "id": step.id,
        "step": step.step,
        "args": dict(step.args),
        "raw_args": step.raw_args,
    }


def _step_from_dict(data: dict[str, Any]) -> PipeStepNode:
    args = data.get("args", {})
    return PipeStepNode(
        step=str(data.get("step", "find")),
        args=dict(args) if isinstance(args, dict) else {},
        raw_args=str(data.get("raw_args", "")),
        id=str(data.get("id") or new_id()),
    )


def _child_to_dict(node: ChildNode) -> dict[str, Any]:
    if isinstance(node, RawDslNode):
        return {
            "kind": "raw",
            "id": node.id,
            "text": node.text,
        }
    if isinstance(node, PipeChainNode):
        return {
            "kind": "chain",
            "id": node.id,
            "output_key": node.output_key,
            "steps": [_step_to_dict(s) for s in node.steps],
        }
    if isinstance(node, ScopeGroupNode):
        return {
            "kind": "scope",
            "id": node.id,
            "selector_step": node.selector_step,
            "selector_arg": node.selector_arg,
            "children": [_child_to_dict(c) for c in node.children],
        }
    raise TypeError(f"Unsupported AST child node: {type(node)!r}")


def _child_from_dict(data: dict[str, Any]) -> ChildNode:
    kind = data.get("kind")
    if kind == "raw":
        return RawDslNode(
            text=str(data.get("text", "")),
            id=str(data.get("id") or new_id()),
        )
    if kind == "chain":
        raw_steps = data.get("steps", [])
        return PipeChainNode(
            steps=[_step_from_dict(s) for s in raw_steps if isinstance(s, dict)],
            output_key=str(data.get("output_key", "")),
            id=str(data.get("id") or new_id()),
        )
    if kind == "scope":
        raw_children = data.get("children", [])
        return ScopeGroupNode(
            selector_step=str(data.get("selector_step", "$")),
            selector_arg=str(data.get("selector_arg", "")),
            children=[_child_from_dict(c) for c in raw_children if isinstance(c, dict)],
            id=str(data.get("id") or new_id()),
        )
    raise ValueError(f"Unknown AST child kind: {kind!r}")


def _count_raw_nodes(children: list[ChildNode]) -> int:
    total = 0
    for node in children:
        if isinstance(node, RawDslNode):
            total += 1
        elif isinstance(node, ScopeGroupNode):
            total += _count_raw_nodes(node.children)
    return total


def count_document_raw_nodes(doc: XselDocumentAST) -> int:
    total = len(doc.prelude)
    for pl in doc.pipelines:
        total += _count_raw_nodes(pl.root_children)
    return total


def ast_to_dict(doc: XselDocumentAST) -> dict[str, Any]:
    return {
        "variables": [[k, v] for k, v in doc.variables],
        "prelude": [{"kind": "raw", "id": n.id, "text": n.text} for n in doc.prelude],
        "pipelines": [
            {
                "id": pl.id,
                "pipeline_name": pl.pipeline_name,
                "trailing_semicolon": bool(pl.trailing_semicolon),
                "assign_op": pl.assign_op,
                "root_children": [_child_to_dict(c) for c in pl.root_children],
            }
            for pl in doc.pipelines
        ],
        "raw_node_count": count_document_raw_nodes(doc),
    }


def dict_to_ast(data: dict[str, Any]) -> XselDocumentAST:
    raw_vars = data.get("variables", [])
    variables: list[tuple[str, str]] = []
    for item in raw_vars:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            variables.append((str(item[0]), str(item[1])))

    raw_prelude = data.get("prelude", [])
    prelude = [
        RawDslNode(
            text=str(n.get("text", "")),
            id=str(n.get("id") or new_id()),
        )
        for n in raw_prelude
        if isinstance(n, dict)
    ]

    raw_pipelines = data.get("pipelines", [])
    pipelines = [
        XselPipelineAST(
            pipeline_name=str(pl.get("pipeline_name", "pipeline")),
            root_children=[
                _child_from_dict(c)
                for c in pl.get("root_children", [])
                if isinstance(c, dict)
            ],
            trailing_semicolon=bool(pl.get("trailing_semicolon", True)),
            assign_op=str(pl.get("assign_op", "=")) if pl.get("assign_op") in ("=", ":=") else "=",
            id=str(pl.get("id") or new_id()),
        )
        for pl in raw_pipelines
        if isinstance(pl, dict)
    ]

    return XselDocumentAST(
        variables=variables,
        prelude=prelude,
        pipelines=pipelines or [XselPipelineAST()],
    )


def get_step_catalog_json() -> dict[str, Any]:
    steps: dict[str, Any] = {}
    for name, spec in STEP_REGISTRY.items():
        steps[name] = {
            "name": spec.name,
            "category": spec.category,
            "doc": spec.doc,
            "aliases": list(spec.aliases),
            "no_parens_if_empty": spec.no_parens_if_empty,
            "args": [
                {
                    "name": a.name,
                    "type": a.type,
                    "default": a.default,
                    "options": list(a.options),
                    "named": a.named,
                    "placeholder": a.placeholder,
                    "allow_ident": a.allow_ident,
                    "omit_default": a.omit_default,
                }
                for a in spec.args
            ],
        }
    return {
        "categories": list(STEP_CATEGORIES),
        "scope_selector_steps": list(SCOPE_SELECTOR_STEPS),
        "aliases": dict(STEP_ALIASES),
        "steps": steps,
    }


def parse_dsl_json(dsl_text: str) -> dict[str, Any]:
    doc = parse_dsl_to_ast(dsl_text)
    return ast_to_dict(doc)


def serialize_ast_json(doc_dict: dict[str, Any]) -> str:
    return serialize_document_to_dsl(dict_to_ast(doc_dict))


def ast_to_python(doc_dict: dict[str, Any]) -> str:
    return serialize_document_to_python(dict_to_ast(doc_dict))


def get_example_ast_json() -> dict[str, Any]:
    return ast_to_dict(build_example_document())
