"""Algorithm-specific table/structure data for the Parsing Table page.

No GUI code here. Every value comes from the analysis result the existing
algorithm code produced. A table is only built when the grammar is
compatible with that algorithm; otherwise the view carries the status,
the reason and the conflicts, and no table at all.

View layout (one per algorithm):
    algorithm, compatibility (Compatible / Not compatible / Error),
    reason, issues, note,
    table_status  "Generated" | "Not generated" | "Not applicable" | "Error"
    explanation   why there is no table (or what the structure is)
    sections      list of {title, caption, headers, rows, groups}
                  rows hold plain strings; the GUI escapes them.
"""

from grammar_analyzer.core import compatibility as C

GENERATED = "Generated"
NOT_GENERATED = "Not generated"
NOT_APPLICABLE = "Not applicable"
TABLE_ERROR = "Error"
TRACE_ROW_LIMIT = 300


def _section(title, headers, rows, caption="", groups=None):
    return {
        "title": title, "caption": caption, "headers": list(headers),
        "rows": [list(r) for r in rows], "groups": groups,
    }


def _view(entry, table_status, explanation, sections=None):
    return {
        "algorithm": entry["algorithm"],
        "compatibility": entry["status"],
        "reason": entry["reason"],
        "issues": list(entry["issues"]),
        "note": entry.get("note", ""),
        "table_status": table_status,
        "explanation": explanation,
        "sections": sections or [],
    }


def _entries(result):
    return {e["algorithm"]: e for e in result.get("compatibility", [])}


def _blocked(entry, what):
    """View for an algorithm whose grammar is not compatible."""

    if entry["status"] == C.ERROR:
        return _view(
            entry, TABLE_ERROR,
            f"{what} could not be generated because the analysis failed. "
            f"{entry['reason']}",
        )

    return _view(
        entry, NOT_GENERATED,
        f"A valid {what} cannot be constructed for this grammar. "
        "Showing it would suggest the grammar works with this algorithm, "
        "so it is hidden. The reason and the conflicts are listed above.",
    )


# ------------------------------------------------------------------ LL(1)

def ll1_view(result, entry):

    if entry["status"] != C.COMPATIBLE:
        return _blocked(entry, "LL(1) parsing table")

    table = result.get("table") or {}

    if not table:
        return _view(entry, TABLE_ERROR, "The LL(1) table is empty.")

    terminals = sorted({t for row in table.values() for t in row})
    rows = [
        [nt] + [table[nt].get(t, "—") for t in terminals]
        for nt in table
    ]

    return _view(
        entry, GENERATED,
        "Rows are non-terminals, columns are lookahead terminals. Each "
        "cell holds the one production to use. “—” means error.",
        [_section("LL(1) predictive parsing table",
                  ["Non-terminal"] + terminals, rows,
                  "Built from the top-down grammar (after left-recursion "
                  "removal and left factoring).")],
    )


# ------------------------------------------------- Recursive Descent

def rd_view(result, entry, last_parse=None):

    grammar = result.get("grammar")

    if grammar is None:
        return _view(entry, TABLE_ERROR,
                     "No top-down grammar is available.")

    conflicted = {c["non_terminal"] for c in result.get("conflicts", [])}

    rows = []

    for nt, alternatives in grammar.productions.items():
        texts = [" ".join(rhs) for rhs in alternatives]
        listed = "   |   ".join(
            f"{i}. {nt} -> {t}" for i, t in enumerate(texts, 1)
        )
        if len(texts) == 1:
            choice = "One alternative: nothing to choose."
        elif nt in conflicted:
            choice = (f"{len(texts)} alternatives overlap on a lookahead: "
                      "may fail and backtrack.")
        else:
            choice = (f"{len(texts)} alternatives: tried in order; "
                      "the lookahead separates them.")
        rows.append([f"{nt}()", listed, choice])

    sections = [_section(
        "Procedures (one per non-terminal)",
        ["Procedure", "Production choices, in the order tried",
         "Choice behaviour"],
        rows,
        "The parser runs on the top-down grammar, so names such as "
        "S_FACTORED come from left factoring.",
    )]

    if last_parse and str(last_parse.get("parser", "")).startswith(
            "Recursive Descent"):
        trace = last_parse.get("trace")
        if trace is not None and len(trace):
            cols = list(trace.columns)
            actions = trace["Action"].astype(str)
            tries = int(actions.str.startswith("TRY").sum())
            backs = int(actions.str.startswith("BACKTRACK").sum())
            shown = [[str(v) for v in r]
                     for r in trace.values.tolist()[:TRACE_ROW_LIMIT]]
            more = (f" Showing the first {TRACE_ROW_LIMIT} of {len(trace)} "
                    "steps." if len(trace) > TRACE_ROW_LIMIT else "")
            sections.append(_section(
                f"Last parse trace: “{last_parse.get('input', '')}”",
                cols, shown,
                f"{tries} alternative(s) tried, {backs} backtrack step(s). "
                "Result: " + ("accepted." if last_parse.get("accepted")
                              else "rejected.") + more,
            ))
            sections[-1]["highlight"] = "BACKTRACK"
        else:
            sections.append(_section(
                "Last parse trace", [], [],
                "The last Recursive Descent parse produced no trace."))
    else:
        sections.append(_section(
            "Execution trace", [], [],
            "No Recursive Descent parse has been run yet. Parse an input "
            "with this algorithm on the Input String Parsing page and the "
            "trace, production choices and backtracking steps appear here."))

    return _view(
        entry, NOT_APPLICABLE,
        "Recursive descent does not use a parsing table: it is a set of "
        "procedures that try production alternatives and backtrack on "
        "failure. Its structure is shown instead.",
        sections,
    )


# ------------------------------------------------------- LR(0) / SLR(1)

def _item_text(item):
    lhs, rhs, dot = item
    symbols = list(rhs)
    symbols.insert(dot, "•")
    return f"{lhs} -> {' '.join(symbols)}"


def _item_sets(result):
    data = result.get("lr0_data")

    if not data or "states" not in data:
        return None

    transitions = {}
    for (state, symbol), target in data["transitions"].items():
        transitions.setdefault(state, []).append(f"{symbol} → {target}")

    augmented = result.get("augmented_grammar") or {}
    start = augmented.get("start_symbol")

    rows = []
    for index, items in enumerate(data["states"]):
        ordered = sorted(items, key=lambda i: (i[0] != start, _item_text(i)))
        rows.append([
            f"I{index}",
            "\n".join(_item_text(i) for i in ordered),
            ", ".join(sorted(transitions.get(index, []))) or "—",
        ])

    return _section(
        "Canonical LR(0) item sets",
        ["State", "Items (• marks the parser position)",
         "Transitions (symbol → state)"],
        rows,
        f"{start} is the augmented start rule. These sets are valid for "
        "any grammar; whether they give a usable table is shown above.",
    )


def _action_text(action):
    kind = action[0]
    if kind == "shift":
        return f"S{action[1]}"
    if kind == "reduce":
        return f"R{action[1]}"
    if kind == "accept":
        return "Accept"
    return str(action)


def _action_goto(tables, title, caption):

    action, goto = tables["action_table"], tables["goto_table"]
    states = sorted(action, key=int)

    terms = sorted({s for r in action.values() for s in r if s != "$"})
    if any("$" in r for r in action.values()):
        terms.append("$")
    nts = sorted({s for r in goto.values() for s in r})

    rows = []
    for st in states:
        rows.append(
            [str(st)]
            + [_action_text(action[st][t]) if t in action[st] else "—"
               for t in terms]
            + [str(goto.get(st, {})[n]) if n in goto.get(st, {}) else "—"
               for n in nts]
        )

    return _section(
        title, ["State"] + terms + nts, rows, caption,
        groups=[("", 1), ("ACTION", len(terms)), ("GOTO", len(nts))],
    )


def _productions(tables):
    return _section(
        "Numbered productions (used by the R entries)",
        ["No.", "Production"],
        [[str(i), f"{lhs} -> {' '.join(rhs)}"]
         for i, (lhs, rhs) in enumerate(tables["productions"])],
    )


def lr_view(result, entry, key, flag, label):

    tables = result.get(key)
    items = _item_sets(result)
    sections = [items] if items else []

    if entry["status"] != C.COMPATIBLE:

        view = _blocked(entry, f"{label} ACTION/GOTO table")
        view["sections"] = sections

        if sections:
            view["explanation"] += (
                " The canonical item sets below are still correct, "
                "because they depend only on the grammar."
            )
        return view

    if not tables or "action_table" not in tables:
        return _view(entry, TABLE_ERROR, "The ACTION/GOTO table is empty.")

    sections.append(_action_goto(
        tables, f"{label} ACTION / GOTO table",
        "S = shift to state, R = reduce by the numbered production, "
        "blank (—) = error. GOTO gives the state after a reduction.",
    ))
    sections.append(_productions(tables))

    return _view(
        entry, GENERATED,
        f"The {label} ACTION/GOTO table has no conflicts: every cell "
        "holds at most one action.",
        sections,
    )


# ------------------------------------------------- Operator Precedence

def op_view(result, entry):

    if entry["status"] != C.COMPATIBLE:
        return _blocked(entry, "operator precedence relations table")

    table_result = result.get("operator_precedence_table") or {}
    frame = table_result.get("table")

    if frame is None or not table_result.get("valid"):
        return _view(entry, TABLE_ERROR,
                     str(table_result.get("error") or "No table."))

    headers = ["Terminal"] + [str(c) for c in frame.columns]
    rows = [[str(i)] + [str(v) if str(v).strip() else "—" for v in r]
            for i, r in zip(frame.index, frame.values.tolist())]

    return _view(
        entry, GENERATED,
        "Row terminal compared with column terminal. “<” the row yields "
        "precedence (shift), “=” equal precedence (shift), “>” the row "
        "takes precedence (reduce a handle). “—” means no relation, "
        "which is an error if it occurs during parsing.",
        [_section("Operator precedence relations", headers, rows)],
    )


# ------------------------------------------------------------- entry point

def build_table_views(result, last_parse=None):
    """One view per algorithm, in the fixed algorithm order."""

    entries = _entries(result)

    def entry_for(name):
        return entries.get(name) or {
            "algorithm": name, "status": C.ERROR, "issues": [], "note": "",
            "reason": "No compatibility result is available.",
        }

    builders = [
        (C.LL1, lambda e: ll1_view(result, e)),
        (C.RD, lambda e: rd_view(result, e, last_parse)),
        (C.LR0, lambda e: lr_view(result, e, "lr0_tables", "is_lr0", "LR(0)")),
        (C.SLR1, lambda e: lr_view(result, e, "slr1_tables", "is_slr1", "SLR(1)")),
        (C.OP, lambda e: op_view(result, e)),
    ]

    views = []
    for name, build in builders:
        e = entry_for(name)
        try:
            views.append(build(e))
        except Exception as error:
            views.append(_view(
                e, TABLE_ERROR,
                f"Table generation failed: {type(error).__name__}: {error}"))
    return views
