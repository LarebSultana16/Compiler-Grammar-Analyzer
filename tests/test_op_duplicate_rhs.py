"""Operator Precedence and productions that share a right-hand side.

A handle on the parser stack must identify exactly ONE production. Two
productions with the same right-hand side but different left-hand sides
(A -> a and B -> a) cannot be told apart, so the grammar is rejected, by the
compatibility check and by the parser alike. The parser must never pick the
first matching production.
"""

import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unittest

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core.analysis_workspace import build_workspace
from grammar_analyzer.core import compatibility as C
from grammar_analyzer.algorithms import operator_precedence as OP
from grammar_analyzer.algorithms.operator_precedence import (
    find_ambiguous_handles,
    calculate_firstvt_lastvt,
    build_operator_precedence_relations,
    operator_precedence_parser,
)

SHARED = "S -> A b | B c\nA -> a\nB -> a"
SHARED_REORDERED = "S -> B c | A b\nA -> a\nB -> a"
UNIT_OVERLAP = "S -> T + T | E + T\nE -> T\nT -> a"

VALID_GRAMMARS = [
    "S -> a b c | a b d | a e | f",
    "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id",
    ("E -> E + T | E - T | T\nT -> T * F | T / F | F\n"
     "F -> F ^ P | P\nP -> ( E ) | num"),
    "E -> E + E | E * E | ( E ) | id",
    "E -> E + E | E - E | E * E | E / E | E ^ E | ( E ) | id",
    "S -> ( S ) | a",
    "S -> ( S ) | ( T )\nT -> a",
    "S -> L = R | R\nL -> * R | id\nR -> L",
    "S -> a | b | c",
    "S -> A + B\nA -> a\nB -> b",
    "E -> id | num",
]


def analyse(text):
    result = analyze_grammar_by_algorithm(Grammar(text))
    op = {e["algorithm"]: e for e in result["compatibility"]}[C.OP]
    return result, op


def strict_op_status(result):
    return {s["algorithm"]: s["status"]
            for s in C.build_status_summary(result)}[C.OP]


def raw_parse(text, string):
    """Call the parser directly on the grammar as typed (no preparation)."""
    grammar = Grammar(text)
    relations = build_operator_precedence_relations(
        grammar, calculate_firstvt_lastvt(grammar))
    return operator_precedence_parser(grammar, relations, string)


def frontier(node):
    if not node["children"]:
        return [node["symbol"]]
    return [leaf for child in node["children"] for leaf in frontier(child)]


def language(grammar, max_len):
    """All terminal strings up to max_len (grammar must have no epsilon)."""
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


class TestFindAmbiguousHandles(unittest.TestCase):

    def test_same_rhs_different_lhs_is_reported(self):
        found = find_ambiguous_handles(Grammar(SHARED))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["kind"], "same_rhs")
        self.assertEqual(found[0]["productions"],
                         [("A", ["a"]), ("B", ["a"])])
        self.assertIn("share the right-hand side a", found[0]["message"])
        self.assertIn("A -> a", found[0]["message"])
        self.assertIn("B -> a", found[0]["message"])

    def test_multi_symbol_shared_rhs(self):
        found = find_ambiguous_handles(Grammar("S -> A | B\nA -> ( a )\nB -> ( a )"))
        self.assertEqual([f["kind"] for f in found], ["same_rhs"])
        self.assertIn("share the right-hand side ( a )", found[0]["message"])

    def test_three_productions_give_three_pairs(self):
        found = find_ambiguous_handles(
            Grammar("S -> A | B | C\nA -> x\nB -> x\nC -> x"))
        pairs = {tuple(p[0] for p in f["productions"]) for f in found}
        self.assertEqual(pairs, {("A", "B"), ("A", "C"), ("B", "C")})

    def test_same_lhs_repeated_alternative_is_one_production(self):
        # E -> a | a is a repeated production, not two different ones.
        self.assertEqual(find_ambiguous_handles(Grammar("E -> a | a")), [])

    def test_same_rhs_inside_larger_grammar(self):
        grammar = Grammar("E -> E + T | T\nT -> T * F | F\n"
                          "F -> ( E ) | id\nG -> ( E ) | id")
        messages = " ".join(f["message"] for f in find_ambiguous_handles(grammar))
        self.assertIn("( E )", messages)
        self.assertIn("id", messages)

    def test_unit_overlap_is_reported(self):
        found = find_ambiguous_handles(Grammar(UNIT_OVERLAP))
        self.assertEqual([f["kind"] for f in found], ["unit_overlap"])
        self.assertIn("S -> T + T", found[0]["message"])
        self.assertIn("S -> E + T", found[0]["message"])

    def test_valid_grammars_are_not_reported(self):
        for text in VALID_GRAMMARS:
            self.assertEqual(find_ambiguous_handles(Grammar(text)), [], text)

    def test_unit_productions_alone_are_not_reported(self):
        # E -> T, T -> F: promotion, never matched against a handle.
        self.assertEqual(find_ambiguous_handles(
            Grammar("E -> T | a + E\nT -> F\nF -> b")), [])

    def test_different_terminals_do_not_clash(self):
        self.assertEqual(find_ambiguous_handles(
            Grammar("S -> A b | B c\nA -> a\nB -> d")), [])


class TestCompatibilityAgreesWithParser(unittest.TestCase):

    def test_shared_rhs_not_compatible_with_clear_message(self):
        result, op = analyse(SHARED)
        self.assertEqual(op["status"], C.NOT_COMPATIBLE)
        self.assertIn("share the right-hand side a", op["reason"])
        self.assertEqual(op["issues"],
                         ["Two productions share the right-hand side a: "
                          "A -> a and B -> a."])
        self.assertFalse(result["is_operator_precedence"])
        self.assertIsNone(result["precedence_result"])

    def test_strict_summary_matches(self):
        for text in [SHARED, SHARED_REORDERED, UNIT_OVERLAP]:
            result, op = analyse(text)
            self.assertEqual(strict_op_status(result), C.NOT_COMPATIBLE, text)
            self.assertEqual(op["status"], C.NOT_COMPATIBLE, text)

    def test_production_order_does_not_change_the_verdict(self):
        for text in [SHARED, SHARED_REORDERED]:
            _, op = analyse(text)
            self.assertEqual(op["status"], C.NOT_COMPATIBLE)

    def test_other_algorithms_are_untouched(self):
        # The shared right-hand side only matters to Operator Precedence.
        # (LL(1) and LR(0) reject this grammar for their own reasons: both
        # A and B start with 'a'.)
        result = analyze_grammar_by_algorithm(Grammar(SHARED))
        statuses = {e["algorithm"]: e["status"] for e in result["compatibility"]}
        self.assertEqual(statuses, {
            C.LL1: C.NOT_COMPATIBLE, C.RD: C.COMPATIBLE,
            C.LR0: C.NOT_COMPATIBLE, C.SLR1: C.COMPATIBLE,
            C.OP: C.NOT_COMPATIBLE})

    def test_workspace_explains_the_problem(self):
        result, _ = analyse(SHARED)
        workspace = build_workspace(result)
        sections = {a["entry"]["algorithm"]: a for a in workspace["algorithms"]}[C.OP]["sections"]
        self.assertEqual(sections[0]["title"],
                         "Why the parser cannot choose a production")
        self.assertIn("share the right-hand side a", sections[0]["rows"][0][0])
        self.assertEqual([s["kind"] for s in sections[1:]], ["na", "na"])

    def test_structural_errors_keep_their_own_wording(self):
        # Adjacent non-terminals: still "not an operator grammar".
        _, op = analyse("S -> A B\nA -> a\nB -> b")
        self.assertIn("not an operator grammar", op["reason"])

    def test_parser_refuses_instead_of_choosing_the_first_match(self):
        for text in [SHARED, SHARED_REORDERED]:
            for string in ["a b", "a c"]:
                out = raw_parse(text, string)
                self.assertFalse(out["accepted"], (text, string))
                self.assertIsNone(out["parse_tree"])
                self.assertIn("share the right-hand side a", out["message"])

    def test_parser_refuses_unit_overlap(self):
        out = raw_parse(UNIT_OVERLAP, "a + a")
        self.assertFalse(out["accepted"])
        self.assertIsNone(out["parse_tree"])
        self.assertIn("same handle", out["message"])

    def test_reduction_guard_never_returns_the_first_of_two_matches(self):
        # Even if the up-front check were bypassed, the reduction step must
        # refuse a handle that fits two productions.
        with mock.patch.object(OP, "find_ambiguous_handles", return_value=[]):
            out = raw_parse(SHARED, "a b")
        self.assertFalse(out["accepted"])
        self.assertIsNone(out["parse_tree"])
        self.assertIn("more than one production", out["message"])
        self.assertTrue(out["trace"][-1]["Action"].startswith("ERROR"))

    def test_every_compatible_grammar_parses_its_whole_language(self):
        # Compatible must mean the parser really parses every valid string,
        # with a tree whose leaves are exactly that string.
        for text in VALID_GRAMMARS:
            result, op = analyse(text)
            if op["status"] != C.COMPATIBLE:
                continue
            grammar = result["operator_precedence_grammar"]
            strings = language(grammar, 5)
            self.assertTrue(strings, text)
            for string in strings:
                out = operator_precedence_parser(
                    grammar, result["precedence_result"], " ".join(string))
                self.assertTrue(out["accepted"], (text, string, out["message"]))
                self.assertEqual(tuple(frontier(out["parse_tree"])), string)

    def test_rejected_grammar_really_had_valid_strings_to_lose(self):
        # Documents the bug being fixed: both strings are in the language,
        # so accepting one and rejecting the other was a wrong answer.
        language_of = language(Grammar(SHARED), 3)
        self.assertEqual(language_of, {("a", "b"), ("a", "c")})
        _, op = analyse(SHARED)
        self.assertEqual(op["status"], C.NOT_COMPATIBLE)


if __name__ == "__main__":
    unittest.main()
