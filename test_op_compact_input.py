"""Requirement 5: Operator Precedence accepts compact and spaced input.

Compact input (id+id) must give exactly the same result as the spaced
form (id + id), because both go through the shared tokenizer."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from grammar_analyzer.core.grammar import Grammar, tokenize_input_string
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.algorithms.operator_precedence import (
    operator_precedence_parser)

AMBIGUOUS = "E -> E + E | E * E | E ^ E | ( E ) | id"
LAYERED = "E -> E + T | E - T | T\nT -> T * F | T / F | F\nF -> ( E ) | id"

EXPRESSIONS = ["id+id", "id*id", "id+id*id", "(id+id)*id", "id^id^id"]


def spaced(text):
    """The same expression with a space between every token."""
    tokens, i = [], 0
    while i < len(text):
        tokens.append("id" if text.startswith("id", i) else text[i])
        i += len(tokens[-1])
    return " ".join(tokens)


def parse(grammar_text, text):
    result = analyze_grammar_by_algorithm(Grammar(grammar_text))
    return operator_precedence_parser(
        result["operator_precedence_grammar"],
        result["precedence_result"],
        text,
    )


def trace_rows(outcome):
    trace = outcome["trace"]
    return trace.to_dict("records") if hasattr(trace, "to_dict") else trace


class TestCompactInput(unittest.TestCase):

    def test_compact_expressions_are_accepted(self):
        for grammar in (AMBIGUOUS, LAYERED):
            for text in EXPRESSIONS:
                if "^" in text and grammar == LAYERED:
                    continue
                outcome = parse(grammar, text)
                self.assertTrue(outcome["accepted"], (grammar, text))
                self.assertIsNotNone(outcome["parse_tree"])

    def test_spaced_expressions_are_accepted(self):
        for text in EXPRESSIONS:
            self.assertTrue(parse(AMBIGUOUS, spaced(text))["accepted"], text)

    def test_compact_and_spaced_give_equivalent_results(self):
        for grammar in (AMBIGUOUS, LAYERED):
            for text in EXPRESSIONS:
                if "^" in text and grammar == LAYERED:
                    continue
                a = parse(grammar, text)
                b = parse(grammar, spaced(text))
                self.assertEqual(a["accepted"], b["accepted"], text)
                self.assertEqual(a["message"], b["message"], text)
                self.assertEqual(trace_rows(a), trace_rows(b), text)
                self.assertEqual(repr(a["parse_tree"]),
                                 repr(b["parse_tree"]), text)

    def test_multi_character_terminal_is_one_token(self):
        outcome = parse(AMBIGUOUS, "id+id")
        shifted = [row["Stack"] for row in trace_rows(outcome)]
        self.assertTrue(any("id" in s.split() for s in shifted))
        self.assertFalse(any(s.split() and "i" in s.split() for s in shifted))

    def test_trailing_end_marker_is_accepted(self):
        self.assertTrue(parse(AMBIGUOUS, "id+id$")["accepted"])
        self.assertTrue(parse(AMBIGUOUS, "id + id $")["accepted"])

    def test_unknown_symbol_gets_a_clear_error(self):
        for text in ("id+x", "id + x", "id#id"):
            outcome = parse(AMBIGUOUS, text)
            self.assertFalse(outcome["accepted"], text)
            self.assertIn("Unknown input symbols", outcome["message"], text)

    def test_unknown_symbol_is_reported_not_swallowed(self):
        outcome = parse(AMBIGUOUS, "id+xyz")
        self.assertIn("xyz", outcome["message"])

    def test_invalid_compact_input_is_rejected_like_spaced(self):
        for text in ("id+", "(id+id", "id)", "+id", "idid"):
            a = parse(AMBIGUOUS, text)
            b = parse(AMBIGUOUS, " ".join(tokenize_input_string(
                text, {"+", "*", "^", "(", ")", "id"})))
            self.assertFalse(a["accepted"], text)
            self.assertEqual(a["accepted"], b["accepted"], text)
            self.assertEqual(a["message"], b["message"], text)

    def test_empty_input_is_still_rejected(self):
        self.assertFalse(parse(AMBIGUOUS, "")["accepted"])
        self.assertFalse(parse(AMBIGUOUS, "   ")["accepted"])

    def test_longest_terminal_wins(self):
        text = "E -> E ** E | E * E | id"
        compact = parse(text, "id**id")
        self.assertTrue(compact["accepted"])
        self.assertEqual(trace_rows(compact),
                         trace_rows(parse(text, "id ** id")))

    def test_right_associativity_is_kept_for_compact_input(self):
        for text in ("id^id^id", "id ^ id ^ id"):
            tree = parse(AMBIGUOUS, text)["parse_tree"]
            left, op, right = tree["children"]
            self.assertEqual(op["symbol"], "^")
            self.assertEqual(len(left["children"]), 1)     # E -> id
            self.assertEqual(len(right["children"]), 3)    # E -> E ^ E

    def test_left_associativity_is_kept_for_compact_input(self):
        tree = parse(AMBIGUOUS, "id+id+id")["parse_tree"]
        left, op, right = tree["children"]
        self.assertEqual(len(left["children"]), 3)         # (id+id)
        self.assertEqual(len(right["children"]), 1)        # id


if __name__ == "__main__":
    unittest.main()
