"""Non-GUI smoke tests for ApiBridge JSON-serializable methods."""

from __future__ import annotations

import json
import tempfile
import threading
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

    def test_window_lifecycle_methods_without_window(self) -> None:
        api = ApiBridge()
        self.assertEqual(api.set_window_title("Ergon Test"), {"ok": True})
        self.assertTrue(api.handle_close_request())
        self.assertEqual(api.force_close(), {"ok": True})

    def test_handle_close_request_does_not_block_on_evaluate_js(self) -> None:
        """Regression: Qt closeEvent deadlocks if emit() runs evaluate_js synchronously."""
        close_returned = threading.Event()
        eval_called = threading.Event()
        eval_thread_id: list[int] = []
        caller_thread_id: list[int] = []

        class FakeWindow:
            width = 1200
            height = 800

            def evaluate_js(self, script: str) -> None:
                eval_thread_id.append(threading.get_ident())
                # Mirror Qt's event loop: JS evaluation cannot finish until
                # handle_close_request() returns control to the main thread.
                if not close_returned.wait(timeout=2.0):
                    raise RuntimeError("evaluate_js deadlocked waiting for closeEvent to return")
                eval_called.set()

            def destroy(self) -> None:
                pass

        api = ApiBridge()
        api.attach_window(FakeWindow())

        result_holder: list[bool] = []

        def _invoke() -> None:
            caller_thread_id.append(threading.get_ident())
            result_holder.append(api.handle_close_request())

        caller = threading.Thread(target=_invoke)
        caller.start()
        caller.join(timeout=1.0)

        try:
            self.assertFalse(caller.is_alive(), "handle_close_request() blocked waiting on evaluate_js")
            self.assertEqual(result_holder, [False])
        finally:
            close_returned.set()
            caller.join(timeout=1.0)

        self.assertTrue(eval_called.wait(timeout=1.0), "app:close_requested event was not emitted")
        self.assertNotEqual(eval_thread_id[0], caller_thread_id[0])
        self.assertEqual(api.force_close(), {"ok": True})
        self.assertTrue(api.handle_close_request())

    def test_force_close_defers_window_destroy(self) -> None:
        """Regression: destroying Qt window inline strands PyWebView's non-daemon _call thread."""
        destroyed = threading.Event()
        destroy_thread_id: list[int] = []
        caller_thread_id = threading.get_ident()

        class FakeWindow:
            width = 1200
            height = 800

            def destroy(self) -> None:
                destroy_thread_id.append(threading.get_ident())
                destroyed.set()

        api = ApiBridge()
        api.attach_window(FakeWindow())

        self.assertEqual(api.force_close(), {"ok": True})
        # Window must not be destroyed inline before force_close() returns to JS.
        self.assertFalse(destroyed.is_set(), "win.destroy() ran synchronously inside force_close()")
        self.assertTrue(api.handle_close_request())
        self.assertTrue(destroyed.wait(timeout=1.0), "deferred win.destroy() did not run")
        self.assertNotEqual(destroy_thread_id[0], caller_thread_id)


if __name__ == "__main__":
    unittest.main()
