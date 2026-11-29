"""Tests for the five-algorithm compatibility report."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core import compatibility as C


def report(text):
    result = analyze_grammar_by_algorithm(Grammar(text))
    return result, {e["algorithm"]: e for e in result["compatibility"]}


class TestCompatibility(unittest.TestCase):

    def test_all_five_always_present_in_order(self):
        for text in ["S -> a A | b\nA -> c",
                     "E -> E + E | E * E | ( E ) | id",
                     "S -> A A\nA -> a A | b"]:
            result, _ = report(text)
            self.assertEqual([e["algorithm"] for e in result["compatibility"]], C.ORDER)

    def test_simple_grammar_compatible_with_everything_it_should_be(self):
        result, r = report("S -> a A | b\nA -> c")
        self.assertEqual(r[C.LL1]["status"], C.COMPATIBLE)
        self.assertEqual(r[C.RD]["status"], C.COMPATIBLE)
        self.assertEqual(r[C.LR0]["status"], C.COMPATIBLE)
        self.assertEqual(r[C.SLR1]["status"], C.COMPATIBLE)
        # S -> a A: terminal then non-terminal is fine; but check agrees with the flag
        self.assertEqual(r[C.OP]["status"] == C.COMPATIBLE, result["is_operator_precedence"])

    def test_ambiguous_expression_grammar(self):
        _, r = report("E -> E + E | E * E | ( E ) | id")
        self.assertEqual(r[C.LL1]["status"], C.NOT_COMPATIBLE)
        self.assertEqual(r[C.RD]["status"], C.COMPATIBLE)
        self.assertEqual(r[C.LR0]["status"], C.NOT_COMPATIBLE)
        self.assertEqual(r[C.SLR1]["status"], C.NOT_COMPATIBLE)
        # Operator Precedence resolves the + / * conflicts with fixed
        # precedence and associativity, so the ambiguous grammar is
        # compatible with it (the other four algorithms still reject it).
        self.assertEqual(r[C.OP]["status"], C.COMPATIBLE)
        self.assertEqual(r[C.OP]["issues"], [])
        self.assertTrue(any("shift/reduce" in i for i in r[C.SLR1]["issues"]))
        self.assertTrue(any("reduce by E ->" in i for i in r[C.SLR1]["issues"]))
        self.assertIn("backtracking", r[C.RD]["reason"].lower())
        self.assertIn("Predictive/deterministic: no", r[C.RD]["reason"])
        self.assertTrue(any("Left recursion in E" in i for i in r[C.RD]["issues"]))

    def test_op_conflicts_are_resolved_for_known_operators(self):
        result, r = report("E -> E + E | E * E | ( E ) | id")
        precedence = result["precedence_result"]
        self.assertTrue(precedence["valid"])
        self.assertEqual(precedence["conflicts"], [])
        resolved = {c["pair"]: c["resolved"]
                    for c in precedence["resolved_conflicts"]}
        # stack operator, incoming operator -> relation
        self.assertEqual(resolved, {("+", "+"): ">", ("*", "*"): ">",
                                    ("+", "*"): "<", ("*", "+"): ">"})

    def test_op_unresolvable_conflict_is_still_not_compatible(self):
        # '#' has no declared precedence, so (#, #) cannot be resolved and
        # must be reported, never guessed.
        result, r = report("E -> E # E | id")
        self.assertFalse(result["precedence_result"]["valid"])
        self.assertEqual(r[C.OP]["status"], C.NOT_COMPATIBLE)
        self.assertTrue(any("'#'" in i for i in r[C.OP]["issues"]))
        self.assertFalse(result["is_operator_precedence"])

    def test_layered_expression_grammar(self):
        _, r = report("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id")
        self.assertEqual(r[C.OP]["status"], C.COMPATIBLE)
        self.assertEqual(r[C.SLR1]["status"], C.COMPATIBLE)
        self.assertEqual(r[C.LR0]["status"], C.NOT_COMPATIBLE)
        self.assertEqual(r[C.LL1]["status"], C.COMPATIBLE)  # after transformation
        self.assertIn("top-down grammar", r[C.LL1]["note"])

    def test_epsilon_grammar_is_not_an_operator_grammar(self):
        _, r = report("S -> A B\nA -> a A | ε\nB -> b")
        self.assertEqual(r[C.OP]["status"], C.NOT_COMPATIBLE)
        self.assertIn("not an operator grammar", r[C.OP]["reason"])
        self.assertTrue(any("Epsilon" in i for i in r[C.OP]["issues"]))

    def test_adjacent_nonterminals_not_operator_grammar(self):
        _, r = report("S -> A B\nA -> a\nB -> b")
        self.assertEqual(r[C.OP]["status"], C.NOT_COMPATIBLE)
        self.assertTrue(r[C.OP]["issues"])

    def test_status_agrees_with_boolean_flags(self):
        for text in ["S -> a A | b\nA -> c", "S -> A A\nA -> a A | b",
                     "E -> E + E | E * E | ( E ) | id",
                     "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id",
                     "S -> A B\nA -> a A | ε\nB -> b",
                     "S -> a S a | a"]:
            result, r = report(text)
            for name, flag in [(C.LL1, "is_ll1"), (C.LR0, "is_lr0"),
                               (C.SLR1, "is_slr1"), (C.OP, "is_operator_precedence")]:
                self.assertEqual(r[name]["status"] == C.COMPATIBLE, bool(result[flag]), (text, name))

    def test_non_compatible_always_explains_itself(self):
        for text in ["E -> E + E | E * E | ( E ) | id", "S -> A B\nA -> a A | ε\nB -> b",
                     "S -> a S a | a"]:
            _, r = report(text)
            for e in r.values():
                if e["status"] == C.NOT_COMPATIBLE:
                    self.assertTrue(e["reason"] and e["issues"], (text, e["algorithm"]))

    def test_rd_has_no_grammar_class_disclaimer(self):
        result, r = report("S -> a A | b\nA -> c")
        text = " ".join(result["warnings"]) + r[C.RD]["note"] + r[C.RD]["reason"]
        self.assertNotIn("grammar-class", text)
        self.assertNotIn("execution safety limits", text)

    def test_missing_data_is_error_not_compatible(self):
        rep = C.build_compatibility_report({})
        self.assertEqual([e["status"] for e in rep], [C.ERROR] * 5)

    def test_invalid_grammar_has_empty_report(self):
        result = analyze_grammar_by_algorithm(Grammar("S -> "))
        self.assertEqual(result["compatibility"], [])


if __name__ == "__main__":
    unittest.main()
