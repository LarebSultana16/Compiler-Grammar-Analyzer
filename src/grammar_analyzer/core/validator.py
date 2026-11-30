"""Grammar validation and cleaning, independent of the GUI."""

from .grammar import Grammar


def validate_grammar(grammar, return_cleaned=False):

    errors = list(grammar.errors)
    warnings = []

    if grammar.start_symbol is None:
        return {
            "valid": False,
            "errors": errors,
            "warnings": warnings
        }

    # Check whether all non-terminals have productions
    for nt in grammar.non_terminals:

        if nt not in grammar.productions or not grammar.productions[nt]:
            errors.append(
                f"Non-terminal {nt} has no production."
            )

    # Find reachable non-terminals
    reachable = {grammar.start_symbol}
    changed = True

    while changed:

        changed = False

        for nt in list(reachable):

            for alternative in grammar.productions.get(nt, []):

                for symbol in alternative:

                    if symbol in grammar.non_terminals:
                        if symbol not in reachable:
                            reachable.add(symbol)
                            changed = True

    unreachable = grammar.non_terminals - reachable

    for nt in sorted(unreachable):
        warnings.append(
            f"{nt} is unreachable from the start symbol."
        )

    # Find productive non-terminals
    productive = set()
    changed = True

    while changed:

        changed = False

        for nt, alternatives in grammar.productions.items():

            if nt in productive:
                continue

            for alternative in alternatives:

                if all(
                    symbol == "ε"
                    or symbol not in grammar.non_terminals
                    or symbol in productive
                    for symbol in alternative
                ):

                    productive.add(nt)
                    changed = True
                    break

    non_productive = grammar.non_terminals - productive

    for nt in sorted(non_productive):
        warnings.append(
            f"{nt} cannot derive a terminal string."
        )

    # The grammar generates an empty language if its start symbol
    # cannot derive any terminal string. Treat this as a hard error.
    if grammar.start_symbol not in productive:
        errors.append(
            f"Start symbol {grammar.start_symbol} cannot derive any terminal string (empty language)."
        )

    # An invalid grammar must not have parser execution
    is_valid = len(errors) == 0

    result = {
        "valid": is_valid,
        "errors": errors,
        "warnings": warnings,
        "reachable": sorted(reachable),
        "productive": sorted(productive)
    }

    if return_cleaned:
        # Keep only symbols that are both reachable and productive.
        keep = reachable & productive
        clean_lines = []
        for lhs, alternatives in grammar.productions.items():
            if lhs not in keep:
                continue
            kept_alternatives = [
                rhs for rhs in alternatives
                if all(
                    sym == "ε" or sym not in grammar.non_terminals
                    or sym in keep
                    for sym in rhs
                )
            ]
            if kept_alternatives:
                rendered = [
                    " ".join(r"\|" if token == "|" else token for token in rhs)
                    for rhs in kept_alternatives
                ]
                clean_lines.append(f"{lhs} -> {' | '.join(rendered)}")
        cleaned = Grammar("\n".join(clean_lines))
        result["cleaned_grammar"] = cleaned
        result["removed_non_terminals"] = sorted(
            grammar.non_terminals - keep
        )
    return result