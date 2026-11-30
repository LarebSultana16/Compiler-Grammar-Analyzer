"""Tests for the Grammar Analysis workspace data."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import inspect
import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core.analysis_workspace import build_workspace
from grammar_analyzer.algorithms.recursive_descent import parse_recursive_descent_backtracking

GRAMMARS = [
    "S -> a A | b\nA -> c",
    "S -> A A\nA -> a A | b",
    "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id",
    "E -> E + E | E * E | ( E ) | id",
    "S -> A B\nA -> a A | ε\nB -> b",
    "S -> a S a | a",
]


def ws(text):
    result = analyze_grammar_by_algorithm(Grammar(text))
    w = build_workspace(result)
    return result, w, {a["entry"]["algorithm"]: a for a in w["algorithms"]}


def sections(algorithm, kind=None, title=None):
    return [s for s in algorithm["sections"]
            if (kind is None or s["kind"] == kind) and (title is None or title in s["title"])]


class TestWorkspace(unittest.TestCase):

    def test_five_algorithms_in_order(self):
        for g in GRAMMARS:
            _, w, _ = ws(g)
            self.assertEqual([a["entry"]["algorithm"] for a in w["algorithms"]],
                             ["LL(1)", "Recursive Descent", "LR(0)", "SLR(1)", "Operator Precedence"])

    def test_overview_matches_grammar(self):
        for g in GRAMMARS:
            result, w, _ = ws(g)
            gr = result["original_grammar"]
            facts = dict(w["overview"]["facts"])
            self.assertEqual(facts["Start symbol"], gr.start_symbol)
            self.assertEqual(set(facts["Non-terminals"].split(", ")), set(gr.non_terminals))
            self.assertEqual(set(facts["Terminals"].split(", ")), set(gr.terminals))
            self.assertEqual(len(w["overview"]["production_rows"]), sum(len(v) for v in gr.productions.values()))

    def test_ll1_conflicts_and_sets_are_the_real_ones(self):
        for g in GRAMMARS:
            result, _, a = ws(g)
            tables = sections(a["LL(1)"], "table")
            if result["conflicts"]:
                self.assertEqual(len(tables[0]["rows"]), len(result["conflicts"]))
            else:
                self.assertFalse(tables)
                self.assertTrue(sections(a["LL(1)"], "note"))
            first = sections(a["LL(1)"], "sets", "FIRST")[0]["sets"]
            self.assertEqual(first, {k: sorted(v) for k, v in result["FIRST"].items()})

    def test_ll1_conflict_kind_uses_epsilon(self):
        _, _, a = ws("E -> E + E | E * E | ( E ) | id")
        rows = sections(a["LL(1)"], "table")[0]["rows"]
        self.assertTrue(all("FIRST/FOLLOW" in r[4] for r in rows))

    def test_lr_conflict_rows_match(self):
        for g in GRAMMARS:
            result, _, a = ws(g)
            for name, key in [("LR(0)", "lr0_tables"), ("SLR(1)", "slr1_tables")]:
                n = len(result[key]["conflicts"])
                tables = sections(a[name], "table")
                self.assertEqual(len(tables[0]["rows"]) if tables else 0, n, (g, name))
                if not n:
                    self.assertTrue(sections(a[name], "note"))

    def test_slr_shows_follow_lr0_says_not_applicable(self):
        result, _, a = ws("S -> A A\nA -> a A | b")
        self.assertEqual(sections(a["SLR(1)"], "sets")[0]["sets"],
                         {k: sorted(v) for k, v in result["slr1_tables"]["follow_sets"].items()})
        self.assertTrue(sections(a["LR(0)"], "na"))
        self.assertFalse(sections(a["LR(0)"], "sets"))

    def test_operator_precedence_sections(self):
        # Ambiguous but resolvable: no unresolved conflicts, so no conflict
        # table; the "Precedence conflicts" section is the "none" note.
        result, _, a = ws("E -> E + E | E * E | ( E ) | id")
        op = a["Operator Precedence"]
        self.assertEqual(result["precedence_result"]["conflicts"], [])
        self.assertFalse(sections(op, "table"))
        self.assertEqual(len(sections(op, "note", "Precedence conflicts")), 1)
        self.assertEqual(sections(a["Operator Precedence"], "sets", "FIRSTVT")[0]["sets"],
                         {k: sorted(v) for k, v in result["firstvt_lastvt"]["FIRSTVT"].items()})

    def test_operator_precedence_unresolved_conflicts_are_tabulated(self):
        # '#' has no precedence, so its conflict stays and is listed.
        result, _, a = ws("E -> E # E | id")
        rows = sections(a["Operator Precedence"], "table")[0]["rows"]
        self.assertEqual(len(rows), len(result["precedence_result"]["conflicts"]))
        self.assertEqual(rows[0][:2], ["#", "#"])

    def test_not_operator_grammar_is_not_applicable_not_empty(self):
        _, _, a = ws("S -> A B\nA -> a A | ε\nB -> b")
        op = a["Operator Precedence"]
        self.assertFalse(sections(op, "sets"))
        self.assertEqual(len(sections(op, "na")), 2)
        self.assertTrue(any("Epsilon" in r[0] for r in sections(op, "table")[0]["rows"]))

    def test_rd_facts_from_real_data(self):
        result, _, a = ws("E -> E + E | E * E | ( E ) | id")
        facts = dict(a["Recursive Descent"]["facts"])
        sig = inspect.signature(parse_recursive_descent_backtracking).parameters
        self.assertIn(str(sig["max_steps"].default), facts["Safety limits"])
        self.assertEqual(facts["Left recursion in the original grammar"], "E")
        self.assertEqual(facts["Predictive / deterministic (no backtracking needed)"], "No")
        rows = sections(a["Recursive Descent"], "table")[0]["rows"]
        self.assertEqual([r[0] for r in rows], list(result["grammar"].productions))
        self.assertTrue(sections(a["Recursive Descent"], "na"))

    def test_rd_predictive_for_ll1_grammar(self):
        _, _, a = ws("S -> a A | b\nA -> c")
        facts = dict(a["Recursive Descent"]["facts"])
        self.assertEqual(facts["Predictive / deterministic (no backtracking needed)"], "Yes")
        self.assertEqual(facts["Left recursion in the original grammar"], "None")

    def test_no_empty_tables(self):
        for g in GRAMMARS:
            _, _, a = ws(g)
            for alg in a.values():
                for s in alg["sections"]:
                    if s["kind"] == "table":
                        self.assertTrue(s["rows"], (g, s["title"]))
                    if s["kind"] == "sets":
                        self.assertTrue(s["sets"], (g, s["title"]))

    def test_broken_input_degrades_to_error_entries(self):
        w = build_workspace({"compatibility": [], "valid": True,
              "original_grammar": Grammar("S -> a")})
        self.assertEqual(len(w["algorithms"]), 5)
        self.assertTrue(all(x["entry"]["status"] == "Error" for x in w["algorithms"]))


if __name__ == "__main__":
    unittest.main()
