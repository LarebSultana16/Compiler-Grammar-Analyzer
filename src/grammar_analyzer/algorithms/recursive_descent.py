
# Recursive Descent parser (migrated from notebook Cell 8)

import sys
import copy
import itertools
import pandas as pd

from grammar_analyzer.core.grammar import tokenize_input_string


def parse_recursive_descent_backtracking(
    grammar, input_string, max_steps=5000, max_depth=200,
    event_sink=None
):
    # event_sink (optional): a function that receives small dictionaries
    # describing what the parser does, for the live tree player. It only
    # observes. Parsing decisions never depend on it, and with
    # event_sink=None the behaviour is exactly the original.

    if grammar is None or grammar.start_symbol is None:
        return pd.DataFrame(), False, "Please load a grammar first.", None

    if grammar.errors:
        return pd.DataFrame(), False, "Grammar contains errors.", None

    tokens = tokenize_input_string(input_string, grammar.terminals)

    if tokens and tokens[-1] == "$":
        tokens.pop()

    if "$" in tokens:
        return pd.DataFrame(), False, "Invalid end marker position.", None

    unknown_tokens = [
        token for token in tokens
        if token not in grammar.terminals
    ]

    if unknown_tokens:
        return pd.DataFrame(), False, f"Unknown tokens: {unknown_tokens}", None

    steps = []

    node_ids = itertools.count()

    def emit(event):
        if event_sink is not None:
            event_sink(event)

    emit({"kind": "start", "tokens": list(tokens)})

    # Packrat cache
    memo = {}
    memo_active = set()

    step_number = 1
    limit_reached = False
    depth_limit_hit = False

    def add_step(function, position, action, depth):

        nonlocal step_number, limit_reached

        if step_number > max_steps:
            limit_reached = True
            return False

        remaining = (
            " ".join(tokens[position:])
            if position < len(tokens)
            else "$"
        )

        steps.append({
            "Step": step_number,
            "Function": function,
            "Remaining Input": remaining,
            "Position": position,
            "Depth": depth,
            "Action": action
        })

        step_number += 1
        return True

    def parse_sequence(
        symbols, index, position, depth, children, ancestors, owner=None
    ):

        nonlocal depth_limit_hit

        if limit_reached:
            return

        if depth > max_depth:
            depth_limit_hit = True
            return

        # All symbols in this production were parsed
        if index == len(symbols):
            yield position, children
            return

        symbol = symbols[index]

        # Epsilon
        if symbol == "ε":

            eps_id = next(node_ids)

            if add_step(
                "Production",
                position,
                "Apply ε (no input consumed)",
                depth
            ):
                emit({"kind": "epsilon", "node": eps_id,
                      "parent": owner, "pos": position})

            epsilon_node = {
                "symbol": "ε",
                "children": []
            }

            yield from parse_sequence(
                symbols,
                index + 1,
                position,
                depth,
                children + [epsilon_node],
                ancestors,
                owner
            )

            emit({"kind": "retract", "node": eps_id})

            return

        # Terminal
        if symbol not in grammar.non_terminals:

            if position < len(tokens) and tokens[position] == symbol:

                term_id = next(node_ids)

                if add_step(
                    "Terminal",
                    position,
                    f"MATCH '{symbol}'",
                    depth
                ):
                    emit({"kind": "match", "node": term_id,
                          "parent": owner, "symbol": symbol,
                          "pos": position})

                terminal_node = {
                    "symbol": symbol,
                    "children": []
                }

                yield from parse_sequence(
                    symbols,
                    index + 1,
                    position + 1,
                    depth,
                    children + [terminal_node],
                    frozenset(),
                    owner
                )

                emit({"kind": "retract", "node": term_id})

            else:

                actual = (
                    tokens[position]
                    if position < len(tokens)
                    else "$"
                )

                if add_step(
                    "Terminal",
                    position,
                    f"FAIL: Expected '{symbol}', found '{actual}'",
                    depth
                ):
                    emit({"kind": "mismatch", "node": next(node_ids),
                          "parent": owner, "symbol": symbol,
                          "found": actual, "pos": position})

            return

        # Non-terminal
        for next_position, child_tree in parse_non_terminal(
            symbol, position, depth + 1, ancestors, owner
        ):

            next_ancestors = (
                ancestors
                if next_position == position
                else frozenset()
            )

            yield from parse_sequence(
                symbols,
                index + 1,
                next_position,
                depth,
                children + [child_tree],
                next_ancestors,
                owner
            )

            if limit_reached:
                return

    def _parse_non_terminal_uncached(
        non_terminal, position, depth, ancestors, node=None
    ):

        nonlocal depth_limit_hit

        if limit_reached:
            return

        if depth > max_depth:

            depth_limit_hit = True

            if add_step(
                non_terminal,
                position,
                "ERROR: Maximum recursion depth reached",
                depth
            ):
                emit({"kind": "depth_error", "node": node,
                      "pos": position})

            return

        # Block a true left-recursive loop
        call_key = (non_terminal, position)

        if call_key in ancestors:

            if add_step(
                non_terminal,
                position,
                "BLOCKED: Recursive call without consuming input",
                depth
            ):
                emit({"kind": "blocked", "node": node, "pos": position})

            return

        ancestors = ancestors | {call_key}

        alternatives = grammar.productions.get(non_terminal, [])

        for index, alternative in enumerate(alternatives):

            if limit_reached:
                return

            production = (
                f"{non_terminal} -> {' '.join(alternative)}"
            )

            if add_step(
                non_terminal,
                position,
                f"TRY alternative {index + 1}: {production}",
                depth
            ):
                emit({"kind": "try", "node": node, "alt": index + 1,
                      "of": len(alternatives), "production": production,
                      "pos": position})

            found_result = False

            for end_position, children in parse_sequence(
                alternative,
                0,
                position,
                depth + 1,
                [],
                ancestors,
                node
            ):

                found_result = True

                current_tree = {
                    "symbol": non_terminal,
                    "production": production,
                    "children": children
                }

                emit({"kind": "done", "node": node})

                yield end_position, current_tree

                # This message is added only if another result
                # is requested after the current result.
                if add_step(
                    non_terminal,
                    position,
                    f"BACKTRACK: Alternative {index + 1} "
                    "did not produce a complete parse",
                    depth
                ):
                    emit({"kind": "backtrack", "node": node,
                          "alt": index + 1, "reason": "incomplete",
                          "pos": position})

                if limit_reached:
                    return

            if not found_result:

                if add_step(
                    non_terminal,
                    position,
                    f"BACKTRACK: Alternative {index + 1} failed",
                    depth
                ):
                    emit({"kind": "backtrack", "node": node,
                          "alt": index + 1, "reason": "failed",
                          "pos": position})

    def parse_non_terminal(
        non_terminal, position, depth, ancestors, parent=None
    ):

        key = (non_terminal, position)

        node = next(node_ids)

        emit({"kind": "call", "node": node, "parent": parent,
              "symbol": non_terminal, "pos": position})

        # Use cached results when available
        if key in memo and key not in ancestors:

            for cached_position, cached_tree in memo[key]:

                emit({"kind": "memo", "node": node,
                      "symbol": non_terminal, "pos": position,
                      "end": cached_position,
                      "tree": copy.deepcopy(cached_tree)})

                yield cached_position, copy.deepcopy(cached_tree)

            emit({"kind": "retract", "node": node})

            return

        # Prevent recursive loops
        if key in ancestors:

            yield from _parse_non_terminal_uncached(
                non_terminal, position, depth, ancestors, node
            )

            emit({"kind": "retract", "node": node})

            return

        if key in memo_active:

            yield from _parse_non_terminal_uncached(
                non_terminal, position, depth, ancestors, node
            )

            emit({"kind": "retract", "node": node})

            return

        memo_active.add(key)

        results = []

        try:

            # Stream results instead of calculating all results first
            for result in _parse_non_terminal_uncached(
                non_terminal, position, depth, ancestors, node
            ):

                results.append(copy.deepcopy(result))

                yield result

            emit({"kind": "retract", "node": node})

            # Cache after all results have been explored
            if not limit_reached:
                memo[key] = copy.deepcopy(results)

        finally:

            memo_active.discard(key)

    # Deeply nested generators need a higher recursion limit
    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old_limit, 10000))

    try:

        accepted_tree = None

        for end_position, tree in parse_non_terminal(
            grammar.start_symbol, 0, 0, frozenset()
        ):

            if end_position == len(tokens):
                accepted_tree = tree
                break

            if add_step(
                "Parser",
                end_position,
                "BACKTRACK: Extra input remains",
                0
            ):
                emit({"kind": "extra", "pos": end_position})

    finally:

        sys.setrecursionlimit(old_limit)

    if limit_reached:

        return (
            pd.DataFrame(steps),
            False,
            "Parsing stopped: step safety limit reached.",
            None
        )

    if accepted_tree is not None:

        if add_step(
            "Parser",
            len(tokens),
            "ACCEPT: Entire input consumed",
            0
        ):
            emit({"kind": "accept", "pos": len(tokens)})

        return (
            pd.DataFrame(steps),
            True,
            "String accepted.",
            accepted_tree
        )

    if depth_limit_hit:

        return (
            pd.DataFrame(steps),
            False,
            "Parsing stopped: maximum recursion depth reached. "
            "The input may be valid but too deeply nested.",
            None
        )

    if add_step(
        "Parser",
        0,
        "REJECT: All production alternatives failed",
        0
    ):
        emit({"kind": "reject", "pos": 0})

    return pd.DataFrame(steps), False, "String rejected.", None
