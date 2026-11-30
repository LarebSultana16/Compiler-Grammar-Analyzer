"""Table-driven LL(1) parser extracted from the original project notebook."""

import pandas as pd

from grammar_analyzer.core.grammar import tokenize_input_string


def parse_ll1(grammar, parsing_table, input_string):

    tokens = tokenize_input_string(input_string, grammar.terminals)

    # Add end marker if needed
    if not tokens or tokens[-1] != "$":
        tokens.append("$")

    # Create root node
    parse_tree = {
        "symbol": grammar.start_symbol,
        "children": []
    }

    # Each stack entry contains (symbol, tree_node)
    stack = [
        ("$", None),
        (grammar.start_symbol, parse_tree)
    ]

    pointer = 0

    steps = []
    step_number = 1

    while stack:

        if pointer >= len(tokens):

            steps.append({
                "Step": step_number,
                "Stack": " ".join(
                    symbol for symbol, node in stack
                ),
                "Input": "",
                "Action": "ERROR: Unexpected end of input"
            })

            break

        stack_content = " ".join(
            symbol for symbol, node in stack
        )

        remaining_input = " ".join(tokens[pointer:])

        top, current_node = stack[-1]
        current_input = tokens[pointer]

        # ----------------------------------------------------
        # ACCEPT
        # ----------------------------------------------------

        if top == "$" and current_input == "$":

            steps.append({
                "Step": step_number,
                "Stack": stack_content,
                "Input": remaining_input,
                "Action": "ACCEPT"
            })

            break

        # ----------------------------------------------------
        # TERMINAL MATCHING
        # ----------------------------------------------------

        elif top not in grammar.non_terminals:

            if top == current_input:

                stack.pop()
                pointer += 1

                action = f"Match {top}"

            else:

                action = (
                    f"ERROR: Expected {top}, "
                    f"found {current_input}"
                )

                steps.append({
                    "Step": step_number,
                    "Stack": stack_content,
                    "Input": remaining_input,
                    "Action": action
                })

                break

        # ----------------------------------------------------
        # NON-TERMINAL EXPANSION
        # ----------------------------------------------------

        else:

            production = parsing_table.get(
                top, {}
            ).get(current_input)

            if production is None:

                action = (
                    f"ERROR: No rule for "
                    f"M[{top}, {current_input}]"
                )

                steps.append({
                    "Step": step_number,
                    "Stack": stack_content,
                    "Input": remaining_input,
                    "Action": action
                })

                break

            stack.pop()

            lhs, rhs = production.split("->", 1)

            rhs_symbols = rhs.strip().split()

            # Handle epsilon production
            if rhs_symbols == ["ε"] or not rhs_symbols:

                current_node["children"].append({
                    "symbol": "ε",
                    "children": []
                })

            else:

                # Create child nodes in production order
                children = []

                for symbol in rhs_symbols:

                    child_node = {
                        "symbol": symbol,
                        "children": []
                    }

                    children.append(child_node)

                current_node["children"] = children

                # Push children in reverse order
                for symbol, child_node in reversed(
                    list(zip(rhs_symbols, children))
                ):

                    stack.append((symbol, child_node))

            action = f"Apply {production}"

        steps.append({
            "Step": step_number,
            "Stack": stack_content,
            "Input": remaining_input,
            "Action": action
        })

        step_number += 1

    accepted = (
        bool(steps)
        and steps[-1]["Action"] == "ACCEPT"
    )

    return (
        pd.DataFrame(steps),
        accepted,
        parse_tree if accepted else None
    )
