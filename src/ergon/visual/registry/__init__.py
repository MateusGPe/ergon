"""Declarative STEP_REGISTRY, argument specs, and aliases for xsel2 visual pipelines."""

from __future__ import annotations

from ergon.visual.registry.dom_steps import DOM_STEPS
from ergon.visual.registry.runtime_steps import RUNTIME_STEPS
from ergon.visual.registry.text_steps import TEXT_STEPS
from ergon.visual.registry.transform_steps import TRANSFORM_STEPS
from ergon.visual.registry.types import (
    ArgSpec,
    ArgType,
    SCOPE_SELECTOR_STEPS,
    STEP_CATEGORIES,
    StepSpec,
    VALUE_MODES,
)

STEP_REGISTRY: dict[str, StepSpec] = {
    **DOM_STEPS,
    **TEXT_STEPS,
    **TRANSFORM_STEPS,
    **RUNTIME_STEPS,
}

# Map DSL aliases to canonical STEP_REGISTRY keys
STEP_ALIASES: dict[str, str] = {}
for _name, _spec in STEP_REGISTRY.items():
    for _alias in _spec.aliases:
        STEP_ALIASES[_alias] = _name


def resolve_step_name(name: str) -> str | None:
    if name in STEP_REGISTRY:
        return name
    return STEP_ALIASES.get(name)


def steps_by_category() -> list[tuple[str, list[StepSpec]]]:
    groups: dict[str, list[StepSpec]] = {cat: [] for cat in STEP_CATEGORIES}
    for spec in STEP_REGISTRY.values():
        groups.setdefault(spec.category, []).append(spec)
    return [(cat, specs) for cat, specs in groups.items() if specs]


__all__ = [
    "ArgSpec",
    "ArgType",
    "SCOPE_SELECTOR_STEPS",
    "STEP_ALIASES",
    "STEP_CATEGORIES",
    "STEP_REGISTRY",
    "StepSpec",
    "VALUE_MODES",
    "resolve_step_name",
    "steps_by_category",
]
