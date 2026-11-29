"""Requirement 6: step limits in LR and Operator Precedence.

Reaching a safety limit must never be reported as a syntax rejection, and a
long valid string must not hit the limit at all."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.core.parse_status import (
    ACCEPTED, REJECTED, LIMIT, ERROR, STEP_LIMIT_MESSAGE,
    parse_status, step_limit)
from grammar_analyzer.algorithms import operator_precedence as op_module
from grammar_analyzer.algorithms.lr import parse_lr0, parse_slr1
from grammar_analyzer.algorithms.operator_precedence import (
    operator_precedence_parser)
from grammar_analyzer.algorithms.recursive_descent import (
    parse_recursive_descent_backtracking)

LAYERED = "E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id"
AMBIGUOUS = "E -> E + E | E * E | E ^ E | ( E ) | id"

_cache = {}


def analysis(text):
    if text not in _cache:
        _cache[text] = analyze_grammar_by_algorithm(Grammar(text))
    return _cache[text]


def expression(operators, ops="+*"):
    """id op id op id ... with the given number of operators."""
    parts = ["id"]
    for i in range(operators):
        parts += [ops[i % len(ops)], "id"]
    return " ".join(parts)


def run_slr(text):
    _, accepted, message, _ = parse_slr1(text, analysis(LAYERED)["slr1_tables"])
    return accepted, message


def run_op(text, grammar=AMBIGUOUS):
    result = analysis(grammar)
    out = operator_precedence_parser(
        result["operator_precedence_grammar"],
        result["precedence_result"], text)
    return out["accepted"], out["message"]


def status_of(outcome):
    return parse_status(*outcome)


class TestStatusClassification(unittest.TestCase):

    def test_four_outcomes_are_distinguished(self):
        self.assertEqual(parse_status(True, "Input accepted."), ACCEPTED)
        self.assertEqual(parse_status(False, "Input rejected."), REJECTED)
        self.assertEqual(parse_status(False, STEP_LIMIT_MESSAGE), LIMIT)
        self.assertEqual(
            parse_status(False, "Internal parser error: boom"), ERROR)

    def test_step_limit_message_is_the_required_text(self):
        self.assertEqual(
            STEP_LIMIT_MESSAGE,
            "Parsing stopped: step limit reached. The parser could not "
            "complete within the allowed number of steps.")

    def test_recursive_descent_limit_messages_count_as_limits(self):
        self.assertEqual(parse_status(
            False, "Parsing stopped: step safety limit reached."), LIMIT)
        self.assertEqual(parse_status(
            False, "Parsing stopped: maximum recursion depth reached."), LIMIT)

    def test_limit_grows_with_input_and_has_a_floor(self):
        self.assertEqual(step_limit(0, 1000), 1000)
        self.assertGreater(step_limit(1000, 1000), 1000)
        self.assertGreater(step_limit(2000, 500), step_limit(1000, 500))


class TestShortInput(unittest.TestCase):

    def test_short_valid(self):
        self.assertEqual(status_of(run_slr("id + id * id")), ACCEPTED)
        self.assertEqual(status_of(run_op("id + id * id")), ACCEPTED)

    def test_short_invalid(self):
        self.assertEqual(status_of(run_slr("id + * id")), REJECTED)
        self.assertEqual(status_of(run_op("id + * id")), REJECTED)
        self.assertEqual(status_of(run_slr("( id")), REJECTED)
        self.assertEqual(status_of(run_op("( id")), REJECTED)


class TestAboutFortyTokens(unittest.TestCase):

    def test_forty_one_token_valid_expression(self):
        text = expression(20)
        self.assertEqual(len(text.split()), 41)
        self.assertEqual(status_of(run_slr(text)), ACCEPTED)
        self.assertEqual(status_of(run_op(text)), ACCEPTED)

    def test_forty_one_token_expression_with_parentheses(self):
        text = "( " * 10 + "id" + " + id )" * 10 + " * id"
        self.assertTrue(40 <= len(text.split()) <= 45)
        self.assertEqual(status_of(run_slr(text)), ACCEPTED)
        self.assertEqual(status_of(run_op(text)), ACCEPTED)

    def test_forty_token_invalid_expressions_are_syntax_rejections(self):
        for bad in (expression(20) + " +",
                    expression(20) + " )",
                    expression(20).replace("id", "+", 1)):
            self.assertEqual(status_of(run_slr(bad)), REJECTED, bad)
            self.assertEqual(status_of(run_op(bad)), REJECTED, bad)


class TestLongInput(unittest.TestCase):
    """These strings need more steps than the old fixed limits allowed
    (1000 for LR, 500 for Operator Precedence)."""

    def test_long_valid_is_accepted_not_rejected(self):
        for operators in (150, 300, 400):
            text = expression(operators)
            self.assertEqual(status_of(run_slr(text)), ACCEPTED, operators)
            self.assertEqual(status_of(run_op(text)), ACCEPTED, operators)

    def test_long_valid_right_associative_chain(self):
        text = expression(300, "^")
        self.assertEqual(status_of(run_op(text)), ACCEPTED)

    def test_long_invalid_is_rejected_not_a_limit(self):
        for operators in (150, 400):
            bad = expression(operators) + " )"
            self.assertEqual(status_of(run_slr(bad)), REJECTED, operators)
            self.assertEqual(status_of(run_op(bad)), REJECTED, operators)

    def test_long_input_is_equivalent_compact_and_spaced(self):
        text = expression(200)
        self.assertEqual(run_op(text), run_op(text.replace(" ", "")))
        self.assertEqual(run_slr(text), run_slr(text.replace(" ", "")))


class TestLimitIsNotARejection(unittest.TestCase):

    def test_operator_precedence_limit(self):
        with mock.patch.object(op_module, "step_limit",
                               lambda tokens, minimum: 3):
            outcome = run_op("id + id * id")
        self.assertFalse(outcome[0])
        self.assertEqual(outcome[1], STEP_LIMIT_MESSAGE)
        self.assertEqual(status_of(outcome), LIMIT)
        self.assertNotEqual(status_of(outcome), REJECTED)

    def test_operator_precedence_keeps_the_trace_when_stopped(self):
        result = analysis(AMBIGUOUS)
        with mock.patch.object(op_module, "step_limit",
                               lambda tokens, minimum: 3):
            out = operator_precedence_parser(
                result["operator_precedence_grammar"],
                result["precedence_result"], "id + id * id")
        self.assertEqual(len(out["trace"]), 3)
        self.assertIsNone(out["parse_tree"])

    def test_lr_endless_reduction_loop_is_stopped_as_a_limit(self):
        # State 0 reduces S -> ε forever and never shifts: a real
        # infinite loop. It must stop, and it must not say "rejected".
        loop = {
            "action_table": {0: {"a": ("reduce", 1)}},
            "goto_table": {0: {"S": 0}},
            "productions": [("S'", ["S"]), ("S", [])],
            "conflicts": [],
        }
        trace, accepted, message, tree = parse_lr0("a", loop)
        self.assertFalse(accepted)
        self.assertEqual(message, STEP_LIMIT_MESSAGE)
        self.assertEqual(parse_status(accepted, message), LIMIT)
        self.assertGreaterEqual(len(trace), 1000)
        self.assertIsNone(tree)

    def test_lr_missing_goto_is_an_internal_error(self):
        broken = {
            "action_table": {0: {"a": ("reduce", 1)}},
            "goto_table": {},
            "productions": [("S'", ["S"]), ("S", [])],
            "conflicts": [],
        }
        _, accepted, message, _ = parse_lr0("a", broken)
        self.assertFalse(accepted)
        self.assertEqual(parse_status(accepted, message), ERROR)

    def test_valid_lr_parse_never_reports_a_limit(self):
        self.assertNotEqual(status_of(run_slr(expression(100))), LIMIT)

    def test_recursive_descent_limit_is_still_a_limit(self):
        result = analysis("S -> S a | b")
        # tiny budget forces the safety limit on a valid string
        _, accepted, message, _ = parse_recursive_descent_backtracking(
            result["grammar"], "b a a a a a a a a a a", max_steps=5)
        self.assertFalse(accepted)
        self.assertEqual(parse_status(accepted, message), LIMIT)


if __name__ == "__main__":
    unittest.main()
