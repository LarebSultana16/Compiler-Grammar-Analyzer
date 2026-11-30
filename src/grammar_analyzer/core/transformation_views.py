"""Step-by-step views of the grammar transformations (no GUI code).

Left recursion
    * Direct left recursion (A -> A alpha) is what the existing
      transformation removes. Its recorded steps are shown as a table.
    * Left recursion that is hidden behind nullable symbols or that goes
      through other non-terminals (indirect) is DETECTED here, but the
      existing transformation does not remove it. It is reported as such
      and never presented as fixed.

All figures come from the analysis result and the original productions.
"""


def _rhs_text(rhs):
    return " ".join(rhs) if rhs else "ε"


def _grammar_lines(grammar):
    if grammar is None:
        return []
    return [f"{lhs} -> {' | '.join(_rhs_text(r) for r in alts)}"
            for lhs, alts in grammar.productions.items()]


# --------------------------------------------------------- detection

def _nullable(grammar):
    nullable = set()
    changed = True
    while changed:
        changed = False
        for lhs, alts in grammar.productions.items():
            if lhs in nullable:
                continue
            for rhs in alts:
                if all(s == "ε" or s in nullable for s in rhs):
                    nullable.add(lhs)
                    changed = True
                    break
    return nullable


def _left_edges(grammar, nullable):
    """edges[A][X] = a production A -> ... that can start with X."""

    non_terminals = set(grammar.non_terminals)
    edges = {nt: {} for nt in grammar.productions}

    for lhs, alts in grammar.productions.items():
        for rhs in alts:
            for symbol in rhs:
                if symbol in non_terminals:
                    edges[lhs].setdefault(symbol, rhs)
                    if symbol in nullable:
                        continue
                break
    return edges


def _cycle_through(start, edges):
    """Shortest cycle start -> ... -> start as a list of non-terminals."""

    queue = [[start]]
    seen = set()

    while queue:
        path = queue.pop(0)
        for nxt in sorted(edges.get(path[-1], {})):
            if nxt == start:
                return path + [start]
            if nxt not in seen:
                seen.add(nxt)
                queue.append(path + [nxt])
    return None


def detect_left_recursion(grammar):
    """Find every left-recursive non-terminal and classify it.

    kind  "direct"    some alternative is A -> A alpha
          "hidden"    A -> X... A ..., where everything before A can
                      vanish (derive ε)
          "indirect"  A =>+ A alpha through other non-terminals
    """

    nullable = _nullable(grammar)
    edges = _left_edges(grammar, nullable)
    found = []

    for nt in grammar.productions:

        direct = [r for r in grammar.productions[nt] if r and r[0] == nt]
        cycle = _cycle_through(nt, edges)

        if not direct and cycle is None:
            continue

        if direct:
            kind = "direct"
            cycle = [nt, nt]
            via = direct[0]
        elif len(cycle) == 2:
            kind = "hidden"
            via = edges[nt][nt]
        else:
            kind = "indirect"
            via = edges[nt][cycle[1]]

        found.append({
            "non_terminal": nt, "kind": kind, "cycle": cycle,
            "production": f"{nt} -> {_rhs_text(via)}",
            "also_direct": kind != "direct" and bool(direct),
        })

    return found



# -------------------------------------------------- leftover recursion

def remaining_left_recursion_text(remaining, reason=""):
    """Plain-language warning for left recursion the tool could not remove.

    remaining  detect_left_recursion() output for the grammar the top-down
               parsers will actually run on.
    reason     why the indirect elimination refused, if it did.
    """

    if not remaining:
        return ""

    names = ", ".join(dict.fromkeys(d["non_terminal"] for d in remaining))
    kinds = {d["kind"] for d in remaining}
    parts = [f"Left recursion remains in {names} after the transformation."]

    if reason:
        parts.append(reason)
    elif "hidden" in kinds:
        parts.append("The recursion is hidden behind ε-productions, which "
                     "the automatic removal does not handle.")
    else:
        parts.append("The automatic removal could not eliminate it.")

    parts.append("A top-down parser calls itself without consuming input "
                 "here, so it cannot parse this grammar as it stands.")
    return " ".join(parts)


# -------------------------------------------------------------- view

def left_recursion_view(result):
    """Everything the Left Recursion section needs."""

    source = result.get("left_recursion_input_grammar")
    after = result.get("left_recursion_grammar")
    steps = result.get("left_recursion_steps", [])

    if source is None or after is None:
        return {"available": False,
                "message": "No left-recursion analysis is available."}

    detections = detect_left_recursion(source)
    direct_done = {s["non_terminal"] for s in steps}
    still = {d["non_terminal"] for d in detect_left_recursion(after)}
    why = result.get("indirect_left_recursion_error", "")

    # ---- detection table
    detection_rows = []
    for d in detections:
        if d["non_terminal"] not in still:
            handled = "Removed by this transformation."
        else:
            handled = ("NOT removed: left recursion is still present. "
                       + (why or "It is hidden behind ε-productions or "
                          "otherwise outside what the automatic removal "
                          "handles."))
        detection_rows.append([
            d["non_terminal"], d["kind"],
            " ⇒ ".join(d["cycle"]), d["production"], handled,
        ])

    # ---- step table (one row per sub-step)
    step_rows = []
    for n, s in enumerate(steps, 1):
        nt, new = s["non_terminal"], s["new_non_terminal"]
        alphas = " | ".join(s["alphas"])
        betas = " | ".join(s["betas"])

        step_rows.append([
            f"{n}.1",
            f"{nt} -> {' | '.join(s['original'])}",
            f"Direct left recursion: {nt} -> {nt} α. "
            f"Recursive: {' | '.join(s['recursive'])}. "
            f"Non-recursive: {betas}.",
            f"Split the alternatives. α = {alphas}; β = {betas}.",
            "(no change yet)",
        ])
        step_rows.append([
            f"{n}.2",
            f"{nt} -> {betas}   (non-recursive part)",
            f"{nt} -> β",
            f"Append the new non-terminal {new} after every β, so "
            f"{nt} -> β {new}.",
            f"{nt} -> {' | '.join(s['new_main'])}",
        ])
        step_rows.append([
            f"{n}.3",
            f"{nt} -> {' | '.join(s['recursive'])}   (recursive part)",
            f"{nt} -> {nt} α",
            f"Drop the leading {nt}, append {new}, and add an ε "
            f"alternative: {new} -> α {new} | ε.",
            f"{new} -> {' | '.join(s['new_helper'])}",
        ])

    pruned = result.get("pruned_non_terminals", [])

    return {
        "available": True,
        "has_direct": bool(steps),
        "has_detected": bool(detections),
        "unhandled": [d for d in detections if d["non_terminal"] in still],
        "detected_non_terminals": [d["non_terminal"] for d in detections],
        "direct_non_terminals": [d["non_terminal"] for d in detections
                                 if d["kind"] == "direct"],
        "new_non_terminals": [s["new_non_terminal"] for s in steps],
        "detection_headers": ["Non-terminal", "Kind", "Left-recursive path",
                              "Production that causes it", "Handling"],
        "detection_rows": detection_rows,
        "step_headers": ["Step", "Original Production", "Detected Pattern",
                         "Transformation Applied", "New Production"],
        "step_rows": step_rows,
        "original_lines": _grammar_lines(result.get("original_grammar")),
        "input_lines": _grammar_lines(source),
        "final_lines": _grammar_lines(after),
        "pruned": list(pruned),
        "pattern_note": ("A -> A α | β   becomes   A -> β A'   and   "
                         "A' -> α A' | ε"),
    }


# =============================================================
# Left factoring
# =============================================================

def _alternatives_text(alternatives):
    return " | ".join(" ".join(a) if a else "ε" for a in alternatives)


def _split(text):
    """'a b | a c' style text of one step back into symbol lists."""
    return text.split()


def _replay_factoring(source, steps):
    """Replay the recorded steps over the grammar they started from.

    Returns (rows, final_productions) where each row carries the full
    production of the factored non-terminal as it stood before the step.
    The caller compares final_productions with the real result.
    """

    current = {}
    for nt, alternatives in source.productions.items():
        unique, seen = [], set()
        for rhs in alternatives:
            key = tuple(rhs)
            if key not in seen:
                seen.add(key)
                unique.append(list(rhs))
        current[nt] = unique

    rows = []

    for number, step in enumerate(steps, 1):

        nt = step["non_terminal"]
        helper = step["new_non_terminal"]
        before = _alternatives_text(current.get(nt, []))
        prefix = step["common_prefix"]
        shared = " | ".join(step["original"])
        suffixes = step["factored_helper"]
        new_main = " | ".join(step["factored_main"])
        new_helper = " | ".join(suffixes)

        rows.append([
            f"{number}.1",
            f"{nt} -> {before}",
            prefix,
            f"Find the alternatives of {nt} that start with “{prefix}”: "
            f"{shared}.",
            "(no change yet)",
        ])
        rows.append([
            f"{number}.2",
            f"{nt} -> {shared}   (the matching alternatives)",
            prefix,
            f"Keep “{prefix}” once and add the new non-terminal {helper} "
            f"after it. {helper} receives what follows the prefix "
            f"(ε where nothing follows).",
            f"{nt} -> {new_main}\n{helper} -> {new_helper}",
        ])

        current[nt] = [_split(a) if a != "ε" else ["ε"]
                       for a in step["factored_main"]]
        current[helper] = [_split(a) if a != "ε" else ["ε"]
                           for a in suffixes]

    return rows, current


def left_factoring_view(result):
    """Everything the Left Factoring section needs."""

    source = result.get("left_recursion_grammar")
    final = result.get("grammar")
    steps = result.get("left_factoring_steps", [])

    if source is None or final is None:
        return {"available": False,
                "message": "No left-factoring analysis is available."}

    view = {
        "available": True,
        "has_steps": bool(steps),
        "consistent": True,
        "step_headers": ["Step", "Original Production", "Common Prefix",
                         "Transformation Applied", "New Productions"],
        "step_rows": [],
        "factored_non_terminals": [],
        "new_non_terminals": [s["new_non_terminal"] for s in steps],
        "input_lines": _grammar_lines(source),
        "final_lines": _grammar_lines(final),
        "original_lines": _grammar_lines(result.get("original_grammar")),
        "duplicates_removed": any(
            len({tuple(r) for r in alts}) != len(alts)
            for alts in source.productions.values()),
        "limit_note": (
            "Only identical leading symbols are factored. A prefix that "
            "appears only after replacing a non-terminal by its "
            "productions is not detected."),
    }

    if not steps:
        return view

    rows, replayed = _replay_factoring(source, steps)

    # The replay must land exactly on the grammar the analyzer produced.
    real = {nt: [list(r) for r in alts]
            for nt, alts in final.productions.items()}
    if replayed != real:
        view["consistent"] = False
        return view

    view["step_rows"] = rows

    seen = []
    for s in steps:
        if s["non_terminal"] not in seen:
            seen.append(s["non_terminal"])
    view["factored_non_terminals"] = seen

    return view
