"""Requirement 3: a grammar whose left recursion survives the transformation
must not be reported as Recursive Descent compatible."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core.transformation_views import (
    detect_left_recursion, left_recursion_view)
from grammar_analyzer.algorithms.recursive_descent import (
    parse_recursive_descent_backtracking as parse)

RD = "Recursive Descent"

# (grammar, a string the grammar really generates)
STUCK = [
    ("S -> A S b | a\nA -> ε", "a b"),
    ("S -> A a | b\nA -> S c | ε", "b c a"),
    ("S -> S a | A S b | c\nA -> ε", "c"),
]
REMOVABLE = [
    "S -> A a | b\nA -> S c | d",
    "E -> E + T | T\nT -> id",
    "S -> S x | A a | b\nA -> S c | d",
]


def analyse(text):
    return analyze_grammar_by_algorithm(Grammar(text))


def rd_entry(result):
    return next(e for e in result["compatibility"]
                if e["algorithm"].startswith(RD))


class TestRemainingRecursion(unittest.TestCase):

    def test_leftover_recursion_is_recorded(self):
        for text, _ in STUCK:
            result = analyse(text)
            self.assertTrue(result["remaining_left_recursion"], text)
            self.assertEqual(result["remaining_left_recursion"],
                             detect_left_recursion(result["grammar"]))

    def test_rd_is_not_compatible_and_says_why(self):
        for text, _ in STUCK:
            entry = rd_entry(analyse(text))
            self.assertEqual(entry["status"], "Not compatible", text)
            self.assertIn("Left recursion remains", entry["reason"])
            self.assertTrue(entry["issues"])

    def test_rd_not_offered_as_available_algorithm(self):
        for text, _ in STUCK:
            self.assertNotIn("Recursive Descent with Backtracking",
                             analyse(text)["algorithms"])

    def test_warning_is_shown(self):
        for text, _ in STUCK:
            self.assertTrue(any("Left recursion remains" in w
                                for w in analyse(text)["warnings"]), text)

    def test_the_old_misleading_case_is_really_a_rejection(self):
        # The grammar generates the string, the parser rejects it, so
        # "Compatible" would have been wrong.
        for text, string in STUCK[:2]:
            result = analyse(text)
            _, ok, _, _ = parse(result["grammar"], string)
            self.assertFalse(ok, text)
            self.assertNotEqual(rd_entry(result)["status"], "Compatible")

    def test_removable_recursion_is_unchanged(self):
        for text in REMOVABLE:
            result = analyse(text)
            self.assertEqual(result["remaining_left_recursion"], [], text)
            self.assertEqual(rd_entry(result)["status"], "Compatible", text)
            self.assertIn("Recursive Descent with Backtracking",
                          result["algorithms"])

    def test_removable_grammar_still_parses(self):
        result = analyse("E -> E + T | T\nT -> id")
        _, ok, _, _ = parse(result["grammar"], "id + id + id")
        self.assertTrue(ok)

    def test_no_recursion_grammar_has_nothing_remaining(self):
        result = analyse("S -> a S b | a")
        self.assertEqual(result["remaining_left_recursion"], [])
        self.assertEqual(rd_entry(result)["status"], "Compatible")

    def test_view_marks_leftover_as_not_removed(self):
        view = left_recursion_view(analyse("S -> A S b | a\nA -> ε"))
        self.assertTrue(view["unhandled"])
        self.assertTrue(all("NOT removed" in r[4]
                            for r in view["detection_rows"]))

    def test_view_does_not_claim_direct_only(self):
        view = left_recursion_view(analyse("S -> A a | b\nA -> S c | ε"))
        for row in view["detection_rows"]:
            self.assertNotIn("direct left recursion only", row[4])


if __name__ == "__main__":
    unittest.main()
