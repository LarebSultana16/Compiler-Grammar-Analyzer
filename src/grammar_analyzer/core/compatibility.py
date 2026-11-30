"""Per-algorithm compatibility report (no GUI dependency).

Every entry is built from results the analyzer has already computed with
the existing algorithm code. Nothing here changes a parser's decisions.

Statuses
    Compatible      the grammar satisfies the algorithm's requirements
    Not compatible  the grammar fails them (reason + conflicts are given)
    Error           the analysis or table construction itself failed
"""

COMPATIBLE = "Compatible"
NOT_COMPATIBLE = "Not compatible"
ERROR = "Error"

LL1 = "LL(1)"
RD = "Recursive Descent"
LR0 = "LR(0)"
SLR1 = "SLR(1)"
OP = "Operator Precedence"

ORDER = [LL1, RD, LR0, SLR1, OP]


def _entry(algorithm, status, reason, issues=None, note=""):
    return {
        "algorithm": algorithm,
        "status": status,
        "reason": reason,
        "issues": list(issues or []),
        "note": note,
    }


def _error(algorithm, why):
    return _entry(
        algorithm, ERROR,
        f"The analysis could not be completed: {why}",
    )


def _production_text(tables, index):
    try:
        lhs, rhs = tables["productions"][index]
        return f"{lhs} -> {' '.join(rhs)}"
    except Exception:
        return f"production {index}"


def _action_text(tables, action):
    try:
        kind, value = action[0], (action[1] if len(action) > 1 else None)
    except Exception:
        return str(action)
    if kind == "shift":
        return f"shift to state {value}"
    if kind == "reduce":
        return f"reduce by {_production_text(tables, value)}"
    return str(kind)


def _lr_conflicts(tables):
    issues = []
    for c in tables.get("conflicts", []):
        kinds = {c["existing"][0], c["new"][0]}
        label = (
            "shift/reduce" if kinds == {"shift", "reduce"}
            else "reduce/reduce" if kinds == {"reduce"}
            else "conflict"
        )
        issues.append(
            f"{label} conflict in state {c['state']} on '{c['symbol']}': "
            f"{_action_text(tables, c['existing'])} or "
            f"{_action_text(tables, c['new'])}"
        )
    return issues


def _ll1(result):
    if result.get("table") is None or "is_ll1" not in result:
        return _error(LL1, "no LL(1) table was built.")

    changed = bool(result.get("left_recursion_steps")
                   or result.get("left_factoring_steps"))
    note = (
        "Checked on the top-down grammar, i.e. after left-recursion "
        "removal and left factoring. The grammar as typed is not itself "
        "tested."
        if changed else
        "Checked on the grammar as typed (no transformation was needed)."
    )

    if result["is_ll1"]:
        return _entry(
            LL1, COMPATIBLE,
            "Every cell of the predictive table holds at most one "
            "production, so one lookahead token always decides the "
            "production to use.",
            note=note,
        )

    issues = [
        f"M[{c['non_terminal']}, {c['terminal']}] holds two productions: "
        f"{c['existing']}  and  {c['new']}"
        for c in result.get("conflicts", [])
    ]
    return _entry(
        LL1, NOT_COMPATIBLE,
        f"{len(issues)} table cell(s) would need two productions for the "
        "same lookahead (FIRST/FIRST or FIRST/FOLLOW overlap, often a "
        "sign of ambiguity), so a single token cannot pick the "
        "production.",
        issues, note,
    )


def _rd(result):
    if result.get("grammar") is None:
        return _error(RD, "no top-down grammar is available.")

    issues = []

    remaining = result.get("remaining_left_recursion") or []
    if remaining:
        from grammar_analyzer.core.transformation_views import (
            remaining_left_recursion_text)
        text = remaining_left_recursion_text(
            remaining, result.get("indirect_left_recursion_error", ""))
        return _entry(
            RD, NOT_COMPATIBLE,
            "Left recursion could not be removed, so the parser would call "
            "itself forever on it or reject strings the grammar generates. "
            + text,
            [f"{d['non_terminal']} ({d['kind']}): {d['production']}"
             for d in remaining],
        )

    for step in result.get("left_recursion_steps", []):
        issues.append(
            f"Left recursion in {step['non_terminal']}: plain recursive "
            f"descent would loop forever, so the parser runs on the "
            f"rewritten rules (new non-terminal {step['new_non_terminal']})."
        )

    for step in result.get("left_factoring_steps", []):
        issues.append(
            f"Common prefix in {step['non_terminal']}: factored with "
            f"{step['new_non_terminal']}."
        )

    deterministic = bool(result.get("is_ll1"))

    if deterministic:
        decision = (
            "Predictive/deterministic: yes. The transformed grammar is "
            "LL(1), so no alternative ever has to be undone."
        )
    else:
        n = len(result.get("conflicts", []))
        decision = (
            f"Predictive/deterministic: no. {n} LL(1) conflict(s) mean "
            "the parser must try alternatives and backtrack."
        )
        issues.append(
            "Not predictive: backtracking is required where "
            "alternatives overlap."
        )

    return _entry(
        RD, COMPATIBLE,
        "Backtracking recursive descent can attempt any grammar once "
        "left recursion is removed, so LL(1) restrictions do not apply. "
        + decision,
        issues,
    )


def _lr(result, algorithm, tables_key, flag_key):
    tables = result.get(tables_key)

    if not tables or flag_key not in tables:
        return _error(algorithm, "no ACTION/GOTO table was built.")

    note = "Checked on the original grammar (augmented with S')."

    if tables[flag_key]:
        why = (
            "No state needs a choice between actions without lookahead: "
            "every state either shifts or has a single reduction."
            if algorithm == LR0 else
            "Reductions are only placed on FOLLOW(A) of the left side, "
            "and no ACTION cell receives two different actions."
        )
        return _entry(algorithm, COMPATIBLE, why, note=note)

    issues = _lr_conflicts(tables)
    why = (
        "Some states hold a complete item together with another item, "
        "and LR(0) has no lookahead to choose between them."
        if algorithm == LR0 else
        "Even with FOLLOW sets used as lookahead, some ACTION cells "
        "still receive two actions. The grammar is not SLR(1)."
    )
    return _entry(
        algorithm, NOT_COMPATIBLE,
        f"{len(issues)} conflict(s) found. {why}", issues, note,
    )


def _op(result):
    prep = result.get("operator_precedence_preparation")

    if prep is None:
        return _error(OP, "the operator grammar check did not run.")

    note = "Checked on the original grammar."

    if not prep.get("valid", False):
        errors = list(prep.get("errors") or ["Unknown reason."])
        handle_messages = [c["message"]
                           for c in prep.get("handle_conflicts") or []]

        # Only the handle problem: the grammar has the operator-grammar
        # shape, but the parser could not tell two productions apart.
        if handle_messages and all(e in handle_messages for e in errors):
            return _entry(
                OP, NOT_COMPATIBLE,
                "The parser cannot tell which production to reduce by: "
                + handle_messages[0] + " Operator Precedence needs every "
                "right-hand side to identify exactly one production.",
                errors, note,
            )

        return _entry(
            OP, NOT_COMPATIBLE,
            "The grammar is not an operator grammar, so precedence "
            "relations cannot be defined: " + errors[0],
            errors, note,
        )

    precedence = result.get("precedence_result")

    if precedence is None:
        return _error(OP, "precedence relations were not computed.")

    if not precedence.get("valid", False):
        issues = [
            f"Terminals '{c['pair'][0]}' and '{c['pair'][1]}' have more "
            f"than one relation: {', '.join(c['relations'])}"
            for c in precedence.get("conflicts", [])
        ]
        return _entry(
            OP, NOT_COMPATIBLE,
            f"{len(issues)} terminal pair(s) have more than one "
            "precedence relation, so the parser cannot decide between "
            "shifting and reducing. Ambiguous operator grammars fail "
            "here unless precedence and associativity are declared, "
            "which this tool does not support.",
            issues, note,
        )

    table_result = result.get("operator_precedence_table") or {}

    if not table_result.get("valid", False):
        return _error(OP, str(table_result.get("error") or
                              "table construction failed."))

    return _entry(
        OP, COMPATIBLE,
        "It is an operator grammar (no ε-productions, no two adjacent "
        "non-terminals) and every pair of terminals has at most one "
        "precedence relation.",
        note=note,
    )


def build_compatibility_report(result):
    """Return one entry per algorithm, in a fixed order."""

    builders = [
        (LL1, lambda: _ll1(result)),
        (RD, lambda: _rd(result)),
        (LR0, lambda: _lr(result, LR0, "lr0_tables", "is_lr0")),
        (SLR1, lambda: _lr(result, SLR1, "slr1_tables", "is_slr1")),
        (OP, lambda: _op(result)),
    ]

    report = []

    for name, build in builders:
        try:
            report.append(build())
        except Exception as error:  # never hide a failure as a result
            report.append(_error(name, f"{type(error).__name__}: {error}"))

    return report


# ----------------------------------------------------------------------
# Strict status summary (shown on the Grammar Analysis page)
#
# Each verdict is about the grammar AS TYPED. A transformation that could
# make the grammar compatible never changes the verdict here.
# ----------------------------------------------------------------------

LABELS = {COMPATIBLE: "Compatible", NOT_COMPATIBLE: "Not Compatible",
          ERROR: "Error"}


def _strict_ll1(grammar):
    from grammar_analyzer.core.first_follow import (
        calculate_first, calculate_follow, construct_ll1_table)
    from grammar_analyzer.core.transformation_views import (
        detect_left_recursion)

    if detect_left_recursion(grammar):
        return NOT_COMPATIBLE          # an LL(1) grammar is never left-recursive
    first = calculate_first(grammar)
    follow = calculate_follow(grammar, first)
    _, _, ok = construct_ll1_table(grammar, first, follow)
    return COMPATIBLE if ok else NOT_COMPATIBLE


def _strict_rd(grammar):
    from grammar_analyzer.core.transformation_views import (
        detect_left_recursion)

    # Backtracking recursive descent tries alternatives in order, so
    # common prefixes and overlapping alternatives are fine. Left
    # recursion (direct, hidden or indirect) makes it call itself forever.
    return NOT_COMPATIBLE if detect_left_recursion(grammar) else COMPATIBLE


def _strict_op(grammar):
    from grammar_analyzer.algorithms.operator_precedence import (
        calculate_firstvt_lastvt, build_operator_precedence_relations,
        find_ambiguous_handles)

    nts = set(grammar.non_terminals)
    for alternatives in grammar.productions.values():
        for rhs in alternatives:
            if "ε" in rhs or not rhs:
                return NOT_COMPATIBLE
            if any(rhs[i] in nts and rhs[i + 1] in nts
                   for i in range(len(rhs) - 1)):
                return NOT_COMPATIBLE

    if find_ambiguous_handles(grammar):
        return NOT_COMPATIBLE          # the parser could not pick a production

    vt = calculate_firstvt_lastvt(grammar)
    relations = build_operator_precedence_relations(grammar, vt)
    return COMPATIBLE if relations["valid"] else NOT_COMPATIBLE


def build_status_summary(result):
    """One {algorithm, status, label} per algorithm, fixed order.

    LR(0) and SLR(1) reuse the verdict already computed on the original
    grammar. LL(1), Recursive Descent and Operator Precedence are judged
    here on the original grammar, not on a transformed one.
    """

    grammar = result.get("original_grammar")
    entries = {e["algorithm"]: e for e in result.get("compatibility", [])}

    def from_entry(name):
        entry = entries.get(name)
        return entry["status"] if entry else ERROR

    builders = [
        (LL1, lambda: _strict_ll1(grammar)),
        (RD, lambda: _strict_rd(grammar)),
        (LR0, lambda: from_entry(LR0)),
        (SLR1, lambda: from_entry(SLR1)),
        (OP, lambda: _strict_op(grammar)),
    ]

    summary = []
    for name, build in builders:
        try:
            if grammar is None or not result.get("valid"):
                status = ERROR
            else:
                status = build()
        except Exception:
            status = ERROR
        summary.append({"algorithm": name, "status": status,
                        "label": LABELS[status]})
    return summary
