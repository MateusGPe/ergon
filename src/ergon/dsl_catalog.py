"""DSL autocomplete catalog derived from the installed scraperpy module."""

from __future__ import annotations

import inspect
from dataclasses import dataclass

import scraperpy as sp


@dataclass(frozen=True)
class CompletionItem:
    name: str
    kind: str  # "step" | "keyword" | "type" | "enum"
    signature: str
    doc: str = ""
    insert_text: str = ""

    @property
    def label(self) -> str:
        return self.name


_DSL_KEYWORDS: tuple[tuple[str, str, str], ...] = (
    ("let", "let name = value", "Bind a variable for reuse in the DSL file."),
    ("pipe", "pipe name { ... }", "Define a reusable pipeline block."),
    ("use", "use(name)", "Apply a previously defined pipe block."),
    ("include", "include(other)", "Inline another scraper or pipeline."),
    ("finalize", "finalize { ... }", "Run steps after the main extraction completes."),
    ("tee", "tee { ... }", "Branch pipeline execution without modifying outer state."),
    ("branch", "branch { ... }", "Conditional/scoped pipeline branch."),
    ("each", 'each("sel") { ... }', "Iterate over each matching element."),
    ("when_exists", 'when_exists("sel") { ... }', "Run block only if selector matches."),
    ("unless_exists", 'unless_exists("sel") { ... }', "Run block only if selector has no match."),
    ("when_match", 'when_match("re") { ... }', "Run block only if current value matches regex."),
    ("skip_if_exists", 'skip_if_exists("sel")', "Skip current block if selector matches."),
    ("skip_if_empty", "skip_if_empty()", "Skip current block if value buffer is empty."),
    ("abort_if_exists", 'abort_if_exists("sel")', "Abort scraper if selector matches."),
    ("save", 'save("slot")', "Save current buffer into a named slot."),
    ("restore", 'restore("slot")', "Restore buffer from a named slot."),
    ("as", "as", "Alias modifier."),
    ("clean", "clean", "Trim and squish whitespace (DSL shorthand)."),
    ("to_number", 'to_number(key="price")', "Parse numeric value from text."),
    ("url_join", "url_join(base)", "Resolve relative URL against base URL."),
    ("true", "true", "Boolean literal."),
    ("false", "false", "Boolean literal."),
    ("null", "null", "Null literal."),
)

_STEP_DOCS: dict[str, str] = {
    "select": "Select DOM nodes using a CSS selector.",
    "find": "Extract the first matching child element (single-pass).",
    "find_all": "Extract all matching child elements (single-pass).",
    "xpath": "Select nodes using XPath 1.0 expression.",
    "xpath3": "Select nodes using XPath 3.1 expression.",
    "text": "Extract text content from selected nodes.",
    "attr": "Extract an attribute (or first matching attribute from a list).",
    "html": "Extract inner HTML (or outer HTML when outer=True).",
    "outer_html": "Extract outer HTML of selected nodes.",
    "trim": "Trim leading and trailing whitespace.",
    "squish": "Collapse internal whitespace runs and trim.",
    "lower": "Convert text to lowercase.",
    "upper": "Convert text to uppercase.",
    "replace": "Replace substring(s) or dictionary mappings.",
    "regex_extract": "Extract regex match or capture group via RE2.",
    "regex_find_all": "Extract all regex matches via RE2.",
    "regex_replace": "Replace regex matches via RE2.",
    "regex_filter": "Keep or exclude values matching regex.",
    "filter": "Multi-pattern Aho-Corasick include (+)/exclude (-) filter.",
    "extract_many": "Extract all matching Aho-Corasick patterns.",
    "fuzzy_filter": "Filter values by Jaro-Winkler or Levenshtein similarity.",
    "js_block": "Heuristically locate a JS object/array block in script text.",
    "js_blocks": "Extract multiple named JS object blocks from script text.",
    "parse_js": "Parse extracted JS object literal into typed JSON (no runtime).",
    "parse_devalue": "Decode SvelteKit devalue hydration payload.",
    "parse_rsc": "Decode Next.js React Server Components payload.",
    "parse_m3u8": "Parse HLS M3U8 playlist.",
    "exec_scripts": "Execute matched <script> tags in sandboxed QuickJS.",
    "eval_js": "Evaluate JavaScript snippet in sandboxed QuickJS.",
    "jmespath": "Transform current JSON output using a JMESPath expression.",
    "jsonpath": "Query current JSON output using a JSONPath expression.",
    "json_parse": "Parse JSON string into output object.",
    "json_dump": "Serialize value or key to JSON string.",
    "json_schema": "Validate output JSON against a JSON Schema.",
    "csv_parse": "Parse CSV string into array of records.",
    "csv_dump": "Serialize records to CSV string.",
    "table": "Extract HTML <table> into structured rows.",
    "dl": "Extract HTML <dl> <dt>/<dd> pairs into object.",
    "forms": "Extract HTML <form> inputs, actions, and options.",
    "extract_meta": "Extract OpenGraph, Twitter Cards, JSON-LD, Dublin Core.",
    "microdata": "Extract schema.org HTML microdata.",
    "rdfa": "Extract RDFa metadata.",
    "microformats": "Extract microformats2 items.",
    "coins": "Extract COinS bibliographic metadata.",
    "readability": "Extract main article content (Readability-style).",
    "extract_links": "Extract and resolve hyperlinks.",
    "extract_media": "Extract images/video/audio and srcset candidates.",
    "eidos_fit": "Induce zero-selector Eidos structural model from HTML.",
    "eidos_extract": "Replay a compiled Eidos model with Exam Gates.",
    "eidos_distill": "Distill DOM into compact HTML or JSON.",
    "zip_keys": "Zip two array keys into an object.",
    "omit_keys": "Remove keys from output object.",
    "pick_keys": "Keep only specified keys in output object.",
    "rename_keys": "Rename keys in output object.",
    "merge_keys": "Merge multiple source keys into a target key.",
    "set": "Store current buffer values into output dict under key.",
    "resolve_url": "Resolve relative URL against base URL.",
    "parse_price": "Parse localized currency price string.",
    "parse_number": "Parse formatted number (supports compact/SI).",
    "parse_date": "Parse date/time string into ISO or formatted output.",
    "parse_duration": "Parse duration string into numeric unit.",
    "format_phone": "Normalize phone number (e.g., E.164).",
    "extract_phones": "Extract phone numbers from text.",
    "decode_cf_email": "Decode Cloudflare obfuscated email hex string.",
    "visible_text": "Extract visible text skipping hidden/script/style nodes.",
    "hash": "Hash string with fnv1a64 or sha256.",
    "base64_encode": "Encode text as Base64.",
    "base64_decode": "Decode Base64 text.",
    "decrypt_aes128": "Decrypt AES-128-CBC payload.",
    "lists": "Extract HTML <ul>/<ol> lists.",
    "headings": "Extract HTML <h1>-<h6> heading hierarchy.",
    "closest": "Navigate to closest ancestor matching selector.",
    "parent": "Navigate to parent element.",
    "siblings": "Navigate to sibling elements.",
}

_EXCLUDED_METHODS = {
    "from_string",
    "from_file",
    "from_document",
    "metrics",
    "reset_metrics",
    "errors",
    "clear_errors",
    "error_policy",
    "set_error_policy",
    "set_strict_js",
    "strict_js",
    "set_strict_eidos",
    "strict_eidos",
    "set_max_scan_bytes",
    "max_scan_bytes",
    "set_max_digger_tokens",
    "max_digger_tokens",
    "set_js_timeout_ms",
    "set_js_memory_limit",
    "set_js_url",
    "set_js_browser_shims",
    "set_js_shim_config",
    "set_js_debug",
    "js_debug_report",
    "js_needed_mocks",
    "js_shim_state",
}


def build_completion_catalog() -> list[CompletionItem]:
    """Build sorted autocomplete catalog from live scraperpy introspection."""
    items: list[CompletionItem] = []
    seen: set[str] = set()

    for name, sig, doc in _DSL_KEYWORDS:
        items.append(CompletionItem(name=name, kind="keyword", signature=sig, doc=doc))
        seen.add(name)

    for type_name in ("Scraper", "ScraperPy", "Value", "InsertMode", "InsertOptions"):
        items.append(
            CompletionItem(
                name=type_name,
                kind="type",
                signature=f"{type_name}()" if "Scraper" in type_name else type_name,
                doc=f"xsel2 built-in {type_name}",
            )
        )
        seen.add(type_name)

    for enum_cls in (sp.Value, sp.InsertMode):
        for member in enum_cls.__members__:
            if member not in seen:
                items.append(
                    CompletionItem(
                        name=member,
                        kind="enum",
                        signature=f"{enum_cls.__name__}.{member}",
                        doc=f"Enum value of {enum_cls.__name__}",
                    )
                )
                seen.add(member)

    for name, obj in inspect.getmembers(sp.ScraperPy):
        if name.startswith("_") or name in _EXCLUDED_METHODS or name in seen:
            continue
        if not callable(obj):
            continue
        try:
            sig_str = f"{name}{inspect.signature(obj)}"
        except (TypeError, ValueError):
            sig_str = f"{name}(...)"
        doc = _STEP_DOCS.get(name, f"xsel2 pipeline step `{name}`")
        items.append(
            CompletionItem(
                name=name,
                kind="step",
                signature=sig_str,
                doc=doc,
                insert_text=f"{name}(",
            )
        )
        seen.add(name)

    items.sort(key=lambda i: (0 if i.kind == "step" else 1, i.name))
    return items


_CATALOG_CACHE: list[CompletionItem] | None = None
_BY_NAME_CACHE: dict[str, CompletionItem] | None = None


def get_catalog() -> list[CompletionItem]:
    global _CATALOG_CACHE
    if _CATALOG_CACHE is None:
        _CATALOG_CACHE = build_completion_catalog()
    return _CATALOG_CACHE


def lookup_symbol(name: str) -> CompletionItem | None:
    global _BY_NAME_CACHE
    if _BY_NAME_CACHE is None:
        _BY_NAME_CACHE = {item.name: item for item in get_catalog()}
    return _BY_NAME_CACHE.get(name)


def filter_completions(prefix: str, limit: int = 20) -> list[CompletionItem]:
    p = prefix.lower()
    if not p:
        return get_catalog()[:limit]
    exact_prefix = [i for i in get_catalog() if i.name.lower().startswith(p)]
    contains = [
        i for i in get_catalog()
        if p in i.name.lower() and not i.name.lower().startswith(p)
    ]
    return (exact_prefix + contains)[:limit]
