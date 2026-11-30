"""Operator Precedence helpers for Stage 6 (no GUI code).

Three independent pieces, none of which changes an existing algorithm:

1. explain_relations       WHY each <, = or > in the relations matrix exists
                           (which rule, which production, which VT set).
2. resolve_precedence      Universal precedence rules applied ONLY to cells
                           that hold more than one relation (a conflict).
3. substitute_adjacent_nonterminals
                           Rewrites productions that have two adjacent
                           non-terminals into an equivalent grammar that
                           has none (E -> T T, T -> a | c  becomes
                           E -> a a | a c | c a | c c).

Nothing is replaced silently: every function returns the steps it took and
the original grammar object is never modified.
"""

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.algorithms.operator_precedence import (
    prepare_operator_precedence_grammar,
    calculate_firstvt_lastvt,
    build_operator_precedence_relations,
    generate_operator_precedence_table,
)

END_MARKER = "$"

# ----------------------------------------------------------------------
# Relation rules (what the existing relation builder does)
# ----------------------------------------------------------------------

RELATION_RULES = [
    ("Rule 1", "a b", "=",
     "Two terminals next to each other: a = b."),
    ("Rule 2", "a B", "<",
     "A terminal followed by a non-terminal: a < every terminal in "
     "FIRSTVT(B)."),
    ("Rule 3", "B a", ">",
     "A non-terminal followed by a terminal: every terminal in LASTVT(B) "
     "> a."),
    ("Rule 4", "a B b", "=",
     "Two terminals with exactly one non-terminal between them: a = b."),
    ("Rule 5", "$", "< and >",
     "End marker: $ < every terminal in FIRSTVT(start symbol), and every "
     "terminal in LASTVT(start symbol) > $."),
]


def _prod(lhs, rhs):
    return f"{lhs} -> {' '.join(rhs) if rhs else 'ε'}"


def explain_relations(grammar, vt_result):
    """List every (row, column, relation) with the rule and reason.

    Mirrors build_operator_precedence_relations step for step, so the set
    of (row, column, relation) triples equals the relations it returns.
    """

    nts = set(grammar.non_terminals)
    firstvt = vt_result["FIRSTVT"]
    lastvt = vt_result["LASTVT"]
    rows = []
    seen = set()

    def add(first, second, relation, rule, why):
        key = (first, second, relation, rule, why)
        if key in seen:
            return
        seen.add(key)
        rows.append({"pair": (first, second), "relation": relation,
                     "rule": rule, "why": why})

    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            prod = _prod(lhs, rhs)

            for i in range(len(rhs) - 1):
                first, second = rhs[i], rhs[i + 1]
                first_t = first not in nts
                second_t = second not in nts

                if first_t and second_t:
                    add(first, second, "=", "Rule 1 (a b)",
                        f"'{first}' and '{second}' are next to each other "
                        f"in {prod}")
                elif first_t and not second_t:
                    for t in sorted(firstvt[second]):
                        add(first, t, "<", "Rule 2 (a B)",
                            f"'{first}' is followed by {second} in {prod}, "
                            f"and '{t}' is in FIRSTVT({second})")
                elif not first_t and second_t:
                    for t in sorted(lastvt[first]):
                        add(t, second, ">", "Rule 3 (B a)",
                            f"{first} is followed by '{second}' in {prod}, "
                            f"and '{t}' is in LASTVT({first})")

            for i in range(len(rhs) - 2):
                a, middle, b = rhs[i], rhs[i + 1], rhs[i + 2]
                if a not in nts and middle in nts and b not in nts:
                    add(a, b, "=", "Rule 4 (a B b)",
                        f"'{a}' {middle} '{b}' in {prod}: only one "
                        f"non-terminal lies between them")

    start = grammar.start_symbol
    for t in sorted(firstvt[start]):
        add(END_MARKER, t, "<", "Rule 5 ($)",
            f"'{t}' is in FIRSTVT({start}) and {start} is the start symbol")
    for t in sorted(lastvt[start]):
        add(t, END_MARKER, ">", "Rule 5 ($)",
            f"'{t}' is in LASTVT({start}) and {start} is the start symbol")

    def order(symbol):
        return (symbol != END_MARKER, symbol)

    rows.sort(key=lambda r: (order(r["pair"][0]), order(r["pair"][1]),
                             r["relation"]))
    return rows


# ----------------------------------------------------------------------
# Classifying terminals
# ----------------------------------------------------------------------

def _bracket_pairs(grammar):
    """Pairs (open, close) used only as  open X close  around a non-terminal.

    Detected from the productions, so { } or begin end work as well as
    ( ). A terminal that is used in any other way is not a bracket.
    """

    nts = set(grammar.non_terminals)
    candidates = {}
    uses = {}

    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            for symbol in rhs:
                if symbol not in nts and symbol != "ε":
                    uses[symbol] = uses.get(symbol, 0) + 1
            if (len(rhs) == 3 and rhs[0] not in nts and rhs[2] not in nts
                    and rhs[1] in nts and rhs[0] != rhs[2]):
                candidates.setdefault((rhs[0], rhs[2]), 0)
                candidates[(rhs[0], rhs[2])] += 1

    pairs = []
    for (opening, closing), count in candidates.items():
        if uses.get(opening) == count and uses.get(closing) == count:
            pairs.append((opening, closing))
    return pairs


def classify_terminals(grammar):
    """Split terminals into operators, operands and brackets.

    operator  a terminal that touches a non-terminal in some production
              (+, *, -, ...), unless it is a bracket
    bracket   an open/close pair such as ( )
    operand   every other terminal (id, num, a literal, ...): the word
              'id' is only an example, any such terminal counts
    """

    nts = set(grammar.non_terminals)
    brackets = _bracket_pairs(grammar)
    bracket_symbols = {s for pair in brackets for s in pair}

    touching = set()
    for alternatives in grammar.productions.values():
        for rhs in alternatives:
            for i, symbol in enumerate(rhs):
                if symbol in nts or symbol == "ε":
                    continue
                left_nt = i > 0 and rhs[i - 1] in nts
                right_nt = i + 1 < len(rhs) and rhs[i + 1] in nts
                if left_nt or right_nt:
                    touching.add(symbol)

    terminals = {s for s in grammar.terminals if s != "ε"}
    operators = touching - bracket_symbols
    operands = terminals - operators - bracket_symbols

    return {
        "operators": sorted(operators),
        "operands": sorted(operands),
        "brackets": brackets,
        "open": {o for o, _ in brackets},
        "close": {c for _, c in brackets},
    }


# ----------------------------------------------------------------------
# Operator priority
# ----------------------------------------------------------------------

# Used only when the grammar itself gives no layering (e.g. the ambiguous
# E -> E + E | E * E). Higher number = binds tighter.
DEFAULT_PRIORITY = {
    "||": 1, "or": 1, "|": 1,
    "&&": 2, "and": 2, "&": 2,
    "==": 3, "!=": 3, "<": 3, ">": 3, "<=": 3, ">=": 3,
    "+": 4, "-": 4,
    "*": 5, "/": 5, "%": 5,
    "^": 6, "**": 6,
}


def _scc_levels(grammar, brackets):
    """Layer number of every non-terminal, counted from the start symbol.

    A non-terminal used inside the operand of another one is one layer
    deeper (E -> T, T -> F). Occurrences inside brackets (F -> ( E )) do
    not count, otherwise every grammar would be one big cycle.
    """

    nts = set(grammar.non_terminals)
    pairs = set(brackets)
    edges = {n: set() for n in nts}

    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            enclosed = (1 if len(rhs) == 3 and (rhs[0], rhs[2]) in pairs
                        else None)
            for i, symbol in enumerate(rhs):
                if symbol in nts and i != enclosed and symbol != lhs:
                    edges[lhs].add(symbol)

    reach = {}
    for n in nts:
        seen, stack = set(), [n]
        while stack:
            current = stack.pop()
            for nxt in edges[current]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        reach[n] = seen

    def component(n):
        return frozenset({n} | {m for m in reach[n] if n in reach[m]})

    comp = {n: component(n) for n in nts}
    start = grammar.start_symbol
    level = {comp[start]: 0}

    for _ in range(len(nts) + 1):
        changed = False
        for u in nts:
            if comp[u] not in level:
                continue
            for v in edges[u]:
                if comp[v] != comp[u]:
                    want = level[comp[u]] + 1
                    if level.get(comp[v], -1) < want:
                        level[comp[v]] = want
                        changed = True
        if not changed:
            break

    return {n: level[comp[n]] for n in nts if comp[n] in level}


def rank_operators(grammar, classification):
    """Priority of every operator, with where the number came from."""

    operators = classification["operators"]
    nts = set(grammar.non_terminals)

    levels = _scc_levels(grammar, classification["brackets"])
    found = {op: set() for op in operators}

    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            for i, symbol in enumerate(rhs):
                if symbol in found:
                    touches = ((i > 0 and rhs[i - 1] in nts)
                               or (i + 1 < len(rhs) and rhs[i + 1] in nts))
                    if touches and lhs in levels:
                        found[symbol].add(levels[lhs])

    consistent = all(len(v) == 1 for v in found.values()) and bool(found)
    distinct = sorted({next(iter(v)) for v in found.values()}) \
        if consistent else []

    if consistent and len(distinct) >= 2:
        dense = {lvl: n + 1 for n, lvl in enumerate(distinct)}
        priority = {op: dense[next(iter(found[op]))] for op in operators}
        return {
            "source": "grammar layers",
            "priority": priority,
            "rows": [[op, str(priority[op]),
                      "from the grammar: it is introduced in a "
                      "layer " + ("closer to" if priority[op] > 1
                                  else "further from") +
                      " the operands"]
                     for op in sorted(operators,
                                      key=lambda o: (-priority[o], o))],
        }

    priority = {}
    rows = []
    for op in operators:
        if op in DEFAULT_PRIORITY:
            priority[op] = DEFAULT_PRIORITY[op]
            reason = "default table (grammar has no layers to read it from)"
        else:
            priority[op] = 0
            reason = ("unknown operator: given the lowest operator "
                      "priority, shared with other unknown operators")
        rows.append([op, str(priority[op]), reason])
    rows.sort(key=lambda r: (-int(r[1]), r[0]))

    return {"source": "default table", "priority": priority, "rows": rows}


# ----------------------------------------------------------------------
# Universal precedence rules
# ----------------------------------------------------------------------

UNIVERSAL_RULES = [
    "Operands (id, numbers, any non-operator terminal) have the highest "
    "priority: operator < operand and operand > operator.",
    "$ has the lowest priority: $ < everything and everything > $.",
    "Operator against operator: the higher priority gets > when it is on "
    "the left and < when it is on the right.",
    "Same priority (for example + and -): use > (left to right).",
    "Brackets: ( = ), ( < anything inside it, anything inside > ), "
    "operator < ( and ) > operator.",
]


def _decide(a, b, cls, priority):
    """The universal rule's answer for (row a, column b), or None."""

    operators = set(cls["operators"])
    operands = set(cls["operands"])
    opening, closing = cls["open"], cls["close"]
    pairs = set(cls["brackets"])

    if a == END_MARKER and b == END_MARKER:
        return None
    if a == END_MARKER:
        return "<", "$ has the lowest priority"
    if b == END_MARKER:
        return ">", "$ has the lowest priority"

    if a in opening and b in closing:
        if (a, b) in pairs:
            return "=", "a bracket pair"
        return None
    if a in opening:
        return "<", "everything after an opening bracket starts a new " \
                    "group"
    if b in opening:
        if a in closing:
            return ">", "a closing bracket ends its group first"
        if a in operators:
            return "<", "an opening bracket starts a group"
        return None
    if a in closing:
        return ">", "a closing bracket ends its group first"
    if b in closing:
        return ">", "everything inside is reduced before the closing " \
                    "bracket"

    if a in operands and b in operands:
        return None
    if a in operands and b in operators:
        return ">", "operands have the highest priority"
    if a in operators and b in operands:
        return "<", "operands have the highest priority"

    if a in operators and b in operators:
        pa, pb = priority.get(a, 0), priority.get(b, 0)
        if pa > pb:
            return ">", f"'{a}' has higher priority than '{b}'"
        if pa < pb:
            return "<", f"'{a}' has lower priority than '{b}'"
        return ">", "same priority: left to right (>)"

    return None


def resolve_precedence(grammar, precedence_result):
    """Apply the universal rules to the conflict cells only.

    A conflict cell is resolved only when the rule's answer is one of the
    relations the cell already holds. Otherwise the cell stays a conflict
    and is reported, never guessed.
    """

    cls = classify_terminals(grammar)
    ranking = rank_operators(grammar, cls)

    relations = {pair: set(rels)
                 for pair, rels in precedence_result["relations"].items()}
    decisions, unresolved = [], []

    for conflict in precedence_result.get("conflicts", []):
        pair = tuple(conflict["pair"])
        held = set(conflict["relations"])
        answer = _decide(pair[0], pair[1], cls, ranking["priority"])

        if answer is not None and answer[0] in held:
            relations[pair] = {answer[0]}
            decisions.append({
                "pair": pair, "held": sorted(held),
                "chosen": answer[0], "reason": answer[1],
            })
        else:
            unresolved.append({"pair": pair, "relations": sorted(held)})

    resolved = {
        "relations": relations,
        "conflicts": unresolved,
        "valid": not unresolved,
    }

    return {
        "classification": cls,
        "ranking": ranking,
        "decisions": decisions,
        "unresolved": unresolved,
        "precedence_result": resolved,
        "table_result": generate_operator_precedence_table(
            grammar, resolved),
    }


# ----------------------------------------------------------------------
# Adjacent non-terminals
# ----------------------------------------------------------------------

def adjacent_pairs(grammar):
    """Productions that have two non-terminals side by side."""

    nts = set(grammar.non_terminals)
    found = []
    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            if any(rhs[i] in nts and rhs[i + 1] in nts
                   for i in range(len(rhs) - 1)):
                found.append((lhs, list(rhs)))
    return found


def _grammar_text(productions, order):
    return "\n".join(
        f"{lhs} -> " + " | ".join(" ".join(rhs) for rhs in productions[lhs])
        for lhs in order if productions.get(lhs)
    )


def substitute_adjacent_nonterminals(grammar, max_rounds=40,
                                     max_productions=400):
    """Replace adjacent non-terminals by their alternatives.

    E -> T T with T -> a | c becomes E -> a a | a c | c a | c c.
    The original grammar object is left untouched.
    """

    nts = set(grammar.non_terminals)
    pairs = adjacent_pairs(grammar)

    result = {"needed": bool(pairs), "success": False, "grammar": None,
              "steps": [], "removed": [], "errors": []}

    if not pairs:
        result["success"] = True
        result["grammar"] = grammar
        return result

    if any("ε" in rhs for alts in grammar.productions.values()
           for rhs in alts):
        result["errors"] = [
            "The grammar has an ε-production. Substitution cannot give an "
            "operator grammar while an ε remains, so remove the "
            "ε-productions first."]
        return result

    productions = {lhs: [list(r) for r in alts]
                   for lhs, alts in grammar.productions.items()}
    order = list(grammar.productions.keys())

    for _ in range(max_rounds):
        target = None
        for lhs in order:
            for rhs in productions[lhs]:
                for i in range(len(rhs) - 1):
                    if rhs[i] in nts and rhs[i + 1] in nts:
                        target = (lhs, rhs, i)
                        break
                if target:
                    break
            if target:
                break

        if target is None:
            break

        lhs, rhs, i = target
        left, right = rhs[i], rhs[i + 1]
        new = []
        for a in productions[left]:
            for b in productions[right]:
                new.append(rhs[:i] + a + b + rhs[i + 2:])

        updated = []
        for r in productions[lhs]:
            if r is rhs:
                for n in new:
                    if n not in updated:
                        updated.append(n)
            elif r not in updated:
                updated.append(r)
        productions[lhs] = updated

        result["steps"].append({
            "non_terminal": lhs,
            "production": _prod(lhs, rhs),
            "left": left, "right": right,
            "replaced_by": [" ".join(n) for n in new],
        })

        if sum(len(a) for a in productions.values()) > max_productions:
            break
    else:
        pass

    still = [(lhs, r) for lhs in order for r in productions[lhs]
             if any(r[i] in nts and r[i + 1] in nts
                    for i in range(len(r) - 1))]

    if still:
        result["errors"] = [
            "Substitution does not end: the adjacent non-terminals keep "
            "reappearing (for example from " + result["steps"][0]["production"]
            + "). This happens when an adjacent non-terminal is recursive, "
            "as in S -> S S."]
        result["steps"] = []
        return result

    reachable, stack = {grammar.start_symbol}, [grammar.start_symbol]
    while stack:
        for r in productions[stack.pop()]:
            for s in r:
                if s in nts and s not in reachable:
                    reachable.add(s)
                    stack.append(s)

    result["removed"] = [n for n in order if n not in reachable]
    kept = [n for n in order if n in reachable]
    new_grammar = Grammar(_grammar_text(productions, kept))

    if new_grammar.errors:
        result["errors"] = list(new_grammar.errors)
        return result

    result["success"] = True
    result["grammar"] = new_grammar
    return result


# ----------------------------------------------------------------------
# The Operator Precedence preparation pipeline used by Stage 6
# ----------------------------------------------------------------------

def operator_precedence_pipeline(grammar):
    """Original grammar -> (substitution) -> relations -> universal rules.

    Returns what happened at each stage and the final verdict. It never
    replaces the OP result the analyzer already produced; it only reports
    what would be needed to make the grammar usable.
    """

    out = {"substitution": None, "grammar": grammar, "prepared": None,
           "vt": None, "precedence": None, "resolution": None,
           "verdict": None, "reason": "", "errors": []}

    work = grammar
    substitution = substitute_adjacent_nonterminals(grammar)
    out["substitution"] = substitution

    if substitution["needed"]:
        if not substitution["success"]:
            out["verdict"] = "Not compatible"
            out["reason"] = " ".join(substitution["errors"])
            out["errors"] = list(substitution["errors"])
            return out
        work = substitution["grammar"]

    out["grammar"] = work
    prepared = prepare_operator_precedence_grammar(work)
    out["prepared"] = prepared

    if not prepared.get("valid", False):
        out["verdict"] = "Not compatible"
        out["errors"] = list(prepared.get("errors") or [])
        out["reason"] = (out["errors"] or ["Not an operator grammar."])[0]
        return out

    op_grammar = prepared["grammar"]
    out["grammar"] = op_grammar
    vt = calculate_firstvt_lastvt(op_grammar)
    precedence = build_operator_precedence_relations(op_grammar, vt)
    out["vt"], out["precedence"] = vt, precedence

    if precedence["valid"]:
        out["verdict"] = "Compatible"
        out["reason"] = ("Every terminal pair has at most one relation"
                         + (" after the adjacent non-terminals were "
                            "substituted." if substitution["needed"]
                            else "."))
        return out

    resolution = resolve_precedence(op_grammar, precedence)
    out["resolution"] = resolution

    if resolution["unresolved"]:
        out["verdict"] = "Not compatible"
        out["reason"] = (
            f"{len(resolution['unresolved'])} conflict(s) could not be "
            "decided by the universal rules.")
    else:
        out["verdict"] = "Compatible"
        out["reason"] = (
            f"{len(resolution['decisions'])} conflicting cell(s) were "
            "decided by the universal precedence rules (declared, not "
            "found in the grammar).")
    return out
