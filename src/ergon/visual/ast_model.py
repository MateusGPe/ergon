"""Pure-Python dataclass AST and declarative STEP_REGISTRY for xsel2 pipelines."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Literal, Union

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


def new_id() -> str:
    return uuid.uuid4().hex[:8]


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

STEP_REGISTRY: dict[str, StepSpec] = {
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
    # ---------------------------------------------------------------- Text & Manipulation
    "clean": StepSpec(
        name="clean",
        category="Text & Manipulation",
        args=(),
        no_parens_if_empty=True,
        doc="Trim and collapse whitespace (DSL shorthand).",
    ),
    "trim": StepSpec(
        name="trim",
        category="Text & Manipulation",
        args=(),
        aliases=("strip",),
        doc="Trim leading and trailing ASCII whitespace.",
    ),
    "squish": StepSpec(
        name="squish",
        category="Text & Manipulation",
        args=(),
        aliases=("normalize_whitespace",),
        doc="Trim and collapse internal whitespace runs.",
    ),
    "lower": StepSpec(
        name="lower",
        category="Text & Manipulation",
        args=(),
        doc="Lowercase each value.",
    ),
    "upper": StepSpec(
        name="upper",
        category="Text & Manipulation",
        args=(),
        doc="Uppercase each value.",
    ),
    "unescape": StepSpec(
        name="unescape",
        category="Text & Manipulation",
        args=(ArgSpec("url_decode", "bool", True, named=True),),
        doc="Decode backslash escapes and optional %XX sequences.",
    ),
    "replace": StepSpec(
        name="replace",
        category="Text & Manipulation",
        args=(
            ArgSpec("from", "str", "", placeholder="search or {k: v}", omit_default=False),
            ArgSpec("to", "str", "", placeholder="replacement"),
            ArgSpec("first_only", "bool", False, named=True),
        ),
        doc="Replace substring occurrences (or Aho-Corasick mapping).",
    ),
    "split": StepSpec(
        name="split",
        category="Text & Manipulation",
        args=(
            ArgSpec("delimiter", "str", ",", placeholder=",", omit_default=False),
            ArgSpec("keep_empty_parts", "bool", False, named=True),
        ),
        doc="Split each value by delimiter into multiple items.",
    ),
    "join": StepSpec(
        name="join",
        category="Text & Manipulation",
        args=(ArgSpec("delimiter", "str", ", ", placeholder=" | ", omit_default=False),),
        doc="Join all values into a single string.",
    ),
    "prepend": StepSpec(
        name="prepend",
        category="Text & Manipulation",
        args=(ArgSpec("prefix", "str", "", placeholder="https://example.com", omit_default=False),),
        doc="Prepend prefix to each value.",
    ),
    "append": StepSpec(
        name="append",
        category="Text & Manipulation",
        args=(ArgSpec("suffix", "str", "", placeholder=" USD", omit_default=False),),
        doc="Append suffix to each value.",
    ),
    "drop_empty": StepSpec(
        name="drop_empty",
        category="Text & Manipulation",
        args=(ArgSpec("also_trim", "bool", True, named=True),),
        doc="Remove empty (or whitespace-only) items.",
    ),
    "substring": StepSpec(
        name="substring",
        category="Text & Manipulation",
        args=(
            ArgSpec("start_pos", "int", 0, placeholder="0", omit_default=False),
            ArgSpec("length", "int", "", placeholder="optional"),
        ),
        doc="Byte-indexed slice with negative index support.",
    ),
    "strip_comments": StepSpec(
        name="strip_comments",
        category="Text & Manipulation",
        args=(
            ArgSpec("multiline", "bool", True, named=True),
            ArgSpec("single_line", "bool", True, named=True),
        ),
        doc="Strip /* ... */ and // ... comments.",
    ),
    "strip_tags": StepSpec(
        name="strip_tags",
        category="Text & Manipulation",
        args=(),
        doc="Strip HTML/XML tags from values.",
    ),
    "base64_encode": StepSpec(
        name="base64_encode",
        category="Text & Manipulation",
        args=(ArgSpec("urlsafe", "bool", False, named=True),),
        doc="Encode values using standard or URL-safe Base64.",
    ),
    "base64_decode": StepSpec(
        name="base64_decode",
        category="Text & Manipulation",
        args=(ArgSpec("urlsafe", "bool", False, named=True),),
        doc="Decode Base64 values.",
    ),
    "hex_encode": StepSpec(
        name="hex_encode",
        category="Text & Manipulation",
        args=(),
        doc="Encode values as lowercase hexadecimal.",
    ),
    "hex_decode": StepSpec(
        name="hex_decode",
        category="Text & Manipulation",
        args=(ArgSpec("allow_0x_prefix", "bool", True, named=True),),
        doc="Decode hexadecimal strings.",
    ),
    "hash": StepSpec(
        name="hash",
        category="Text & Manipulation",
        args=(ArgSpec("algo", "enum", "fnv1a64", options=("fnv1a64", "sha256")),),
        doc="Compute fnv1a64 or sha256 hex digest.",
    ),
    "hmac_sha256": StepSpec(
        name="hmac_sha256",
        category="Text & Manipulation",
        args=(ArgSpec("secret", "str", "", placeholder="secret", omit_default=False),),
        doc="Compute lowercase hex HMAC-SHA256 digest.",
    ),
    "truncate": StepSpec(
        name="truncate",
        category="Text & Manipulation",
        args=(
            ArgSpec("max_len", "int", 120, placeholder="120", omit_default=False),
            ArgSpec("suffix", "str", "...", placeholder="..."),
        ),
        doc="UTF-8-safe truncation with optional suffix.",
    ),
    "strip_control_chars": StepSpec(
        name="strip_control_chars",
        category="Text & Manipulation",
        args=(ArgSpec("keep_newlines", "bool", True, named=True),),
        doc="Remove ASCII control characters.",
    ),
    "slugify": StepSpec(
        name="slugify",
        category="Text & Manipulation",
        args=(
            ArgSpec("separator", "str", "-", placeholder="-"),
            ArgSpec("max_len", "int", "", named=True, placeholder="40"),
        ),
        doc="Convert text to lowercase ASCII URL slug.",
    ),
    "map_values": StepSpec(
        name="map_values",
        category="Text & Manipulation",
        args=(
            ArgSpec("mapping", "raw", "", placeholder='{"old": "new"}', omit_default=False),
            ArgSpec("default_val", "str", "", named=True, placeholder="unknown"),
        ),
        doc="O(1) exact-string lookup replacement.",
    ),
    "unescape_html": StepSpec(
        name="unescape_html",
        category="Text & Manipulation",
        args=(),
        doc="Decode HTML entities to UTF-8.",
    ),
    "parse_srcset": StepSpec(
        name="parse_srcset",
        category="Text & Manipulation",
        args=(ArgSpec("mode", "enum", "largest", options=("largest", "best", "smallest", "all")),),
        doc="Pick largest, smallest, or all URLs from srcset.",
    ),
    "css_url": StepSpec(
        name="css_url",
        category="Text & Manipulation",
        args=(),
        doc="Extract URLs from CSS url(...) declarations.",
    ),
    "decode_cf_email": StepSpec(
        name="decode_cf_email",
        category="Text & Manipulation",
        args=(),
        aliases=("cf_decode_email",),
        doc="Decode Cloudflare obfuscated email hex strings.",
    ),
    "rot13": StepSpec(
        name="rot13",
        category="Text & Manipulation",
        args=(),
        doc="Apply ASCII ROT13 cipher in place.",
    ),
    "reverse_text": StepSpec(
        name="reverse_text",
        category="Text & Manipulation",
        args=(),
        aliases=("str_reverse",),
        doc="Reverse each string by UTF-8 codepoints.",
    ),
    "visible_text": StepSpec(
        name="visible_text",
        category="Text & Manipulation",
        args=(),
        doc="Extract visible DOM text skipping hidden noise.",
    ),
    "parse_devalue": StepSpec(
        name="parse_devalue",
        category="Text & Manipulation",
        args=(
            ArgSpec("objname", "str", "", placeholder="nuxt"),
            ArgSpec("strict", "bool", True, named=True),
        ),
        doc="Resolve Nuxt 3 __NUXT_DATA__ flat-array payload into dict.",
    ),
    "parse_rsc": StepSpec(
        name="parse_rsc",
        category="Text & Manipulation",
        args=(
            ArgSpec("objname", "str", "", placeholder="rsc"),
            ArgSpec("strict", "bool", True, named=True),
        ),
        doc="Reassemble Next.js App Router Flight payload into dict.",
    ),
    "parse_m3u8": StepSpec(
        name="parse_m3u8",
        category="Text & Manipulation",
        args=(
            ArgSpec("objname", "str", "", placeholder="playlist"),
            ArgSpec("strict", "bool", True, named=True),
        ),
        doc="Parse HLS .m3u8 master/media playlist into dict.",
    ),
    "decrypt_aes128": StepSpec(
        name="decrypt_aes128",
        category="Text & Manipulation",
        args=(
            ArgSpec("key", "str", "", placeholder="32-char hex key", omit_default=False),
            ArgSpec("iv", "str", "", named=True, placeholder="32-char hex iv"),
            ArgSpec("encoding", "enum", "raw", options=("raw", "base64", "hex"), named=True),
            ArgSpec("unpad", "bool", True, named=True),
        ),
        doc="Decrypt AES-128-CBC values.",
    ),
    # ---------------------------------------------------------------- URLs
    "url_join": StepSpec(
        name="url_join",
        category="URLs",
        args=(
            ArgSpec(
                "base",
                "str",
                "base",
                placeholder="base or https://...",
                allow_ident=True,
                omit_default=False,
            ),
        ),
        doc="Resolve relative URL against a base URL or let variable.",
    ),
    "resolve_url": StepSpec(
        name="resolve_url",
        category="URLs",
        args=(
            ArgSpec(
                "base_url",
                "str",
                "base",
                placeholder="base or https://...",
                allow_ident=True,
                omit_default=False,
            ),
        ),
        doc="Resolve relative URLs against base_url.",
    ),
    "url_part": StepSpec(
        name="url_part",
        category="URLs",
        args=(
            ArgSpec(
                "part",
                "enum",
                "host",
                options=("scheme", "host", "port", "path", "query", "fragment"),
                omit_default=False,
            ),
        ),
        doc="Extract a component from each URL.",
    ),
    "query_param": StepSpec(
        name="query_param",
        category="URLs",
        args=(
            ArgSpec("name", "str", "", placeholder="utm_source", omit_default=False),
            ArgSpec("default_val", "str", "", placeholder="direct"),
        ),
        doc="Extract and URL-decode a single query parameter.",
    ),
    "query_params": StepSpec(
        name="query_params",
        category="URLs",
        args=(
            ArgSpec("mapping", "raw", "", placeholder='{"id": "item_id"}', omit_default=False),
            ArgSpec("default_val", "str", "", named=True, placeholder=""),
        ),
        doc="Extract multiple query parameters into dict.",
    ),
    "set_query_param": StepSpec(
        name="set_query_param",
        category="URLs",
        args=(
            ArgSpec("name", "str", "", placeholder="page", omit_default=False),
            ArgSpec("value", "str", "", placeholder="2", omit_default=False),
        ),
        doc="Set or replace a query parameter.",
    ),
    "merge_query_params": StepSpec(
        name="merge_query_params",
        category="URLs",
        args=(
            ArgSpec("params", "raw", "", placeholder='{"page": "2", "sort": "asc"}', omit_default=False),
        ),
        doc="Merge query parameters into URLs.",
    ),
    "strip_query": StepSpec(
        name="strip_query",
        category="URLs",
        args=(
            ArgSpec("keep_params", "list", "", named=True, placeholder="id, page"),
            ArgSpec("drop_params", "list", "", named=True, placeholder="utm_*, fbclid"),
        ),
        doc="Strip all, non-whitelisted, or blacklisted query params.",
    ),
    "normalize_url": StepSpec(
        name="normalize_url",
        category="URLs",
        args=(
            ArgSpec("sort_query", "bool", True, named=True),
            ArgSpec("strip_fragment", "bool", True, named=True),
            ArgSpec("strip_default_port", "bool", True, named=True),
        ),
        doc="Canonicalize scheme, host, port, query, and fragment.",
    ),
    "url_encode": StepSpec(
        name="url_encode",
        category="URLs",
        args=(ArgSpec("space_as_plus", "bool", False, named=True),),
        doc="Percent-encode strings.",
    ),
    "url_decode": StepSpec(
        name="url_decode",
        category="URLs",
        args=(ArgSpec("plus_as_space", "bool", False, named=True),),
        doc="Percent-decode strings.",
    ),
    "filter_urls": StepSpec(
        name="filter_urls",
        category="URLs",
        args=(
            ArgSpec("allowed_domains", "list", "", named=True, placeholder="example.com"),
            ArgSpec("blocked_domains", "list", "", named=True, placeholder="ads.example.com"),
            ArgSpec("allowed_schemes", "list", "http, https", named=True, placeholder="http, https"),
            ArgSpec("same_origin_of", "str", "", named=True, placeholder="https://example.com", allow_ident=True),
        ),
        doc="Filter URLs by scheme, domain suffix, and origin.",
    ),
    # ---------------------------------------------------------------- Regex & Filtering
    "regex_replace": StepSpec(
        name="regex_replace",
        category="Regex & Filtering",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"[^0-9.]", omit_default=False),
            ArgSpec("replacement", "str", "", placeholder="", omit_default=False),
            ArgSpec("flags", "str", "", named=True, placeholder="i / im / s"),
        ),
        aliases=("sub",),
        doc="RE2 global regex replacement.",
    ),
    "regex_filter": StepSpec(
        name="regex_filter",
        category="Regex & Filtering",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"^https://", omit_default=False),
            ArgSpec("negate", "bool", False, named=True),
            ArgSpec("flags", "str", "", named=True, placeholder="i / im / s"),
        ),
        aliases=("grep",),
        doc="Keep (or exclude) values matching RE2 pattern.",
    ),
    "regex_extract": StepSpec(
        name="regex_extract",
        category="Regex & Filtering",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"(\d+)", omit_default=False),
            ArgSpec("group_index", "int", 1, placeholder="1"),
            ArgSpec("flags", "str", "", named=True, placeholder="i / im / s"),
        ),
        aliases=("extract",),
        doc="Extract RE2 regex match or capture group.",
    ),
    "regex_find_all": StepSpec(
        name="regex_find_all",
        category="Regex & Filtering",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"#([a-z0-9_]+)", omit_default=False),
            ArgSpec("group_index", "int", 0, placeholder="0"),
            ArgSpec("flags", "str", "", named=True, placeholder="i / im / s"),
        ),
        doc="Extract all non-overlapping RE2 matches.",
    ),
    "regex_groups": StepSpec(
        name="regex_groups",
        category="Regex & Filtering",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"(?P<w>\d+)x(?P<h>\d+)", omit_default=False),
            ArgSpec("flags", "str", "", named=True, placeholder="i / im / s"),
            ArgSpec("prefix", "str", "", named=True, placeholder="size_"),
        ),
        doc="Extract named RE2 capture groups directly into dict.",
    ),
    "regex_split": StepSpec(
        name="regex_split",
        category="Regex & Filtering",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"[,;]+", omit_default=False),
            ArgSpec("keep_empty", "bool", False, named=True),
            ArgSpec("flags", "str", "", named=True, placeholder="i"),
        ),
        doc="Split values on RE2 regex matches.",
    ),
    "regex_count": StepSpec(
        name="regex_count",
        category="Regex & Filtering",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"\bTODO\b", omit_default=False),
            ArgSpec("flags", "str", "", named=True, placeholder="i"),
            ArgSpec("key", "str", "", named=True, placeholder="todo_count"),
        ),
        doc="Count non-overlapping RE2 matches.",
    ),
    "filter": StepSpec(
        name="filter",
        category="Regex & Filtering",
        args=(ArgSpec("patterns", "list", "", placeholder="+Pro, -Refurbished", omit_default=False),),
        doc="Aho-Corasick multi-pattern include (+)/exclude (-) filter.",
    ),
    "filter_all": StepSpec(
        name="filter_all",
        category="Regex & Filtering",
        args=(ArgSpec("patterns", "list", "", placeholder="NVMe, SSD, 16GB", omit_default=False),),
        doc="Aho-Corasick filter keeping items containing all patterns.",
    ),
    "extract_many": StepSpec(
        name="extract_many",
        category="Regex & Filtering",
        args=(
            ArgSpec("patterns", "list", "", placeholder="C++20, CMake, RE2", omit_default=False),
            ArgSpec("unique", "bool", True, named=True),
        ),
        doc="Find all literal patterns occurring in values.",
    ),
    # ---------------------------------------------------------------- Slicing & Ordering
    "first": StepSpec(
        name="first",
        category="Slicing & Ordering",
        args=(ArgSpec("count", "int", 1, placeholder="1"),),
        aliases=("limit",),
        doc="Keep the first count items.",
    ),
    "last": StepSpec(
        name="last",
        category="Slicing & Ordering",
        args=(ArgSpec("count", "int", 1, placeholder="1"),),
        doc="Keep the last count items.",
    ),
    "nth": StepSpec(
        name="nth",
        category="Slicing & Ordering",
        args=(ArgSpec("index", "int", 0, placeholder="0", omit_default=False),),
        doc="Keep the item at index.",
    ),
    "slice": StepSpec(
        name="slice",
        category="Slicing & Ordering",
        args=(
            ArgSpec("start_index", "int", 0, placeholder="0", omit_default=False),
            ArgSpec("end_index_inclusive", "int", 1, placeholder="3", omit_default=False),
        ),
        doc="Keep inclusive range [start, end].",
    ),
    "unique": StepSpec(
        name="unique",
        category="Slicing & Ordering",
        args=(ArgSpec("preserve_order", "bool", True, named=True),),
        aliases=("dedup",),
        doc="Deduplicate values.",
    ),
    "sort": StepSpec(
        name="sort",
        category="Slicing & Ordering",
        args=(
            ArgSpec("ascending", "bool", True, named=True),
            ArgSpec("numeric", "bool", False, named=True),
        ),
        doc="Sort values lexicographically or numerically.",
    ),
    "reverse": StepSpec(
        name="reverse",
        category="Slicing & Ordering",
        args=(),
        doc="Reverse the order of values.",
    ),
    "default": StepSpec(
        name="default",
        category="Slicing & Ordering",
        args=(ArgSpec("default_value", "str", "", placeholder="N/A", omit_default=False),),
        doc="Fallback value when buffer is empty or whitespace-only.",
    ),
    # ---------------------------------------------------------------- Dates, Prices & Parsing
    "parse_date": StepSpec(
        name="parse_date",
        category="Dates, Prices & Parsing",
        args=(
            ArgSpec("fmt", "str", "", named=True, placeholder="%Y-%m-%d"),
            ArgSpec("output", "enum", "iso", options=("iso", "date", "unix", "unix_ms"), named=True),
            ArgSpec("key", "str", "", named=True, placeholder="posted_date"),
            ArgSpec("tz", "str", "UTC", named=True, placeholder="UTC"),
            ArgSpec("now", "str", "", named=True, placeholder="2026-11-20T12:00:00Z"),
        ),
        doc="Parse dates and relative time expressions via absl::Time.",
    ),
    "format_date": StepSpec(
        name="format_date",
        category="Dates, Prices & Parsing",
        args=(
            ArgSpec("fmt", "str", "%Y-%m-%dT%H:%M:%SZ", placeholder="%Y/%m/%d"),
            ArgSpec("tz", "str", "UTC", named=True, placeholder="UTC"),
            ArgSpec("input_fmt", "str", "", named=True, placeholder=""),
            ArgSpec("key", "str", "", named=True, placeholder="dt"),
        ),
        doc="Format parsed timestamps to target format and timezone.",
    ),
    "parse_price": StepSpec(
        name="parse_price",
        category="Dates, Prices & Parsing",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="price"),
            ArgSpec("prefix", "str", "", named=True, placeholder="price_"),
            ArgSpec("default_currency", "str", "", named=True, placeholder="USD"),
        ),
        doc="Extract {amount, currency, raw} from price strings.",
    ),
    "parse_bytes": StepSpec(
        name="parse_bytes",
        category="Dates, Prices & Parsing",
        args=(
            ArgSpec(
                "unit",
                "enum",
                "bytes",
                options=("bytes", "kb", "mb", "gb", "tb", "pb", "kib", "mib", "gib", "tib", "pib"),
                named=True,
            ),
            ArgSpec("key", "str", "", named=True, placeholder="size_mib"),
        ),
        doc="Parse human-readable byte sizes (SI and IEC).",
    ),
    "unicode_normalize": StepSpec(
        name="unicode_normalize",
        category="Dates, Prices & Parsing",
        args=(ArgSpec("form", "enum", "NFC", options=("NFC", "NFD", "NFKC", "NFKD")),),
        doc="Normalize UTF-8 strings (NFC/NFD/NFKC/NFKD).",
    ),
    "strip_accents": StepSpec(
        name="strip_accents",
        category="Dates, Prices & Parsing",
        args=(),
        doc="Strip Unicode combining marks.",
    ),
    "fuzzy_filter": StepSpec(
        name="fuzzy_filter",
        category="Dates, Prices & Parsing",
        args=(
            ArgSpec("query", "str", "", placeholder="target text", omit_default=False),
            ArgSpec("threshold", "float", 0.8, named=True, placeholder="0.8"),
            ArgSpec("algo", "enum", "jaro_winkler", options=("jaro_winkler", "levenshtein"), named=True),
            ArgSpec("case_sensitive", "bool", False, named=True),
            ArgSpec("sort_by_score", "bool", False, named=True),
        ),
        doc="Filter values by fuzzy string similarity.",
    ),
    "similarity": StepSpec(
        name="similarity",
        category="Dates, Prices & Parsing",
        args=(
            ArgSpec("query", "str", "", placeholder="target text", omit_default=False),
            ArgSpec("algo", "enum", "jaro_winkler", options=("jaro_winkler", "levenshtein"), named=True),
            ArgSpec("case_sensitive", "bool", False, named=True),
            ArgSpec("key", "str", "", named=True, placeholder="score"),
        ),
        doc="Score similarity against query in [0.0, 1.0].",
    ),
    "format_phone": StepSpec(
        name="format_phone",
        category="Dates, Prices & Parsing",
        args=(
            ArgSpec("default_country", "str", "US", named=True, placeholder="US"),
            ArgSpec("style", "enum", "e164", options=("e164", "international", "national", "digits"), named=True),
            ArgSpec("drop_invalid", "bool", True, named=True),
        ),
        doc="Normalize phone numbers.",
    ),
    "extract_phones": StepSpec(
        name="extract_phones",
        category="Dates, Prices & Parsing",
        args=(
            ArgSpec("default_country", "str", "US", named=True, placeholder="US"),
            ArgSpec("style", "enum", "e164", options=("e164", "international", "national", "digits"), named=True),
            ArgSpec("deduplicate", "bool", True, named=True),
        ),
        doc="Extract and format all phone numbers from text.",
    ),
    # ---------------------------------------------------------------- JS, JSON, CSV & Dict
    "js_block": StepSpec(
        name="js_block",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("prefix", "str", "", placeholder="window.__DATA__ ="),),
        aliases=("extract_js_block",),
        doc="Extract balanced JS object/array block after prefix.",
    ),
    "js_blocks": StepSpec(
        name="js_blocks",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("prefixes", "raw", "", placeholder='["app.config", "varObj_*"]', omit_default=False),
            ArgSpec("aliases", "raw", "", named=True, placeholder='{"window.__USER__": "user"}'),
        ),
        aliases=("extract_js_blocks",),
        doc="Extract multiple named JS blocks into dict.",
    ),
    "parse_js": StepSpec(
        name="parse_js",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("objname", "str", "", placeholder="data", omit_default=False),
            ArgSpec("simplify", "bool", True, named=True),
        ),
        doc="Parse extracted JS literal into JSON inside dict.",
    ),
    "set": StepSpec(
        name="set",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("name", "str", "", placeholder="output_key", omit_default=False),
            ArgSpec(
                "type",
                "enum",
                "string",
                options=("string", "int", "float", "number", "bool", "auto"),
                named=True,
            ),
        ),
        doc="Coerce and store values into dict[name].",
    ),
    "append_to": StepSpec(
        name="append_to",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("key", "str", "", placeholder="links", omit_default=False),
            ArgSpec("allow_empty", "bool", False, named=True),
        ),
        doc="Append values into array at dict[key].",
    ),
    "count": StepSpec(
        name="count",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("dict_key", "str", "", placeholder="item_count", omit_default=False),),
        doc="Write len(values) to dict[dict_key] and clear values.",
    ),
    "to_number": StepSpec(
        name="to_number",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="price"),
            ArgSpec("compact", "bool", False, named=True),
            ArgSpec("si", "bool", False, named=True),
            ArgSpec("si_loose", "bool", False, named=True),
        ),
        doc="Parse numeric value from text (shorthand for parse_number).",
    ),
    "parse_number": StepSpec(
        name="parse_number",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("decimal", "str", ".", named=True, placeholder="."),
            ArgSpec("thousands", "str", ",", named=True, placeholder=","),
            ArgSpec("allow_float", "bool", True, named=True),
            ArgSpec("key", "str", "", named=True, placeholder="price"),
            ArgSpec("compact", "bool", False, named=True),
            ArgSpec("si", "bool", False, named=True),
            ArgSpec("si_loose", "bool", False, named=True),
        ),
        doc="Extract and normalize numeric tokens from text.",
    ),
    "parse_duration": StepSpec(
        name="parse_duration",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="duration_sec"),
            ArgSpec("unit", "enum", "seconds", options=("seconds", "ms", "minutes"), named=True),
        ),
        doc="Parse ISO-8601, colon, or prose durations.",
    ),
    "to_int": StepSpec(
        name="to_int",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="count"),
            ArgSpec("default_val", "raw", "", named=True, placeholder="0"),
        ),
        doc="Coerce values to integer.",
    ),
    "to_float": StepSpec(
        name="to_float",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="rating"),
            ArgSpec("default_val", "raw", "", named=True, placeholder="0.0"),
        ),
        doc="Coerce values to float.",
    ),
    "to_bool": StepSpec(
        name="to_bool",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="in_stock"),
            ArgSpec("default_val", "raw", "", named=True, placeholder="false"),
        ),
        doc="Coerce values to boolean.",
    ),
    "cast_keys": StepSpec(
        name="cast_keys",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("schema", "raw", "", placeholder='{"price": "float", "qty": "int"}', omit_default=False),),
        doc="Coerce dict string fields matching schema.",
    ),
    "zip_keys": StepSpec(
        name="zip_keys",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("keys_key", "str", "", placeholder="spec_keys", omit_default=False),
            ArgSpec("values_key", "str", "", placeholder="spec_vals", omit_default=False),
            ArgSpec("target_key", "str", "", placeholder="specs"),
        ),
        doc="Zip two parallel array keys into an object.",
    ),
    "coalesce_keys": StepSpec(
        name="coalesce_keys",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("mapping", "raw", "", placeholder='{"title": ["og_title", "h1"]}', omit_default=False),
            ArgSpec("drop_sources", "bool", True, named=True),
        ),
        doc="Pick first non-empty source dot-path per target key.",
    ),
    "flatten": StepSpec(
        name="flatten",
        category="JS, JSON, CSV & Dict",
        args=(),
        doc="Flatten nested objects using underscore keys.",
    ),
    "unflatten_keys": StepSpec(
        name="unflatten_keys",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("separator", "str", ".", placeholder="."),),
        doc="Expand delimited keys into nested objects.",
    ),
    "group_by": StepSpec(
        name="group_by",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("array_key", "str", "", placeholder="items", omit_default=False),
            ArgSpec("by_key", "str", "", placeholder="category", omit_default=False),
            ArgSpec("out_key", "str", "", placeholder="by_category"),
        ),
        doc="Group array of objects by field value.",
    ),
    "pick_keys": StepSpec(
        name="pick_keys",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("keys_to_keep", "list", "", placeholder="title, price", omit_default=False),),
        doc="Keep only specified keys recursively.",
    ),
    "omit_keys": StepSpec(
        name="omit_keys",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("keys_to_remove", "list", "", placeholder="_tmp, raw_html", omit_default=False),),
        doc="Remove specified keys recursively.",
    ),
    "rename_keys": StepSpec(
        name="rename_keys",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("pairs", "raw", "", placeholder='{"title": "heading"}', omit_default=False),),
        doc="Recursively rename exact object keys.",
    ),
    "merge_keys": StepSpec(
        name="merge_keys",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("source_keys", "list", "", placeholder="primary_tags, extra_tags", omit_default=False),
            ArgSpec("target_key", "str", "", placeholder="all_tags", omit_default=False),
        ),
        doc="Combine top-level array/scalar keys into target_key.",
    ),
    "sort_array": StepSpec(
        name="sort_array",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("ascending", "bool", True, named=True),),
        doc="Recursively sort JSON array elements.",
    ),
    "deduplicate": StepSpec(
        name="deduplicate",
        category="JS, JSON, CSV & Dict",
        args=(),
        doc="Recursively deduplicate JSON array elements.",
    ),
    "jmespath": StepSpec(
        name="jmespath",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("expr", "str", "", placeholder="{title: title, n: length(tags)}", omit_default=False),),
        doc="Transform JSON document with a JMESPath expression.",
    ),
    "jsonpath": StepSpec(
        name="jsonpath",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("expr", "str", "", placeholder="$.items[*].title", omit_default=False),),
        doc="Query JSON document with a JSONPath expression.",
    ),
    "json_pointer": StepSpec(
        name="json_pointer",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("pointer", "str", "", placeholder="/meta/author/name", omit_default=False),
            ArgSpec("key", "str", "", named=True, placeholder="author_name"),
        ),
        doc="Evaluate an RFC 6901 JSON Pointer.",
    ),
    "json_merge_patch": StepSpec(
        name="json_merge_patch",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("patch", "str", "", placeholder='{"verified": true}', omit_default=False),),
        doc="Apply an RFC 7396 JSON Merge Patch.",
    ),
    "json_patch": StepSpec(
        name="json_patch",
        category="JS, JSON, CSV & Dict",
        args=(ArgSpec("patch", "str", "", placeholder='[{"op":"replace","path":"/a","value":1}]', omit_default=False),),
        doc="Apply an RFC 6902 JSON Patch array.",
    ),
    "json_schema": StepSpec(
        name="json_schema",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("schema", "raw", "", placeholder='{type: "object", required: ["title"]}', omit_default=False),
            ArgSpec("strict", "bool", True, named=True),
            ArgSpec("error_key", "str", "_schema_errors", named=True, placeholder="_schema_errors"),
        ),
        doc="Validate dict/dest against a JSON Schema.",
    ),
    "format_metadata": StepSpec(
        name="format_metadata",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("profile", "enum", "common", options=("common", "spec", "ogp", "dublin_core", "citation", "robots"), named=True),
            ArgSpec("source_key", "str", "meta", named=True, placeholder="meta"),
            ArgSpec("target_key", "str", "", named=True, placeholder=""),
        ),
        doc="Reshape extracted metadata into a standard profile.",
    ),
    "json_parse": StepSpec(
        name="json_parse",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("objname", "str", "", placeholder="cfg"),
            ArgSpec("allow_comments", "bool", False, named=True),
            ArgSpec("allow_trailing_comma", "bool", False, named=True),
            ArgSpec("allow_inf_and_nan", "bool", False, named=True),
            ArgSpec("lossless_number", "bool", False, named=True),
            ArgSpec("max_nesting_depth", "int", 1024, named=True, placeholder="1024"),
            ArgSpec("strict", "bool", True, named=True),
            ArgSpec("lenient", "bool", False, named=True),
        ),
        aliases=("json",),
        doc="Parse JSON string from values into dict.",
    ),
    "json_dump": StepSpec(
        name="json_dump",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("pretty", "bool", False, named=True),
            ArgSpec("indent", "int", 2, named=True, placeholder="2"),
            ArgSpec("source_key", "str", "", named=True, placeholder=""),
        ),
        doc="Serialize dict (or dict[source_key]) to JSON string.",
    ),
    "csv_parse": StepSpec(
        name="csv_parse",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("objname", "str", "", placeholder="rows"),
            ArgSpec("assume_header", "bool", True, named=True),
            ArgSpec("delimiter", "str", ",", named=True, placeholder=","),
            ArgSpec("trim", "bool", True, named=True),
            ArgSpec("strict", "bool", True, named=True),
        ),
        doc="Parse CSV values into dict.",
    ),
    "csv_dump": StepSpec(
        name="csv_dump",
        category="JS, JSON, CSV & Dict",
        args=(
            ArgSpec("assume_header", "bool", True, named=True),
            ArgSpec("delimiter", "str", ",", named=True, placeholder=","),
            ArgSpec("trim", "bool", True, named=True),
            ArgSpec("source_key", "str", "", named=True, placeholder=""),
        ),
        doc="Serialize dict/source_key to CSV string.",
    ),
    # ---------------------------------------------------------------- QuickJS
    "exec_scripts": StepSpec(
        name="exec_scripts",
        category="QuickJS",
        args=(
            ArgSpec("selector", "str", "script", placeholder="script"),
            ArgSpec("ignore_errors", "bool", False, named=True),
        ),
        doc="Execute inline <script> tags in sandboxed QuickJS.",
    ),
    "eval_js": StepSpec(
        name="eval_js",
        category="QuickJS",
        args=(
            ArgSpec("code", "str", "", placeholder="JS code or var name", allow_ident=True, omit_default=False),
            ArgSpec("key", "str", "", placeholder="output_key"),
        ),
        doc="Evaluate JavaScript with node, document, values, and dict.",
    ),
    "js_mock": StepSpec(
        name="js_mock",
        category="QuickJS",
        args=(
            ArgSpec("path", "str", "", placeholder="window.config.tier", omit_default=False),
            ArgSpec("value", "raw", "{}", placeholder='[] or { key: "val" }', omit_default=False),
        ),
        doc="Set a JSON/literal value at a dotted JS path.",
    ),
    "js_mock_fn": StepSpec(
        name="js_mock_fn",
        category="QuickJS",
        args=(
            ArgSpec("path", "str", "", placeholder="document.getElementsByTagName", omit_default=False),
            ArgSpec("code", "str", "", placeholder="function (x) { return x; }", omit_default=False),
        ),
        doc="Install a JS mock function at a dotted path.",
    ),
    "js_mock_fetch": StepSpec(
        name="js_mock_fetch",
        category="QuickJS",
        args=(
            ArgSpec("pattern", "str", "", placeholder="/api/price", omit_default=False),
            ArgSpec("status", "int", 200, placeholder="200"),
            ArgSpec("body", "str", "", placeholder='{"price": 49.99}'),
            ArgSpec("headers", "raw", "", placeholder="{}"),
        ),
        doc="Register an offline fetch() mock matching URL pattern.",
    ),
    "js_spy": StepSpec(
        name="js_spy",
        category="QuickJS",
        args=(ArgSpec("path", "str", "", placeholder="window.fetch", omit_default=False),),
        doc="Install a call spy on a dotted JS path.",
    ),
    "js_debug": StepSpec(
        name="js_debug",
        category="QuickJS",
        args=(ArgSpec("key", "str", "", placeholder="js_debug"),),
        doc="Emit the QuickJS session debug report.",
    ),
    "js_shim_state": StepSpec(
        name="js_shim_state",
        category="QuickJS",
        args=(ArgSpec("key", "str", "", placeholder="shim_state"),),
        doc="Recover browser shim state as JSON.",
    ),
    # ---------------------------------------------------------------- Control Flow & Guards
    "save": StepSpec(
        name="save",
        category="Control Flow & Guards",
        args=(ArgSpec("name", "str", "", placeholder="slot_name", omit_default=False),),
        doc="Snapshot values into per-node slot.",
    ),
    "restore": StepSpec(
        name="restore",
        category="Control Flow & Guards",
        args=(ArgSpec("name", "str", "", placeholder="slot_name", omit_default=False),),
        doc="Restore values from per-node slot.",
    ),
    "skip_if_exists": StepSpec(
        name="skip_if_exists",
        category="Control Flow & Guards",
        args=(ArgSpec("selector", "str", "", placeholder=".ad-banner", omit_default=False),),
        doc="Drop current item if selector matches inside node.",
    ),
    "skip_if_empty": StepSpec(
        name="skip_if_empty",
        category="Control Flow & Guards",
        args=(),
        doc="Drop current item if values has no non-whitespace items.",
    ),
    "abort_if_exists": StepSpec(
        name="abort_if_exists",
        category="Control Flow & Guards",
        args=(
            ArgSpec("selector", "str", "", placeholder=".captcha", omit_default=False),
            ArgSpec("key", "str", "", named=True, placeholder="blocked_reason"),
            ArgSpec("reason", "str", "", named=True, placeholder="geo"),
        ),
        doc="Abort remaining extractors if selector matches.",
    ),
    "use": StepSpec(
        name="use",
        category="Control Flow & Guards",
        args=(ArgSpec("name", "str", "", placeholder="pipe_name", allow_ident=True, omit_default=False),),
        doc="Splice a reusable pipe block into the chain.",
    ),
    "include": StepSpec(
        name="include",
        category="Control Flow & Guards",
        args=(ArgSpec("scraper_name", "str", "", placeholder="base_scraper", allow_ident=True, omit_default=False),),
        doc="Append extractors and finalize steps from another scraper.",
    ),
    # ---------------------------------------------------------------- Debugging
    "debug": StepSpec(
        name="debug",
        category="Debugging",
        args=(
            ArgSpec("prefix", "str", "DEBUG: ", placeholder="raw_price"),
            ArgSpec("print_dict", "bool", False, named=True),
            ArgSpec("print_node", "bool", False, named=True),
            ArgSpec("print_slots", "bool", False, named=True),
            ArgSpec("print_loc", "bool", False, named=True),
        ),
        doc="Print live pipeline state to stderr/trace.",
    ),
    "trace": StepSpec(
        name="trace",
        category="Debugging",
        args=(
            ArgSpec("label", "str", "", placeholder="checkpoint"),
            ArgSpec("enabled", "bool", True, named=True),
        ),
        doc="Emit a trace marker or toggle tracing.",
    ),
    "trace_on": StepSpec(
        name="trace_on",
        category="Debugging",
        args=(),
        doc="Enable step trace recording.",
    ),
    "trace_off": StepSpec(
        name="trace_off",
        category="Debugging",
        args=(),
        doc="Disable step trace recording.",
    ),
    "inspect_node": StepSpec(
        name="inspect_node",
        category="Debugging",
        args=(
            ArgSpec("prefix", "str", "NODE", placeholder="NODE"),
            ArgSpec("depth", "int", 1, named=True, placeholder="1"),
            ArgSpec("attrs", "bool", True, named=True),
            ArgSpec("text", "bool", True, named=True),
        ),
        doc="Print DOM node tag, attributes, and text summary.",
    ),
    "dump_slots": StepSpec(
        name="dump_slots",
        category="Debugging",
        args=(
            ArgSpec("prefix", "str", "SLOTS", placeholder="SLOTS"),
            ArgSpec("keys", "list", "", named=True, placeholder="slot1, slot2"),
        ),
        doc="Print save/restore slots.",
    ),
    "snapshot": StepSpec(
        name="snapshot",
        category="Debugging",
        args=(ArgSpec("label", "str", "default", placeholder="before"),),
        doc="Capture values, dict, and slots under label.",
    ),
    "diff": StepSpec(
        name="diff",
        category="Debugging",
        args=(
            ArgSpec("label", "str", "default", placeholder="before"),
            ArgSpec("prefix", "str", "", named=True, placeholder=""),
        ),
        doc="Print diff against a prior snapshot.",
    ),
    "breakpoint": StepSpec(
        name="breakpoint",
        category="Debugging",
        args=(
            ArgSpec("label", "str", "", placeholder="stop"),
            ArgSpec("condition", "str", "", named=True, placeholder=""),
        ),
        doc="Trigger debugger breakpoint hook.",
    ),
    "assert_not_empty": StepSpec(
        name="assert_not_empty",
        category="Debugging",
        args=(ArgSpec("message", "str", "", placeholder="missing value"),),
        doc="Fail if values is empty.",
    ),
    "assert_match": StepSpec(
        name="assert_match",
        category="Debugging",
        args=(
            ArgSpec("pattern", "str", "", placeholder=r"\d+", omit_default=False),
            ArgSpec("message", "str", "", placeholder="pattern mismatch"),
        ),
        doc="Fail if no item in values matches RE2 pattern.",
    ),
    "assert_key": StepSpec(
        name="assert_key",
        category="Debugging",
        args=(
            ArgSpec("key", "str", "", placeholder="title", omit_default=False),
            ArgSpec("message", "str", "", placeholder="missing key"),
        ),
        doc="Fail if dict does not contain key.",
    ),
    # ---------------------------------------------------------------- Eidos
    "eidos_fit": StepSpec(
        name="eidos_fit",
        category="Eidos",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="data"),
            ArgSpec("mode", "str", "auto", named=True, placeholder="auto"),
            ArgSpec("save_model_key", "str", "", named=True, placeholder="model"),
        ),
        doc="Induce zero-selector Eidos template from HTML.",
    ),
    "eidos_extract": StepSpec(
        name="eidos_extract",
        category="Eidos",
        args=(
            ArgSpec("model", "str", "", placeholder="model_name", allow_ident=True, omit_default=False),
            ArgSpec("key", "str", "", named=True, placeholder="data"),
            ArgSpec("normalize", "bool", False, named=True),
        ),
        doc="Replay a compiled Eidos model with optional Exam Gates.",
    ),
    "eidos_distill": StepSpec(
        name="eidos_distill",
        category="Eidos",
        args=(
            ArgSpec("key", "str", "", named=True, placeholder="distilled"),
            ArgSpec("format", "enum", "html", options=("html", "json"), named=True),
            ArgSpec("top_k", "int", 3, named=True, placeholder="3"),
        ),
        doc="Distill DOM into compact HTML or JSON.",
    ),
    # ---------------------------------------------------------------- Other
    "custom": StepSpec(
        name="custom",
        category="Other",
        args=(),
        doc="Raw xsel2 step expression.",
    ),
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
