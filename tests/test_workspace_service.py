"""Unit tests for pure-Python workspace_service."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ergon.workspace_service import (
    create_file,
    create_folder,
    delete_entry,
    list_directory,
    read_text_file,
    rename_entry,
    write_text_file,
)


class TestWorkspaceService(unittest.TestCase):
    def test_crud_and_listing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Ignored dir should not show up
            (root / "__pycache__").mkdir()
            sub = create_folder(root, "pages")
            f1 = create_file(sub, "index.html")
            write_text_file(f1, "<h1>Hello</h1>")
            self.assertEqual(read_text_file(f1), "<h1>Hello</h1>")

            f2 = rename_entry(f1, "home.html")
            self.assertTrue(f2.is_file())
            self.assertFalse(f1.exists())

            entries = list_directory(root)
            names = [e["name"] for e in entries]
            self.assertEqual(names, ["pages"])

            filtered = list_directory(root, filter_text="home")
            self.assertEqual(len(filtered), 1)
            self.assertEqual(filtered[0]["children"][0]["name"], "home.html")

            delete_entry(f2)
            self.assertFalse(f2.exists())
            delete_entry(sub)
            self.assertFalse(sub.exists())

    def test_rejects_path_separators(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                create_file(root, "../escape.txt")
            with self.assertRaises(ValueError):
                create_folder(root, "a/b")


if __name__ == "__main__":
    unittest.main()
