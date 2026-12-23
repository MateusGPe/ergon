"""Unit tests for ergon.visual AST, serializer, parser, and Python codegen."""

from __future__ import annotations

import unittest
from pathlib import Path

import scraperpy as sp

from ergon.visual import (
    PipeChainNode,
    PipeStepNode,
    RawDslNode,
    SCOPE_SELECTOR_STEPS,
    STEP_ALIASES,
    STEP_REGISTRY,
    ScopeGroupNode,
    XselDocumentAST,
    XselPipelineAST,
    build_example_document,
    parse_dsl_to_ast,
    resolve_step_name,
    serialize_document_to_dsl,
    serialize_document_to_python,
)


class TestVisualDslModelAndSerializer(unittest.TestCase):
    def test_empty_document_serializes_to_empty_string(self) -> None:
        doc = XselDocumentAST()
        self.assertTrue(doc.is_effectively_empty())
        self.assertEqual(serialize_document_to_dsl(doc), "")

    def test_example_document_serializes_and_compiles(self) -> None:
        doc = build_example_document()
        dsl = serialize_document_to_dsl(doc)
        self.assertIn('let base = "https://example.com";', dsl)
        self.assertIn("product = Scraper()", dsl)
        self.assertIn('.$("article.product-card") {', dsl)
        self.assertIn("url_join(base)", dsl)
        self.assertIn('to_number(key="price")', dsl)
        self.assertIn('.$("script") {', dsl)
        self.assertIn("js_block(", dsl)
        self.assertIn('parse_js("state")', dsl)

        compiled = sp.parse_dsl_string(dsl)
        self.assertIn("product", compiled)

    def test_nested_scope_uses_pipe_syntax(self) -> None:
        nested = ScopeGroupNode(
            selector_step="$",
            selector_arg="span.inner",
            children=[
                PipeChainNode(
                    steps=[PipeStepNode(step="text"), PipeStepNode(step="trim")],
                    output_key="label",
                )
            ],
        )
        outer = ScopeGroupNode(
            selector_step="$",
            selector_arg="div.card",
            children=[nested],
        )
        doc = XselDocumentAST(
            pipelines=[XselPipelineAST(pipeline_name="cards", root_children=[outer])]
        )
        dsl = serialize_document_to_dsl(doc)
        self.assertIn('.$("div.card") {', dsl)
        self.assertIn('| $("span.inner") {', dsl)
        self.assertIn('text() | trim() -> "label"', dsl)

    def test_python_codegen_for_example(self) -> None:
        doc = build_example_document()
        py_code = serialize_document_to_python(doc)
        self.assertIn("import scraperpy as sp", py_code)
        self.assertIn("base = 'https://example.com'", py_code)
        self.assertIn("sp.ScraperPy()", py_code)
        self.assertIn(".select('article.product-card')", py_code)
        self.assertIn("sp.Value.Attribute", py_code)
        self.assertIn(".resolve_url(base)", py_code)
        self.assertIn(".set('title')", py_code)

    def test_step_registry_covers_all_documented_steps(self) -> None:
        all_known = set(STEP_REGISTRY.keys()) | set(STEP_ALIASES.keys()) | set(SCOPE_SELECTOR_STEPS)
        documented = {
            # DOM & Selection
            "select", "text", "attr", "find", "find_all", "closest", "parent",
            "siblings", "extract_fields", "fields", "html", "inner_html",
            "outer_html", "tag_name", "classes", "attrs", "xpath", "xpath3",
            # Structured Metadata & Eidos
            "table", "dl", "lists", "headings", "forms", "microdata",
            "extract_links", "extract_media", "readability", "extract_meta",
            "rdfa", "microformats", "coins", "eidos_fit", "eidos_extract",
            "eidos_distill",
            # Text & Manipulation
            "trim", "strip", "squish", "clean", "normalize_whitespace",
            "lower", "upper", "unescape", "replace", "split", "join",
            "prepend", "append", "drop_empty", "substring", "strip_comments",
            "strip_tags", "base64_encode", "base64_decode", "hex_encode",
            "hex_decode", "hash", "hmac_sha256", "truncate",
            "strip_control_chars", "slugify", "map_values", "unescape_html",
            "parse_srcset", "css_url", "decode_cf_email", "cf_decode_email",
            "rot13", "reverse_text", "str_reverse", "visible_text",
            "parse_devalue", "parse_rsc", "parse_m3u8", "decrypt_aes128",
            # URLs
            "resolve_url", "url_join", "url_part", "query_param",
            "query_params", "set_query_param", "merge_query_params",
            "strip_query", "normalize_url", "url_encode", "url_decode",
            "filter_urls",
            # Regex & Filtering
            "regex_replace", "sub", "regex_filter", "grep", "regex_extract",
            "extract", "regex_find_all", "regex_groups", "regex_split",
            "regex_count", "filter", "filter_all", "extract_many",
            # Slicing & Ordering
            "first", "limit", "last", "nth", "slice", "unique", "dedup",
            "sort", "reverse", "default",
            # Dates, Prices & Parsing
            "parse_date", "format_date", "parse_price", "parse_bytes",
            "unicode_normalize", "strip_accents", "fuzzy_filter",
            "similarity", "format_phone", "extract_phones",
            # JS, JSON, CSV & Dict
            "js_block", "extract_js_block", "js_blocks", "extract_js_blocks",
            "parse_js", "set", "append_to", "count", "parse_number",
            "to_number", "parse_duration", "to_int", "to_float", "to_bool",
            "cast_keys", "zip_keys", "coalesce_keys", "flatten",
            "unflatten_keys", "group_by", "pick_keys", "omit_keys",
            "rename_keys", "merge_keys", "sort_array", "deduplicate",
            "jmespath", "jsonpath", "json_pointer", "json_merge_patch",
            "json_patch", "json_schema", "format_metadata", "json_parse",
            "json", "json_dump", "csv_parse", "csv_dump",
            # QuickJS
            "exec_scripts", "eval_js", "js_mock", "js_mock_fn",
            "js_mock_fetch", "js_spy", "js_debug", "js_shim_state",
            # Control Flow & Debugging
            "save", "restore", "tee", "branch", "each", "when_exists",
            "unless_exists", "when_match", "skip_if_exists", "skip_if_empty",
            "abort_if_exists", "finalize", "use", "include", "debug",
            "trace", "trace_on", "trace_off", "inspect_node", "dump_slots",
            "snapshot", "diff", "breakpoint", "assert_not_empty",
            "assert_match", "assert_key",
            # Fallback
            "custom",
        }
        missing = documented - all_known
        self.assertEqual(missing, set(), f"Missing documented steps: {sorted(missing)}")

    def test_aliases_resolve_to_canonical_steps(self) -> None:
        self.assertEqual(resolve_step_name("strip"), "trim")
        self.assertEqual(resolve_step_name("sub"), "regex_replace")
        self.assertEqual(resolve_step_name("grep"), "regex_filter")
        self.assertEqual(resolve_step_name("extract"), "regex_extract")
        self.assertEqual(resolve_step_name("dedup"), "unique")
        self.assertEqual(resolve_step_name("limit"), "first")
        self.assertEqual(resolve_step_name("json"), "json_parse")
        self.assertEqual(resolve_step_name("inner_html"), "html")
        self.assertEqual(resolve_step_name("fields"), "extract_fields")


class TestVisualDslParser(unittest.TestCase):
    def test_empty_text_parses_to_empty_document(self) -> None:
        doc = parse_dsl_to_ast("   \n  ")
        self.assertTrue(doc.is_effectively_empty())

    def test_round_trip_example_document(self) -> None:
        original = build_example_document()
        dsl_1 = serialize_document_to_dsl(original)
        parsed = parse_dsl_to_ast(dsl_1)
        dsl_2 = serialize_document_to_dsl(parsed)
        self.assertEqual(dsl_1, dsl_2)
        compiled = sp.parse_dsl_string(dsl_2)
        self.assertIn("product", compiled)

    def test_multi_pipeline_parsing(self) -> None:
        dsl = """
        let base = "https://example.com";

        product = Scraper()
            .$("article") {
                find("h1") | clean -> "title"
            };

        category = Scraper()
            .$("nav a") {
                attr("href") | url_join(base) -> "links"
            };
        """
        doc = parse_dsl_to_ast(dsl)
        self.assertEqual(len(doc.pipelines), 2)
        self.assertEqual(doc.pipelines[0].pipeline_name, "product")
        self.assertEqual(doc.pipelines[1].pipeline_name, "category")
        self.assertEqual(doc.variables, [("base", "https://example.com")])

    def test_untitled_dsl_parses_as_typed_steps_in_single_chain(self) -> None:
        sample_path = Path(__file__).resolve().parent.parent / "untitled.dsl"
        if not sample_path.is_file():
            self.skipTest("untitled.dsl not present")
        raw_text = sample_path.read_text(encoding="utf-8")
        doc = parse_dsl_to_ast(raw_text)
        self.assertEqual(len(doc.pipelines), 1)
        self.assertEqual(doc.pipelines[0].pipeline_name, "video_page_globals_mock")
        self.assertEqual(doc.pipelines[0].assign_op, ":=")
        self.assertEqual(len(doc.variables), 1)
        self.assertEqual(doc.variables[0][0], "EXTRACT_GLOBALS_JS")

        # Should parse as 1 scope containing 1 pipe chain of 8 typed steps (no custom fallback!)
        self.assertEqual(len(doc.pipelines[0].root_children), 1)
        scope = doc.pipelines[0].root_children[0]
        self.assertIsInstance(scope, ScopeGroupNode)
        self.assertEqual(len(scope.children), 1)
        chain = scope.children[0]
        self.assertIsInstance(chain, PipeChainNode)
        step_names = [s.step for s in chain.steps]
        self.assertEqual(
            step_names,
            [
                "eval_js",
                "js_mock",
                "js_mock",
                "js_mock",
                "js_mock_fn",
                "exec_scripts",
                "eval_js",
                "js_debug",
            ],
        )
        self.assertNotIn("custom", step_names)

        out = serialize_document_to_dsl(doc)
        self.assertIn("js_mock", out)
        self.assertIn("exec_scripts", out)
        self.assertIn("eval_js(EXTRACT_GLOBALS_JS", out)
        self.assertIn("js_debug", out)
        compiled = sp.parse_dsl_string(out)
        self.assertIn("video_page_globals_mock", compiled)

    def test_finalize_and_control_flow_blocks(self) -> None:
        dsl = """
        product = Scraper()
            .$("h1") {
                text | strip -> "title"
            }
            .finalize {
                omit_keys(["_tmp"])
            };
        """
        doc = parse_dsl_to_ast(dsl)
        self.assertEqual(len(doc.pipelines[0].root_children), 2)
        fin = doc.pipelines[0].root_children[1]
        self.assertIsInstance(fin, ScopeGroupNode)
        self.assertEqual(fin.selector_step, "finalize")
        out = serialize_document_to_dsl(doc)
        self.assertIn(".finalize {", out)
        self.assertIn('omit_keys(["_tmp"])', out)
        compiled = sp.parse_dsl_string(out)
        self.assertIn("product", compiled)

    def test_unrecognized_comments_preserved_as_raw_nodes(self) -> None:
        dsl = """
        # top-level comment
        foo = Scraper()
            .$("div") {
                # inside scope
                text() -> "body"
            };
        """
        doc = parse_dsl_to_ast(dsl)
        self.assertTrue(any(isinstance(n, RawDslNode) and "top-level" in n.text for n in doc.prelude))
        scope = doc.pipelines[0].root_children[0]
        self.assertIsInstance(scope, ScopeGroupNode)
        self.assertTrue(any(isinstance(c, RawDslNode) and "inside scope" in c.text for c in scope.children))

    def test_semicolon_free_and_shorthand_grammar(self) -> None:
        dsl = """
        /* multi-line
           header comment */
        let base = "https://example.com"

        p1 = Scraper()
            |> $("a.link", "links") {
                @href | url_join(base) -> "abs"
                | @"data-label" ?? "untitled" >> "label"
                | @("data-id") as "id"
                | find_all("span") | [0] -> "first_span"
                | find_all("span") | [-1] -> "last_span"
            }

        p2: ScraperPy()
            .select("h1") {
                text | strip -> "title"
            }
        """
        doc = parse_dsl_to_ast(dsl)
        self.assertEqual(doc.variables, [("base", "https://example.com")])
        self.assertEqual([p.pipeline_name for p in doc.pipelines], ["p1", "p2"])
        self.assertTrue(any("header comment" in n.text for n in doc.prelude))

        p1_scope = doc.pipelines[0].root_children[0]
        self.assertIsInstance(p1_scope, ScopeGroupNode)
        chains = [c for c in p1_scope.children if isinstance(c, PipeChainNode)]
        self.assertEqual(len(chains), 5)
        self.assertEqual(([s.step for s in chains[0].steps], chains[0].output_key), (["attr", "url_join"], "abs"))
        self.assertEqual(([s.step for s in chains[1].steps], chains[1].output_key), (["attr", "default"], "label"))
        self.assertEqual(([s.step for s in chains[2].steps], chains[2].output_key), (["attr"], "id"))
        self.assertEqual(([s.step for s in chains[3].steps], chains[3].output_key), (["find_all", "nth"], "first_span"))
        self.assertEqual(([s.step for s in chains[4].steps], chains[4].output_key), (["find_all", "last"], "last_span"))

    def test_all_steps_showcase_parses_without_custom_steps(self) -> None:
        showcase = Path("/home/mateusgp/projects/xsel2/examples/all_steps_showcase.dsl")
        if not showcase.is_file():
            self.skipTest("xsel2 all_steps_showcase.dsl not present")
        doc = parse_dsl_to_ast(showcase.read_text(encoding="utf-8"))
        self.assertEqual(doc.variables, [("base_origin", "https://shop.example.com")])
        self.assertEqual(
            [p.pipeline_name for p in doc.pipelines],
            [
                "dom_and_text",
                "urls_dates_unicode",
                "algorithms_and_matching",
                "types_tables_and_dict",
                "serialization",
                "json_transforms",
                "debug_trace",
            ],
        )
        custom_steps: list[str] = []
        for pl in doc.pipelines:
            for ch in pl.root_children:
                if isinstance(ch, ScopeGroupNode):
                    for sub in ch.children:
                        if isinstance(sub, PipeChainNode):
                            custom_steps.extend(s.raw_args for s in sub.steps if s.step == "custom")
                elif isinstance(ch, PipeChainNode):
                    custom_steps.extend(s.raw_args for s in ch.steps if s.step == "custom")
        self.assertEqual(custom_steps, [])

        out = serialize_document_to_dsl(doc)
        self.assertIn('url_part("host")', out)
        self.assertIn('join(" | ")', out)
        self.assertIn('debug("SHOWCASE: ")', out)
        self.assertIn('replace({"USB-C": "Type-C", "Hot-Swap": "Hotswap"})', out)
        compiled = sp.parse_dsl_string(out)
        self.assertEqual(
            sorted(compiled.keys()),
            [
                "algorithms_and_matching",
                "debug_trace",
                "dom_and_text",
                "json_transforms",
                "serialization",
                "types_tables_and_dict",
                "urls_dates_unicode",
            ],
        )


if __name__ == "__main__":
    unittest.main()
