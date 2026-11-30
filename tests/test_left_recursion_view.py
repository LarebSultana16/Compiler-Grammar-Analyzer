"""Tests for the Left Recursion Transformation view."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import copy
import itertools
import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core.transformation_views import left_recursion_view, detect_left_recursion
from grammar_analyzer.algorithms.lr import parse_slr1
from grammar_analyzer.algorithms.recursive_descent import parse_recursive_descent_backtracking as rd

EXPR = "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id"


def run(text):
    result = analyze_grammar_by_algorithm(Grammar(text))
    return result, left_recursion_view(result)


class TestDetection(unittest.TestCase):

    def kinds(self, text):
        g = Grammar(text)
        return {d["non_terminal"]: d["kind"] for d in detect_left_recursion(g)}

    def test_direct(self):
        self.assertEqual(self.kinds(EXPR), {"E": "direct", "T": "direct"})

    def test_none(self):
        self.assertEqual(self.kinds("S -> a A | b\nA -> c"), {})

    def test_indirect(self):
        self.assertEqual(self.kinds("S -> A a | b\nA -> S c | d"),
                         {"S": "indirect", "A": "indirect"})

    def test_hidden_behind_epsilon(self):
        self.assertEqual(self.kinds("S -> B S a | b\nB -> ε | x"), {"S": "hidden"})

    def test_right_recursion_is_not_left_recursion(self):
        self.assertEqual(self.kinds("S -> a S | b"), {})

    def test_not_fooled_by_non_nullable_prefix(self):
        self.assertEqual(self.kinds("S -> a S | b\nA -> B S\nB -> x"), {})


class TestView(unittest.TestCase):

    def test_no_left_recursion_message_data(self):
        _, v = run("S -> a A | b\nA -> c")
        self.assertTrue(v["available"])
        self.assertFalse(v["has_detected"])
        self.assertEqual(v["step_rows"], [])

    def test_three_rows_per_transformed_non_terminal(self):
        result, v = run(EXPR)
        self.assertEqual(len(v["step_rows"]), 3 * len(result["left_recursion_steps"]))
        self.assertEqual([r[0] for r in v["step_rows"]], ["1.1", "1.2", "1.3", "2.1", "2.2", "2.3"])
        self.assertEqual(v["step_headers"],
                         ["Step", "Original Production", "Detected Pattern",
                          "Transformation Applied", "New Production"])

    def test_new_production_cells_equal_the_final_grammar(self):
        result, v = run(EXPR)
        final = set(v["final_lines"])
        for row in v["step_rows"]:
            if row[0].endswith((".2", ".3")):
                self.assertIn(row[4], final)

    def test_final_grammar_is_the_grammar_after_recursion_only(self):
        # a grammar needing both transformations: factoring must NOT appear yet
        result, v = run("S -> S a | S b | c d | c e")
        self.assertIn("S' -> a S' | b S' | ε", v["final_lines"])
        self.assertIn("S -> c d S' | c e S'", v["final_lines"])
        self.assertTrue(result["left_factoring_steps"])
        self.assertNotEqual(v["final_lines"], [f"{l} -> {' | '.join(' '.join(r) or 'ε' for r in a)}"
                                               for l, a in result["grammar"].productions.items()])

    def test_epsilon_beta(self):
        _, v = run("S -> S a | ε")
        self.assertIn("S -> S'", v["final_lines"])
        self.assertIn("S' -> a S' | ε", v["final_lines"])

    def test_original_grammar_object_is_not_modified(self):
        for text in [EXPR, "S -> S a | S b | c d | c e", "S -> A a | b\nA -> S c | d"]:
            g = Grammar(text)
            before = (copy.deepcopy(g.productions), g.start_symbol, set(g.non_terminals), set(g.terminals))
            result = analyze_grammar_by_algorithm(g)
            after = (g.productions, g.start_symbol, g.non_terminals, g.terminals)
            self.assertEqual(before, after)
            self.assertIs(result["original_grammar"], g)
            self.assertEqual(left_recursion_view(result)["original_lines"],
                             [f"{l} -> {' | '.join(' '.join(r) or 'ε' for r in a)}" for l, a in before[0].items()])

    def test_indirect_is_now_eliminated_since_stage_2(self):
        result, v = run("S -> A a | b\nA -> S c | d")
        self.assertEqual(result["indirect_left_recursion_error"], "")
        self.assertTrue(result["indirect_left_recursion_events"])

    def test_indirect_with_epsilon_is_reported_not_removed(self):
        result, v = run("S -> A a | ε\nA -> S c | d")
        self.assertFalse(v["has_direct"])
        self.assertEqual(v["step_rows"], [])
        self.assertEqual({d["non_terminal"] for d in v["unhandled"]}, {"S", "A"})
        self.assertTrue(all("NOT removed" in r[4] for r in v["detection_rows"]))
        self.assertEqual(v["final_lines"], v["input_lines"])

    def test_mixed_direct_and_indirect(self):
        _, v = run("S -> S x | A a | b\nA -> S c | d")
        kinds = {r[0]: r[1] for r in v["detection_rows"]}
        self.assertEqual(kinds["S"], "direct")
        self.assertEqual(kinds["A"], "indirect")
        # Indirect recursion is eliminated too (Stage 2), so nothing is left.
        self.assertTrue(v["has_direct"])
        self.assertEqual(v["unhandled"], [])
        self.assertTrue(all("Removed" in r[4] for r in v["detection_rows"]))

    def test_unsupported_shapes_fail_clearly(self):
        for text in ["A -> A", "A -> A a"]:
            result = analyze_grammar_by_algorithm(Grammar(text))
            self.assertFalse(result["valid"])
            self.assertTrue(result["errors"])


class TestLanguagePreserved(unittest.TestCase):
    """The original grammar (parsed by the SLR(1) parser, which accepts
    left recursion) and the transformed grammar (parsed by recursive
    descent) must accept exactly the same short strings."""

    def check(self, text, max_len):
        result = analyze_grammar_by_algorithm(Grammar(text))
        self.assertTrue(result["is_slr1"], text)
        terminals = sorted(result["original_grammar"].terminals)
        checked = accepted = 0
        for n in range(0, max_len + 1):
            for combo in itertools.product(terminals, repeat=n):
                string = " ".join(combo)
                _, ok_lr, _, _ = parse_slr1(string, result["slr1_tables"]) if string else (None, False, None, None)
                _, ok_rd, _, _ = rd(result["grammar"], string) if string else (None, False, None, None)
                if not string:
                    continue
                self.assertEqual(ok_lr, ok_rd, f"{text!r} on {string!r}")
                checked += 1
                accepted += ok_lr
        self.assertGreater(accepted, 2, text)
        return checked

    def test_expression_grammar(self):
        self.assertGreater(self.check(EXPR, 5), 1000)

    def test_multiple_recursive_alternatives(self):
        self.check("S -> S a | S b | c | d", 5)

    def test_multi_symbol_alpha(self):
        self.check("S -> S a b | c", 6)

    def test_two_betas(self):
        self.check("S -> S a | b c | d", 5)


if __name__ == "__main__":
    unittest.main()
