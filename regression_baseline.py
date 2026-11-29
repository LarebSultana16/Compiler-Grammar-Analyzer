"""Regression baseline for the Compiler Grammar Analyzer.

Runs the REAL analyzer and the five REAL parsers on a fixed set of grammars
and input strings, and stores everything they return (analysis results,
tables, traces, parse trees) in tests/baseline.json.

Usage (from the project root):

    python tests/regression_baseline.py --record   # create / overwrite the snapshot
    python tests/regression_baseline.py --check    # compare current behaviour to it

--check exits with status 0 when nothing changed and 1 when anything differs.
Run it after every development stage. The UI is never imported here, so the
check works without Streamlit installed.
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
BASELINE_PATH = Path(__file__).resolve().parent / "baseline.json"

if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm
from grammar_analyzer.algorithms.ll1 import parse_ll1
from grammar_analyzer.algorithms.recursive_descent import (
    parse_recursive_descent_backtracking,
)
from grammar_analyzer.algorithms.lr import parse_lr0, parse_slr1
from grammar_analyzer.algorithms.operator_precedence import (
    operator_precedence_parser,
)

LL1 = "LL(1) Table-Driven Parsing"
RD = "Recursive Descent with Backtracking"
LR0 = "LR(0)"
SLR1 = "SLR(1)"
OP = "Operator Precedence Parsing"

# ------------------------------------------------------------------
# Test grammars and inputs.
# Every case is executed exactly the way interface.py executes it.
# ------------------------------------------------------------------

CASES = [
    {
        "name": "simple_ll1",
        "grammar": "S -> a A | b\nA -> c",
        "inputs": ["a c", "b", "a", "c", "a c c", "ac"],
    },
    {
        "name": "left_recursive_expression",
        "grammar": (
            "E -> E + T | T\n"
            "T -> T * F | F\n"
            "F -> ( E ) | id"
        ),
        "inputs": [
            "id + id * id",
            "( id + id ) * id",
            "id",
            "id +",
            "id id",
            "( id",
        ],
    },
    {
        "name": "ambiguous_operator_pattern",
        "grammar": "E -> E A E | ( E ) | id\nA -> + | *",
        "inputs": ["id + id * id", "id * id + id", "( id + id )", "id +"],
    },
    {
        "name": "epsilon_grammar",
        "grammar": "S -> A B\nA -> a A | ε\nB -> b",
        "inputs": ["a a b", "b", "a", "a a"],
    },
    {
        "name": "backtracking_grammar",
        "grammar": "S -> a S a | a",
        "inputs": ["a", "a a a", "a a", "a a a a a"],
    },
    {
        "name": "common_prefix_grammar",
        "grammar": "S -> i E t S | i E t S e S | a\nE -> b",
        "inputs": ["i b t a", "i b t a e a", "a", "i b t"],
    },
    {
        "name": "lr0_friendly",
        "grammar": "S -> A A\nA -> a A | b",
        "inputs": ["a b b", "b b", "a a b a b", "b"],
    },
    {
        "name": "invalid_undefined_nonterminal",
        "grammar": "S -> A b",
        "inputs": [],
    },
    {
        "name": "invalid_syntax",
        "grammar": "S a b",
        "inputs": [],
    },
    {
        "name": "unreachable_symbol",
        "grammar": "S -> a\nX -> b",
        "inputs": ["a", "b"],
    },
]


# ------------------------------------------------------------------
# Normalisation: turn any result into JSON-safe, order-independent data
# ------------------------------------------------------------------

def normalise(value):
    """Convert results into deterministic, JSON-serialisable structures."""

    if isinstance(value, pd.DataFrame):
        return {
            "__dataframe__": True,
            "columns": [str(c) for c in value.columns],
            "records": normalise(value.to_dict("records")),
        }

    if isinstance(value, Grammar):
        return {
            "__grammar__": True,
            "start_symbol": value.start_symbol,
            "non_terminals": sorted(value.non_terminals),
            "terminals": sorted(value.terminals),
            "productions": {
                str(lhs): [list(rhs) for rhs in alternatives]
                for lhs, alternatives in value.productions.items()
            },
            "errors": list(value.errors),
        }

    if isinstance(value, dict):
        return {str(k): normalise(v) for k, v in value.items()}

    if isinstance(value, (set, frozenset)):
        items = [normalise(v) for v in value]
        return sorted(items, key=lambda item: json.dumps(item, sort_keys=True))

    if isinstance(value, (list, tuple)):
        return [normalise(v) for v in value]

    if isinstance(value, (str, int, float, bool)) or value is None:
        return value

    # numpy scalars and anything else
    try:
        return normalise(value.item())
    except Exception:
        return str(value)


def sort_conflicts(items):
    """Conflict lists are produced by iterating sets, so order may vary."""

    return sorted(items, key=lambda item: json.dumps(item, sort_keys=True))


# ------------------------------------------------------------------
# Run one case
# ------------------------------------------------------------------

def summarise_analysis(result):
    """Keep every field the UI relies on, in a stable form."""

    keys = [
        "valid", "errors", "warnings", "changed", "messages",
        "left_recursion_steps", "left_factoring_steps",
        "pruned_non_terminals",
        "FIRST", "FOLLOW", "table", "is_ll1",
        "is_lr0", "is_slr1", "is_operator_precedence",
        "algorithms",
        "original_grammar", "grammar",
        "operator_precedence_grammar",
        "firstvt_lastvt",
    ]

    summary = {key: normalise(result.get(key)) for key in keys}

    summary["ll1_conflicts"] = sort_conflicts(
        normalise(result.get("conflicts", []))
    )

    for name in ("lr0_tables", "slr1_tables"):

        tables = result.get(name)

        if tables is None:
            summary[name] = None
            continue

        entry = normalise(tables)
        entry["conflicts"] = sort_conflicts(entry["conflicts"])
        summary[name] = entry

    lr0_data = result.get("lr0_data")

    summary["lr0_state_count"] = (
        len(lr0_data["states"]) if lr0_data else None
    )

    precedence = result.get("precedence_result")

    if precedence is None:
        summary["precedence_result"] = None
    else:
        entry = normalise(precedence)
        entry["conflicts"] = sort_conflicts(entry["conflicts"])
        summary["precedence_result"] = entry

    table_result = result.get("operator_precedence_table")

    summary["operator_precedence_table"] = (
        normalise(table_result) if table_result is not None else None
    )

    return summary


def run_parser(name, result, text):
    """Run one parser exactly as interface.py does and capture the outcome."""

    if name == LL1:

        trace, accepted, tree = parse_ll1(
            result["grammar"], result["table"], text
        )
        message = (
            "Input accepted by LL(1)."
            if accepted else "Input rejected by LL(1)."
        )

    elif name == RD:

        trace, accepted, message, tree = (
            parse_recursive_descent_backtracking(result["grammar"], text)
        )

    elif name == LR0:

        trace, accepted, message, tree = parse_lr0(
            text, result["lr0_tables"]
        )

    elif name == SLR1:

        trace, accepted, message, tree = parse_slr1(
            text, result["slr1_tables"]
        )

    else:

        output = operator_precedence_parser(
            result["operator_precedence_grammar"],
            result["precedence_result"],
            text,
        )
        accepted = output["accepted"]
        message = output["message"]
        trace = output["trace"]
        tree = output["parse_tree"]

    return {
        "accepted": bool(accepted),
        "message": message,
        "trace": normalise(trace),
        "parse_tree": normalise(tree),
    }


def run_case(case):

    outcome = {"grammar_text": case["grammar"]}

    try:
        grammar = Grammar(case["grammar"])
        result = analyze_grammar_by_algorithm(grammar)
    except Exception as error:
        outcome["analysis_exception"] = f"{type(error).__name__}: {error}"
        return outcome

    outcome["analysis"] = summarise_analysis(result)
    outcome["parses"] = {}

    for name in result.get("algorithms", []):

        outcome["parses"][name] = {}

        for text in case["inputs"]:

            try:
                outcome["parses"][name][text] = run_parser(
                    name, result, text
                )
            except Exception as error:
                outcome["parses"][name][text] = {
                    "exception": f"{type(error).__name__}: {error}"
                }

    return outcome


def collect():

    return {case["name"]: run_case(case) for case in CASES}


# ------------------------------------------------------------------
# Comparison
# ------------------------------------------------------------------

def diff(expected, actual, path=""):
    """Return a list of human-readable differences."""

    problems = []

    if type(expected) is not type(actual):
        problems.append(f"{path or '<root>'}: type changed")
        return problems

    if isinstance(expected, dict):

        for key in sorted(set(expected) | set(actual)):

            sub = f"{path}/{key}"

            if key not in expected:
                problems.append(f"{sub}: new key appeared")
            elif key not in actual:
                problems.append(f"{sub}: key disappeared")
            else:
                problems.extend(diff(expected[key], actual[key], sub))

    elif isinstance(expected, list):

        if len(expected) != len(actual):
            problems.append(
                f"{path}: length {len(expected)} -> {len(actual)}"
            )

        for index, (old, new) in enumerate(zip(expected, actual)):
            problems.extend(diff(old, new, f"{path}[{index}]"))

    elif expected != actual:

        problems.append(f"{path}: {expected!r} -> {actual!r}")

    return problems


def summary_line(data):

    parses = sum(
        len(per_input)
        for case in data.values()
        for per_input in case.get("parses", {}).values()
    )

    return f"{len(data)} grammars, {parses} parser runs"


def main():

    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()

    current = json.loads(json.dumps(collect(), ensure_ascii=False))

    if args.record:

        BASELINE_PATH.write_text(
            json.dumps(current, indent=1, ensure_ascii=False,
                       sort_keys=True),
            encoding="utf-8",
        )

        print(f"Baseline recorded: {summary_line(current)}")
        print(f"Saved to {BASELINE_PATH}")
        return 0

    if not BASELINE_PATH.exists():
        print("No baseline found. Run with --record first.")
        return 1

    expected = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))

    problems = diff(expected, current)

    if problems:

        print(f"REGRESSION: {len(problems)} difference(s) found.")

        for line in problems[:40]:
            print("  -", line)

        if len(problems) > 40:
            print(f"  ... and {len(problems) - 40} more")

        return 1

    print(f"OK: behaviour identical to baseline ({summary_line(current)}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())