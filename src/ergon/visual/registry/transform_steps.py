"""Slicing & Ordering, Dates/Prices & Parsing, and JS/JSON/CSV/Dict step specs."""

from __future__ import annotations

from ergon.visual.registry.types import ArgSpec, StepSpec

TRANSFORM_STEPS: dict[str, StepSpec] = {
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
}
