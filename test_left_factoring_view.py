"""Tests for the Left Factoring Transformation view."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import copy
import itertools
import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core.transformation_views import left_factoring_view, left_recursion_view
from grammar_analyzer.algorithms.lr import parse_slr1
from grammar_analyzer.algorithms.recursive_descent import parse_recursive_descent_backtracking as rd

GRAMMARS = [
    "A -> a b | a c",
    "S -> a b c | a b d | a e | f",
    "S -> a | a b",
    "S -> a S a | a",
    "S -> S a | S b | c d | c e",
    "S -> a b | a b c | a b d",
    "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id",
    "S -> a A | b\nA -> c",
]


def run(text):
    result = analyze_grammar_by_algorithm(Grammar(text))
    return result, left_factoring_view(result)


def lines(grammar):
    return [f"{l} -> {' | '.join(' '.join(r) or 'ε' for r in a)}" for l, a in grammar.productions.items()]


class TestFactoringView(unittest.TestCase):

    def test_headers(self):
        _, v = run("A -> a b | a c")
        self.assertEqual(v["step_headers"], ["Step", "Original Production", "Common Prefix",
                                             "Transformation Applied", "New Productions"])

    def test_simple_example_from_the_requirements(self):
        _, v = run("A -> a b | a c")
        self.assertEqual(v["final_lines"], ["A -> a A_FACTORED", "A_FACTORED -> b | c"])
        self.assertEqual(len(v["step_rows"]), 2)
        self.assertEqual(v["step_rows"][0][1], "A -> a b | a c")
        self.assertEqual(v["step_rows"][0][2], "a")
        self.assertEqual(v["step_rows"][1][4], "A -> a A_FACTORED\nA_FACTORED -> b | c")
        self.assertEqual(v["new_non_terminals"], ["A_FACTORED"])

    def test_no_prefix_means_no_steps(self):
        for g in ["S -> a A | b\nA -> c", "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id"]:
            _, v = run(g)
            self.assertTrue(v["available"])
            self.assertFalse(v["has_steps"])
            self.assertEqual(v["step_rows"], [])

    def test_multiple_steps_longest_prefix_first(self):
        _, v = run("S -> a b c | a b d | a e | f")
        self.assertEqual([r[0] for r in v["step_rows"]], ["1.1", "1.2", "2.1", "2.2"])
        self.assertEqual([v["step_rows"][0][2], v["step_rows"][2][2]], ["a b", "a"])
        # the second step starts from the production as the first step left it
        self.assertEqual(v["step_rows"][2][1], "S -> a b S_FACTORED | a e | f")
        self.assertEqual(v["factored_non_terminals"], ["S"])

    def test_epsilon_suffix(self):
        _, v = run("S -> a | a b")
        self.assertIn("S_FACTORED -> ε | b", v["final_lines"])

    def test_replay_always_reproduces_the_real_grammar(self):
        for g in GRAMMARS:
            result, v = run(g)
            self.assertTrue(v["consistent"], g)
            self.assertEqual(v["final_lines"], lines(result["grammar"]))

    def test_before_factoring_is_the_recursion_free_grammar(self):
        result, v = run("S -> S a | S b | c d | c e")
        self.assertEqual(v["input_lines"], left_recursion_view(result)["final_lines"])
        self.assertEqual(v["input_lines"][0], "S -> c d S' | c e S'")
        self.assertNotEqual(v["input_lines"], v["final_lines"])

    def test_original_grammar_is_not_modified(self):
        for g in GRAMMARS:
            grammar = Grammar(g)
            before = (copy.deepcopy(grammar.productions), set(grammar.non_terminals), set(grammar.terminals))
            result = analyze_grammar_by_algorithm(grammar)
            self.assertEqual(before, (grammar.productions, grammar.non_terminals, grammar.terminals))
            self.assertEqual(left_factoring_view(result)["original_lines"], lines(grammar))

    def test_no_name_clash_with_existing_symbols(self):
        result, v = run("S -> a b | a c\nS_FACTORED -> x")
        if result["valid"]:
            names = [l.split(" -> ")[0] for l in v["final_lines"]]
            self.assertEqual(len(names), len(set(names)))

    def test_statement_of_the_limit(self):
        _, v = run("A -> a b | a c")
        self.assertIn("identical leading symbols", v["limit_note"])


class TestLanguagePreserved(unittest.TestCase):

    def check(self, text, max_len):
        result = analyze_grammar_by_algorithm(Grammar(text))
        self.assertTrue(result["is_slr1"], text)
        terminals = sorted(result["original_grammar"].terminals)
        accepted = 0
        for n in range(1, max_len + 1):
            for combo in itertools.product(terminals, repeat=n):
                string = " ".join(combo)
                _, ok_lr, _, _ = parse_slr1(string, result["slr1_tables"])
                _, ok_rd, _, _ = rd(result["grammar"], string)
                self.assertEqual(ok_lr, ok_rd, f"{text!r} on {string!r}")
                accepted += ok_lr
        self.assertGreater(accepted, 1, text)

    def test_simple(self):
        self.check("A -> a b | a c", 4)

    def test_nested(self):
        self.check("S -> a b c | a b d | a e | f", 5)

    def test_epsilon_suffix(self):
        self.check("S -> a | a b", 4)

    def test_prefix_inside_longer_alternatives(self):
        self.check("S -> a b | a b c | a b d", 5)

    def test_after_left_recursion_removal_too(self):
        self.check("S -> S a | c d | c e", 5)


if __name__ == "__main__":
    unittest.main()
