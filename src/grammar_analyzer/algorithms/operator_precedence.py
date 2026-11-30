"""Operator-precedence grammar preparation and parsing algorithms.

This module contains algorithm logic only. It does not import or depend on
the graphical user interface.
"""

import pandas as pd

from grammar_analyzer.core.grammar import Grammar, tokenize_input_string
from grammar_analyzer.core.parse_status import (
    STEP_LIMIT_MESSAGE, internal_error_message, step_limit)


# ============================================================
# HANDLE AMBIGUITY (SHARED RIGHT-HAND SIDES)
#
# An operator-precedence parser reduces a handle found on a stack whose
# terminals decide the shifts and reductions; the non-terminals carry no
# context. The handle must therefore identify exactly ONE production.
# Two productions with the same right-hand side but different left-hand
# sides (A -> a and B -> a) cannot be told apart, so such a grammar is
# rejected instead of letting the parser pick whichever comes first.
#
# The parser also lets a non-terminal in a handle stand for the
# non-terminal it can be promoted to through unit productions (F -> T).
# Two productions that can match the same handle that way are equally
# ambiguous, so they are reported too.
#
# The parser and the compatibility checks both call this function, so
# they always agree.
# ============================================================

def find_ambiguous_handles(grammar):
    """List pairs of productions the parser could not tell apart.

    Each item is {"kind", "productions", "message"}, where kind is
    "same_rhs" (identical right-hand sides) or "unit_overlap" (different
    right-hand sides that can match one handle through unit productions).
    Productions with no terminal (unit productions) are never matched
    against a handle, so they are not compared.
    """

    non_terminals = set(grammar.non_terminals)

    # parents[c] = non-terminals that c can be promoted to in one step.
    parents = {nt: set() for nt in non_terminals}

    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            if len(rhs) == 1 and rhs[0] in non_terminals:
                parents[rhs[0]].add(lhs)

    # promotable[h] = h and every non-terminal h can be promoted to.
    promotable = {}

    for nt in non_terminals:
        reached, pending = {nt}, [nt]
        while pending:
            for parent in parents.get(pending.pop(), ()):
                if parent not in reached:
                    reached.add(parent)
                    pending.append(parent)
        promotable[nt] = reached

    productions = []
    seen = set()

    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            key = (lhs, tuple(rhs))
            if key in seen or "ε" in rhs:
                continue
            seen.add(key)
            if any(symbol not in non_terminals for symbol in rhs):
                productions.append(key)

    def one_handle_fits_both(first, second):
        for a, b in zip(first, second):
            a_nt, b_nt = a in non_terminals, b in non_terminals
            if a_nt != b_nt:
                return False
            if not a_nt:
                if a != b:
                    return False
            elif not any(a in reach and b in reach
                         for reach in promotable.values()):
                return False
        return True

    found = []

    for i, (lhs1, rhs1) in enumerate(productions):
        for lhs2, rhs2 in productions[i + 1:]:

            if len(rhs1) != len(rhs2) or not one_handle_fits_both(rhs1, rhs2):
                continue

            first_text = f"{lhs1} -> {' '.join(rhs1)}"
            second_text = f"{lhs2} -> {' '.join(rhs2)}"

            if rhs1 == rhs2:
                kind = "same_rhs"
                message = (
                    f"Two productions share the right-hand side "
                    f"{' '.join(rhs1)}: {first_text} and {second_text}."
                )
            else:
                kind = "unit_overlap"
                message = (
                    f"Productions {first_text} and {second_text} can match "
                    f"the same handle through unit productions."
                )

            found.append({
                "kind": kind,
                "productions": [(lhs1, list(rhs1)), (lhs2, list(rhs2))],
                "message": message,
            })

    return found


# ============================================================
# CELL 18: OPERATOR PRECEDENCE GRAMMAR PREPARATION
# ============================================================

def prepare_operator_precedence_grammar(grammar):

    errors = []
    messages = []

    # --------------------------------------------------------
    # STEP 1: CHECK ORIGINAL GRAMMAR
    # --------------------------------------------------------

    if grammar.errors:
        return {
            "valid": False,
            "errors": list(grammar.errors),
            "messages": messages,
            "grammar": None,
            "transformed": False
        }

    messages.append("Original grammar received without modification.")

    # --------------------------------------------------------
    # STEP 2: CHECK FOR EPSILON PRODUCTIONS
    # --------------------------------------------------------

    for lhs, alternatives in grammar.productions.items():

        for rhs in alternatives:

            if "ε" in rhs:
                errors.append(
                    f"Epsilon production found: {lhs} -> {' '.join(rhs)}. "
                    "Operator precedence grammar does not allow epsilon productions."
                )

    if errors:
        return {
            "valid": False,
            "errors": errors,
            "messages": messages,
            "grammar": None,
            "transformed": False
        }

    # --------------------------------------------------------
    # STEP 3: DETECT OPERATOR NON-TERMINAL PATTERN
    #
    # Example:
    # E -> E A E | ( E ) | id
    # A -> + | *
    #
    # A is a helper non-terminal containing operators.
    # --------------------------------------------------------

    expression_symbol = None
    operator_symbol = None
    operator_terminals = set()

    for lhs, alternatives in grammar.productions.items():

        for rhs in alternatives:

            for index in range(1, len(rhs) - 1):

                previous_symbol = rhs[index - 1]
                middle_symbol = rhs[index]
                next_symbol = rhs[index + 1]

                if (
                    previous_symbol == next_symbol
                    and previous_symbol in grammar.non_terminals
                    and middle_symbol in grammar.non_terminals
                ):

                    helper_alternatives = grammar.productions.get(
                        middle_symbol, []
                    )

                    if (
                        helper_alternatives
                        and all(
                            len(alt) == 1
                            and alt[0] not in grammar.non_terminals
                            and alt[0] != "ε"
                            for alt in helper_alternatives
                        )
                    ):

                        expression_symbol = previous_symbol
                        operator_symbol = middle_symbol

                        operator_terminals = {
                            alt[0] for alt in helper_alternatives
                        }

                        break

            if expression_symbol is not None:
                break

        if expression_symbol is not None:
            break

    # --------------------------------------------------------
    # STEP 4: TRANSFORM THE EXPRESSION GRAMMAR
    # --------------------------------------------------------

    transformed = False
    prepared_text = grammar.grammar_text

    if expression_symbol is not None:

        messages.append(
            f"Operator helper non-terminal detected: {operator_symbol}"
        )

        messages.append(
            "Operator alternatives: "
            + ", ".join(sorted(operator_terminals))
        )

        # This first version supports conventional + and *
        if not {"+", "*"}.issubset(operator_terminals):

            return {
                "valid": False,
                "errors": [
                    "Automatic precedence transformation currently "
                    "requires both + and * operators."
                ],
                "messages": messages,
                "grammar": None,
                "transformed": False
            }

        # Find a terminal used as an operand, such as id.
        operand = None
        has_parentheses = False

        for rhs in grammar.productions.get(expression_symbol, []):

            if (
                len(rhs) == 1
                and rhs[0] not in grammar.non_terminals
                and rhs[0] not in operator_terminals
                and rhs[0] != "ε"
            ):
                operand = rhs[0]
                break

            if rhs == ["(", expression_symbol, ")"]:
                has_parentheses = True

        if operand is None:

            return {
                "valid": False,
                "errors": [
                    "Could not identify an operand terminal "
                    "such as id in the expression grammar."
                ],
                "messages": messages,
                "grammar": None,
                "transformed": False
            }

        # Choose helper names that do not collide with existing symbols.
        used_symbols = set(grammar.non_terminals)

        def choose_symbol(base):
            candidate = base
            counter = 1

            while candidate in used_symbols:
                candidate = f"{base}_{counter}"
                counter += 1

            used_symbols.add(candidate)
            return candidate

        term_symbol = choose_symbol("T")
        factor_symbol = choose_symbol("F")

        # Build a separate precedence-aware grammar.
        lines = []

        if grammar.start_symbol != expression_symbol:
            lines.append(
                f"{grammar.start_symbol} -> {expression_symbol}"
            )

        lines.append(
            f"{expression_symbol} -> "
            f"{expression_symbol} + {term_symbol} | {term_symbol}"
        )

        lines.append(
            f"{term_symbol} -> "
            f"{term_symbol} * {factor_symbol} | {factor_symbol}"
        )

        if has_parentheses:
            lines.append(
                f"{factor_symbol} -> "
                f"( {expression_symbol} ) | {operand}"
            )
        else:
            lines.append(
                f"{factor_symbol} -> {operand}"
            )

        prepared_text = "\n".join(lines)
        transformed = True

        messages.append(
            "The ambiguous expression pattern was converted "
            "into a precedence-aware grammar."
        )

        messages.append(
            "Multiplication (*) has higher precedence than addition (+)."
        )

        messages.append(
            "Parentheses are preserved for grouped expressions."
            if has_parentheses
            else "No parentheses production was found."
        )

    # --------------------------------------------------------
    # STEP 5: CREATE A SEPARATE GRAMMAR OBJECT
    # --------------------------------------------------------

    operator_grammar = Grammar(prepared_text)

    if operator_grammar.errors:

        return {
            "valid": False,
            "errors": list(operator_grammar.errors),
            "messages": messages,
            "grammar": None,
            "transformed": transformed
        }

    # --------------------------------------------------------
    # STEP 6: OPERATOR GRAMMAR CONDITIONS
    #
    # 1. No epsilon productions.
    # 2. No adjacent non-terminals in a RHS.
    # --------------------------------------------------------

    for lhs, alternatives in operator_grammar.productions.items():

        for rhs in alternatives:

            if "ε" in rhs:
                errors.append(
                    f"Epsilon production is not allowed: "
                    f"{lhs} -> {' '.join(rhs)}"
                )
                continue

            for index in range(len(rhs) - 1):

                first_symbol = rhs[index]
                second_symbol = rhs[index + 1]

                if (
                    first_symbol in operator_grammar.non_terminals
                    and second_symbol in operator_grammar.non_terminals
                ):

                    errors.append(
                        f"Adjacent non-terminals found in "
                        f"{lhs} -> {' '.join(rhs)}"
                    )

    # Two productions that the parser could not tell apart (for example
    # A -> a and B -> a) are reported after the structural errors.
    handle_conflicts = find_ambiguous_handles(operator_grammar)

    errors.extend(conflict["message"] for conflict in handle_conflicts)

    if errors:

        return {
            "valid": False,
            "errors": errors,
            "messages": messages,
            "grammar": operator_grammar,
            "transformed": transformed,
            "handle_conflicts": handle_conflicts
        }

    messages.append("No epsilon productions found.")
    messages.append("No adjacent non-terminals found.")
    messages.append("No two productions can match the same handle.")
    messages.append("Operator grammar structural validation successful.")

    return {
        "valid": True,
        "errors": [],
        "messages": messages,
        "grammar": operator_grammar,
        "transformed": transformed
    }


# ============================================================
# CELL 19: FIRSTVT AND LASTVT CALCULATION
# ============================================================

def calculate_firstvt_lastvt(grammar):

    non_terminals = set(grammar.non_terminals)

    firstvt = {
        nt: set() for nt in non_terminals
    }

    lastvt = {
        nt: set() for nt in non_terminals
    }

    # --------------------------------------------------------
    # STEP 1: CALCULATE FIRSTVT
    # --------------------------------------------------------

    changed = True

    while changed:

        changed = False

        for lhs, alternatives in grammar.productions.items():

            for rhs in alternatives:

                if not rhs:
                    continue

                first_symbol = rhs[0]

                # Rule 1:
                # A -> a ...
                if first_symbol not in non_terminals:

                    if first_symbol not in firstvt[lhs]:
                        firstvt[lhs].add(first_symbol)
                        changed = True

                else:

                    # Rule 2:
                    # A -> B a ...
                    if len(rhs) >= 2:

                        second_symbol = rhs[1]

                        if second_symbol not in non_terminals:

                            if second_symbol not in firstvt[lhs]:
                                firstvt[lhs].add(second_symbol)
                                changed = True

                    # Rule 3:
                    # A -> B ...
                    for terminal in firstvt[first_symbol]:

                        if terminal not in firstvt[lhs]:
                            firstvt[lhs].add(terminal)
                            changed = True

    # --------------------------------------------------------
    # STEP 2: CALCULATE LASTVT
    # --------------------------------------------------------

    changed = True

    while changed:

        changed = False

        for lhs, alternatives in grammar.productions.items():

            for rhs in alternatives:

                if not rhs:
                    continue

                last_symbol = rhs[-1]

                # Rule 1:
                # A -> ... a
                if last_symbol not in non_terminals:

                    if last_symbol not in lastvt[lhs]:
                        lastvt[lhs].add(last_symbol)
                        changed = True

                else:

                    # Rule 2:
                    # A -> ... a B
                    if len(rhs) >= 2:

                        second_last_symbol = rhs[-2]

                        if second_last_symbol not in non_terminals:

                            if second_last_symbol not in lastvt[lhs]:
                                lastvt[lhs].add(second_last_symbol)
                                changed = True

                    # Rule 3:
                    # A -> ... B
                    for terminal in lastvt[last_symbol]:

                        if terminal not in lastvt[lhs]:
                            lastvt[lhs].add(terminal)
                            changed = True

    return {
        "FIRSTVT": firstvt,
        "LASTVT": lastvt
    }


# ============================================================
# CELL 20: OPERATOR PRECEDENCE RELATION GENERATOR
# ============================================================

# Operator precedence and associativity used to resolve the conflicts that
# an ambiguous operator grammar produces (lab manual, Section 3.4).
#
#   * A larger number means higher precedence.
#   * "id" has the highest precedence and "$" the lowest; their relations
#     come straight from the grammar, so they need no entry here.
#   * Operators missing from this table cannot be ranked, so a conflict
#     involving them is reported instead of being guessed.
OPERATOR_PRECEDENCE = {
    "+": 1, "-": 1,
    "*": 2, "/": 2, "%": 2,
    "^": 3, "**": 3,
}

# Every operator is left-associative unless listed here.
RIGHT_ASSOCIATIVE_OPERATORS = {"^", "**"}


def resolve_precedence_conflict(stack_op, input_op, relation_set):
    """Resolve one conflicting table cell using precedence/associativity.

    stack_op is the terminal on top of the stack (table row) and input_op
    is the next input terminal (table column).

    Returns (relation, reason), or (None, reason) when the cell cannot be
    resolved by precedence and associativity alone.
    """

    if not set(relation_set) <= {"<", ">"}:
        return None, "the cell contains a relation other than < and >"

    stack_level = OPERATOR_PRECEDENCE.get(stack_op)
    input_level = OPERATOR_PRECEDENCE.get(input_op)

    if stack_level is None or input_level is None:
        unknown = stack_op if stack_level is None else input_op
        return None, f"no precedence is defined for '{unknown}'"

    if stack_level > input_level:
        return ">", f"stack '{stack_op}' has higher precedence than '{input_op}'"

    if stack_level < input_level:
        return "<", f"incoming '{input_op}' has higher precedence than '{stack_op}'"

    # Equal precedence: decide by associativity.
    stack_right = stack_op in RIGHT_ASSOCIATIVE_OPERATORS
    input_right = input_op in RIGHT_ASSOCIATIVE_OPERATORS

    if stack_right != input_right:
        return None, (
            f"'{stack_op}' and '{input_op}' have equal precedence but "
            "different associativity"
        )

    if stack_right:
        return "<", f"'{stack_op}' and '{input_op}' are right-associative (shift)"

    return ">", f"'{stack_op}' and '{input_op}' are left-associative (reduce first)"


def build_operator_precedence_relations(grammar, vt_result):

    non_terminals = set(grammar.non_terminals)

    firstvt = vt_result["FIRSTVT"]
    lastvt = vt_result["LASTVT"]

    # Each terminal pair can have one or more relations.
    relations = {}

    def add_relation(first, second, relation):

        pair = (first, second)

        if pair not in relations:
            relations[pair] = set()

        relations[pair].add(relation)

    # --------------------------------------------------------
    # STEP 1: EXAMINE EACH PRODUCTION
    # --------------------------------------------------------

    for lhs, alternatives in grammar.productions.items():

        for rhs in alternatives:

            for i in range(len(rhs) - 1):

                first = rhs[i]
                second = rhs[i + 1]

                first_is_terminal = first not in non_terminals
                second_is_terminal = second not in non_terminals

                # Rule 1:
                # a b  =>  a = b
                if first_is_terminal and second_is_terminal:

                    add_relation(first, second, "=")

                # Rule 2:
                # a B  =>  a < FIRSTVT(B)
                elif first_is_terminal and not second_is_terminal:

                    for terminal in firstvt[second]:
                        add_relation(first, terminal, "<")

                # Rule 3:
                # B a  =>  LASTVT(B) > a
                elif not first_is_terminal and second_is_terminal:

                    for terminal in lastvt[first]:
                        add_relation(terminal, second, ">")

            # ------------------------------------------------
            # STEP 2: HANDLE THE a B b PATTERN
            # ------------------------------------------------

            for i in range(len(rhs) - 2):

                first = rhs[i]
                middle = rhs[i + 1]
                last = rhs[i + 2]

                if (
                    first not in non_terminals
                    and middle in non_terminals
                    and last not in non_terminals
                ):

                    add_relation(first, last, "=")

    # --------------------------------------------------------
    # STEP 3: ADD END-MARKER RELATIONS
    # --------------------------------------------------------

    start_symbol = grammar.start_symbol

    for terminal in firstvt[start_symbol]:
        add_relation("$", terminal, "<")

    for terminal in lastvt[start_symbol]:
        add_relation(terminal, "$", ">")

    # --------------------------------------------------------
    # STEP 4: RESOLVE PRECEDENCE CONFLICTS
    #
    # An ambiguous grammar such as E -> E + E | E * E | id gives some
    # operator pairs both < and >. When both terminals are operators
    # with a known precedence, the cell is resolved by precedence and
    # associativity and only the chosen relation is stored. Cells with
    # a single relation (and blank cells) are never touched.
    # --------------------------------------------------------

    operators = set(OPERATOR_PRECEDENCE)

    conflicts = []
    resolved_conflicts = []

    for (first, second), relation_set in list(relations.items()):

        if len(relation_set) <= 1:
            continue

        original = sorted(relation_set)
        chosen = None
        reason = "only operator pairs can be resolved by precedence"

        if first in operators and second in operators:
            chosen, reason = resolve_precedence_conflict(
                first, second, relation_set
            )

        if chosen is None:

            conflicts.append({
                "pair": (first, second),
                "relations": original,
                "reason": reason
            })

        else:

            relations[(first, second)] = {chosen}

            resolved_conflicts.append({
                "pair": (first, second),
                "relations": original,
                "resolved": chosen,
                "reason": reason
            })

    return {
        "relations": relations,
        "conflicts": conflicts,
        "resolved_conflicts": resolved_conflicts,
        "valid": len(conflicts) == 0
    }


# ============================================================
# CELL 21: OPERATOR PRECEDENCE TABLE GENERATOR
# ============================================================

def generate_operator_precedence_table(grammar, precedence_result):

    if not precedence_result["valid"]:
        return {
            "valid": False,
            "table": None,
            "error": "Cannot generate table because precedence conflicts exist."
        }

    # Include the end marker.
    terminals = sorted(set(grammar.terminals) | {"$"})

    # Create an empty table.
    table = pd.DataFrame(
        "",
        index=terminals,
        columns=terminals
    )

    # Fill the table using calculated relations.
    for (first, second), relation_set in precedence_result["relations"].items():

        relation = "".join(sorted(relation_set))

        table.loc[first, second] = relation

    # $ compared with $ means the input is accepted.
    table.loc["$", "$"] = "Accept"

    return {
        "valid": True,
        "table": table,
        "error": None
    }


# cell 22
# ============================================================
# OPERATOR PRECEDENCE PARSER WITH BOTTOM-UP PARSE TREE
# ============================================================

def operator_precedence_parser(grammar, precedence_result, input_string):

    if not precedence_result["valid"]:
        return {
            "accepted": False,
            "message": "Cannot parse: precedence conflicts exist.",
            "trace": [],
            "parse_tree": None
        }

    # A handle must identify exactly one production. Never guess.
    handle_conflicts = find_ambiguous_handles(grammar)

    if handle_conflicts:
        return {
            "accepted": False,
            "message": (
                "Cannot parse: " + handle_conflicts[0]["message"]
                + " The parser cannot tell which production to reduce by."
            ),
            "trace": [],
            "parse_tree": None
        }

    relations = precedence_result["relations"]
    non_terminals = set(grammar.non_terminals)
    terminals = set(grammar.terminals)
    start_symbol = grammar.start_symbol

    # --------------------------------------------------------
    # STEP 1: PREPARE INPUT
    # --------------------------------------------------------

    # Same shared tokenizer as the other parsers: spaced input is split
    # on spaces, compact input (id+id) is matched against the grammar's
    # own terminals, longest first.
    tokens = tokenize_input_string(input_string, terminals)

    if tokens and tokens[-1] == "$":
        tokens.pop()

    if not tokens:
        return {
            "accepted": False,
            "message": "Input cannot be empty.",
            "trace": [],
            "parse_tree": None
        }

    unknown_tokens = [
        token for token in tokens
        if token not in terminals
    ]

    if unknown_tokens:
        return {
            "accepted": False,
            "message": f"Unknown input symbols: {unknown_tokens}",
            "trace": [],
            "parse_tree": None
        }

    tokens.append("$")

    # --------------------------------------------------------
    # STEP 2: BUILD UNIT-PRODUCTION RELATIONSHIPS
    # --------------------------------------------------------

    reverse_unit = {
        nt: set() for nt in non_terminals
    }

    for lhs, alternatives in grammar.productions.items():

        for rhs in alternatives:

            if len(rhs) == 1 and rhs[0] in non_terminals:
                reverse_unit[rhs[0]].add(lhs)

    def promotion_path(source, target):

        if source == target:
            return [source]

        queue = [[source]]
        visited = {source}

        while queue:

            path = queue.pop(0)
            current = path[-1]

            for parent in sorted(reverse_unit.get(current, set())):

                if parent in visited:
                    continue

                new_path = path + [parent]

                if parent == target:
                    return new_path

                visited.add(parent)
                queue.append(new_path)

        return None

    # --------------------------------------------------------
    # STEP 3: CREATE TREE NODE AND UNIT PROMOTION FUNCTIONS
    # --------------------------------------------------------

    def make_node(symbol, children=None):

        return {
            "symbol": symbol,
            "children": children if children is not None else []
        }

    def promote_tree(node, source, target):

        path = promotion_path(source, target)

        if path is None:
            return None

        # Create parent nodes for each unit production.
        # Example: F -> T -> E
        for parent in path[1:]:

            node = make_node(parent, [node])

        return node

    # --------------------------------------------------------
    # STEP 4: MATCH A HANDLE WITH A PRODUCTION
    # --------------------------------------------------------

    def match_handle(handle):
        """Return (lhs, rhs, children) for the ONE production that fits.

        Returns None when nothing fits and "ambiguous" when more than one
        distinct production fits; the first match is never chosen blindly.
        """

        matches = []

        for lhs, alternatives in grammar.productions.items():

            for rhs in alternatives:

                if len(rhs) != len(handle):
                    continue

                matched = True
                adjusted_children = []

                for current, expected in zip(handle, rhs):

                    if expected in non_terminals:

                        if current not in non_terminals:
                            matched = False
                            break

                        path = promotion_path(current, expected)

                        if path is None:
                            matched = False
                            break

                        adjusted_children.append(
                            path
                        )

                    elif current == expected:

                        adjusted_children.append(None)

                    else:

                        matched = False
                        break

                if matched and not any(
                    m[0] == lhs and m[1] == rhs for m in matches
                ):
                    matches.append((lhs, rhs, adjusted_children))

        if not matches:
            return None

        if len(matches) > 1:
            return "ambiguous"

        return matches[0]

    # --------------------------------------------------------
    # STEP 5: INITIALIZE PARSER
    # --------------------------------------------------------

    stack = ["$"]

    # Each stack symbol has a matching tree node.
    # The end marker has no tree node.
    tree_stack = [None]

    position = 0
    trace = []
    max_steps = step_limit(len(tokens), 500)

    def record(step, relation, action):

        trace.append({
            "Step": step,
            "Stack": " ".join(stack),
            "Input": " ".join(tokens[position:]),
            "Relation": relation,
            "Action": action
        })

    # --------------------------------------------------------
    # STEP 6: SHIFT AND REDUCE
    # --------------------------------------------------------

    for step in range(1, max_steps + 1):

        lookahead = tokens[position]

        # ----------------------------------------------------
        # STEP 6A: FINAL UNIT-PRODUCTION PROMOTION
        # ----------------------------------------------------

        if (
            lookahead == "$"
            and len(stack) == 2
            and stack[0] == "$"
            and stack[1] in non_terminals
        ):

            path = promotion_path(stack[1], start_symbol)

            if path is not None and len(path) > 1:

                source = stack[1]

                promoted_node = promote_tree(
                    tree_stack[-1],
                    source,
                    start_symbol
                )

                if promoted_node is None:
                    record(step, "unit", "ERROR: unit reduction failed")
                    return {
                        "accepted": False,
                        "message": internal_error_message(
                            "the unit reduction could not be applied."),
                        "trace": trace,
                        "parse_tree": None
                    }

                stack[-1] = start_symbol
                tree_stack[-1] = promoted_node

                record(
                    step,
                    "unit",
                    f"UNIT REDUCTION {' -> '.join(path)}"
                )

                continue

        # ----------------------------------------------------
        # STEP 6B: FIND RIGHTMOST TERMINAL
        # ----------------------------------------------------

        terminal_index = None

        for i in range(len(stack) - 1, -1, -1):

            if stack[i] in terminals or stack[i] == "$":
                terminal_index = i
                break

        if terminal_index is None:

            record(step, "-", "ERROR: No terminal found in stack")

            return {
                "accepted": False,
                "message": "Parsing failed: no terminal found.",
                "trace": trace,
                "parse_tree": None
            }

        top_terminal = stack[terminal_index]

        # ----------------------------------------------------
        # STEP 6C: ACCEPT CONDITION
        # ----------------------------------------------------

        if (
            stack == ["$", start_symbol]
            and lookahead == "$"
        ):

            record(step, "=", "ACCEPT")

            return {
                "accepted": True,
                "message": "Input accepted by Operator Precedence Parser.",
                "trace": trace,
                "parse_tree": tree_stack[-1]
            }

        # ----------------------------------------------------
        # STEP 6D: LOOK UP PRECEDENCE RELATION
        # ----------------------------------------------------

        relation_set = relations.get(
            (top_terminal, lookahead),
            set()
        )

        if len(relation_set) != 1:

            record(
                step,
                "undefined",
                f"ERROR: No unique precedence relation between "
                f"{top_terminal} and {lookahead}"
            )

            return {
                "accepted": False,
                "message": "Input rejected: undefined precedence relation.",
                "trace": trace,
                "parse_tree": None
            }

        relation = next(iter(relation_set))

        # ----------------------------------------------------
        # STEP 6E: SHIFT
        # ----------------------------------------------------

        if relation in {"<", "="}:

            if lookahead == "$":

                record(
                    step,
                    relation,
                    "ERROR: Cannot shift end marker"
                )

                return {
                    "accepted": False,
                    "message": "Input rejected: unexpected end of input.",
                    "trace": trace,
                    "parse_tree": None
                }

            stack.append(lookahead)

            # Every shifted terminal becomes a leaf node.
            tree_stack.append(
                make_node(lookahead)
            )

            position += 1

            record(
                step,
                relation,
                f"SHIFT {lookahead}"
            )

        # ----------------------------------------------------
        # STEP 6F: REDUCE
        # ----------------------------------------------------

        elif relation == ">":

            right_terminal_index = terminal_index
            boundary_index = None

            while True:

                previous_terminal_index = None

                for i in range(right_terminal_index - 1, -1, -1):

                    if stack[i] in terminals or stack[i] == "$":
                        previous_terminal_index = i
                        break

                if previous_terminal_index is None:
                    break

                left_terminal = stack[previous_terminal_index]
                right_terminal = stack[right_terminal_index]

                boundary_relation = relations.get(
                    (left_terminal, right_terminal),
                    set()
                )

                if "<" in boundary_relation:

                    boundary_index = previous_terminal_index
                    break

                right_terminal_index = previous_terminal_index

            if boundary_index is None:

                record(
                    step,
                    relation,
                    "ERROR: Could not find handle boundary"
                )

                return {
                    "accepted": False,
                    "message": "Input rejected: invalid handle boundary.",
                    "trace": trace,
                    "parse_tree": None
                }

            handle_start = boundary_index + 1
            handle = stack[handle_start:]

            match = match_handle(handle)

            if match == "ambiguous":

                record(
                    step,
                    relation,
                    f"ERROR: More than one production matches handle "
                    f"{' '.join(handle)}"
                )

                return {
                    "accepted": False,
                    "message": (
                        "Cannot parse: more than one production matches "
                        f"the handle {' '.join(handle)}."
                    ),
                    "trace": trace,
                    "parse_tree": None
                }

            if match is None:

                record(
                    step,
                    relation,
                    f"ERROR: No production matches handle "
                    f"{' '.join(handle)}"
                )

                return {
                    "accepted": False,
                    "message": "Input rejected: invalid handle.",
                    "trace": trace,
                    "parse_tree": None
                }

            lhs, rhs, adjusted_children = match

            # -----------------------------------------------
            # BUILD PARENT NODE DURING REDUCTION
            # -----------------------------------------------

            handle_nodes = tree_stack[handle_start:]

            reduction_children = []

            for current, expected, child_node, path in zip(
                handle,
                rhs,
                handle_nodes,
                adjusted_children
            ):

                if expected in non_terminals:

                    promoted_child = child_node

                    for parent in path[1:]:

                        promoted_child = make_node(
                            parent,
                            [promoted_child]
                        )

                    reduction_children.append(promoted_child)

                else:

                    reduction_children.append(child_node)

            new_tree_node = make_node(
                lhs,
                reduction_children
            )

            # -----------------------------------------------
            # UPDATE SYMBOL STACK AND TREE STACK
            # -----------------------------------------------

            stack = stack[:handle_start] + [lhs]

            tree_stack = (
                tree_stack[:handle_start] + [new_tree_node]
            )

            record(
                step,
                relation,
                f"REDUCE {' '.join(rhs)} -> {lhs}"
            )

        else:

            record(step, relation, "ERROR: Invalid relation")

            return {
                "accepted": False,
                "message": "Invalid precedence relation.",
                "trace": trace,
                "parse_tree": None
            }

    return {
        "accepted": False,
        "message": STEP_LIMIT_MESSAGE,
        "trace": trace,
        "parse_tree": None
    }