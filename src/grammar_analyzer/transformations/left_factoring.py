"""Left-factoring transformation for context-free grammars.

This module contains transformation logic only. It has no GUI dependency.
"""

from grammar_analyzer.core.grammar import Grammar


def left_factor_grammar(grammar):
    """Apply left factoring repeatedly until no common prefixes remain.

    Args:
        grammar: A Grammar instance from grammar_analyzer.core.grammar.

    Returns:
        A dictionary containing success, grammar, changed, messages, steps,
        and error. The input Grammar object is never modified.
    """

    if grammar.errors:
        return {
            "success": False,
            "grammar": None,
            "changed": False,
            "messages": [],
            "steps": [],
            "error": "Cannot apply left factoring to an invalid grammar: "
                     + "; ".join(grammar.errors),
        }

    # Copy productions so that the original Grammar remains unchanged.
    productions = {
        nt: [list(rhs) for rhs in alternatives]
        for nt, alternatives in grammar.productions.items()
    }

    # Remove exact duplicate alternatives while preserving their order.
    for nt, alternatives in productions.items():
        unique = []
        seen = set()
        for rhs in alternatives:
            key = tuple(rhs)
            if key not in seen:
                seen.add(key)
                unique.append(rhs)
        productions[nt] = unique

    existing_symbols = set(grammar.non_terminals)
    existing_symbols.update(grammar.terminals)

    def fresh_non_terminal(base):
        candidate = base + "_FACTORED"
        number = 1
        while candidate in existing_symbols:
            candidate = f"{base}_FACTORED_{number}"
            number += 1
        existing_symbols.add(candidate)
        return candidate

    def effective_rhs(rhs):
        # Represent epsilon as an empty sequence for prefix comparisons.
        return [] if rhs == ["ε"] else list(rhs)

    steps = []
    messages = []
    changed = False

    # Every successful factoring reduces the number of alternatives at the
    # current non-terminal and moves their suffixes to a fresh non-terminal.
    # Newly created non-terminals are also examined in later iterations.
    pending = list(productions.keys())
    processed = set()

    while pending:
        nt = pending.pop(0)
        if nt in processed:
            continue
        processed.add(nt)

        alternatives = productions.get(nt, [])
        while len(alternatives) >= 2:
            candidates = []

            # Find the longest prefix shared by at least two alternatives.
            for i in range(len(alternatives)):
                left = effective_rhs(alternatives[i])
                if not left:
                    continue
                for j in range(i + 1, len(alternatives)):
                    right = effective_rhs(alternatives[j])
                    limit = min(len(left), len(right))
                    common_length = 0
                    while (common_length < limit
                           and left[common_length] == right[common_length]):
                        common_length += 1
                    if common_length:
                        prefix = left[:common_length]
                        candidates.append((common_length, i, j, prefix))

            if not candidates:
                break

            # Prefer the longest prefix; ties are resolved by source order.
            candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
            prefix_length, first_index, second_index, prefix = candidates[0]

            # Include every alternative that starts with this chosen prefix.
            matching_indices = []
            for index, rhs in enumerate(alternatives):
                tokens = effective_rhs(rhs)
                if len(tokens) >= prefix_length and tokens[:prefix_length] == prefix:
                    matching_indices.append(index)

            if len(matching_indices) < 2:
                break

            helper = fresh_non_terminal(nt)
            matching_set = set(matching_indices)
            suffixes = []
            original_matching = []

            for index in matching_indices:
                original_rhs = alternatives[index]
                tokens = effective_rhs(original_rhs)
                suffix = tokens[prefix_length:]
                suffixes.append(suffix if suffix else ["ε"])
                original_matching.append(" ".join(original_rhs) if original_rhs else "ε")

            # Preserve the position of the first matching alternative.
            new_alternatives = []
            inserted = False
            for index, rhs in enumerate(alternatives):
                if index == matching_indices[0] and not inserted:
                    new_alternatives.append(prefix + [helper])
                    inserted = True
                if index not in matching_set:
                    new_alternatives.append(rhs)

            # Remove duplicate suffixes to avoid redundant productions.
            unique_suffixes = []
            suffix_seen = set()
            for suffix in suffixes:
                key = tuple(suffix)
                if key not in suffix_seen:
                    suffix_seen.add(key)
                    unique_suffixes.append(suffix)

            productions[nt] = new_alternatives
            productions[helper] = unique_suffixes
            alternatives = new_alternatives
            pending.append(helper)

            step = {
                "non_terminal": nt,
                "new_non_terminal": helper,
                "common_prefix": " ".join(prefix),
                "original": original_matching,
                "factored_main": [" ".join(rhs) for rhs in new_alternatives],
                "factored_helper": [" ".join(rhs) for rhs in unique_suffixes],
            }
            steps.append(step)
            changed = True
            messages.append(
                f"Common prefix detected in {nt}: {' '.join(prefix)}."
            )
            messages.append(
                f"Factored {nt} using new non-terminal {helper}."
            )

    # Rebuild the grammar text in production order.
    grammar_lines = []
    for nt, alternatives in productions.items():
        rhs_text = [" ".join(rhs) if rhs else "ε" for rhs in alternatives]
        grammar_lines.append(f"{nt} -> {' | '.join(rhs_text)}")

    transformed_grammar = Grammar("\n".join(grammar_lines))

    if transformed_grammar.errors:
        return {
            "success": False,
            "grammar": None,
            "changed": changed,
            "messages": messages,
            "steps": steps,
            "error": "The transformed grammar is invalid: "
                     + "; ".join(transformed_grammar.errors),
        }

    if not changed:
        messages.append("No common prefixes found. Grammar was not changed.")
    else:
        messages.append("Left factoring completed successfully.")

    return {
        "success": True,
        "grammar": transformed_grammar,
        "changed": changed,
        "messages": messages,
        "steps": steps,
        "error": None,
    }
