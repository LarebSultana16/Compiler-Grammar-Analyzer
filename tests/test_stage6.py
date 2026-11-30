"""Tests for Stage 6: OP rules, universal precedence, substitution, comparison."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core.analysis_workspace import build_workspace
from grammar_analyzer.core.comparison import build_comparison
from grammar_analyzer.core import compatibility as C
from grammar_analyzer.core.operator_rules import (
    explain_relations,
    classify_terminals,
    rank_operators,
    resolve_precedence,
    substitute_adjacent_nonterminals,
    operator_precedence_pipeline,
    adjacent_pairs,
)
from grammar_analyzer.algorithms.operator_precedence import (
    calculate_firstvt_lastvt,
    build_operator_precedence_relations,
    operator_precedence_parser,
)

USER_GRAMMAR = "S -> a b c | a b d | a e | f"
AMBIGUOUS = "E -> E + E | E * E | ( E ) | id"
LAYERED = "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id"
THREE_LAYERS = ("E -> E + T | E - T | T\nT -> T * F | T / F | F\n"
                "F -> F ^ P | P\nP -> ( E ) | num")


def relations_for(text):
    g = Grammar(text)
    vt = calculate_firstvt_lastvt(g)
    return g, vt, build_operator_precedence_relations(g, vt)


def language(grammar, max_len):
    """All terminal strings up to max_len (grammar must have no ε)."""
    nts = set(grammar.non_terminals)
    seen, found = set(), set()
    todo = [(grammar.start_symbol,)]
    while todo:
        form = todo.pop()
        if form in seen or len(form) > max_len:
            continue
        seen.add(form)
        index = next((i for i, s in enumerate(form) if s in nts), None)
        if index is None:
            found.add(form)
            continue
        for rhs in grammar.productions[form[index]]:
            todo.append(form[:index] + tuple(rhs) + form[index + 1:])
    return found


class TestRelationExplanations(unittest.TestCase):

    def test_explanations_match_the_real_relations(self):
        for text in [USER_GRAMMAR, AMBIGUOUS, LAYERED, THREE_LAYERS]:
            g, vt, rel = relations_for(text)
            triples = {(r["pair"], r["relation"])
                       for r in explain_relations(g, vt)}
            # explain_relations lists the relations the five rules produce.
            # For a cell that the builder later resolved by precedence, the
            # matrix keeps only the chosen relation, so the explained set is
            # that cell's ORIGINAL relations.
            original = {c["pair"]: set(c["relations"])
                        for c in rel["resolved_conflicts"]}
            expected = {(pair, r)
                        for pair, rs in rel["relations"].items()
                        for r in original.get(pair, rs)}
            self.assertEqual(triples, expected, text)

    def test_resolved_cells_keep_only_one_of_their_original_relations(self):
        _, _, rel = relations_for(AMBIGUOUS)
        self.assertTrue(rel["resolved_conflicts"])
        for c in rel["resolved_conflicts"]:
            self.assertEqual(rel["relations"][c["pair"]], {c["resolved"]})
            self.assertIn(c["resolved"], c["relations"])
            self.assertGreater(len(c["relations"]), 1)

    def test_users_matrix_cells(self):
        _, _, rel = relations_for(USER_GRAMMAR)
        r = rel["relations"]
        self.assertEqual(r[("$", "a")], {"<"})
        self.assertEqual(r[("$", "f")], {"<"})
        self.assertEqual(r[("a", "b")], {"="})
        self.assertEqual(r[("a", "e")], {"="})
        self.assertEqual(r[("b", "c")], {"="})
        self.assertEqual(r[("b", "d")], {"="})
        for t in "cdef":
            self.assertEqual(r[(t, "$")], {">"})

    def test_every_row_names_a_rule(self):
        g, vt, _ = relations_for(LAYERED)
        for row in explain_relations(g, vt):
            self.assertTrue(row["rule"].startswith("Rule "))
            self.assertTrue(row["why"])


class TestClassification(unittest.TestCase):

    def test_operands_are_not_only_id(self):
        for word in ["id", "num", "x", "literal"]:
            g = Grammar(f"E -> E + E | ( E ) | {word}")
            c = classify_terminals(g)
            self.assertEqual(c["operands"], [word])
            self.assertEqual(c["operators"], ["+"])
            self.assertEqual(c["brackets"], [("(", ")")])

    def test_other_brackets(self):
        g = Grammar("E -> E + E | { E } | id")
        self.assertEqual(classify_terminals(g)["brackets"], [("{", "}")])

    def test_same_terminal_both_sides_is_not_a_bracket(self):
        g = Grammar("S -> a S a | a")
        self.assertEqual(classify_terminals(g)["brackets"], [])


class TestRanking(unittest.TestCase):

    def test_priority_read_from_grammar_layers(self):
        g = Grammar(THREE_LAYERS)
        rank = rank_operators(g, classify_terminals(g))
        p = rank["priority"]
        self.assertEqual(rank["source"], "grammar layers")
        self.assertEqual(p["+"], p["-"])
        self.assertEqual(p["*"], p["/"])
        self.assertLess(p["+"], p["*"])
        self.assertLess(p["*"], p["^"])

    def test_ambiguous_grammar_uses_default_table(self):
        g = Grammar(AMBIGUOUS)
        rank = rank_operators(g, classify_terminals(g))
        self.assertEqual(rank["source"], "default table")
        self.assertGreater(rank["priority"]["*"], rank["priority"]["+"])

    def test_unknown_operators_share_lowest_priority(self):
        g = Grammar("E -> E @ E | E # E | id")
        rank = rank_operators(g, classify_terminals(g))
        self.assertEqual(rank["priority"], {"@": 0, "#": 0})


class TestUniversalRules(unittest.TestCase):

    def resolved(self, text):
        g, _, rel = relations_for(text)
        return g, resolve_precedence(g, rel)

    def test_ambiguous_grammar_resolved(self):
        _, res = self.resolved(AMBIGUOUS)
        r = res["precedence_result"]["relations"]
        self.assertEqual(r[("+", "+")], {">"})      # same priority
        self.assertEqual(r[("*", "*")], {">"})
        self.assertEqual(r[("*", "+")], {">"})      # * binds tighter
        self.assertEqual(r[("+", "*")], {"<"})
        self.assertEqual(res["unresolved"], [])
        self.assertTrue(res["precedence_result"]["valid"])
        self.assertTrue(res["table_result"]["valid"])

    def test_same_priority_gives_greater_than(self):
        _, res = self.resolved("E -> E + E | E - E | id")
        r = res["precedence_result"]["relations"]
        self.assertEqual(r[("+", "-")], {">"})
        self.assertEqual(r[("-", "+")], {">"})

    def test_cells_without_conflict_are_untouched(self):
        g, _, rel = relations_for(AMBIGUOUS)
        res = resolve_precedence(g, rel)
        before, after = rel["relations"], res["precedence_result"]["relations"]
        for pair, rs in before.items():
            if len(rs) == 1:
                self.assertEqual(after[pair], rs)

    def test_original_relations_not_modified(self):
        g, _, rel = relations_for(AMBIGUOUS)
        snapshot = {p: set(r) for p, r in rel["relations"].items()}
        resolve_precedence(g, rel)
        self.assertEqual(rel["relations"], snapshot)

    def test_rule_outside_held_relations_stays_a_conflict(self):
        g = Grammar("S -> a S | S a | b")
        vt = calculate_firstvt_lastvt(g)
        rel = build_operator_precedence_relations(g, vt)
        res = resolve_precedence(g, rel)
        for u in res["unresolved"]:
            self.assertGreater(len(u["relations"]), 1)
        self.assertEqual(res["precedence_result"]["valid"],
                         not res["unresolved"])

    def test_precedence_decides_the_parse(self):
        g, _, rel = relations_for(AMBIGUOUS)
        res = resolve_precedence(g, rel)
        out = operator_precedence_parser(
            g, res["precedence_result"], "id + id * id")
        self.assertTrue(out["accepted"])
        root = out["parse_tree"]
        self.assertEqual(root["children"][1]["symbol"], "+")
        right = root["children"][2]
        self.assertEqual(right["children"][1]["symbol"], "*")

        out = operator_precedence_parser(
            g, res["precedence_result"], "id * id + id")
        root = out["parse_tree"]
        self.assertEqual(root["children"][1]["symbol"], "+")
        self.assertEqual(root["children"][0]["children"][1]["symbol"], "*")

    def test_left_to_right_for_same_priority(self):
        g, _, rel = relations_for(AMBIGUOUS)
        res = resolve_precedence(g, rel)
        out = operator_precedence_parser(
            g, res["precedence_result"], "id + id + id")
        root = out["parse_tree"]
        self.assertEqual(root["children"][1]["symbol"], "+")
        self.assertEqual(root["children"][0]["children"][1]["symbol"], "+")

    def test_brackets_override_priority(self):
        g, _, rel = relations_for(AMBIGUOUS)
        res = resolve_precedence(g, rel)
        out = operator_precedence_parser(
            g, res["precedence_result"], "( id + id ) * id")
        self.assertTrue(out["accepted"])
        self.assertEqual(out["parse_tree"]["children"][1]["symbol"], "*")


class TestAdjacentSubstitution(unittest.TestCase):

    def test_users_example(self):
        g = Grammar("E -> T T\nT -> a | c")
        res = substitute_adjacent_nonterminals(g)
        self.assertTrue(res["success"])
        alts = {" ".join(r) for r in res["grammar"].productions["E"]}
        self.assertEqual(alts, {"a a", "c c", "a c", "c a"})
        self.assertEqual(res["removed"], ["T"])
        self.assertNotIn("T", res["grammar"].non_terminals)
        self.assertEqual(adjacent_pairs(res["grammar"]), [])

    def test_original_grammar_untouched(self):
        g = Grammar("E -> T T\nT -> a | c")
        text, prods = g.grammar_text, {k: [list(r) for r in v]
                                       for k, v in g.productions.items()}
        substitute_adjacent_nonterminals(g)
        self.assertEqual(g.grammar_text, text)
        self.assertEqual(dict(g.productions), prods)

    def test_language_is_preserved(self):
        for text in ["E -> T T\nT -> a | c",
                     "S -> A B\nA -> a | b\nB -> c | d e",
                     "S -> A A\nA -> a A | b",
                     "S -> A B c\nA -> a\nB -> A b | d"]:
            g = Grammar(text)
            res = substitute_adjacent_nonterminals(g)
            self.assertTrue(res["success"], text)
            self.assertEqual(language(g, 7), language(res["grammar"], 7), text)
            self.assertEqual(adjacent_pairs(res["grammar"]), [], text)

    def test_epsilon_is_refused_with_a_reason(self):
        g = Grammar("S -> A B\nA -> a A | ε\nB -> b")
        res = substitute_adjacent_nonterminals(g)
        self.assertFalse(res["success"])
        self.assertIn("ε", res["errors"][0])

    def test_non_terminating_substitution_is_refused(self):
        res = substitute_adjacent_nonterminals(Grammar("S -> S S | a"))
        self.assertFalse(res["success"])
        self.assertIn("does not end", res["errors"][0])
        self.assertIsNone(res["grammar"])

    def test_nothing_to_do(self):
        g = Grammar(LAYERED)
        res = substitute_adjacent_nonterminals(g)
        self.assertFalse(res["needed"])
        self.assertTrue(res["success"])
        self.assertIs(res["grammar"], g)

    def test_pipeline_makes_users_example_compatible(self):
        p = operator_precedence_pipeline(Grammar("E -> T T\nT -> a | c"))
        self.assertEqual(p["verdict"], "Compatible")


class TestWorkspaceSections(unittest.TestCase):

    def op(self, text):
        w = build_workspace(analyze_grammar_by_algorithm(Grammar(text)))
        return {a["entry"]["algorithm"]: a
                for a in w["algorithms"]}[C.OP]

    def titles(self, text):
        return [s["title"] for s in self.op(text)["sections"]]

    # The Operator Precedence workspace analyses the grammar exactly as
    # typed. The old Stage 6 sections (rule tables, "universal precedence
    # rules", adjacent-non-terminal substitution) were replaced when
    # precedence/associativity resolution moved into the relation builder;
    # the helpers behind them still exist and are tested above.

    OLD_STAGE6_TITLES = [
        "Rules used to build the relations",
        "Why each relation is in the matrix",
        "Universal precedence rules",
        "Operator priority used",
        "Conflicts decided by the universal rules",
        "Relations after applying the universal rules",
        "Adjacent non-terminals: substitution steps",
        "Adjacent non-terminals: substitution not possible",
        "Grammar after substitution",
    ]

    def test_sections_on_compatible_grammar(self):
        w = self.op(USER_GRAMMAR)
        self.assertEqual(w["entry"]["status"], C.COMPATIBLE)
        self.assertEqual([s["title"] for s in w["sections"]],
                         ["FIRSTVT sets", "LASTVT sets",
                          "Precedence conflicts"])
        self.assertEqual(w["sections"][2]["kind"], "note")
        for name in self.OLD_STAGE6_TITLES:
            self.assertNotIn(name, self.titles(USER_GRAMMAR))

    def test_ambiguous_grammar_is_resolved_not_listed_as_conflict(self):
        w = self.op(AMBIGUOUS)
        self.assertEqual([s["title"] for s in w["sections"]],
                         ["FIRSTVT sets", "LASTVT sets",
                          "Precedence conflicts"])
        self.assertEqual(w["sections"][2]["kind"], "note")

    def test_unresolved_conflict_is_listed(self):
        w = self.op("E -> E # E | id")
        self.assertEqual(w["entry"]["status"], C.NOT_COMPATIBLE)
        table = w["sections"][2]
        self.assertEqual(table["kind"], "table")
        self.assertEqual(table["title"], "Precedence conflicts")
        self.assertEqual(table["rows"][0][:2], ["#", "#"])

    def test_verdict_for_typed_ambiguous_grammar(self):
        # + and * have declared precedence/associativity, so the grammar as
        # typed is Operator Precedence compatible.
        w = self.op(AMBIGUOUS)
        self.assertEqual(w["entry"]["status"], C.COMPATIBLE)

    def test_adjacent_grammar_is_not_an_operator_grammar(self):
        w = self.op("E -> T T\nT -> a | c")
        self.assertEqual(w["entry"]["status"], C.NOT_COMPATIBLE)
        self.assertEqual([s["title"] for s in w["sections"]],
                         ["Why this is not an operator grammar",
                          "FIRSTVT / LASTVT", "Precedence relations"])
        self.assertIn("Adjacent non-terminals", w["sections"][0]["rows"][0][0])
        self.assertEqual([s["kind"] for s in w["sections"][1:]], ["na", "na"])

    def test_epsilon_grammar_is_not_an_operator_grammar(self):
        w = self.op("S -> A B\nA -> a A | ε\nB -> b")
        self.assertEqual(w["entry"]["status"], C.NOT_COMPATIBLE)
        self.assertEqual(w["sections"][0]["title"],
                         "Why this is not an operator grammar")
        self.assertTrue(any("Epsilon" in row[0]
                            for row in w["sections"][0]["rows"]))
        for name in self.OLD_STAGE6_TITLES:
            self.assertNotIn(name, self.titles("S -> A B\nA -> a A | ε\nB -> b"))


class TestComparison(unittest.TestCase):

    def compare(self, text):
        r = analyze_grammar_by_algorithm(Grammar(text))
        return r, build_comparison(r)

    def test_five_algorithms_in_order(self):
        _, c = self.compare(LAYERED)
        self.assertEqual([r["algorithm"] for r in c["rows"]],
                         [C.LL1, C.RD, C.LR0, C.SLR1, C.OP])

    def test_transformed_column_matches_existing_verdicts(self):
        r, c = self.compare(LAYERED)
        existing = {e["algorithm"]: e["status"] for e in r["compatibility"]}
        rows = {x["algorithm"]: x for x in c["rows"]}
        self.assertEqual(rows[C.LL1]["transformed"]["status"],
                         existing[C.LL1])
        self.assertEqual(rows[C.RD]["transformed"]["status"],
                         existing[C.RD])
        self.assertEqual(rows[C.LR0]["original"]["status"], existing[C.LR0])
        self.assertEqual(rows[C.SLR1]["original"]["status"],
                         existing[C.SLR1])
        self.assertEqual(rows[C.OP]["original"]["status"], existing[C.OP])

    def test_left_recursion_shows_improvement(self):
        _, c = self.compare(LAYERED)
        rows = {x["algorithm"]: x for x in c["rows"]}
        self.assertEqual(rows[C.LL1]["original"]["status"],
                         C.NOT_COMPATIBLE)
        self.assertEqual(rows[C.LL1]["transformed"]["status"], C.COMPATIBLE)
        self.assertEqual(rows[C.LL1]["effect"], "Improved")
        self.assertEqual(rows[C.RD]["original"]["status"], C.NOT_COMPATIBLE)
        self.assertEqual(rows[C.RD]["effect"], "Improved")

    def test_ambiguous_grammar_op_is_compatible_as_typed(self):
        # + and * conflicts are resolved by the relation builder itself, so
        # nothing needs to be applied afterwards.
        _, c = self.compare(AMBIGUOUS)
        op = {x["algorithm"]: x for x in c["rows"]}[C.OP]
        self.assertEqual(op["original"]["status"], C.COMPATIBLE)
        self.assertEqual(op["transformed"]["status"], C.COMPATIBLE)
        self.assertEqual(op["effect"], "No change")

    def test_operator_without_declared_precedence_improves_only_with_rules(self):
        # '#' has no declared precedence, so the grammar as typed is not
        # compatible; only the comparison's universal-rules column decides it.
        _, c = self.compare("E -> E # E | id")
        op = {x["algorithm"]: x for x in c["rows"]}[C.OP]
        self.assertEqual(op["original"]["status"], C.NOT_COMPATIBLE)
        self.assertEqual(op["transformed"]["status"], C.COMPATIBLE)
        self.assertEqual(op["effect"], "Improved")
        self.assertIn("universal precedence rules",
                      op["transformed"]["grammar_used"])

    def test_no_transformation_means_same_grammar(self):
        r, c = self.compare("E -> T T\nT -> a | c")
        self.assertFalse(r["changed"])
        rows = {x["algorithm"]: x for x in c["rows"]}
        for name in [C.LL1, C.RD, C.LR0, C.SLR1]:
            self.assertEqual(rows[name]["original"]["status"],
                             rows[name]["transformed"]["status"])
            self.assertEqual(rows[name]["effect"], "No change")
        self.assertEqual(rows[C.OP]["effect"], "Improved")

    def test_lr_transformed_column_is_really_recomputed(self):
        _, c = self.compare("S -> a b c | a b d | a e | f")
        rows = {x["algorithm"]: x for x in c["rows"]}
        self.assertIn("top-down", rows[C.LR0]["transformed"]["grammar_used"])

    def test_original_grammar_is_kept(self):
        r, c = self.compare(LAYERED)
        self.assertEqual(c["grammars"]["original"][0], "E -> E + T | T")
        self.assertIn("E -> E + T | T",
                      " ".join(c["grammars"]["original"]))

    def test_invalid_grammar_has_no_comparison(self):
        r = analyze_grammar_by_algorithm(Grammar("S -> a A"))
        c = build_comparison(r)
        self.assertFalse(c["available"])

    def test_effect_values_are_known(self):
        for text in [LAYERED, AMBIGUOUS, USER_GRAMMAR, "S -> a S a | a"]:
            _, c = self.compare(text)
            for row in c["rows"]:
                self.assertIn(row["effect"],
                              {"Improved", "No change", "Worse",
                               "Could not compare"})


FULL_AMBIGUOUS = "E -> E + E | E - E | E * E | E / E | E ^ E | ( E ) | id"


def sexp(node):
    """Parse tree as a nested string: (E (E id) + (E id))."""
    if not node["children"]:
        return node["symbol"]
    return "(" + node["symbol"] + " " + " ".join(
        sexp(c) for c in node["children"]) + ")"


class TestAmbiguousOperatorGrammarParsing(unittest.TestCase):
    """The parser must really apply the precedence/associativity that makes
    an ambiguous operator grammar compatible, not just report it so."""

    def parse(self, grammar_text, text):
        result = analyze_grammar_by_algorithm(Grammar(grammar_text))
        return operator_precedence_parser(
            result["operator_precedence_grammar"],
            result["precedence_result"], text)

    def assert_tree(self, grammar_text, text, expected):
        out = self.parse(grammar_text, text)
        self.assertTrue(out["accepted"], (text, out["message"]))
        self.assertEqual(sexp(out["parse_tree"]), expected, text)

    def test_multiplication_binds_tighter_than_addition(self):
        self.assert_tree(AMBIGUOUS, "id + id * id",
                         "(E (E id) + (E (E id) * (E id)))")
        self.assert_tree(AMBIGUOUS, "id * id + id",
                         "(E (E (E id) * (E id)) + (E id))")

    def test_left_associativity(self):
        self.assert_tree(AMBIGUOUS, "id + id + id",
                         "(E (E (E id) + (E id)) + (E id))")
        self.assert_tree(FULL_AMBIGUOUS, "id - id - id",
                         "(E (E (E id) - (E id)) - (E id))")
        self.assert_tree(FULL_AMBIGUOUS, "id / id - id",
                         "(E (E (E id) / (E id)) - (E id))")

    def test_exponent_is_right_associative_and_highest(self):
        self.assert_tree(FULL_AMBIGUOUS, "id ^ id ^ id",
                         "(E (E id) ^ (E (E id) ^ (E id)))")
        self.assert_tree(FULL_AMBIGUOUS, "id + id * id ^ id",
                         "(E (E id) + (E (E id) * (E (E id) ^ (E id))))")
        self.assert_tree(FULL_AMBIGUOUS, "id ^ id * id",
                         "(E (E (E id) ^ (E id)) * (E id))")

    def test_parentheses_override_precedence(self):
        self.assert_tree(AMBIGUOUS, "( id + id ) * id",
                         "(E (E ( (E (E id) + (E id)) )) * (E id))")

    def test_invalid_strings_are_rejected(self):
        for text in ["id +", "+ id", "id id", "( id", "id )", "id + + id"]:
            self.assertFalse(self.parse(AMBIGUOUS, text)["accepted"], text)

    def test_parser_refuses_grammar_with_unresolved_conflict(self):
        out = self.parse("E -> E # E | id", "id # id")
        self.assertFalse(out["accepted"])
        self.assertIsNone(out["parse_tree"])


if __name__ == "__main__":
    unittest.main()
