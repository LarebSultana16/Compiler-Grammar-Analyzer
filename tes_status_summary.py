"""Stage 1: the Compatible / Not Compatible summary for the five algorithms."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core import compatibility as C

LL1, RD, LR0, SLR1, OP = C.ORDER


def summary(text):
    result = analyze_grammar_by_algorithm(Grammar(text))
    return result, {s["algorithm"]: s["status"]
                    for s in C.build_status_summary(result)}


class TestStatusSummary(unittest.TestCase):

    def test_five_entries_in_order_with_only_status_and_label(self):
        result = analyze_grammar_by_algorithm(Grammar("S -> a A | b\nA -> c"))
        items = C.build_status_summary(result)
        self.assertEqual([i["algorithm"] for i in items], C.ORDER)
        for i in items:
            self.assertEqual(set(i), {"algorithm", "status", "label"})
        self.assertEqual({i["label"] for i in items}, {"Compatible"})

    def test_labels(self):
        _, s = summary("E -> E + E | E * E | ( E ) | id")
        result = analyze_grammar_by_algorithm(
            Grammar("E -> E + E | E * E | ( E ) | id"))
        labels = {i["algorithm"]: i["label"]
                  for i in C.build_status_summary(result)}
        # Operator Precedence resolves the + / * conflicts itself, so it is
        # the only algorithm that accepts this ambiguous grammar as typed.
        self.assertEqual(labels, {LL1: "Not Compatible", RD: "Not Compatible",
                                  LR0: "Not Compatible", SLR1: "Not Compatible",
                                  OP: "Compatible"})

    def test_left_recursion_is_not_ll1_or_rd_even_though_removable(self):
        result, s = summary("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id")
        self.assertTrue(result["changed"])
        self.assertTrue(result["is_ll1"])          # the transformed grammar is LL(1)
        self.assertEqual(s[LL1], C.NOT_COMPATIBLE)  # but the typed grammar is not
        self.assertEqual(s[RD], C.NOT_COMPATIBLE)

    def test_indirect_left_recursion_is_not_rd_compatible(self):
        _, s = summary("S -> A a | b\nA -> S c | d")
        self.assertEqual(s[RD], C.NOT_COMPATIBLE)
        self.assertEqual(s[LL1], C.NOT_COMPATIBLE)

    def test_common_prefix_is_not_ll1_but_rd_backtracks(self):
        _, s = summary("S -> a b c | a b d | a e | f")
        self.assertEqual(s[LL1], C.NOT_COMPATIBLE)
        self.assertEqual(s[RD], C.COMPATIBLE)

    def test_ll1_grammar_with_epsilon(self):
        _, s = summary("E -> T E'\nE' -> + T E' | ε\nT -> F T'\n"
                       "T' -> * F T' | ε\nF -> ( E ) | id")
        self.assertEqual(s[LL1], C.COMPATIBLE)
        self.assertEqual(s[RD], C.COMPATIBLE)
        self.assertEqual(s[OP], C.NOT_COMPATIBLE)   # ε-productions

    def test_lr_statuses_come_from_the_real_tables(self):
        for text in ["S -> a A | b\nA -> c", "S -> A A\nA -> a A | b",
                     "E -> E + E | E * E | ( E ) | id",
                     "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id",
                     "S -> a S a | a"]:
            result, s = summary(text)
            self.assertEqual(s[LR0] == C.COMPATIBLE, result["is_lr0"], text)
            self.assertEqual(s[SLR1] == C.COMPATIBLE, result["is_slr1"], text)

    def test_ll1_equals_real_flag_when_nothing_was_transformed(self):
        for text in ["S -> a A | b\nA -> c", "S -> A A\nA -> a A | b",
                     "S -> A B\nA -> a A | ε\nB -> b"]:
            result, s = summary(text)
            if not result["changed"]:
                self.assertEqual(s[LL1] == C.COMPATIBLE, result["is_ll1"],
                                 text)

    def test_operator_precedence_conditions(self):
        _, s = summary("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id")
        self.assertEqual(s[OP], C.COMPATIBLE)
        _, s = summary("S -> A B\nA -> a\nB -> b")            # adjacent
        self.assertEqual(s[OP], C.NOT_COMPATIBLE)
        _, s = summary("S -> a S a | a")                      # a > a and a < a
        self.assertEqual(s[OP], C.NOT_COMPATIBLE)

    def test_helper_pattern_is_not_silently_made_compatible(self):
        # E A E has adjacent non-terminals; the old helper rewrite must not
        # turn it into "Compatible".
        result, s = summary("E -> E A E | ( E ) | id\nA -> + | *")
        self.assertEqual(s[OP], C.NOT_COMPATIBLE)

    def test_original_grammar_is_not_modified(self):
        g = Grammar("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id")
        before = {k: [list(r) for r in v] for k, v in g.productions.items()}
        result = analyze_grammar_by_algorithm(g)
        C.build_status_summary(result)
        self.assertEqual(dict(g.productions), before)

    def test_invalid_grammar_gives_error_not_compatible(self):
        result = analyze_grammar_by_algorithm(Grammar("S -> a A"))
        for item in C.build_status_summary(result):
            self.assertEqual(item["status"], C.ERROR)


if __name__ == "__main__":
    unittest.main()
