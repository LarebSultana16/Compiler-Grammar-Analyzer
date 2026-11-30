"""Data for the Grammar Analysis workspace (no GUI code).

Everything is read from the analysis result the existing algorithm code
produced. Where a topic does not apply to an algorithm, the section says
so (kind "na") instead of showing invented data.

Section kinds
    table  title, caption, headers, rows (plain strings)
    sets   title, header, sets {name: [symbols]}
    note   title, text            (informational, e.g. "no conflicts")
    na     title, text            (not applicable to this algorithm)
"""

import inspect

from grammar_analyzer.core import compatibility as C
from grammar_analyzer.algorithms.recursive_descent import (
    parse_recursive_descent_backtracking,
)


def _table(title, headers, rows, caption=""):
    return {"kind": "table", "title": title, "caption": caption,
            "headers": list(headers), "rows": [list(r) for r in rows]}


def _sets(title, header, sets):
    return {"kind": "sets", "title": title, "header": header,
            "sets": {k: sorted(v) for k, v in sets.items()}}


def _note(title, text):
    return {"kind": "note", "title": title, "text": text}


def _na(title, text):
    return {"kind": "na", "title": title, "text": text}


def _rhs_text(rhs):
    return " ".join(rhs) if rhs else "ε"


def _entries(result):
    return {e["algorithm"]: e for e in result.get("compatibility", [])}


# ------------------------------------------------------------- overview

def overview(result):

    grammar = result.get("original_grammar")
    top_down = result.get("grammar")

    facts = [
        ("Grammar validity", "Valid" if result.get("valid") else "Invalid"),
        ("Start symbol", grammar.start_symbol),
        ("Non-terminals",
         ", ".join(sorted(grammar.non_terminals,
                          key=lambda n: (n != grammar.start_symbol, n)))),
        ("Terminals", ", ".join(sorted(grammar.terminals))),
        ("Productions",
         str(sum(len(v) for v in grammar.productions.values()))),
    ]

    rows = []
    number = 0
    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            rows.append([str(number), f"{lhs} -> {_rhs_text(rhs)}"])
            number += 1

    return {
        "facts": facts,
        "production_rows": rows,
        "transformed": bool(result.get("changed")),
        "warnings": list(result.get("warnings", [])),
        "top_down_productions": {
            lhs: [_rhs_text(r) for r in alts]
            for lhs, alts in (top_down.productions.items() if top_down else [])
        },
    }


# --------------------------------------------------------------- LL(1)

def _ll1_cause(existing, new):
    """Classify a table conflict from the two productions themselves."""

    def rhs(text):
        return text.split("->", 1)[1].strip()

    if "ε" in (rhs(existing), rhs(new)):
        return "FIRST/FOLLOW: an ε alternative competes with another one"
    return "FIRST/FIRST: two alternatives can start with the same terminal"


def ll1_workspace(result, entry):

    sections = []
    conflicts = result.get("conflicts", [])

    if conflicts:
        sections.append(_table(
            "Predictive-table conflicts",
            ["Non-terminal", "Lookahead", "Production 1", "Production 2",
             "Kind"],
            [[c["non_terminal"], c["terminal"], c["existing"], c["new"],
              _ll1_cause(c["existing"], c["new"])] for c in conflicts],
            "Each row is a table cell that would need two productions.",
        ))
    else:
        sections.append(_note("Predictive-table conflicts",
                              "No conflicts: no cell holds two productions."))

    if result.get("FIRST"):
        sections.append(_sets("FIRST sets (top-down grammar)", "FIRST",
                              result["FIRST"]))
    if result.get("FOLLOW"):
        sections.append(_sets("FOLLOW sets (top-down grammar)", "FOLLOW",
                              result["FOLLOW"]))

    facts = [("Grammar analysed",
              "Top-down grammar (left recursion removed, left factored)"
              if result.get("changed") else "Grammar as typed")]

    return {"entry": entry, "facts": facts, "sections": sections}


# ---------------------------------------------------- Recursive Descent

def rd_workspace(result, entry):

    grammar = result.get("grammar")
    original = result.get("original_grammar")

    if grammar is None:
        return {"entry": entry, "facts": [], "sections": [
            _na("Analysis", "No top-down grammar is available.")]}

    signature = inspect.signature(parse_recursive_descent_backtracking)
    max_steps = signature.parameters["max_steps"].default
    max_depth = signature.parameters["max_depth"].default

    recursion = [s["non_terminal"]
                 for s in result.get("left_recursion_steps", [])]
    prefixes = [s["non_terminal"]
                for s in result.get("left_factoring_steps", [])]
    epsilon = [nt for nt, alts in grammar.productions.items()
               if any(r == ["ε"] or not r for r in alts)]
    conflicted = {c["non_terminal"] for c in result.get("conflicts", [])}

    facts = [
        ("Can attempt parsing by backtracking",
         "No: left recursion remains" if result.get("remaining_left_recursion")
         else "Yes"),
        ("Predictive / deterministic (no backtracking needed)",
         "Yes" if result.get("is_ll1") else "No"),
        ("Left recursion in the original grammar",
         ", ".join(recursion) if recursion else "None"),
        ("Common prefixes in the original grammar",
         ", ".join(prefixes) if prefixes else "None"),
        ("Non-terminals with an ε alternative",
         ", ".join(epsilon) if epsilon else "None"),
        ("Safety limits", f"{max_steps} steps, recursion depth {max_depth}"),
    ]

    rows = []
    for nt, alts in grammar.productions.items():
        count = len(alts)
        if count == 1:
            overlap = "—"
        else:
            overlap = "Yes: may backtrack" if nt in conflicted else "No"
        rows.append([nt, str(count), overlap])

    sections = [
        _table("Choice points in the grammar the parser runs on",
               ["Non-terminal", "Alternatives", "Alternatives overlap"],
               rows,
               "“Overlap” comes from the LL(1) conflict analysis of the "
               "same grammar."),
        _na("FIRST / FOLLOW and parsing tables",
            "Recursive descent with backtracking uses no FIRST/FOLLOW "
            "sets and no parsing table; it tries alternatives in order. "
            "The LL(1) restrictions therefore do not apply to it."),
    ]

    if original is not None and (recursion or prefixes):
        sections.insert(0, _note(
            "Why the grammar was rewritten",
            "Plain recursive descent loops forever on left recursion, so "
            "the parser runs on the rewritten grammar. Compatibility is "
            "about being able to parse, not about the original rules "
            "being predictive."))

    return {"entry": entry, "facts": facts, "sections": sections}


# ------------------------------------------------------- LR(0) / SLR(1)

def _production_text(tables, index):
    try:
        lhs, rhs = tables["productions"][index]
        return f"{lhs} -> {_rhs_text(rhs)}"
    except Exception:
        return f"production {index}"


def _action_text(tables, action):
    kind = action[0]
    if kind == "shift":
        return f"shift to state {action[1]}"
    if kind == "reduce":
        return f"reduce by {_production_text(tables, action[1])}"
    return str(kind)


def lr_workspace(result, entry, key, label):

    tables = result.get(key)
    data = result.get("lr0_data")

    if not tables or not data:
        return {"entry": entry, "facts": [], "sections": [
            _na("Analysis", "No LR table data is available.")]}

    conflicts = tables.get("conflicts", [])

    facts = [
        ("Grammar analysed", "Original grammar, augmented with a new start rule"),
        ("LR(0) item sets (states)", str(len(data["states"]))),
        ("Conflicts", str(len(conflicts))),
        ("Lookahead used",
         "None: a reduce is placed in every column" if label == "LR(0)"
         else "FOLLOW sets: a reduce is placed only on FOLLOW(left side)"),
    ]

    sections = []

    if conflicts:
        rows = []
        for c in conflicts:
            kinds = {c["existing"][0], c["new"][0]}
            kind = ("shift/reduce" if kinds == {"shift", "reduce"}
                    else "reduce/reduce")
            rows.append([str(c["state"]), c["symbol"], kind,
                         _action_text(tables, c["existing"]),
                         _action_text(tables, c["new"])])
        sections.append(_table(
            f"{label} ACTION conflicts",
            ["State", "On symbol", "Kind", "Action 1", "Action 2"], rows,
            "One ACTION cell would hold both actions, so the parser could "
            "not decide.",
        ))
    else:
        sections.append(_note(f"{label} ACTION conflicts",
                              "No conflicts: every ACTION cell holds at "
                              "most one action."))

    if label == "SLR(1)":
        if tables.get("follow_sets"):
            sections.append(_sets(
                "FOLLOW sets used to place reductions", "FOLLOW",
                tables["follow_sets"]))
    else:
        sections.append(_na(
            "FIRST / FOLLOW",
            "LR(0) uses no lookahead, so FIRST and FOLLOW sets play no "
            "part in its table."))

    return {"entry": entry, "facts": facts, "sections": sections}


# ------------------------------------------------ Operator Precedence

def op_workspace(result, entry):

    prep = result.get("operator_precedence_preparation") or {}
    vt = result.get("firstvt_lastvt")
    precedence = result.get("precedence_result") or {}
    sections = []

    if not prep.get("valid", False):

        errors = prep.get("errors") or ["No reason was recorded."]
        handle_messages = [c["message"]
                           for c in prep.get("handle_conflicts") or []]

        if handle_messages and all(e in handle_messages for e in errors):
            sections.append(_table(
                "Why the parser cannot choose a production", ["Problem"],
                [[e] for e in errors],
                "A handle must identify exactly one production, so no two "
                "productions may share a right-hand side."))
            sections.append(_na(
                "FIRSTVT / LASTVT",
                "Not shown: the grammar is rejected before the precedence "
                "relations are built."))
            sections.append(_na(
                "Precedence relations",
                "Not shown: relations are not built for a grammar whose "
                "handles cannot be told apart."))
            return {"entry": entry, "facts": [], "sections": sections}

        sections.append(_table(
            "Why this is not an operator grammar", ["Problem"],
            [[e] for e in errors]))
        sections.append(_na(
            "FIRSTVT / LASTVT",
            "Not applicable: they are only defined for an operator "
            "grammar, and this grammar is not one."))
        sections.append(_na(
            "Precedence relations",
            "Not applicable: relations cannot be built for a grammar "
            "that is not an operator grammar."))
        return {"entry": entry, "facts": [], "sections": sections}

    facts = [("Grammar analysed", "Original grammar, unmodified"),
             ("Operator grammar", "Yes: no ε-productions, no adjacent "
                                  "non-terminals")]

    if vt:
        sections.append(_sets("FIRSTVT sets", "FIRSTVT", vt["FIRSTVT"]))
        sections.append(_sets("LASTVT sets", "LASTVT", vt["LASTVT"]))

    conflicts = precedence.get("conflicts", [])

    if conflicts:
        sections.append(_table(
            "Precedence conflicts",
            ["Terminal 1", "Terminal 2", "Relations found"],
            [[c["pair"][0], c["pair"][1], ", ".join(c["relations"])]
             for c in conflicts],
            "A pair with more than one relation makes shift/reduce "
            "decisions ambiguous. This tool has no way to declare "
            "precedence or associativity to resolve it.",
        ))
    else:
        sections.append(_note(
            "Precedence conflicts",
            "No conflicts: every terminal pair has at most one relation."))

    return {"entry": entry, "facts": facts, "sections": sections}


# ------------------------------------------------------------- entry point

def build_workspace(result):
    """Overview plus one workspace per algorithm, in fixed order."""

    entries = _entries(result)

    def entry_for(name):
        return entries.get(name) or {
            "algorithm": name, "status": C.ERROR, "issues": [], "note": "",
            "reason": "No compatibility result is available."}

    builders = [
        (C.LL1, lambda e: ll1_workspace(result, e)),
        (C.RD, lambda e: rd_workspace(result, e)),
        (C.LR0, lambda e: lr_workspace(result, e, "lr0_tables", "LR(0)")),
        (C.SLR1, lambda e: lr_workspace(result, e, "slr1_tables", "SLR(1)")),
        (C.OP, lambda e: op_workspace(result, e)),
    ]

    algorithms = []
    for name, build in builders:
        e = entry_for(name)
        try:
            algorithms.append(build(e))
        except Exception as error:
            algorithms.append({"entry": e, "facts": [], "sections": [
                _na("Error", f"Analysis display failed: "
                             f"{type(error).__name__}: {error}")]})

    return {"overview": overview(result), "algorithms": algorithms}
