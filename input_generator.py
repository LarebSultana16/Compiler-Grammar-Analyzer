
"""Random input string generator for Compiler Grammar Analyzer."""

import random


def generate_random_string(grammar, max_expansions=100):
    """Generate a random terminal string from a grammar.

    Args:
        grammar: A Grammar object.
        max_expansions: Maximum number of non-terminal expansions.

    Returns:
        A space-separated string of generated terminals.

    Raises:
        ValueError: If the grammar has no usable productions.
        RuntimeError: If generation does not finish within the limit.
    """

    if grammar is None or not grammar.start_symbol:
        raise ValueError("A valid grammar is required.")

    if grammar.errors:
        raise ValueError("Cannot generate input from a grammar with errors.")

    if not grammar.productions.get(grammar.start_symbol):
        raise ValueError("The start symbol has no productions.")

    symbols = [grammar.start_symbol]
    expansions = 0

    while any(symbol in grammar.non_terminals for symbol in symbols):

        if expansions >= max_expansions:
            raise RuntimeError(
                "Input generation reached its expansion limit. "
                "The grammar may contain recursion."
            )

        index = next(
            i for i, symbol in enumerate(symbols)
            if symbol in grammar.non_terminals
        )

        non_terminal = symbols[index]
        alternatives = grammar.productions.get(non_terminal, [])

        if not alternatives:
            raise ValueError(
                f"Non-terminal {non_terminal} has no production."
            )

        selected = random.choice(alternatives)

        if selected == ["ε"]:
            selected = []

        symbols[index:index + 1] = selected
        expansions += 1

    return " ".join(symbols)
