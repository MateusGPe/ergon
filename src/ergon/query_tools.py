"""Query playground helpers (JMESPath, JSONPath, JSON Schema, Aho-Corasick, Eidos)."""

from __future__ import annotations

import json
import time
from typing import Any

import scraperpy as sp

from ergon.batch import format_json


def eval_query(
    mode: str,
    input_text: str,
    expression: str,
    *,
    is_json_input: bool = True,
) -> tuple[bool, str]:
    """Run JMESPath, JSONPath, JSON Schema validation, Aho-Corasick, or parse_js."""
    try:
        if mode == "jmespath":
            data = json.loads(input_text) if is_json_input else input_text
            res = sp.jmespath_eval(data, expression)
            return True, json.dumps(res, ensure_ascii=False, indent=2)
        if mode == "jsonpath":
            data = json.loads(input_text) if is_json_input else input_text
            res = sp.jsonpath_query(data, expression)
            return True, json.dumps(res, ensure_ascii=False, indent=2)
        if mode == "json_schema":
            data = json.loads(input_text)
            schema = json.loads(expression)
            valid, errs = sp.json_schema_validate(data, schema)
            return valid, json.dumps({"valid": valid, "errors": errs}, ensure_ascii=False, indent=2)
        if mode == "aho":
            ac = sp.AhoCorasick()
            for p in (ln.strip() for ln in expression.splitlines() if ln.strip()):
                ac.add_pattern(p)
            ac.build()
            formatted = [
                {"start": start, "end": end, "pattern": pat, "pattern_id": pid}
                for start, end, pat, pid in ac.search(input_text)
            ]
            return True, json.dumps(
                {
                    "pattern_count": ac.pattern_count(),
                    "match_count": len(formatted),
                    "has_all": ac.has_all(input_text),
                    "matches": formatted,
                },
                ensure_ascii=False,
                indent=2,
            )
        if mode == "parse_js":
            res = sp.parse_js(input_text, simplify=True)
            return True, json.dumps(res, ensure_ascii=False, indent=2)
        return False, f"Unknown query mode: {mode}"
    except Exception as exc:
        return False, str(exc)


def run_eidos_operation(
    operation: str,
    html_text: str,
    *,
    mode: str = "auto",
    top_k: int = 3,
    similarity: float = 0.65,
    normalize: bool = True,
    base_url: str = "",
    strict_eidos: bool = False,
    context_json: str = "",
    model_json: str = "",
    distill_format: str = "html",
    max_instances: int = 2,
    max_bytes: int = 16384,
) -> tuple[bool, Any, str, float]:
    """Run an Eidos operation ('fit', 'extract', or 'distill') against HTML text."""
    if not sp.HAS_EIDOS:
        return False, None, "Eidos support is not available in this xsel2 build.", 0.0
    t0 = time.perf_counter()
    try:
        context: dict[str, Any] | None = json.loads(context_json) if context_json.strip() else None
        s = sp.ScraperPy()
        s.set_strict_eidos(strict_eidos)
        s.set_error_policy(sp.ErrorPolicy.CollectErrors)
        if operation == "fit":
            s.eidos_fit(
                key="records",
                mode=mode,
                top_k=top_k,
                similarity=similarity,
                normalize=normalize,
                base_url=base_url,
                context=context,
                strict=strict_eidos,
                diag_key="diag",
                save_model_key="model",
            )
        elif operation == "extract":
            if not model_json.strip():
                raise ValueError("Provide a saved Eidos model JSON to run eidos_extract.")
            s.eidos_extract(
                model=model_json,
                key="records",
                normalize=normalize,
                base_url=base_url,
                strict=strict_eidos,
                diag_key="diag",
            )
        elif operation == "distill":
            s.eidos_distill(
                key="distilled",
                format=distill_format,
                top_k=top_k,
                max_instances=max_instances,
                max_bytes=max_bytes,
                context=context,
            )
        else:
            raise ValueError(f"Unknown Eidos operation: {operation}")
        data = s.from_string(html_text)
        elapsed = (time.perf_counter() - t0) * 1000.0
        return True, data, format_json(data, compact=False, indent=2), elapsed
    except Exception as exc:
        return False, None, str(exc), (time.perf_counter() - t0) * 1000.0
