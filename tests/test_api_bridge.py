"""Non-GUI smoke tests for ApiBridge JSON-serializable methods."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ergon.api import ApiBridge


class TestApiBridge(unittest.TestCase):
    def test_initial_state_and_catalog_json_serializable(self) -> None:
        api = ApiBridge()
        init = api.get_initial_state()
        self.assertIn("state", init)
        self.assertIn("features", init)
        self.assertIn("palettes", init)
        json.dumps(init)

        catalog = api.get_dsl_catalog()
        self.assertTrue(len(catalog) > 0)
        json.dumps(catalog)

    def test_pipeline_sync_and_visual_codec(self) -> None:
        api = ApiBridge()
        dsl = """
        product = Scraper()
          .$("article.card") {
            find("h1") | clean -> "title"
          }
        """
        html = '<article class="card"><h1>  Hello World  </h1></article>'
        res = api.run_pipeline_sync(dsl, html, {"mode": "dsl", "scraper_name": "product"})
        self.assertTrue(res["ok"], msg=res.get("error_message"))
        json.dumps(res)

        parsed = api.parse_dsl_to_ast(dsl)
        self.assertTrue(parsed["ok"])
        ser = api.serialize_ast_to_dsl(parsed["ast"])
        self.assertTrue(ser["ok"])
        self.assertIn("article.card", ser["dsl"])

    def test_workspace_crud_and_html_tools(self) -> None:
        api = ApiBridge()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = api.create_file(str(root), "sample.html")
            self.assertTrue(f["ok"])
            w = api.write_file(f["path"], "<div><p>Hi</p></div>")
            self.assertTrue(w["ok"])
            r = api.read_file(f["path"])
            self.assertTrue(r["ok"])
            self.assertEqual(r["content"], "<div><p>Hi</p></div>")

            stats = api.get_html_stats(r["content"])
            self.assertEqual(stats["tags"], 2)

            fmt = api.format_html(r["content"], minify=True)
            self.assertTrue(fmt["ok"])


if __name__ == "__main__":
    unittest.main()
