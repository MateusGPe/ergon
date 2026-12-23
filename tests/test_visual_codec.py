"""Unit tests for Visual DSL AST JSON codec."""

from __future__ import annotations

import json
import unittest

from ergon.visual.codec import (
    ast_to_dict,
    ast_to_python,
    dict_to_ast,
    get_example_ast_json,
    get_step_catalog_json,
    parse_dsl_json,
    serialize_ast_json,
)
from ergon.visual.ast_model import build_example_document
from ergon.visual.serializer import serialize_document_to_dsl


class TestVisualCodec(unittest.TestCase):
    def test_round_trip_example_document(self) -> None:
        doc = build_example_document()
        dsl_before = serialize_document_to_dsl(doc)
        payload = ast_to_dict(doc)
        # Must be cleanly JSON-serializable
        encoded = json.dumps(payload)
        decoded = json.loads(encoded)
        rebuilt = dict_to_ast(decoded)
        dsl_after = serialize_document_to_dsl(rebuilt)
        self.assertEqual(dsl_before, dsl_after)

    def test_parse_and_serialize_json(self) -> None:
        example_dict = get_example_ast_json()
        dsl = serialize_ast_json(example_dict)
        reparsed = parse_dsl_json(dsl)
        self.assertIn("pipelines", reparsed)
        self.assertTrue(reparsed["pipelines"])
        py_code = ast_to_python(example_dict)
        self.assertIn("ScraperPy", py_code)

    def test_step_catalog_json(self) -> None:
        cat = get_step_catalog_json()
        self.assertTrue(cat["categories"])
        self.assertIn("select", cat["steps"])
        self.assertIn("find", cat["steps"])
        encoded = json.dumps(cat)
        self.assertTrue(len(encoded) > 100)


if __name__ == "__main__":
    unittest.main()
