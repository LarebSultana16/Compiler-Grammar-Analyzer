"""Direct left-recursion removal transformation.

This module contains grammar transformation logic only; it has no GUI dependency.
"""

from grammar_analyzer.core.grammar import Grammar


#  CELL 10: AUTOMATIC DIRECT LEFT RECURSION REMOVAL

def remove_direct_left_recursion(grammar):

    new_productions = {}
    messages = []
    transformed = False
    steps = []

    existing_symbols = (
        set(grammar.non_terminals) | set(grammar.terminals)
    )

    for nt, alternatives in grammar.productions.items():

        recursive = []
        non_recursive = []

        # Separate recursive and non-recursive productions
        for alternative in alternatives:

            if alternative[0] == nt:

                alpha = alternative[1:]

                if not alpha:
                    return {
                        "success": False,
                        "grammar": None,
                        "changed": False,
                        "messages": messages,
                        "error": (
                            f"Cannot automatically transform "
                            f"{nt} -> {nt}. It has no symbol after "
                            "the recursive non-terminal."
                        )
                    }

                recursive.append(alpha)

            else:
                non_recursive.append(alternative)

        # No direct left recursion in this non-terminal
        if not recursive:

            new_productions[nt] = alternatives
            continue

        # Standard transformation requires at least one
        # non-recursive alternative.
        if not non_recursive:

            return {
                "success": False,
                "grammar": None,
                "changed": False,
                "messages": messages,
                "error": (
                    f"Cannot apply standard left recursion "
                    f"removal to {nt}: no non-recursive "
                    "alternative exists."
                )
            }

        # Generate a unique new non-terminal
        new_nt = nt + "'"

        while new_nt in existing_symbols:
            new_nt += "'"

        existing_symbols.add(new_nt)

        # A -> beta A'
        new_main_alternatives = []

        for beta in non_recursive:

            if beta == ["ε"]:
                new_main_alternatives.append([new_nt])
            else:
                new_main_alternatives.append(
                    beta + [new_nt]
                )

        # A' -> alpha A' | ε
        new_helper_alternatives = []

        for alpha in recursive:

            new_helper_alternatives.append(
                alpha + [new_nt]
            )

        new_helper_alternatives.append(["ε"])

        steps.append({
            "non_terminal": nt,
            "new_non_terminal": new_nt,
            "original": [" ".join(a) for a in alternatives],
            "recursive": [" ".join([nt] + a) for a in recursive],
            "alphas": [" ".join(a) for a in recursive],
            "betas": [" ".join(b) for b in non_recursive],
            "new_main": [" ".join(a) for a in new_main_alternatives],
            "new_helper": [" ".join(a) for a in new_helper_alternatives],
        })

        new_productions[nt] = new_main_alternatives
        new_productions[new_nt] = new_helper_alternatives

        transformed = True

        messages.append(
            f"Direct left recursion detected in {nt}."
        )

        messages.append(
            f"Transformed {nt} using new non-terminal {new_nt}."
        )

    # Convert transformed productions back into grammar text
    grammar_lines = []

    for nt, alternatives in new_productions.items():

        right_sides = [
            " ".join(alternative)
            for alternative in alternatives
        ]

        grammar_lines.append(
            f"{nt} -> {' | '.join(right_sides)}"
        )

    transformed_text = "\n".join(grammar_lines)

    # Create a new Grammar object
    transformed_grammar = Grammar(transformed_text)

    return {
        "success": True,
        "grammar": transformed_grammar,
        "changed": transformed,
        "messages": messages,
        "steps": steps,
        "error": None
    }


