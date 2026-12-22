"""Unit tests for Ergon IDE core modules and xsel2 (scraperpy) integration."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ergon.cli_sync import extract_scrapers
from ergon.codegen import dsl_to_python_snippet
from ergon.dsl_catalog import filter_completions, get_catalog, lookup_symbol
from ergon.editor.highlighting import detect_lang
from ergon.engine import (
    BatchItemResult,
    JsMockEntry,
    RunConfig,
    classify_batch_item,
    compute_field_coverage,
    discover_folder_files,
    eval_query,
    export_batch_results,
    get_feature_flags,
    is_empty_extraction,
    list_warc_records,
    pack_warc_files,
    read_warc_record_text,
    run_batch,
    run_eidos_operation,
    run_pipeline,
    run_warc_scrape,
)
from ergon.html_tools import format_html_pretty, html_stats, minify_html
from ergon.state import AppState, load_state, save_state


class TestEngineAndBatch(unittest.TestCase):
    def test_feature_flags(self) -> None:
        ff = get_feature_flags()
        self.assertTrue(ff.version)
        self.assertTrue(ff.dom_backend)
        self.assertIn("xsel2", ff.summary)

    def test_dsl_pipeline_execution(self) -> None:
        html = """
        <article class="card">
          <h1>  Mechanical   Keyboard  </h1>
          <span class="price">$199.50</span>
        </article>
        """
        dsl = """
        product = Scraper()
          .$("article.card") {
            find("h1") | clean -> "title"
            | find(".price") | to_number(key="price")
          }
        """
        cfg = RunConfig(mode="dsl", scraper_name="product", collect_metrics=True)
        res = run_pipeline(dsl, html, cfg)
        self.assertTrue(res.ok, msg=res.error_message)
        self.assertEqual(res.output_data["title"], "Mechanical Keyboard")
        self.assertAlmostEqual(res.output_data["price"], 199.5)

    def test_quick_xpath_mode(self) -> None:
        cfg = RunConfig(mode="xpath", selector="//li")
        res = run_pipeline("", "<ul><li>one</li><li>two</li></ul>", cfg)
        self.assertTrue(res.ok, msg=res.error_message)
        self.assertEqual(res.output_data["matches"], ["one", "two"])

    def test_invalid_dsl_reports_error(self) -> None:
        res = run_pipeline("broken = Scraper().not_a_real_step(", "<div></div>", RunConfig())
        self.assertFalse(res.ok)
        self.assertTrue(res.errors)

    def test_empty_classification_and_coverage(self) -> None:
        self.assertTrue(is_empty_extraction(None))
        self.assertTrue(is_empty_extraction(""))
        self.assertTrue(is_empty_extraction("   "))
        self.assertTrue(is_empty_extraction([]))
        self.assertTrue(is_empty_extraction({}))
        self.assertTrue(is_empty_extraction({"a": None, "b": "", "c": []}))
        self.assertFalse(is_empty_extraction({"a": "ok", "b": None}))

        r_ok = BatchItemResult(path="/a.html", ok=True, data={"title": "A", "price": 10})
        r_partial = BatchItemResult(path="/b.html", ok=True, data={"title": "B", "price": None})
        r_empty = BatchItemResult(path="/c.html", ok=True, data={"title": "", "price": None})
        r_fail = BatchItemResult(path="/d.html", ok=False, error="boom")

        self.assertEqual(classify_batch_item(r_ok), "ok")
        self.assertEqual(classify_batch_item(r_partial), "ok")
        self.assertEqual(classify_batch_item(r_empty), "empty")
        self.assertEqual(classify_batch_item(r_fail), "failed")

        cov = dict((k, (pop, tot)) for k, pop, tot in compute_field_coverage([r_ok, r_partial, r_empty, r_fail]))
        self.assertEqual(cov["title"], (2, 3))
        self.assertEqual(cov["price"], (1, 3))

    def test_discover_folder_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.html").write_text("<h1>A</h1>", encoding="utf-8")
            (root / "skip_me.html").write_text("<h1>Skip</h1>", encoding="utf-8")
            sub = root / "sub"
            sub.mkdir()
            (sub / "b.htm").write_text("<h1>B</h1>", encoding="utf-8")
            (sub / "c.xml").write_text("<x/>", encoding="utf-8")
            git_dir = root / ".git"
            git_dir.mkdir()
            (git_dir / "ignored.html").write_text("<h1>No</h1>", encoding="utf-8")

            rec = discover_folder_files(root, patterns="*.html, *.htm, *.xml", recursive=True, exclude="skip_*")
            names = [p.name for p in rec]
            self.assertEqual(names, ["a.html", "b.htm", "c.xml"])

            non_rec = discover_folder_files(root, patterns="*.html", recursive=False, exclude="skip_*")
            self.assertEqual([p.name for p in non_rec], ["a.html"])

    def test_export_batch_results_and_collision(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            results = [
                BatchItemResult(path="/d1/item.html", ok=True, data={"n": 1}),
                BatchItemResult(path="/d2/item.html", ok=True, data={"n": 2}),
                BatchItemResult(path="/d3/fail.html", ok=False, error="bad"),
            ]

            ndjson_p = root / "out.ndjson"
            self.assertEqual(export_batch_results(results, "ndjson", ndjson_p), 3)
            lines = ndjson_p.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 3)
            self.assertEqual(json.loads(lines[2])["status"], "failed")

            arr_p = root / "out.json"
            export_batch_results(results, "json_array", arr_p)
            self.assertEqual(len(json.loads(arr_p.read_text(encoding="utf-8"))), 3)

            obj_p = root / "obj.json"
            export_batch_results(results, "json_object", obj_p)
            obj = json.loads(obj_p.read_text(encoding="utf-8"))
            self.assertEqual(obj["/d1/item.html"]["n"], 1)
            self.assertEqual(obj["/d3/fail.html"]["_error"], "bad")

            out_dir = root / "per_file"
            export_batch_results(results, "out_dir", out_dir)
            self.assertTrue((out_dir / "item.json").is_file())
            self.assertTrue((out_dir / "item_1.json").is_file())
            self.assertTrue((out_dir / "fail.json").is_file())

    def test_eval_query_modes(self) -> None:
        ok, out = eval_query("jmespath", '{"a": 1, "b": 2}', "a")
        self.assertTrue(ok)
        self.assertEqual(json.loads(out), 1)

        ok, out = eval_query("jsonpath", '{"items": [{"x": 10}, {"x": 20}]}', "$.items[*].x")
        self.assertTrue(ok)
        self.assertEqual(json.loads(out), [10, 20])

        ok, out = eval_query(
            "json_schema",
            '{"name": "ergon"}',
            '{"type": "object", "required": ["name"]}',
        )
        self.assertTrue(ok)
        self.assertTrue(json.loads(out)["valid"])

        ok, out = eval_query("aho", "alpha beta gamma", "alpha\ngamma", is_json_input=False)
        self.assertTrue(ok)
        self.assertEqual(json.loads(out)["match_count"], 2)

        ok, out = eval_query("parse_js", "{a: 1, b: 'hi',}", "", is_json_input=False)
        self.assertTrue(ok)
        self.assertEqual(json.loads(out)["a"], 1)

    def test_batch_and_warc(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "a.html"
            f2 = root / "b.html"
            f1.write_text("<h1>First</h1>", encoding="utf-8")
            f2.write_text("<h1>Second</h1>", encoding="utf-8")

            cfg = RunConfig(mode="css", selector="h1")
            ndjson_out = root / "out.ndjson"
            results = run_batch("", [f1, f2], cfg, output_format="ndjson", output_path=ndjson_out, max_workers=2)
            self.assertEqual(len(results), 2)
            self.assertTrue(all(r.ok for r in results))
            self.assertTrue(ndjson_out.is_file())

            ff = get_feature_flags()
            if ff.has_warc:
                warc_path = root / "sample.warc.gz"
                count = pack_warc_files(str(warc_path), [f1, f2], base_url="https://example.test/", gzip=True)
                self.assertEqual(count, 2)
                recs = list_warc_records(str(warc_path))
                self.assertEqual(len(recs), 2)
                url, html = read_warc_record_text(str(warc_path), 0)
                self.assertIn("example.test", url)
                self.assertIn("<h1>", html)
                scraped = run_warc_scrape(str(warc_path), "", cfg)
                self.assertEqual(len(scraped), 2)

    def test_eidos_fit_extract_distill(self) -> None:
        ff = get_feature_flags()
        if not ff.has_eidos:
            self.skipTest("Eidos disabled")
        html = "<ul><li class='item'><h3>One</h3><span>$10</span></li><li class='item'><h3>Two</h3><span>$20</span></li></ul>"
        ok, data, _txt, _ms = run_eidos_operation("fit", html, mode="list")
        self.assertTrue(ok)
        self.assertIsInstance(data, dict)
        ok_d, _d, _txt_d, _ms_d = run_eidos_operation("distill", html, distill_format="html")
        self.assertTrue(ok_d)


class TestHtmlTools(unittest.TestCase):
    def test_html_stats_pretty_and_minify(self) -> None:
        raw = '<div><p>Hello</p><script>const x = "a   b";</script></div>'
        st = html_stats(raw)
        self.assertEqual(st["tags"], 3)
        self.assertEqual(st["scripts"], 1)

        pretty = format_html_pretty(raw)
        self.assertIn("\n  <p>", pretty)
        self.assertIn('const x = "a   b";', pretty)

        minified = minify_html(pretty)
        self.assertIn("><p>Hello</p><", minified)
        self.assertIn('const x = "a   b";', minified)


class TestStateCatalogAndHelpers(unittest.TestCase):
    def test_state_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "state.json"
            st = AppState(
                theme="light",
                last_workspace="/tmp/ws",
                layout_mode="bottom_output",
                auto_run_mode="live",
                batch_glob="*.html, *.xml",
                batch_recursive=False,
                batch_exclude="tmp_*",
                open_secondary_panels=["query"],
                run_config=RunConfig(
                    strict_js=True,
                    js_mocks=[JsMockEntry(kind="value", path="window.x", value="42")],
                ),
            )
            st.push_recent_workspace("/tmp/ws")
            st.push_recent_file("/tmp/ws/a.dsl")
            save_state(st, p)
            loaded = load_state(p)
            self.assertEqual(loaded.theme, "light")
            self.assertEqual(loaded.layout_mode, "bottom_output")
            self.assertEqual(loaded.auto_run_mode, "live")
            self.assertEqual(loaded.batch_glob, "*.html, *.xml")
            self.assertFalse(loaded.batch_recursive)
            self.assertEqual(loaded.batch_exclude, "tmp_*")
            self.assertEqual(loaded.open_secondary_panels, ["query"])
            self.assertTrue(loaded.run_config.strict_js)
            self.assertEqual(loaded.run_config.js_mocks[0].path, "window.x")
            self.assertEqual(loaded.recent_files, ["/tmp/ws/a.dsl"])

    def test_dsl_catalog(self) -> None:
        cat = get_catalog()
        self.assertGreater(len(cat), 80)
        self.assertIsNotNone(lookup_symbol("find"))
        self.assertIsNotNone(lookup_symbol("parse_js"))
        matches = filter_completions("eidos")
        self.assertTrue(any(m.name == "eidos_fit" for m in matches))

    def test_codegen(self) -> None:
        cfg = RunConfig(
            scraper_name="product",
            strict_js=True,
            js_mocks=[JsMockEntry(kind="value", path="window.cfg", value='{"a":1}')],
        )
        code = dsl_to_python_snippet("product = Scraper().select('h1').text().set('t')", cfg, html_path="a.html")
        self.assertIn("import scraperpy as sp", code)
        self.assertIn("set_strict_js(True)", code)
        self.assertIn("js_mock_value", code)

    def test_extract_scrapers_ignores_comments_and_strings(self) -> None:
        dsl = '''
        // fake = Scraper()
        let x = "other = Scraper()"
        alpha = Scraper().select("h1")
        beta := Scraper().select("h2")
        '''
        self.assertEqual(extract_scrapers(dsl), ["alpha", "beta"])

    def test_detect_lang(self) -> None:
        self.assertEqual(detect_lang(Path("a.dsl")), "dsl")
        self.assertEqual(detect_lang(Path("a.html")), "html")
        self.assertEqual(detect_lang(Path("a.xml")), "xml")
        self.assertEqual(detect_lang(Path("a.json")), "json")
        self.assertEqual(detect_lang(Path("a.js")), "js")


if __name__ == "__main__":
    unittest.main()
