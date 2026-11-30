"""LR(0) and SLR(1) construction and parsing logic.

This module contains computation only; UI and notebook display code belongs
in the GUI/presentation layer.
"""

import pandas as pd
from grammar_analyzer.core.grammar import tokenize_input_string
from grammar_analyzer.core.parse_status import (
    STEP_LIMIT_MESSAGE, internal_error_message, step_limit)

from grammar_analyzer.core.first_follow import (
    calculate_first,
    calculate_follow
)




def normalize_lr0_rhs(rhs):
    """
    Convert an epsilon production into an empty RHS.
    This is the standard representation used by LR parsers.
    """
    if rhs == ["ε"] or rhs == ("ε",):
        return tuple()

    return tuple(rhs)


def augment_grammar(grammar):
    """
    Add a new start production:
    S_AUG -> OriginalStartSymbol
    """

    augmented_start = grammar.start_symbol + "_AUG"

    while augmented_start in grammar.non_terminals:
        augmented_start += "_"

    augmented_productions = {
        augmented_start: [[grammar.start_symbol]]
    }

    # Copy all original productions
    for lhs, alternatives in grammar.productions.items():
        augmented_productions[lhs] = [
            list(rhs) for rhs in alternatives
        ]

    return {
        "start_symbol": augmented_start,
        "productions": augmented_productions
    }


def generate_lr0_items(augmented_grammar):
    """
    Generate every possible LR(0) item.

    Item format:
    (left_hand_side, right_hand_side, dot_position)
    """

    items = []

    productions = augmented_grammar["productions"]

    for lhs, alternatives in productions.items():

        for rhs in alternatives:

            # Normalize epsilon into an empty RHS
            rhs = normalize_lr0_rhs(rhs)

            # Place the dot at every possible position
            for dot_position in range(len(rhs) + 1):

                item = (
                    lhs,
                    rhs,
                    dot_position
                )

                items.append(item)

    return items


def format_lr0_item(item):
    """
    Display an LR(0) item in readable form.
    """

    lhs, rhs, dot_position = item

    rhs_with_dot = list(rhs)
    rhs_with_dot.insert(dot_position, ".")

    return f"{lhs} -> {' '.join(rhs_with_dot)}"


def display_lr0_items(augmented_grammar, items):
    """
    Display the augmented grammar and generated LR(0) items.
    """

    print("=" * 65)
    print("AUGMENTED GRAMMAR")
    print("=" * 65)

    print("New Start Symbol:", augmented_grammar["start_symbol"])

    for lhs, alternatives in augmented_grammar["productions"].items():

        for rhs in alternatives:

            normalized_rhs = normalize_lr0_rhs(rhs)
            rhs_text = " ".join(normalized_rhs) if normalized_rhs else "ε"

            print(f"{lhs} -> {rhs_text}")

    print("\n" + "=" * 65)
    print("GENERATED LR(0) ITEMS")
    print("=" * 65)

    for number, item in enumerate(items, start=1):
        print(f"Item {number}: {format_lr0_item(item)}")

    print("\nTotal LR(0) Items:", len(items))


def get_lr0_symbols(augmented_grammar):

    productions = augmented_grammar["productions"]

    non_terminals = set(productions.keys())
    terminals = set()
    symbols = []

    for alternatives in productions.values():

        for rhs in alternatives:

            rhs = normalize_lr0_rhs(rhs)

            for symbol in rhs:

                if symbol not in non_terminals:
                    terminals.add(symbol)

                if symbol not in symbols:
                    symbols.append(symbol)

    return non_terminals, terminals, symbols


def lr0_closure(items, productions):
    """
    Add items for non-terminals appearing after the dot.
    """

    closure_set = set(items)

    changed = True

    while changed:

        changed = False

        for lhs, rhs, dot in list(closure_set):

            if dot < len(rhs):

                next_symbol = rhs[dot]

                if next_symbol in productions:

                    for production in productions[next_symbol]:

                        production = normalize_lr0_rhs(production)

                        new_item = (next_symbol, production, 0)

                        if new_item not in closure_set:

                            closure_set.add(new_item)
                            changed = True

    return frozenset(closure_set)


def lr0_goto(items, symbol, productions):
    """
    Move the dot over the given symbol and calculate closure.
    """

    moved_items = set()

    for lhs, rhs, dot in items:

        if dot < len(rhs) and rhs[dot] == symbol:

            moved_item = (lhs, rhs, dot + 1)

            moved_items.add(moved_item)

    if not moved_items:
        return frozenset()

    return lr0_closure(moved_items, productions)


def generate_lr0_states(augmented_grammar):
    """
    Generate the canonical collection of LR(0) item sets.
    """

    productions = augmented_grammar["productions"]

    start_symbol = augmented_grammar["start_symbol"]

    original_start = productions[start_symbol][0][0]

    # Initial item: S_AUG -> . S
    initial_item = (
        start_symbol,
        (original_start,),
        0
    )

    initial_state = lr0_closure(
        {initial_item},
        productions
    )

    states = [initial_state]

    transitions = {}

    non_terminals, terminals, symbols = get_lr0_symbols(
        augmented_grammar
    )

    index = 0

    while index < len(states):

        current_state = states[index]

        for symbol in symbols:

            new_state = lr0_goto(
                current_state,
                symbol,
                productions
            )

            if not new_state:
                continue

            if new_state not in states:

                states.append(new_state)

            target_index = states.index(new_state)

            transitions[(index, symbol)] = target_index

        index += 1

    return {
        "states": states,
        "transitions": transitions,
        "non_terminals": non_terminals,
        "terminals": terminals,
        "symbols": symbols
    }


def construct_lr0_parsing_tables(augmented_grammar, lr0_data):

    productions_dict = augmented_grammar["productions"]
    augmented_start = augmented_grammar["start_symbol"]

    states = lr0_data["states"]
    transitions = lr0_data["transitions"]

    # Store original productions with production numbers.
    # The augmented production is excluded from reductions.
    productions = []

    for lhs, alternatives in productions_dict.items():

        if lhs == augmented_start:
            continue

        for rhs in alternatives:

            rhs = normalize_lr0_rhs(rhs)

            productions.append((lhs, rhs))

    action_table = {}
    goto_table = {}
    conflicts = []

    terminals = set(lr0_data["terminals"])
    non_terminals = set(lr0_data["non_terminals"])

    terminals.add("$")

    # Initialize tables
    for state_number in range(len(states)):

        action_table[state_number] = {}
        goto_table[state_number] = {}

    # Build SHIFT and GOTO entries
    for (source, symbol), target in transitions.items():

        if symbol in terminals and symbol != "$":

            action_table[source][symbol] = ("shift", target)

        elif symbol in non_terminals:

            goto_table[source][symbol] = target

    # Build REDUCE and ACCEPT entries
    for state_number, state in enumerate(states):

        for lhs, rhs, dot in state:

            if dot != len(rhs):
                continue

            # Completed augmented production
            if lhs == augmented_start:

                entry = ("accept", None)

                existing = action_table[state_number].get("$")

                if existing is not None and existing != entry:

                    conflicts.append({
                        "state": state_number,
                        "symbol": "$",
                        "existing": existing,
                        "new": entry
                    })

                else:

                    action_table[state_number]["$"] = entry

            else:

                # Find the production number
                production_number = None

                for index, production in enumerate(productions):

                    if production == (lhs, rhs):

                        production_number = index
                        break

                if production_number is None:
                    continue

                # LR(0) reduction is entered under ALL terminals
                for terminal in terminals:

                    entry = ("reduce", production_number)

                    existing = action_table[state_number].get(terminal)

                    if existing is not None and existing != entry:

                        conflicts.append({
                            "state": state_number,
                            "symbol": terminal,
                            "existing": existing,
                            "new": entry
                        })

                    else:

                        action_table[state_number][terminal] = entry

    return {
        "action_table": action_table,
        "goto_table": goto_table,
        "productions": productions,
        "conflicts": conflicts,
        "is_lr0": len(conflicts) == 0
    }


def parse_lr(input_string, parsing_tables, algorithm_name="LR"):

    action_table = parsing_tables["action_table"]
    goto_table = parsing_tables["goto_table"]
    productions = parsing_tables["productions"]
    conflicts = parsing_tables["conflicts"]

    # Do not parse if conflicts exist
    if conflicts:
        return (
            pd.DataFrame(),
            False,
            f"{algorithm_name} parsing cannot proceed because conflicts exist.",
            None
        )

    # Prepare input
    known_terminals = {
        token
        for state_actions in action_table.values()
        for token in state_actions
        if token != "$"
    }
    input_tokens = tokenize_input_string(input_string, known_terminals)

    if input_tokens and input_tokens[-1] == "$":
        pass
    else:
        input_tokens.append("$")

    # Initialize parser stacks
    state_stack = [0]
    symbol_stack = []

    # Each symbol has a matching parse-tree node
    tree_stack = []

    position = 0
    step = 1
    trace = []

    max_steps = step_limit(len(input_tokens), 1000)

    while step <= max_steps:

        if position >= len(input_tokens):
            return (
                pd.DataFrame(trace),
                False,
                internal_error_message("unexpected end of input."),
                None
            )

        current_state = state_stack[-1]
        current_token = input_tokens[position]

        action = action_table.get(
            current_state, {}
        ).get(current_token)

        stack_parts = []
        for index, state in enumerate(state_stack):
            stack_parts.append(str(state))
            if index < len(symbol_stack):
                stack_parts.append(symbol_stack[index])
        stack_display = " ".join(stack_parts)

        remaining_input = " ".join(
            input_tokens[position:]
        )

        action_type = (
            action[0].lower()
            if action else None
        )

        # ----------------------------------------------------
        # ACCEPT
        # ----------------------------------------------------

        if action_type == "accept":

            trace.append({
                "Step": step,
                "Stack": stack_display,
                "Input": remaining_input,
                "Action": "ACCEPT"
            })

            parse_tree = (
                tree_stack[-1]
                if tree_stack
                else None
            )

            return (
                pd.DataFrame(trace),
                True,
                f"Input accepted by {algorithm_name}.",
                parse_tree
            )

        # ----------------------------------------------------
        # SHIFT
        # ----------------------------------------------------

        elif action_type == "shift":

            next_state = action[1]

            trace.append({
                "Step": step,
                "Stack": stack_display,
                "Input": remaining_input,
                "Action": (
                    f"SHIFT {current_token}, "
                    f"go to state {next_state}"
                )
            })

            symbol_stack.append(current_token)
            state_stack.append(next_state)

            # Create a leaf node for the shifted terminal
            tree_stack.append({
                "symbol": current_token,
                "children": []
            })

            position += 1

        # ----------------------------------------------------
        # REDUCE
        # ----------------------------------------------------

        elif action_type == "reduce":

            production_number = action[1]

            lhs, rhs = productions[production_number]

            rhs_length = len(rhs)

            rhs_text = (
                " ".join(rhs) if rhs else "ε"
            )

            trace.append({
                "Step": step,
                "Stack": stack_display,
                "Input": remaining_input,
                "Action": (
                    f"REDUCE using {lhs} -> {rhs_text}"
                )
            })

            # Check whether enough symbols are available
            if (
                len(symbol_stack) < rhs_length
                or len(state_stack) <= rhs_length
                or len(tree_stack) < rhs_length
            ):

                return (
                    pd.DataFrame(trace),
                    False,
                    internal_error_message("insufficient symbols for reduction."),
                    None
                )

            # -----------------------------------------------
            # COLLECT CHILDREN IN THEIR ORIGINAL ORDER
            # -----------------------------------------------

            if rhs_length > 0:

                children = tree_stack[-rhs_length:]

                del tree_stack[-rhs_length:]

                del symbol_stack[-rhs_length:]

                del state_stack[-rhs_length:]

            else:

                # Epsilon production has no children
                children = []

            # -----------------------------------------------
            # CREATE PARENT NODE
            # -----------------------------------------------

            parent_node = {
                "symbol": lhs,
                "children": children
            }

            tree_stack.append(parent_node)

            # -----------------------------------------------
            # PUSH LHS AND FIND GOTO STATE
            # -----------------------------------------------

            symbol_stack.append(lhs)

            previous_state = state_stack[-1]

            next_state = goto_table.get(
                previous_state, {}
            ).get(lhs)

            if next_state is None:

                return (
                    pd.DataFrame(trace),
                    False,
                    internal_error_message(
                        f"GOTO entry missing for {lhs} from state {previous_state}."),
                    None
                )

            state_stack.append(next_state)

        # ----------------------------------------------------
        # ERROR
        # ----------------------------------------------------

        else:

            trace.append({
                "Step": step,
                "Stack": stack_display,
                "Input": remaining_input,
                "Action": f"ERROR: No action for {current_token}"
            })

            return (
                pd.DataFrame(trace),
                False,
                f"Input rejected by {algorithm_name}.",
                None
            )

        step += 1

    return (
        pd.DataFrame(trace),
        False,
        STEP_LIMIT_MESSAGE,
        None
    )


# ------------------------------------------------------------
# LR(0) WRAPPER
# ------------------------------------------------------------

def parse_lr0(input_string, lr0_tables):

    return parse_lr(
        input_string,
        lr0_tables,
        "LR(0)"
    )


# ------------------------------------------------------------
# SLR(1) WRAPPER
# ------------------------------------------------------------

def parse_slr1(input_string, slr_tables):

    return parse_lr(
        input_string,
        slr_tables,
        "SLR(1)"
    )


def construct_slr1_parsing_tables(grammar, augmented_grammar, lr0_data):

    productions_dict = augmented_grammar["productions"]
    augmented_start = augmented_grammar["start_symbol"]

    states = lr0_data["states"]
    transitions = lr0_data["transitions"]

    # Calculate FIRST and FOLLOW sets
    first_sets = calculate_first(grammar)
    follow_sets = calculate_follow(grammar, first_sets)

    action_table = {}
    goto_table = {}
    conflicts = []

    # Prepare production list
    productions = []

    for lhs, alternatives in productions_dict.items():

        if lhs == augmented_start:
            continue

        for rhs in alternatives:
            rhs = normalize_lr0_rhs(rhs)
            productions.append((lhs, rhs))

    # Initialize table rows
    for state_id in range(len(states)):
        action_table[state_id] = {}
        goto_table[state_id] = {}

    # IMPORTANT: Correct order of returned values
    non_terminals, terminals, _ = get_lr0_symbols(augmented_grammar)

    terminals = set(terminals)
    non_terminals = set(non_terminals)

    terminals.add("$")

    # Add SHIFT and GOTO actions
    for (state_id, symbol), next_state in transitions.items():

        if symbol in terminals:

            action_table[state_id][symbol] = (
                "shift", next_state
            )

        elif symbol in non_terminals:

            goto_table[state_id][symbol] = next_state

    # Add REDUCE and ACCEPT actions
    for state_id, state_items in enumerate(states):

        for lhs, rhs, dot_position in state_items:

            # Check for completed item
            if dot_position != len(rhs):
                continue

            # Accept condition
            if lhs == augmented_start:

                new_action = ("accept",)
                terminal = "$"

                existing = action_table[state_id].get(terminal)

                if existing is None:
                    action_table[state_id][terminal] = new_action

                elif existing != new_action:
                    conflicts.append({
                        "state": state_id,
                        "symbol": terminal,
                        "existing": existing,
                        "new": new_action
                    })

                continue

            # Find production index
            production = (lhs, rhs)

            if production not in productions:
                continue

            production_number = productions.index(production)

            # SLR(1): Reduce only on FOLLOW(lhs)
            for terminal in follow_sets.get(lhs, set()):

                new_action = (
                    "reduce", production_number
                )

                existing = action_table[state_id].get(terminal)

                if existing is None:
                    action_table[state_id][terminal] = new_action

                elif existing != new_action:
                    conflicts.append({
                        "state": state_id,
                        "symbol": terminal,
                        "existing": existing,
                        "new": new_action
                    })

    # Determine SLR(1) compatibility
    is_slr1 = len(conflicts) == 0

    return {
        "action_table": action_table,
        "goto_table": goto_table,
        "productions": productions,
        "first_sets": first_sets,
        "follow_sets": follow_sets,
        "conflicts": conflicts,
        "is_slr1": is_slr1
    }


# STEP 2: FORMAT PARSING ACTIONS
