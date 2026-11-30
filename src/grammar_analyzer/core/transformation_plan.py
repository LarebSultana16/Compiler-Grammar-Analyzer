"""What the Transformations tab shows (no GUI code).

A transformation is only applied when its condition is found AND the
grammar, as typed, fails LL(1) or Recursive Descent. Each table row
follows the same four columns:

    Step | Original Production | Applied Operation | Resulting Production

Nothing here changes a grammar; it reads the analysis result.
"""

from grammar_analyzer.core import compatibility as C
from grammar_analyzer.core.transformation_views import (
    detect_left_recursion,
    left_factoring_view,
    _grammar_lines,
)

HEADERS = ["Step", "Original Production", "Applied Operation",
           "Resulting Production"]


def _join(lines):
    return "\n".join(lines)


def _final_row(number, lines):
    return [str(number), "(all steps above)", "Final result", _join(lines)]


# ---------------------------------------------------------- left recursion

def _direct_rows(step, number):
    a, new = step["non_terminal"], step["new_non_terminal"]
    alphas = " | ".join(step["alphas"])
    betas = " | ".join(step["betas"])
    rows = [
        [str(number),
         f"{a} -> {' | '.join(step['original'])}",
         f"Condition found: DIRECT left recursion ({a} -> {a} α). "
         f"Recursive alternatives: {' | '.join(step['recursive'])}. "
         f"So α = {alphas} and β = {betas}.",
         "Alternatives split into α and β parts."],
        [str(number + 1),
         f"{a} -> {betas}   (non-recursive part)",
         f"Append the new non-terminal {new} after every β.",
         f"{a} -> {' | '.join(step['new_main'])}"],
        [str(number + 2),
         f"{a} -> {' | '.join(step['recursive'])}   (recursive part)",
         f"Drop the leading {a}, append {new}, and add an ε alternative.",
         f"{new} -> {' | '.join(step['new_helper'])}"],
    ]
    return rows, number + 3


def _substitution_rows(event, cycle, number):
    a, aj = event["non_terminal"], event["via"]
    path = " ⇒ ".join(cycle) if cycle else f"{a} ⇒ {aj} ⇒ … ⇒ {a}"
    rows = [
        [str(number),
         f"{a} -> {event['before']}",
         f"Condition found: INDIRECT left recursion ({path}). "
         f"{a} starts with {aj}: {' | '.join(event['replaced'])}.",
         f"{aj} must be replaced by its alternatives."],
        [str(number + 1),
         f"{aj} -> {event['via_alternatives']}",
         f"Substitute every leading {aj} in {a} by these alternatives.",
         f"{a} -> {event['after']}"],
    ]
    return rows, number + 2


def _left_recursion_rows(result):
    source = result.get("left_recursion_input_grammar")
    after = result.get("left_recursion_grammar")
    steps = result.get("left_recursion_steps", [])
    events = result.get("indirect_left_recursion_events", [])

    if not steps and not events:
        return None

    cycles = {d["non_terminal"]: d["cycle"]
              for d in detect_left_recursion(source)} if source else {}

    rows, number = [], 1

    if events:
        for event in events:
            if event["type"] == "substitute":
                chunk, number = _substitution_rows(
                    event, cycles.get(event["non_terminal"]), number)
            else:
                chunk, number = _direct_rows(event, number)
            rows.extend(chunk)
    else:
        for step in steps:
            chunk, number = _direct_rows(step, number)
            rows.extend(chunk)

    rows.append(_final_row(number, _grammar_lines(after)))
    return rows


# ---------------------------------------------------------- left factoring

def _left_factoring_rows(result):
    view = left_factoring_view(result)

    if not view.get("available") or not view.get("has_steps"):
        return None, True

    if not view["consistent"]:
        return None, False

    rows = []
    for number, (_, original, prefix, applied, new) in enumerate(
            view["step_rows"], 1):
        if applied.startswith("Find the alternatives"):
            applied = ("Condition found: LEFT FACTORING is needed, the "
                       f"alternatives share the prefix “{prefix}”. "
                       + applied)
        rows.append([str(number), original, applied, new])

    rows.append(_final_row(len(rows) + 1, view["final_lines"]))
    return rows, True


# ------------------------------------------------------------------ plan

def build_transformation_plan(result):
    """Conditions, tables and grammars for the Transformations tab."""

    plan = {
        "available": False, "message": "", "needed": False,
        "headers": HEADERS, "conditions": [], "left_recursion_rows": None,
        "left_factoring_rows": None, "factoring_consistent": True,
        "original_lines": [], "final_lines": [], "after_notes": [],
        "status": [],
    }

    if not result.get("valid") or result.get("original_grammar") is None:
        plan["message"] = "A transformation needs a valid grammar."
        return plan

    plan["available"] = True
    plan["original_lines"] = _grammar_lines(result["original_grammar"])
    summary = {s["algorithm"]: s
               for s in C.build_status_summary(result)}
    plan["status"] = [(name, summary[name]["label"])
                      for name in (C.LL1, C.RD)]

    needed = any(summary[n]["status"] != C.COMPATIBLE
                 for n in (C.LL1, C.RD))
    plan["needed"] = needed

    if not needed:
        plan["message"] = (
            "The grammar as typed is already compatible with LL(1) and "
            "Recursive Descent, so no transformation is applied.")
        plan["final_lines"] = plan["original_lines"]
        return plan

    # ---- conditions found
    source = result.get("left_recursion_input_grammar")
    found = detect_left_recursion(source) if source else []
    direct = [d["non_terminal"] for d in found if d["kind"] == "direct"]
    indirect = [d for d in found if d["kind"] == "indirect"]
    hidden = [d["non_terminal"] for d in found if d["kind"] == "hidden"]
    prefixes = []
    for s in result.get("left_factoring_steps", []):
        if s["non_terminal"] not in prefixes:
            prefixes.append(s["non_terminal"])

    error = result.get("indirect_left_recursion_error", "")

    def row(name, where, handling):
        plan["conditions"].append([name, where, handling])

    row("Direct left recursion", ", ".join(direct) or "not found",
        "Left-recursion elimination applied" if direct else "—")
    row("Indirect left recursion",
        ", ".join(d["non_terminal"] for d in indirect) or "not found",
        ("Not removed: " + error) if error
        else ("Substitution, then left-recursion elimination applied"
              if indirect else "—"))
    if hidden:
        row("Left recursion hidden behind ε", ", ".join(hidden),
            "Not removed: the tool does not eliminate this kind")
    row("Common prefixes (checked after left-recursion elimination)",
        ", ".join(prefixes) or "not found",
        "Left factoring applied" if prefixes else "—")

    plan["left_recursion_rows"] = _left_recursion_rows(result)
    plan["left_factoring_rows"], plan["factoring_consistent"] = \
        _left_factoring_rows(result)
    plan["final_lines"] = _grammar_lines(result.get("grammar"))

    nothing = (plan["left_recursion_rows"] is None
               and plan["left_factoring_rows"] is None)
    if nothing:
        plan["message"] = (
            "The grammar fails LL(1) or Recursive Descent, but no "
            "transformation this tool supports could be applied. The "
            "table above says what was found and why it was not "
            "changed.")
        plan["final_lines"] = plan["original_lines"]
        return plan

    plan["after_notes"] = [
        "LL(1) table check on the transformed grammar: "
        + ("passes." if result.get("is_ll1") else
           "still fails (what remains is not fixed by these "
           "transformations)."),
        "The compatibility results are for the grammar as typed and are "
        "not changed by this transformation.",
    ]
    return plan
