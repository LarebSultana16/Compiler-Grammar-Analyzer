
"""Tests for the grammar validator."""

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.validator import validate_grammar


class TestGrammarValidator(unittest.TestCase):

    def test_valid_grammar(self):
        grammar = Grammar("S -> a A\nA -> b")

        result = validate_grammar(grammar)

        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])

    def test_unreachable_non_terminal(self):
        grammar = Grammar("S -> a\nA -> b")

        result = validate_grammar(grammar)

        self.assertTrue(
            any("unreachable" in warning.lower()
                for warning in result["warnings"])
        )

    def test_non_productive_non_terminal(self):
        grammar = Grammar("S -> a\nA -> A")

        result = validate_grammar(grammar)

        self.assertTrue(
            any("cannot derive a terminal string" in warning.lower()
                for warning in result["warnings"])
        )

    def test_empty_language(self):
        grammar = Grammar("S -> A\nA -> A")

        result = validate_grammar(grammar)

        self.assertFalse(result["valid"])
        self.assertTrue(
            any("empty language" in error.lower()
                for error in result["errors"])
        )

    def test_missing_production(self):
        grammar = Grammar("S -> a\nA -> b")

        # Remove A's production to simulate a declared
        # non-terminal without any production.
        grammar.productions["A"] = []

        result = validate_grammar(grammar)

        self.assertFalse(result["valid"])
        self.assertTrue(
            any("has no production" in error.lower()
                for error in result["errors"])
        )

    def test_cleaned_grammar(self):
        grammar = Grammar("S -> a A\nA -> b\nB -> c")

        result = validate_grammar(
            grammar,
            return_cleaned=True
        )

        self.assertIn("cleaned_grammar", result)
        self.assertIn("B", result["removed_non_terminals"])
        self.assertEqual(
            result["cleaned_grammar"].start_symbol,
            "S"
        )


if __name__ == "__main__":
    unittest.main()
