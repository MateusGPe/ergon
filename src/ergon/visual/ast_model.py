"""Pure-Python dataclass AST nodes and builder helpers for xsel2 pipelines."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Union

from ergon.visual.registry import (
    ArgSpec,
    ArgType,
    SCOPE_SELECTOR_STEPS,
    STEP_ALIASES,
    STEP_CATEGORIES,
    STEP_REGISTRY,
    StepSpec,
    VALUE_MODES,
    resolve_step_name,
    steps_by_category,
)

__all__ = [
    "ArgSpec",
    "ArgType",
    "ChildNode",
    "PipeChainNode",
    "PipeStepNode",
    "RawDslNode",
    "SCOPE_SELECTOR_STEPS",
    "STEP_ALIASES",
    "STEP_CATEGORIES",
    "STEP_REGISTRY",
    "ScopeGroupNode",
    "StepSpec",
    "VALUE_MODES",
    "XselDocumentAST",
    "XselPipelineAST",
    "build_example_document",
    "make_default_step",
    "new_id",
    "resolve_step_name",
    "steps_by_category",
]


def new_id() -> str:
    return uuid.uuid4().hex[:8]


@dataclass
class PipeStepNode:
    step: str = "find"
    args: dict[str, Any] = field(default_factory=dict)
    raw_args: str = ""
    id: str = field(default_factory=new_id)


@dataclass
class RawDslNode:
    text: str = ""
    id: str = field(default_factory=new_id)


@dataclass
class PipeChainNode:
    steps: list[PipeStepNode] = field(default_factory=lambda: [make_default_step("find")])
    output_key: str = ""
    id: str = field(default_factory=new_id)


@dataclass
class ScopeGroupNode:
    selector_step: str = "$"
    selector_arg: str = ""
    children: list[ChildNode] = field(default_factory=list)
    id: str = field(default_factory=new_id)


ChildNode = Union[PipeChainNode, ScopeGroupNode, RawDslNode]


@dataclass
class XselPipelineAST:
    pipeline_name: str = "pipeline"
    root_children: list[ChildNode] = field(default_factory=list)
    trailing_semicolon: bool = True
    assign_op: str = "="  # "=" (spec style) or ":="
    id: str = field(default_factory=new_id)


@dataclass
class XselDocumentAST:
    variables: list[tuple[str, str]] = field(default_factory=list)
    prelude: list[RawDslNode] = field(default_factory=list)
    pipelines: list[XselPipelineAST] = field(
        default_factory=lambda: [XselPipelineAST()]
    )

    def is_effectively_empty(self) -> bool:
        if self.variables or self.prelude:
            return False
        if not self.pipelines:
            return True
        if len(self.pipelines) == 1 and not self.pipelines[0].root_children:
            return True
        return False


def make_default_step(step_name: str) -> PipeStepNode:
    canonical = resolve_step_name(step_name)
    if canonical is None:
        return PipeStepNode(step="custom", raw_args=f"{step_name}()")
    spec = STEP_REGISTRY[canonical]
    defaults: dict[str, Any] = {}
    for arg in spec.args:
        defaults[arg.name] = arg.default
    return PipeStepNode(step=canonical, args=defaults)


def build_example_document() -> XselDocumentAST:
    """Return the starter product card scraper example."""
    product_scope = ScopeGroupNode(
        selector_step="$",
        selector_arg="article.product-card",
        children=[
            PipeChainNode(
                steps=[
                    PipeStepNode(step="find", args={"selector": "h2.title", "mode": "Text", "attr": "", "squish": True, "required": False}),
                    PipeStepNode(step="clean"),
                ],
                output_key="title",
            ),
            PipeChainNode(
                steps=[
                    PipeStepNode(step="find", args={"selector": "span.price", "mode": "Text", "attr": "", "squish": True, "required": False}),
                    PipeStepNode(step="to_number", args={"key": "price", "compact": False, "si": False, "si_loose": False}),
                ],
                output_key="",
            ),
            PipeChainNode(
                steps=[
                    PipeStepNode(step="find", args={"selector": "a.product-link", "mode": "Attribute", "attr": "href", "squish": True, "required": False}),
                    PipeStepNode(step="url_join", args={"base": "base"}),
                ],
                output_key="url",
            ),
            PipeChainNode(
                steps=[
                    PipeStepNode(step="find_all", args={"selector": "dt.spec-key", "mode": "Text", "attr": "", "squish": False, "required": False}),
                    PipeStepNode(step="clean"),
                ],
                output_key="spec_keys",
            ),
            PipeChainNode(
                steps=[
                    PipeStepNode(step="find_all", args={"selector": "dd.spec-val", "mode": "Text", "attr": "", "squish": False, "required": False}),
                    PipeStepNode(step="clean"),
                ],
                output_key="spec_vals",
            ),
            PipeChainNode(
                steps=[
                    PipeStepNode(
                        step="zip_keys",
                        args={"keys_key": "spec_keys", "values_key": "spec_vals", "target_key": "specs"},
                    ),
                ],
                output_key="",
            ),
        ],
    )
    script_scope = ScopeGroupNode(
        selector_step="$",
        selector_arg="script",
        children=[
            PipeChainNode(
                steps=[
                    PipeStepNode(step="js_block", args={"prefix": "window.__INITIAL_STATE__ ="}),
                    PipeStepNode(step="parse_js", args={"objname": "state", "simplify": True}),
                ],
                output_key="",
            ),
        ],
    )
    return XselDocumentAST(
        variables=[("base", "https://example.com")],
        prelude=[],
        pipelines=[
            XselPipelineAST(
                pipeline_name="product",
                root_children=[product_scope, script_scope],
                trailing_semicolon=True,
                assign_op="=",
            )
        ],
    )
