"""Declarative STEP_REGISTRY, argument specs, and aliases for xsel2 visual pipelines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

ArgType = Literal["str", "enum", "int", "float", "bool", "list", "raw"]

SCOPE_SELECTOR_STEPS: tuple[str, ...] = (
    "$",
    "select",
    "each",
    "when_exists",
    "unless_exists",
    "when_match",
    "tee",
    "branch",
    "finalize",
    "find",
    "xpath",
    "eidos_extract",
)



@dataclass(frozen=True)
class ArgSpec:
    name: str
    type: ArgType = "str"
    default: Any = ""
    options: tuple[str, ...] = ()
    named: bool = False
    placeholder: str = ""
    allow_ident: bool = False  # e.g. url_join(base) or eval_js(SCRIPT_VAR, "key")
    omit_default: bool = True  # omit from serialized DSL when value equals default


@dataclass(frozen=True)
class StepSpec:
    name: str
    category: str
    args: tuple[ArgSpec, ...] = ()
    no_parens_if_empty: bool = False
    doc: str = ""
    aliases: tuple[str, ...] = ()


VALUE_MODES: tuple[str, ...] = (
    "Text",
    "OwnText",
    "Attribute",
    "ElementExists",
    "AttributeExists",
    "Adjacent",
)

STEP_CATEGORIES: tuple[str, ...] = (
    "DOM & Selection",
    "Structured Metadata",
    "Text & Manipulation",
    "URLs",
    "Regex & Filtering",
    "Slicing & Ordering",
    "Dates, Prices & Parsing",
    "JS, JSON, CSV & Dict",
    "QuickJS",
    "Control Flow & Guards",
    "Debugging",
    "Eidos",
    "Other",
)
