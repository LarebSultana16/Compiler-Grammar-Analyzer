"""Stage 2: conditional transformations and their step tables."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core.transformation_plan import (
    build_transformation_plan, HEADERS)
from grammar_analyzer.core.transformation_views import detect_left_recursion
from grammar_analyzer.transformations.indirect_left_recursion import (
    eliminate_left_recursion)

INDIRECT = "S -> A a | b\nA -> S c | d | e"
THREE = "A -> B a | b\nB -> C c | d\nC -> A e | f"
DIRECT = "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id"
PREFIX = "S -> a b c | a b d | a e | f"


def language(grammar, max_len):
    """Terminal strings up to max_len (ε allowed)."""
    nts = set(grammar.non_terminals)
    seen, found, todo = set(), set(), [(grammar.start_symbol,)]
    while todo:
        form = todo.pop()
        if form in seen:
            continue
        seen.add(form)
        terminals = [s for s in form if s not in nts and s != "ε"]
        if len(terminals) > max_len or len(form) > max_len + 6:
            continue
        i = next((k for k, s in enumerate(form) if s in nts), None)
        if i is None:
            found.add(tuple(terminals))
            continue
        for rhs in grammar.productions[form[i]]:
            todo.append(form[:i] + tuple(rhs) + form[i + 1:])
    return found


def plan(text):
    return build_transformation_plan(
        analyze_grammar_by_algorithm(Grammar(text)))


class TestIndirectElimination(unittest.TestCase):

    def test_language_preserved_and_recursion_gone(self):
        for text in [INDIRECT, THREE, "S -> A a | b\nA -> S c | d",
                     "A -> B a | b\nB -> A c | d"]:
            g = Grammar(text)
            res = eliminate_left_recursion(g)
            self.assertTrue(res["success"], text)
            self.assertEqual(detect_left_recursion(res["grammar"]), [], text)
            self.assertEqual(language(g, 6), language(res["grammar"], 6),
                             text)

    def test_original_untouched(self):
        g = Grammar(INDIRECT)
        before = {k: [list(r) for r in v] for k, v in g.productions.items()}
        eliminate_left_recursion(g)
        self.assertEqual(dict(g.productions), before)

    def test_epsilon_refused_with_reason(self):
        res = eliminate_left_recursion(Grammar("S -> A a | ε\nA -> S c | d"))
        self.assertFalse(res["success"])
        self.assertIn("ε", res["error"])

    def test_cycle_refused(self):
        res = eliminate_left_recursion(Grammar("A -> B | a\nB -> A | b"))
        self.assertFalse(res["success"])
        self.assertIn("cycle", res["error"])

    def test_events_record_substitution_before_direct_removal(self):
        res = eliminate_left_recursion(Grammar(INDIRECT))
        self.assertEqual([e["type"] for e in res["events"]],
                         ["substitute", "direct"])


class TestAnalyzerIntegration(unittest.TestCase):

    def test_indirect_grammar_now_gets_a_recursion_free_grammar(self):
        r = analyze_grammar_by_algorithm(Grammar(INDIRECT))
        self.assertEqual(detect_left_recursion(r["grammar"]), [])
        self.assertTrue(r["indirect_left_recursion_events"])
        self.assertEqual(r["indirect_left_recursion_error"], "")

    def test_original_grammar_object_unchanged(self):
        g = Grammar(INDIRECT)
        r = analyze_grammar_by_algorithm(g)
        self.assertIs(r["original_grammar"], g)
        self.assertEqual([" ".join(x) for x in g.productions["A"]],
                         ["S c", "d", "e"])

    def test_direct_only_grammar_takes_the_old_path(self):
        r = analyze_grammar_by_algorithm(Grammar(DIRECT))
        self.assertEqual(r["indirect_left_recursion_events"], [])
        self.assertEqual([s["non_terminal"] for s in r["left_recursion_steps"]],
                         ["E", "T"])

    def test_epsilon_indirect_keeps_old_behaviour_and_records_reason(self):
        r = analyze_grammar_by_algorithm(Grammar("S -> A a | ε\nA -> S c | d"))
        self.assertTrue(r["valid"])
        self.assertIn("ε-production", r["indirect_left_recursion_error"])


class TestPlan(unittest.TestCase):

    def test_compatible_grammar_gets_no_transformation(self):
        for text in ["S -> a A | b\nA -> c", "S -> A A\nA -> a A | b"]:
            p = plan(text)
            self.assertFalse(p["needed"], text)
            self.assertIsNone(p["left_recursion_rows"])
            self.assertIsNone(p["left_factoring_rows"])
            self.assertIn("no transformation", p["message"])

    def test_no_left_factoring_when_only_left_recursion(self):
        p = plan(DIRECT)
        self.assertTrue(p["needed"])
        self.assertIsNotNone(p["left_recursion_rows"])
        self.assertIsNone(p["left_factoring_rows"])

    def test_no_left_recursion_table_when_only_common_prefix(self):
        p = plan(PREFIX)
        self.assertIsNone(p["left_recursion_rows"])
        self.assertIsNotNone(p["left_factoring_rows"])

    def test_both_transformations_when_both_conditions_exist(self):
        p = plan("A -> A a b | A a c | d")
        self.assertIsNotNone(p["left_recursion_rows"])
        self.assertIsNotNone(p["left_factoring_rows"])

    def test_four_columns_numbered_steps_and_final_row(self):
        for text in [DIRECT, PREFIX, INDIRECT]:
            p = plan(text)
            self.assertEqual(p["headers"], HEADERS)
            for rows in (p["left_recursion_rows"], p["left_factoring_rows"]):
                if rows is None:
                    continue
                for n, row in enumerate(rows, 1):
                    self.assertEqual(len(row), 4)
                    self.assertEqual(row[0], str(n))
                self.assertEqual(rows[-1][2], "Final result")

    def test_conditions_distinguish_direct_indirect_and_prefix(self):
        c = {row[0].split(" (")[0]: row for row in plan(INDIRECT)["conditions"]}
        self.assertEqual(c["Direct left recursion"][1], "not found")
        self.assertEqual(c["Indirect left recursion"][1], "S, A")
        c = {row[0].split(" (")[0]: row for row in plan(DIRECT)["conditions"]}
        self.assertEqual(c["Direct left recursion"][1], "E, T")
        self.assertEqual(c["Indirect left recursion"][1], "not found")
        c = {row[0].split(" (")[0]: row for row in plan(PREFIX)["conditions"]}
        self.assertEqual(c["Common prefixes"][1], "S")

    def test_rows_name_the_condition_before_applying(self):
        text = " ".join(r[2] for r in plan(INDIRECT)["left_recursion_rows"])
        self.assertIn("INDIRECT left recursion", text)
        self.assertIn("DIRECT left recursion", text)
        text = " ".join(r[2] for r in plan(PREFIX)["left_factoring_rows"])
        self.assertIn("LEFT FACTORING", text)

    def test_final_row_is_the_real_transformed_grammar(self):
        for text in [DIRECT, PREFIX, INDIRECT]:
            r = analyze_grammar_by_algorithm(Grammar(text))
            p = build_transformation_plan(r)
            rows = p["left_factoring_rows"] or p["left_recursion_rows"]
            last = p["left_factoring_rows"][-1] if p["left_factoring_rows"] \
                else p["left_recursion_rows"][-1]
            self.assertEqual(last[3].split("\n"), p["final_lines"])
            real = [f"{nt} -> " + " | ".join(" ".join(x) for x in alts)
                    for nt, alts in r["grammar"].productions.items()]
            self.assertEqual(p["final_lines"], real)

    def test_unsupported_case_is_reported_not_hidden(self):
        p = plan("S -> A a | ε\nA -> S c | d")
        self.assertTrue(p["needed"])
        self.assertIsNone(p["left_recursion_rows"])
        self.assertTrue(p["message"])
        row = [c for c in p["conditions"]
               if c[0] == "Indirect left recursion"][0]
        self.assertIn("Not removed", row[2])

    def test_ambiguity_only_grammar_is_not_called_fixed(self):
        p = plan("S -> a S | S a | b")           # left recursion + ambiguity
        self.assertTrue(p["needed"])
        self.assertTrue(any("still fails" in n or "passes" in n
                            for n in p["after_notes"]))

    def test_invalid_grammar_has_no_plan(self):
        p = plan("S -> a A")
        self.assertFalse(p["available"])

    def test_plan_does_not_change_the_analysis(self):
        r = analyze_grammar_by_algorithm(Grammar(DIRECT))
        text = [ " ".join(x) for x in r["original_grammar"].productions["E"]]
        build_transformation_plan(r)
        self.assertEqual([" ".join(x) for x in r["original_grammar"].productions["E"]], text)


if __name__ == "__main__":
    unittest.main()
