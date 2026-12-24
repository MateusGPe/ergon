"""DOM & Selection and Structured Metadata step specs."""

from __future__ import annotations

from ergon.visual.registry.types import ArgSpec, StepSpec, VALUE_MODES

DOM_STEPS: dict[str, StepSpec] = {
    # ---------------------------------------------------------------- DOM & Selection
    "select": StepSpec(
        name="select",
        category="DOM & Selection",
        args=(
            ArgSpec("selector", "str", "", placeholder="CSS selector", omit_default=False),
            ArgSpec("key", "str", "", placeholder="dot.path key"),
        ),
        doc="Select DOM nodes using a CSS selector.",
    ),
    "text": StepSpec(
        name="text",
        category="DOM & Selection",
        args=(ArgSpec("own_text", "bool", False, named=True),),
        doc="Extract text content from the current node.",
    ),
    "attr": StepSpec(
        name="attr",
        category="DOM & Selection",
        args=(ArgSpec("attr_name", "str", "href", placeholder="href or [data-src, src]", omit_default=False),),
        doc="Extract an HTML attribute (or fallback list of attributes).",
    ),
    "find": StepSpec(
        name="find",
        category="DOM & Selection",
        args=(
            ArgSpec("selector", "str", "", placeholder="CSS selector", omit_default=False),
            ArgSpec("mode", "enum", "Text", options=VALUE_MODES),
            ArgSpec("attr", "list", "", placeholder="href, data-src"),
            ArgSpec("squish", "bool", True, named=True),
            ArgSpec("required", "bool", False, named=True),
        ),
        doc="Append the first matching descendant value.",
    ),
    "find_all": StepSpec(
        name="find_all",
        category="DOM & Selection",
        args=(
            ArgSpec("selector", "str", "", placeholder="CSS selector", omit_default=False),
            ArgSpec("mode", "enum", "Text", options=VALUE_MODES),
            ArgSpec("attr", "list", "", placeholder="href, data-src"),
            ArgSpec("squish", "bool", False, named=True),
            ArgSpec("required", "bool", False, named=True),
        ),
        doc="Append all matching descendant values.",
    ),
    "closest": StepSpec(
        name="closest",
        category="DOM & Selection",
        args=(
            ArgSpec("selector", "str", "", placeholder="CSS selector", omit_default=False),
            ArgSpec("attr", "str", "", named=True, placeholder="data-sku"),
            ArgSpec("own_text", "bool", False, named=True),
            ArgSpec("html", "bool", False, named=True),
            ArgSpec("include_self", "bool", True, named=True),
        ),
        doc="Extract from the first matching ancestor (or self).",
    ),
    "parent": StepSpec(
        name="parent",
        category="DOM & Selection",
        args=(
            ArgSpec("attr", "str", "", named=True, placeholder="href"),
            ArgSpec("own_text", "bool", False, named=True),
            ArgSpec("html", "bool", False, named=True),
        ),
        doc="Extract from the immediate parent element.",
    ),
    "siblings": StepSpec(
        name="siblings",
        category="DOM & Selection",
        args=(
            ArgSpec("selector", "str", "", placeholder="CSS selector"),
            ArgSpec("direction", "enum", "all", options=("all", "prev", "next"), named=True),
            ArgSpec("attr", "str", "", named=True, placeholder="href"),
            ArgSpec("own_text", "bool", False, named=True),
            ArgSpec("html", "bool", False, named=True),
        ),
        doc="Collect matching sibling elements.",
    ),
    "extract_fields": StepSpec(
        name="extract_fields",
        category="DOM & Selection",
        args=(
            ArgSpec("spec", "raw", "", placeholder='{title: "h1", price: ".price"}', omit_default=False),
            ArgSpec("allow_empty", "bool", False, named=True),
        ),
        aliases=("fields",),
        doc="Extract multiple fields in a single DOM traversal into dict.",
    ),
    "html": StepSpec(
        name="html",
        category="DOM & Selection",
        args=(ArgSpec("outer", "bool", False, named=True),),
        aliases=("inner_html",),
        doc="Serialize inner (or outer) HTML of the current node.",
    ),
    "outer_html": StepSpec(
        name="outer_html",
        category="DOM & Selection",
        args=(),
        doc="Serialize outer HTML of the current node.",
    ),
    "tag_name": StepSpec(
        name="tag_name",
        category="DOM & Selection",
        args=(),
        doc="Append the current node's tag name.",
    ),
    "classes": StepSpec(
        name="classes",
        category="DOM & Selection",
        args=(),
        doc="Split and append CSS class names.",
    ),
    "attrs": StepSpec(
        name="attrs",
        category="DOM & Selection",
        args=(ArgSpec("data_only", "bool", False, named=True),),
        doc="Write current node attributes directly into dict.",
    ),
    "xpath": StepSpec(
        name="xpath",
        category="DOM & Selection",
        args=(
            ArgSpec("expr", "str", "", placeholder=".//a/@href", omit_default=False),
            ArgSpec("attr", "str", "", named=True, placeholder="attribute"),
        ),
        doc="Evaluate an XPath 1.0 expression.",
    ),
    "xpath3": StepSpec(
        name="xpath3",
        category="DOM & Selection",
        args=(
            ArgSpec("expr", "str", "", placeholder="string-join(.//a/@href, ', ')", omit_default=False),
            ArgSpec("attr", "str", "", named=True, placeholder="attribute"),
        ),
        doc="Evaluate an XPath 3.1 expression.",
    ),
    # ---------------------------------------------------------------- Structured Metadata
    "table": StepSpec(
        name="table",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="specs"),
            ArgSpec("header", "bool", True, named=True),
            ArgSpec("normalize_headers", "bool", False, named=True),
            ArgSpec("trim_cells", "bool", True, named=True),
        ),
        doc="Extract HTML <table> into row objects or arrays.",
    ),
    "dl": StepSpec(
        name="dl",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="specs"),
            ArgSpec("normalize_keys", "bool", False, named=True),
            ArgSpec("trim_values", "bool", True, named=True),
            ArgSpec("collapse_single", "bool", True, named=True),
        ),
        doc="Extract HTML <dl>/<dt>/<dd> key-value pairs.",
    ),
    "lists": StepSpec(
        name="lists",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="lists"),
            ArgSpec("nested", "bool", True, named=True),
        ),
        doc="Extract HTML <ul>/<ol> lists.",
    ),
    "headings": StepSpec(
        name="headings",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="toc"),
            ArgSpec("min_level", "int", 1, named=True, placeholder="1"),
            ArgSpec("max_level", "int", 6, named=True, placeholder="6"),
        ),
        doc="Extract <h1>-<h6> heading outline.",
    ),
    "forms": StepSpec(
        name="forms",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="forms"),
            ArgSpec("include_hidden", "bool", True, named=True),
            ArgSpec("include_options", "bool", True, named=True),
            ArgSpec("base_url", "str", "", named=True, placeholder="https://example.com", allow_ident=True),
        ),
        doc="Extract HTML <form> action, method, and fields.",
    ),
    "microdata": StepSpec(
        name="microdata",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="microdata"),
            ArgSpec("resolve_urls", "bool", False, named=True),
            ArgSpec("base_url", "str", "", named=True, placeholder="https://example.com", allow_ident=True),
            ArgSpec("format", "enum", "raw", options=("raw", "spec", "common"), named=True),
        ),
        doc="Extract HTML5 itemscope/itemprop microdata.",
    ),
    "extract_links": StepSpec(
        name="extract_links",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="links_info"),
            ArgSpec("base_url", "str", "", named=True, placeholder="https://example.com", allow_ident=True),
            ArgSpec("unique", "bool", True, named=True),
            ArgSpec("include_rel_links", "bool", True, named=True),
            ArgSpec("format", "enum", "raw", options=("raw", "spec", "common"), named=True),
        ),
        doc="Extract <a> links, pagination, and discovery links.",
    ),
    "extract_media": StepSpec(
        name="extract_media",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="media"),
            ArgSpec("base_url", "str", "", named=True, placeholder="https://cdn.example.com", allow_ident=True),
            ArgSpec("parse_srcset", "bool", True, named=True),
        ),
        doc="Extract <img>/<source>/<video>/<audio> and srcset.",
    ),
    "readability": StepSpec(
        name="readability",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="article"),
            ArgSpec("include_html", "bool", False, named=True),
            ArgSpec("include_headings", "bool", True, named=True),
            ArgSpec("min_text_len", "int", 25, named=True, placeholder="25"),
        ),
        doc="Extract main article text, title, excerpt, and headings.",
    ),
    "extract_meta": StepSpec(
        name="extract_meta",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "meta", named=True, placeholder="meta"),
            ArgSpec("include_json_ld", "bool", True, named=True),
            ArgSpec("index_json_ld", "bool", False, named=True),
            ArgSpec("format", "enum", "raw", options=("raw", "spec", "common"), named=True),
            ArgSpec("resolve_urls", "bool", False, named=True),
            ArgSpec("base_url", "str", "", named=True, placeholder="https://example.com", allow_ident=True),
        ),
        doc="Extract title, meta tags, OGP, Dublin Core, citations, JSON-LD.",
    ),
    "rdfa": StepSpec(
        name="rdfa",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="rdfa"),
            ArgSpec("resolve_urls", "bool", False, named=True),
            ArgSpec("base_url", "str", "", named=True, placeholder="https://example.com", allow_ident=True),
            ArgSpec("format", "enum", "spec", options=("spec", "common"), named=True),
        ),
        doc="Extract W3C RDFa 1.1 Core/Lite structured data.",
    ),
    "microformats": StepSpec(
        name="microformats",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="mf2"),
            ArgSpec("base_url", "str", "", named=True, placeholder="https://example.com", allow_ident=True),
            ArgSpec("format", "enum", "spec", options=("spec", "common"), named=True),
        ),
        doc="Extract Microformats2 h-* items and rels.",
    ),
    "coins": StepSpec(
        name="coins",
        category="Structured Metadata",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="coins"),
            ArgSpec("format", "enum", "spec", options=("spec", "common"), named=True),
        ),
        doc="Parse OpenURL COinS Z39.88 bibliographic metadata.",
    ),
}
