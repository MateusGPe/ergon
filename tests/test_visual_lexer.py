"""Unit tests for ergon.visual.lexer low-level DSL scanning helpers."""

from __future__ import annotations

import unittest

from ergon.visual.lexer import (
    find_arrow_output,
    find_matching_delim,
    skip_comment,
    skip_ws_and_comments,
    split_chain_steps,
    split_top_level,
    split_top_level_statements,
    unquote,
)


class TestVisualLexer(unittest.TestCase):
    def test_unquote(self) -> None:
        self.assertEqual(unquote('"hello"'), "hello")
        self.assertEqual(unquote("'hello'"), "hello")
        self.assertEqual(unquote(r'"a \"b\" \\c"'), 'a "b" \\c')
        self.assertEqual(unquote(r"'a \'b\' \\c'"), "a 'b' \\c")
        self.assertEqual(unquote("bare_ident"), "bare_ident")
        self.assertEqual(unquote("  'spaced'  "), "spaced")

    def test_skip_comment_and_ws(self) -> None:
        self.assertEqual(skip_comment("# hello\nworld", 0), 7)
        self.assertEqual(skip_comment("// hello\nworld", 0), 8)
        self.assertEqual(skip_comment("/* block */after", 0), 11)
        self.assertEqual(skip_comment("code", 0), 0)
        self.assertEqual(skip_ws_and_comments("  # c\n  // d\n  /* e */x", 0), 22)

    def test_split_top_level_respects_quotes_comments_and_brackets(self) -> None:
        src = 'a, "b, c", fn(1, 2), [x, y], {k: v} # ,ignored'
        parts = [p.strip() for p in split_top_level(src, ",")]
        self.assertEqual(parts[0], "a")
        self.assertEqual(parts[1], '"b, c"')
        self.assertEqual(parts[2], "fn(1, 2)")
        self.assertEqual(parts[3], "[x, y]")
        self.assertEqual(parts[4], "{k: v} # ,ignored")

    def test_split_top_level_statements(self) -> None:
        src = 'let base = "https://x.com";\nproduct = Scraper().$("a") { text() }\nother = Scraper().text()'
        stmts = [(s.strip(), semi) for s, semi in split_top_level_statements(src)]
        self.assertEqual(len(stmts), 3)
        self.assertEqual(stmts[0], ('let base = "https://x.com"', True))
        self.assertFalse(stmts[1][1])
        self.assertTrue(stmts[2][0].startswith("other ="))

    def test_find_matching_delim(self) -> None:
        text = 'foo(")", (1, 2)) { a { b } }'
        self.assertEqual(find_matching_delim(text, 3, "(", ")"), 15)
        self.assertEqual(find_matching_delim(text, 17, "{", "}"), len(text) - 1)
        self.assertEqual(find_matching_delim("foo(unclosed", 3, "(", ")"), -1)

    def test_find_arrow_output(self) -> None:
        self.assertEqual(find_arrow_output('find("h1") | clean() -> "title"'), ('find("h1") | clean()', "title"))
        self.assertEqual(find_arrow_output('text() >> "name"'), ("text()", "name"))
        self.assertEqual(find_arrow_output('text() as "label"'), ("text()", "label"))
        self.assertEqual(find_arrow_output('find("a -> b")'), ('find("a -> b")', ""))

    def test_split_chain_steps(self) -> None:
        steps = split_chain_steps('find("a|b") |> trim() | clean() ?? "fallback"')
        self.assertEqual(
            steps,
            [
                ('find("a|b")', False),
                ("trim()", False),
                ("clean()", False),
                ('"fallback"', True),
            ],
        )


if __name__ == "__main__":
    unittest.main()
