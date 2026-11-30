"""Original grammar versus transformed grammar, for all five algorithms.

Stage 6 (no GUI code). Every verdict comes from the existing algorithm code
run on a stated grammar. Nothing here replaces the grammar an algorithm
uses on the Input Parsing page: this is an analysis comparison only.

Which grammar each column means
    Original      the grammar as typed
    Transformed   LL(1), Recursive Descent, LR(0), SLR(1):
                      the top-down grammar (left recursion removed, then
                      left factored) the analyzer already builds
                  Operator Precedence:
                      the original grammar after (a) adjacent non-terminals
                      are substituted and (b) the universal precedence rules
                      decide any remaining conflict. The top-down grammar is
                      not used here because it contains ε-productions, which
                      an operator grammar cannot have.
"""

from grammar_analyzer.core import compatibility as C
from grammar_analyzer.core.first_follow import (
    calculate_first,
    calculate_follow,
    construct_ll1_table,
)
from grammar_analyzer.core.transformation_views import detect_left_recursion
from grammar_analyzer.core.operator_rules import (
    operator_precedence_pipeline,
    adjacent_pairs,
)
from grammar_analyzer.algorithms.lr import (
    augment_grammar,
    generate_lr0_states,
    construct_lr0_parsing_tables,
    construct_slr1_parsing_tables,
)

_RANK = {C.NOT_COMPATIBLE: 0, C.COMPATIBLE: 1}


def _lines(grammar):
    if grammar is None:
        return []
    return [f"{lhs} -> " + " | ".join(" ".join(r) if r else "ε"
                                      for r in alts)
            for lhs, alts in grammar.productions.items()]


def _has_epsilon(grammar):
    return grammar is not None and any(
        "ε" in rhs for alts in grammar.productions.values() for rhs in alts)


def _side(status, detail, issues=None, grammar_used=""):
    return {"status": status, "detail": detail,
            "issues": list(issues or []), "grammar_used": grammar_used}


def _from_entry(entry, grammar_used):
    return _side(entry["status"], entry["reason"], entry.get("issues"),
                 grammar_used)


def _error(why, grammar_used=""):
    return _side(C.ERROR, f"Could not be computed: {why}", None,
                 grammar_used)


# ------------------------------------------------------ original grammar

def _original_ll1(grammar):
    try:
        first = calculate_first(grammar)
        follow = calculate_follow(grammar, first)
        _, conflicts, ok = construct_ll1_table(grammar, first, follow)
    except Exception as error:
        return _error(f"{type(error).__name__}: {error}", "original")

    if ok:
        return _side(C.COMPATIBLE,
                     "Every cell of the predictive table holds at most "
                     "one production.", None, "original")

    issues = [f"M[{c['non_terminal']}, {c['terminal']}]: "
              f"{c['existing']}  and  {c['new']}" for c in conflicts]
    return _side(C.NOT_COMPATIBLE,
                 f"{len(issues)} table cell(s) need two productions for "
                 "the same lookahead.", issues, "original")


def _original_rd(grammar):
    try:
        recursive = detect_left_recursion(grammar)
    except Exception as error:
        return _error(f"{type(error).__name__}: {error}", "original")

    if recursive:
        names = ", ".join(r["non_terminal"] for r in recursive)
        return _side(
            C.NOT_COMPATIBLE,
            "Left recursion in " + names + ": a recursive-descent "
            "procedure for such a non-terminal calls itself before "
            "reading any input, so it never ends.",
            [f"{r['non_terminal']}: {r['production']} ({r['kind']})"
             for r in recursive], "original")

    return _side(C.COMPATIBLE,
                 "No left recursion, so backtracking recursive descent "
                 "can run on it as typed.", None, "original")


# ------------------------------------------------------ transformed LR

def _lr_pair(grammar):
    """LR(0) and SLR(1) verdicts for the given grammar, or an error."""

    try:
        augmented = augment_grammar(grammar)
        data = generate_lr0_states(augmented)
        lr0 = construct_lr0_parsing_tables(augmented, data)
        slr1 = construct_slr1_parsing_tables(grammar, augmented, data)
        mini = {"lr0_tables": lr0, "slr1_tables": slr1}
        return (C._lr(mini, C.LR0, "lr0_tables", "is_lr0"),
                C._lr(mini, C.SLR1, "slr1_tables", "is_slr1"))
    except Exception as error:
        why = f"{type(error).__name__}: {error}"
        return (C._error(C.LR0, why), C._error(C.SLR1, why))


# ------------------------------------------------------------ explaining

def _effect(before, after):
    a, b = before["status"], after["status"]
    if C.ERROR in (a, b):
        return "Could not compare"
    if _RANK[b] > _RANK[a]:
        return "Improved"
    if _RANK[b] < _RANK[a]:
        return "Worse"
    return "No change"


def _explain(algorithm, effect, result, original, transformed, pipeline):
    changed = bool(result.get("changed"))
    eps = _has_epsilon(transformed)

    if algorithm == C.LL1:
        if not changed:
            return ("No transformation was needed, so both columns are "
                    "the same grammar.")
        if effect == "Improved":
            return ("Removing left recursion and factoring common "
                    "prefixes is what LL(1) needs: the rewritten grammar "
                    "no longer lets two alternatives start with the same "
                    "token.")
        if effect == "No change":
            return ("The transformations did not change the verdict. "
                    "What remains (for example ambiguity or an "
                    "ε-alternative overlapping FOLLOW) is not fixed by "
                    "left-recursion removal or left factoring.")
        return "The transformations made the LL(1) result worse."

    if algorithm == C.RD:
        if not changed:
            return ("No transformation was needed, so both columns are "
                    "the same grammar.")
        return ("Left recursion has to be removed before recursive "
                "descent can run; left factoring only reduces "
                "backtracking.")

    if algorithm in (C.LR0, C.SLR1):
        if not changed:
            return ("No transformation was needed, so both columns are "
                    "the same grammar.")
        text = ("LR parsers handle left recursion directly, so they do "
                "not need the rewrite; it is run here only to compare. ")
        if eps:
            text += ("The rewrite introduced ε-productions, which add "
                     "reduce actions and can create new conflicts. ")
        if effect == "Worse":
            text += "Here it made the result worse."
        elif effect == "Improved":
            text += "Here it happened to improve the result."
        else:
            text += "Here it did not change the verdict."
        return text.strip()

    # Operator precedence
    if pipeline is None:
        return ("The grammar already qualifies as typed, so no "
                "preparation was needed.")
    steps = []
    if pipeline["substitution"]["needed"]:
        steps.append("adjacent non-terminals were substituted")
    if pipeline["resolution"]:
        steps.append("the universal precedence rules decided the "
                     "conflicting cells")
    if not steps:
        return pipeline["reason"]
    return ("After preparation (" + " and ".join(steps) + "): "
            + pipeline["reason"])


# ------------------------------------------------------------- the entry

def build_comparison(result):
    """Side-by-side comparison, one row per algorithm, fixed order."""

    original = result.get("original_grammar")
    transformed = result.get("grammar")

    if not result.get("valid") or original is None or transformed is None:
        return {"available": False,
                "reason": "A comparison needs a valid grammar.",
                "rows": [], "grammars": {}, "notes": []}

    changed = bool(result.get("changed"))
    entries = {e["algorithm"]: e for e in result.get("compatibility", [])}

    def entry(name):
        return entries.get(name) or {
            "algorithm": name, "status": C.ERROR, "issues": [],
            "reason": "No compatibility result is available."}

    transformed_label = ("top-down grammar" if changed
                         else "original (no transformation needed)")

    # LL(1)
    ll1_before = _original_ll1(original)
    ll1_after = _from_entry(entry(C.LL1), transformed_label)

    # Recursive Descent
    rd_before = _original_rd(original)
    rd_after = _from_entry(entry(C.RD), transformed_label)

    # LR(0) / SLR(1)
    lr0_before = _from_entry(entry(C.LR0), "original")
    slr1_before = _from_entry(entry(C.SLR1), "original")
    if changed:
        lr0_e, slr1_e = _lr_pair(transformed)
        lr0_after = _from_entry(lr0_e, transformed_label)
        slr1_after = _from_entry(slr1_e, transformed_label)
    else:
        lr0_after = dict(lr0_before, grammar_used=transformed_label)
        slr1_after = dict(slr1_before, grammar_used=transformed_label)

    # Operator precedence
    op_entry = entry(C.OP)
    op_before = _from_entry(op_entry, "original")
    pipeline = None
    op_grammar = original

    if op_entry["status"] == C.COMPATIBLE:
        helper = (result.get("operator_precedence_preparation") or {}) \
            .get("transformed")
        op_after = dict(
            op_before,
            grammar_used=("original (the E A E helper pattern was "
                          "already rewritten with fixed + and * "
                          "precedence)" if helper
                          else "original (already compatible)"))
    else:
        pipeline = operator_precedence_pipeline(original)
        op_grammar = pipeline["grammar"]
        verdict = (C.COMPATIBLE if pipeline["verdict"] == "Compatible"
                   else C.NOT_COMPATIBLE)
        used = []
        if pipeline["substitution"]["needed"] and \
                pipeline["substitution"]["success"]:
            used.append("adjacent non-terminals substituted")
        if pipeline["resolution"]:
            used.append("universal precedence rules")
        op_after = _side(verdict, pipeline["reason"],
                         pipeline["errors"],
                         ", ".join(used) if used else "original")

    rows = []
    pairs = [
        (C.LL1, ll1_before, ll1_after, None),
        (C.RD, rd_before, rd_after, None),
        (C.LR0, lr0_before, lr0_after, None),
        (C.SLR1, slr1_before, slr1_after, None),
        (C.OP, op_before, op_after, pipeline),
    ]
    for name, before, after, pipe in pairs:
        effect = _effect(before, after)
        rows.append({
            "algorithm": name,
            "original": before,
            "transformed": after,
            "effect": effect,
            "explanation": _explain(name, effect, result, original,
                                    transformed, pipe),
        })

    notes = [
        "Nothing is replaced silently: the original grammar stays "
        "available, and the Input Parsing page keeps using the same "
        "grammar for each algorithm as before.",
        "Left-recursion removal, left factoring and adjacent-non-terminal "
        "substitution keep the language the same; the universal "
        "precedence rules do not rewrite the grammar, they add a "
        "declared priority for operators.",
    ]
    if adjacent_pairs(original) and op_entry["status"] != C.COMPATIBLE \
            and pipeline and pipeline["substitution"]["needed"]:
        notes.append(
            "The original grammar has adjacent non-terminals, so it is "
            "not an operator grammar as typed.")

    return {
        "available": True,
        "reason": "",
        "rows": rows,
        "transformed_changed": changed,
        "grammars": {
            "original": _lines(original),
            "top_down": _lines(transformed),
            "operator": _lines(op_grammar),
        },
        "operator_pipeline": pipeline,
        "notes": notes,
    }
