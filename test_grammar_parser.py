
"""Tests for the grammar reader and input tokenizer."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unittest

from grammar_analyzer.core.grammar import (
    Grammar,
    tokenize_input_string,
)


class TestGrammarParser(unittest.TestCase):

    def test_start_symbol(self):
        grammar = Grammar("S -> a A\nA -> b")

        self.assertEqual(grammar.start_symbol, "S")

    def test_non_terminals(self):
        grammar = Grammar("S -> a A\nA -> b")

        self.assertEqual(
            grammar.non_terminals,
            {"S", "A"}
        )

    def test_terminals(self):
        grammar = Grammar("S -> a A\nA -> b")

        self.assertEqual(
            grammar.terminals,
            {"a", "b"}
        )

    def test_productions(self):
        grammar = Grammar("S -> a A | b\nA -> c")

        self.assertEqual(
            grammar.productions["S"],
            [["a", "A"], ["b"]]
        )

    def test_epsilon_production(self):
        grammar = Grammar("S -> a | epsilon")

        self.assertIn(
            ["ε"],
            grammar.productions["S"]
        )

    def test_empty_grammar(self):
        grammar = Grammar("")

        self.assertTrue(
            any("empty" in error.lower()
                for error in grammar.errors)
        )

    def test_input_tokenizer(self):
        tokens = tokenize_input_string(
            "abc",
            {"a", "b", "c"}
        )

        self.assertEqual(tokens, ["a", "b", "c"])

    def test_spaced_input_tokenizer(self):
        tokens = tokenize_input_string(
            "a b c",
            {"a", "b", "c"}
        )

        self.assertEqual(tokens, ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
