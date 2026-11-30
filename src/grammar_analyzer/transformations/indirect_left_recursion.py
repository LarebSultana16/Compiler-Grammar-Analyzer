"""Left-recursion elimination that also handles INDIRECT left recursion.

Used only when indirect left recursion is detected; grammars with direct
left recursion alone keep going through remove_direct_left_recursion.

Standard algorithm: order the non-terminals A1..An. For each Ai, replace a
leading Aj (j < i) by Aj's current alternatives, then remove the direct
left recursion that this exposes. It needs a grammar without ε-productions
and without cycles (A =>+ A); otherwise it refuses and says why.

No GUI dependency. The grammar passed in is never modified.
"""

from grammar_analyzer.core.grammar import Grammar


def _text(rhs):
    return " ".join(rhs) if rhs else "ε"


def _alts(alternatives):
    return " | ".join(_text(r) for r in alternatives)


def _fail(message):
    return {"success": False, "grammar": None, "events": [],
            "direct_steps": [], "messages": [], "error": message}


def _has_unit_cycle(prods, nts):
    edges = {nt: {r[0] for r in alts if len(r) == 1 and r[0] in nts}
             for nt, alts in prods.items()}

    def reaches(start, target, seen):
        for nxt in edges[start]:
            if nxt == target:
                return True
            if nxt not in seen:
                seen.add(nxt)
                if reaches(nxt, target, seen):
                    return True
        return False

    return any(reaches(nt, nt, set()) for nt in prods)


def eliminate_left_recursion(grammar):
    """Return the left-recursion-free grammar and every step taken.

    events        substitution and direct-removal steps in the order done
    direct_steps  the direct-removal steps in the same format as
                  remove_direct_left_recursion records them
    """

    nts = set(grammar.non_terminals)
    prods = {nt: [list(r) for r in alts]
             for nt, alts in grammar.productions.items()}
    order = list(prods)

    if any("ε" in r or not r for alts in prods.values() for r in alts):
        return _fail("The grammar has an ε-production. Indirect "
                     "left-recursion elimination needs a grammar without "
                     "ε-productions, so it was not applied.")

    if _has_unit_cycle(prods, nts):
        return _fail("The grammar has a cycle (a non-terminal can derive "
                     "itself), so left recursion cannot be eliminated "
                     "automatically.")

    existing = nts | set(grammar.terminals)
    out_order = []
    events, direct_steps = [], []

    for i, a in enumerate(order):

        for aj in order[:i]:
            before = [list(r) for r in prods[a]]
            new, used = [], []
            for rhs in prods[a]:
                if rhs[0] == aj:
                    used.append(rhs)
                    for delta in prods[aj]:
                        new.append(delta + rhs[1:])
                else:
                    new.append(rhs)
            if not used:
                continue

            unique = []
            for r in new:
                if r not in unique:
                    unique.append(r)
            prods[a] = unique
            events.append({
                "type": "substitute",
                "non_terminal": a,
                "via": aj,
                "before": _alts(before),
                "replaced": [_text(r) for r in used],
                "via_alternatives": _alts(prods[aj]),
                "after": _alts(unique),
            })

        recursive = [r[1:] for r in prods[a] if r[0] == a]
        non_recursive = [r for r in prods[a] if r[0] != a]
        out_order.append(a)

        if not recursive:
            continue

        if any(not alpha for alpha in recursive):
            return _fail(f"{a} derives itself ({a} -> {a}); left "
                         "recursion cannot be eliminated automatically.")
        if not non_recursive:
            return _fail(f"{a} has no non-recursive alternative, so "
                         "standard left-recursion elimination cannot be "
                         "applied.")

        new_nt = a + "'"
        while new_nt in existing:
            new_nt += "'"
        existing.add(new_nt)

        main = [beta + [new_nt] for beta in non_recursive]
        helper = [alpha + [new_nt] for alpha in recursive] + [["ε"]]

        step = {
            "non_terminal": a,
            "new_non_terminal": new_nt,
            "original": [_text(r) for r in prods[a]],
            "recursive": [" ".join([a] + r) for r in recursive],
            "alphas": [" ".join(r) for r in recursive],
            "betas": [" ".join(r) for r in non_recursive],
            "new_main": [" ".join(r) for r in main],
            "new_helper": [" ".join(r) for r in helper],
        }
        direct_steps.append(step)
        events.append(dict(step, type="direct"))

        prods[a] = main
        prods[new_nt] = helper
        out_order.append(new_nt)

    text = "\n".join(
        f"{nt} -> " + " | ".join(" ".join(r) for r in prods[nt])
        for nt in out_order
    )
    result_grammar = Grammar(text)

    if result_grammar.errors:
        return _fail("The rewritten grammar was invalid: "
                     + "; ".join(result_grammar.errors))

    # Local import: core.transformation_views needs nothing from here.
    from grammar_analyzer.core.transformation_views import (
        detect_left_recursion)

    if detect_left_recursion(result_grammar):
        return _fail("Left recursion was still present after the "
                     "elimination, so the rewritten grammar was not used.")

    return {
        "success": True,
        "grammar": result_grammar,
        "events": events,
        "direct_steps": direct_steps,
        "messages": [
            "Indirect left recursion detected; eliminated by "
            "substitution followed by direct left-recursion removal."
        ] + [f"Substituted {e['via']} into {e['non_terminal']}."
             for e in events if e["type"] == "substitute"]
          + [f"Transformed {s['non_terminal']} using new non-terminal "
             f"{s['new_non_terminal']}." for s in direct_steps],
        "error": None,
    }
