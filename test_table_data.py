"""Tests for the per-algorithm Parsing Table views."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.algorithms.recursive_descent import parse_recursive_descent_backtracking
from grammar_analyzer.visualization.table_data import build_table_views, GENERATED, NOT_GENERATED, NOT_APPLICABLE

TABLE_TITLES = ("LL(1) predictive parsing table", "ACTION / GOTO table",
                "Operator precedence relations")

GRAMMARS = [
    "S -> a A | b\nA -> c",
    "S -> A A\nA -> a A | b",
    "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id",
    "E -> E + E | E * E | ( E ) | id",
    "S -> A B\nA -> a A | ε\nB -> b",
    "S -> a S a | a",
]


def views_for(text, last_parse=None):
    result = analyze_grammar_by_algorithm(Grammar(text))
    return result, {v["algorithm"]: v for v in build_table_views(result, last_parse)}


def has_table(view):
    return any(any(t in s["title"] for t in TABLE_TITLES) for s in view["sections"])


class TestTableViews(unittest.TestCase):

    def test_five_views_in_order(self):
        for g in GRAMMARS:
            _, v = views_for(g)
            self.assertEqual(list(v), ["LL(1)", "Recursive Descent", "LR(0)", "SLR(1)", "Operator Precedence"])

    def test_table_only_when_compatible(self):
        for g in GRAMMARS:
            _, views = views_for(g)
            for name, v in views.items():
                if name == "Recursive Descent":
                    self.assertEqual(v["table_status"], NOT_APPLICABLE)
                    self.assertFalse(has_table(v))
                elif v["compatibility"] == "Compatible":
                    self.assertEqual(v["table_status"], GENERATED, (g, name))
                    self.assertTrue(has_table(v), (g, name))
                else:
                    self.assertFalse(has_table(v), (g, name))
                    self.assertEqual(v["table_status"], NOT_GENERATED, (g, name))
                    self.assertTrue(v["reason"] and v["explanation"], (g, name))

    def test_ll1_cells_match_real_table(self):
        result, v = views_for("S -> a A | b\nA -> c")
        sec = v["LL(1)"]["sections"][0]
        for row in sec["rows"]:
            for terminal, cell in zip(sec["headers"][1:], row[1:]):
                self.assertEqual(cell, result["table"][row[0]].get(terminal, "—"))

    def test_lr_cells_match_real_action_goto(self):
        for g, name, key in [("S -> A A\nA -> a A | b", "SLR(1)", "slr1_tables"),
                             ("S -> A A\nA -> a A | b", "LR(0)", "lr0_tables"),
                             ("S -> a A | b\nA -> c", "LR(0)", "lr0_tables")]:
            result, v = views_for(g)
            tables = result[key]
            sec = [s for s in v[name]["sections"] if "ACTION" in s["title"]][0]
            n_act = sec["groups"][1][1]
            heads = sec["headers"]
            for row in sec["rows"]:
                state = row[0]
                for sym, cell in zip(heads[1:1 + n_act], row[1:1 + n_act]):
                    real = tables["action_table"][int(state)].get(sym)
                    if real is None:
                        self.assertEqual(cell, "—")
                    elif real[0] == "accept":
                        self.assertEqual(cell, "Accept")
                    else:
                        self.assertEqual(cell, f"{'S' if real[0] == 'shift' else 'R'}{real[1]}")
                for sym, cell in zip(heads[1 + n_act:], row[1 + n_act:]):
                    real = tables["goto_table"].get(int(state), {}).get(sym)
                    self.assertEqual(cell, "—" if real is None else str(real))

    def test_item_sets_shown_even_when_table_hidden(self):
        _, v = views_for("E -> E + E | E * E | ( E ) | id")
        for name in ("LR(0)", "SLR(1)"):
            self.assertEqual(v[name]["table_status"], NOT_GENERATED)
            self.assertTrue(any("item sets" in s["title"] for s in v[name]["sections"]))
            self.assertTrue(any("shift/reduce" in i for i in v[name]["issues"]))

    def test_item_sets_count_matches_real_states(self):
        result, v = views_for("S -> A A\nA -> a A | b")
        sec = [s for s in v["LR(0)"]["sections"] if "item sets" in s["title"]][0]
        self.assertEqual(len(sec["rows"]), len(result["lr0_data"]["states"]))
        self.assertTrue(all("•" in r[1] for r in sec["rows"]))

    def test_operator_precedence_matches_real_table(self):
        result, v = views_for("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id")
        sec = v["Operator Precedence"]["sections"][0]
        frame = result["operator_precedence_table"]["table"]
        self.assertEqual(len(sec["rows"]), len(frame.index))
        self.assertEqual(sec["headers"][1:], [str(c) for c in frame.columns])

    def test_rd_procedures_come_from_the_parsed_grammar(self):
        result, v = views_for("S -> a S a | a")
        sec = v["Recursive Descent"]["sections"][0]
        self.assertEqual([r[0] for r in sec["rows"]],
                         [f"{nt}()" for nt in result["grammar"].productions])
        self.assertIn("No Recursive Descent parse", v["Recursive Descent"]["sections"][1]["caption"])

    def test_rd_trace_shown_after_an_rd_parse(self):
        result = analyze_grammar_by_algorithm(Grammar("S -> a S a | a"))
        df, ok, msg, tree = parse_recursive_descent_backtracking(result["grammar"], "a a a")
        last = {"parser": "Recursive Descent with Backtracking", "input": "a a a",
                "trace": df, "accepted": ok}
        v = {x["algorithm"]: x for x in build_table_views(result, last)}["Recursive Descent"]
        trace = v["sections"][1]
        self.assertEqual(len(trace["rows"]), len(df))
        self.assertIn("backtrack", trace["caption"])
        n = int(trace["caption"].split(",")[1].split()[0])
        self.assertEqual(n, int(df["Action"].astype(str).str.startswith("BACKTRACK").sum()))
        # a trace from another parser is not shown as RD execution
        other = dict(last, parser="LL(1)")
        v2 = {x["algorithm"]: x for x in build_table_views(result, other)}["Recursive Descent"]
        self.assertIn("No Recursive Descent parse", v2["sections"][1]["caption"])

    def test_missing_data_is_error(self):
        views = build_table_views({"compatibility": []})
        self.assertTrue(all(v["compatibility"] == "Error" for v in views))
        self.assertTrue(all(not has_table(v) for v in views))


if __name__ == "__main__":
    unittest.main()
