# FIRST, FOLLOW, and LL(1) table calculations.
# This module contains computation only; it has no GUI or display dependencies.


def first_of_sequence(sequence, first_sets, non_terminals):
    """Return FIRST(sequence) using the supplied FIRST sets."""
    result = set()
    if not sequence:
        return {"ε"}
    nullable = True
    for symbol in sequence:
        if symbol == "ε":
            result.add("ε")
            break
        if symbol not in non_terminals:
            result.add(symbol)
            nullable = False
            break
        result.update(first_sets.get(symbol, set()) - {"ε"})
        if "ε" not in first_sets.get(symbol, set()):
            nullable = False
            break
    if nullable:
        result.add("ε")
    return result


def calculate_first(grammar):
    FIRST = {
        nt: set() for nt in grammar.non_terminals
    }

    changed = True
    while changed:
        changed = False
        for nt, alternatives in grammar.productions.items():
            for alternative in alternatives:
                before = len(FIRST[nt])
                FIRST[nt].update(
                    first_of_sequence(alternative, FIRST, grammar.non_terminals)
                )
                if len(FIRST[nt]) > before:
                    changed = True

    return FIRST


def calculate_follow(grammar, FIRST):
    FOLLOW = {
        nt: set() for nt in grammar.non_terminals
    }

    # End marker for the start symbol
    FOLLOW[grammar.start_symbol].add("$")

    changed = True
    while changed:
        changed = False
        for lhs, alternatives in grammar.productions.items():
            for alternative in alternatives:
                for i, symbol in enumerate(alternative):
                    if symbol not in grammar.non_terminals:
                        continue

                    # Symbols appearing after the current non-terminal
                    beta = alternative[i + 1:]
                    first_beta = set()

                    if not beta:
                        first_beta.add("ε")
                    else:
                        nullable = True
                        for next_symbol in beta:
                            if next_symbol == "ε":
                                first_beta.add("ε")
                                break
                            if next_symbol not in grammar.non_terminals:
                                first_beta.add(next_symbol)
                                nullable = False
                                break
                            first_beta.update(FIRST[next_symbol] - {"ε"})
                            if "ε" not in FIRST[next_symbol]:
                                nullable = False
                                break
                        if nullable:
                            first_beta.add("ε")

                    before = len(FOLLOW[symbol])
                    FOLLOW[symbol].update(first_beta - {"ε"})
                    if "ε" in first_beta:
                        FOLLOW[symbol].update(FOLLOW[lhs])
                    if len(FOLLOW[symbol]) > before:
                        changed = True

    return FOLLOW


def construct_ll1_table(grammar, FIRST, FOLLOW):
    """Build the LL(1) table and retain every conflicting production."""
    table = {nt: {} for nt in grammar.non_terminals}
    conflicts = []
    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            first_rhs = first_of_sequence(rhs, FIRST, grammar.non_terminals)
            lookaheads = set(first_rhs - {"ε"})
            if "ε" in first_rhs:
                lookaheads.update(FOLLOW.get(lhs, set()))
            production_text = f"{lhs} -> {' '.join(rhs)}"
            for terminal in lookaheads:
                existing = table[lhs].get(terminal)
                if existing is None:
                    table[lhs][terminal] = production_text
                elif existing != production_text:
                    conflicts.append({
                        "non_terminal": lhs,
                        "terminal": terminal,
                        "existing": existing,
                        "new": production_text
                    })
    return table, conflicts, len(conflicts) == 0
