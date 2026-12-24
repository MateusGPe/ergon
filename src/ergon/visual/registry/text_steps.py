"""Text & Manipulation, URLs, and Regex & Filtering step specs."""

from __future__ import annotations

from ergon.visual.registry.types import ArgSpec, StepSpec

TEXT_STEPS: dict[str, StepSpec] = {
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
}
