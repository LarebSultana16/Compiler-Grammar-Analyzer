"""Event layer for the live parse-tree player.

The events are rebuilt from the trace that the real parser already returns
(Stack / Input / Action columns), so no parsing decision is made here and
the parser code is not touched. For an accepted parse the rebuilt tree is
identical to the tree the parser returned (the tests check this).

Currently supported: LL(1) table-driven parsing.

Public function:
    build_ll1_events(grammar, trace_df) -> dict | None

The returned dictionary is plain JSON-friendly data:

    {
      "tokens":  ["a", "c", "$"],
      "nodes":   [{"id", "sym", "kind", "parent", "children",
                   "born", "done", "final"}, ...],
      "events":  [{"step", "kind", "node", "created", "production",
                   "lookahead", "stack", "pos", "title", "text"}, ...],
      "accepted": bool
    }

Node "kind" is "nt" (non-terminal), "t" (terminal) or "eps".
"born" is the event index at which the node appears in the tree and
"done" the event index at which it is finished (matched / expanded /
error); "final" is its end state: "expanded", "matched", "epsilon",
"error" or "pending" (never reached).
"""

EPSILON_NAMES = {"ε", "epsilon", "Epsilon", "EPSILON", "eps", "λ"}


def _is_epsilon(symbols):
    return not symbols or (len(symbols) == 1 and symbols[0] in EPSILON_NAMES)


def build_ll1_events(grammar, trace_df):
    """Rebuild tree-growth events from an LL(1) trace. None if impossible."""

    if trace_df is None or len(trace_df) == 0:
        return None

    rows = trace_df.to_dict("records")

    for needed in ("Stack", "Input", "Action"):
        if needed not in rows[0]:
            return None

    non_terminals = set(grammar.non_terminals)

    first_input = str(rows[0]["Input"]).split()
    tokens = list(first_input)

    nodes = []

    def new_node(symbol, parent, born):

        if symbol in EPSILON_NAMES:
            kind = "eps"
        elif symbol in non_terminals:
            kind = "nt"
        else:
            kind = "t"

        node = {
            "id": len(nodes),
            "sym": symbol,
            "kind": kind,
            "parent": parent,
            "children": [],
            "born": born,
            "done": None,
            "final": "pending",
        }
        nodes.append(node)

        if parent is not None:
            nodes[parent]["children"].append(node["id"])

        return node["id"]

    root = new_node(grammar.start_symbol, None, 0)

    stack = [root]  # node ids; the "$" marker is shown separately

    def stack_symbols():
        return ["$"] + [nodes[i]["sym"] for i in stack]

    events = [{
        "step": 0,
        "kind": "start",
        "node": root,
        "created": [],
        "production": None,
        "lookahead": tokens[0] if tokens else "$",
        "stack": stack_symbols(),
        "pos": 0,
        "title": "Start",
        "text": (
            f"The parser pushes $ and the start symbol {grammar.start_symbol} "
            f"onto the stack. The tree starts as a single root node "
            f"{grammar.start_symbol}. The first lookahead token is "
            f"{tokens[0] if tokens else '$'}."
        ),
    }]

    accepted = False

    for row in rows:

        action = str(row["Action"]).strip()
        remaining = str(row["Input"]).split()
        pos = max(0, len(tokens) - len(remaining))
        lookahead = remaining[0] if remaining else "$"
        index = len(events)

        if action.startswith("Apply "):

            production = action[len("Apply "):].strip()
            lhs, _, rhs = production.partition("->")
            lhs = lhs.strip()
            rhs_symbols = rhs.strip().split()

            if not stack or nodes[stack[-1]]["sym"] != lhs:
                raise ValueError(
                    f"Trace is inconsistent: expected {lhs} on top of the "
                    f"stack at step {row.get('Step')}."
                )

            target = stack.pop()
            nodes[target]["done"] = index
            nodes[target]["final"] = "expanded"

            created = []

            if _is_epsilon(rhs_symbols):

                child = new_node("ε", target, index)
                nodes[child]["done"] = index
                nodes[child]["final"] = "epsilon"
                created.append(child)

                kind = "epsilon"
                title = f"Expand {lhs} to ε"
                text = (
                    f"Top of stack is {lhs} and the lookahead is "
                    f"{lookahead}. The table entry M[{lhs}, {lookahead}] is "
                    f"{production}, so {lhs} derives the empty string. An ε "
                    f"leaf is added under {lhs} and nothing is pushed."
                )

            else:

                for symbol in rhs_symbols:
                    created.append(new_node(symbol, target, index))

                stack.extend(reversed(created))

                kind = "expand"
                title = f"Expand {lhs}"
                text = (
                    f"Top of stack is {lhs} and the lookahead is "
                    f"{lookahead}. The table entry M[{lhs}, {lookahead}] is "
                    f"{production}. {lhs} is popped and its right-hand side "
                    f"is pushed in reverse so that {rhs_symbols[0]} is on "
                    f"top. The children {', '.join(rhs_symbols)} are added "
                    f"to the tree."
                )

            events.append({
                "step": index,
                "kind": kind,
                "node": target,
                "created": created,
                "production": production,
                "lookahead": lookahead,
                "stack": stack_symbols(),
                "pos": pos,
                "title": title,
                "text": text,
            })

        elif action.startswith("Match "):

            symbol = action[len("Match "):].strip()

            if not stack or nodes[stack[-1]]["sym"] != symbol:
                raise ValueError(
                    f"Trace is inconsistent: expected {symbol} on top of the "
                    f"stack at step {row.get('Step')}."
                )

            target = stack.pop()
            nodes[target]["done"] = index
            nodes[target]["final"] = "matched"

            events.append({
                "step": index,
                "kind": "match",
                "node": target,
                "created": [],
                "production": None,
                "lookahead": lookahead,
                "stack": stack_symbols(),
                "pos": pos + 1,
                "title": f"Match {symbol}",
                "text": (
                    f"The terminal {symbol} on top of the stack equals the "
                    f"lookahead token {lookahead}. It is popped, the input "
                    f"pointer moves one token forward and the leaf {symbol} "
                    f"is marked as matched."
                ),
            })

        elif action == "ACCEPT":

            accepted = True

            events.append({
                "step": index,
                "kind": "accept",
                "node": None,
                "created": [],
                "production": None,
                "lookahead": lookahead,
                "stack": stack_symbols(),
                "pos": pos,
                "title": "Accept",
                "text": (
                    "Both the stack and the input are down to $. The input "
                    "string is accepted and the parse tree is complete."
                ),
            })

        elif action.startswith("ERROR"):

            target = stack[-1] if stack else None

            if target is not None:
                nodes[target]["done"] = index
                nodes[target]["final"] = "error"

            events.append({
                "step": index,
                "kind": "error",
                "node": target,
                "created": [],
                "production": None,
                "lookahead": lookahead,
                "stack": stack_symbols(),
                "pos": pos,
                "title": "Error",
                "text": (
                    action.replace("ERROR:", "").strip()
                    + ". The parser stops and the input string is rejected. "
                    "The tree shows how far the parse got."
                ),
            })

        else:
            raise ValueError(f"Unknown LL(1) trace action: {action!r}")

    return {
        "tokens": tokens,
        "nodes": nodes,
        "events": events,
        "accepted": accepted,
    }


def events_to_tree(payload):
    """Rebuild the nested {"symbol", "children"} dictionary (for tests)."""

    nodes = payload["nodes"]

    def build(node_id):
        node = nodes[node_id]
        return {
            "symbol": node["sym"],
            "children": [build(child) for child in node["children"]],
        }

    return build(0)


# ======================================================================
# Recursive Descent with backtracking
# ======================================================================
#
# The parser (recursive_descent.py) reports what it does through an
# optional `event_sink`. This builder replays that raw stream into a
# timeline: every node has a birth step, an optional removal step and a
# list of (step, state) changes, so the player can show nodes being added
# and then undone while the parser backtracks.
#
# Node states: "trying" (a call that is still being worked on), "done"
# (a complete result was found), "failed", "matched", "epsilon", "error".


def build_rd_events(raw_events, accepted_tree=None):
    """Turn the raw RD sink stream into player data. None if empty."""

    if not raw_events or raw_events[0].get("kind") != "start":
        return None

    tokens = list(raw_events[0]["tokens"])
    shown_tokens = tokens + ["$"]

    nodes = []
    events = []
    id_map = {}          # parser node id -> builder node id
    auto_remove = []     # mismatch nodes vanish at the next visible event
    accepted = False

    def cur():
        return len(events)

    def make(symbol, kind, parent, state, cached=False):

        node = {
            "id": len(nodes),
            "sym": symbol,
            "kind": kind,
            "parent": parent,
            "children": [],
            "born": cur(),
            "removed": None,
            "states": [[cur(), state]],
            "cached": cached,
            "prod": None,
        }
        nodes.append(node)

        if parent is not None:
            nodes[parent]["children"].append(node["id"])

        return node["id"]

    def remove(node_id):

        node = nodes[node_id]

        if node["removed"] is None:
            node["removed"] = cur()

        for child in node["children"]:
            remove(child)

    def clear_children(node_id):
        for child in nodes[node_id]["children"]:
            remove(child)

    def set_state(node_id, state):
        nodes[node_id]["states"].append([cur(), state])

    def materialize(tree, parent):
        """Create nodes for a cached subtree (shown all at once)."""

        symbol = tree["symbol"]

        if symbol == "ε":
            kind, state = "eps", "epsilon"
        elif tree.get("children") or "production" in tree:
            kind, state = "nt", "done"
        else:
            kind, state = "t", "matched"

        node_id = make(symbol, kind, parent, state)

        for child in tree.get("children", []):
            materialize(child, node_id)

        return node_id

    def path_for(node_id):

        chain = []

        while node_id is not None:
            node = nodes[node_id]
            if node["kind"] == "nt":
                chain.append(node["prod"] or node["sym"])
            node_id = node["parent"]

        return list(reversed(chain))

    def add_event(kind, node_id, title, text, pos, production=None):

        for victim in auto_remove:
            remove(victim)
        auto_remove.clear()

        events.append({
            "step": len(events),
            "kind": kind,
            "node": node_id,
            "production": production,
            "pos": min(pos, len(tokens)),
            "stack": path_for(node_id) if node_id is not None else [],
            "title": title,
            "text": text,
        })

    def look(pos):
        return tokens[pos] if pos < len(tokens) else "$"

    add_event(
        "start", None, "Start",
        "Parsing starts. The parser will call the start symbol at input "
        "position 0 and try its alternatives from left to right. When an "
        "alternative fails, the tree is undone and the next one is tried.",
        0,
    )

    def bid(parser_id):
        return id_map.get(parser_id)

    for e in raw_events[1:]:

        kind = e["kind"]

        if kind == "call":

            parent = bid(e["parent"]) if e["parent"] is not None else None
            id_map[e["node"]] = make(e["symbol"], "nt", parent, "trying")

        elif kind == "retract":

            node_id = bid(e["node"])

            if node_id is not None:
                remove(node_id)

        elif kind == "done":

            node_id = bid(e["node"])
            if node_id is not None:
                set_state(node_id, "done")

        elif kind == "memo":

            node_id = bid(e["node"])
            clear_children(node_id)
            nodes[node_id]["cached"] = True
            set_state(node_id, "done")

            for child in e["tree"].get("children", []):
                materialize(child, node_id)

            sym = nodes[node_id]["sym"]
            add_event(
                "memo", node_id, f"Reuse saved result for {sym}",
                f"{sym} was already parsed from input position {e['pos']}, "
                f"so the parser reuses the saved (memoized) result instead "
                f"of trying its alternatives again. The saved subtree "
                f"appears at once and the input pointer jumps to "
                f"position {e['end']}.",
                e["end"],
            )

        elif kind == "try":

            node_id = bid(e["node"])
            clear_children(node_id)
            nodes[node_id]["prod"] = e["production"]
            set_state(node_id, "trying")

            sym = nodes[node_id]["sym"]
            add_event(
                "try", node_id,
                f"Try {sym}, alternative {e['alt']} of {e['of']}",
                f"At input position {e['pos']} (lookahead {look(e['pos'])}) "
                f"the parser tries {e['production']}. Its symbols are "
                f"attempted from left to right and each one that succeeds "
                f"is added to the tree.",
                e["pos"], e["production"],
            )

        elif kind == "match":

            node_id = make(e["symbol"], "t", bid(e["parent"]), "matched")
            id_map[e["node"]] = node_id

            add_event(
                "match", node_id, f"Match '{e['symbol']}'",
                f"The input token at position {e['pos']} is "
                f"'{e['symbol']}', which is exactly what the production "
                f"expects. The leaf is added and the pointer moves "
                f"forward. If something later fails, this leaf is removed "
                f"again.",
                e["pos"] + 1,
            )

        elif kind == "mismatch":

            node_id = make(e["symbol"], "t", bid(e["parent"]), "error")
            id_map[e["node"]] = node_id

            add_event(
                "mismatch", node_id, f"Expected '{e['symbol']}'",
                f"The production expects '{e['symbol']}' but the input has "
                f"'{e['found']}' at position {e['pos']}. This alternative "
                f"cannot continue, so the parser will backtrack.",
                e["pos"],
            )

            auto_remove.append(node_id)

        elif kind == "epsilon":

            node_id = make("ε", "eps", bid(e["parent"]), "epsilon")
            id_map[e["node"]] = node_id

            add_event(
                "epsilon", node_id, "Apply ε",
                "The empty production is used. An ε leaf is added and no "
                "input is consumed.",
                e["pos"],
            )

        elif kind == "backtrack":

            node_id = bid(e["node"])
            sym = nodes[node_id]["sym"]

            # Nothing is removed here: the parser resumes the same child
            # calls, and each node is removed by its own "retract" event
            # as its call finishes.

            if e["reason"] == "failed":

                set_state(node_id, "failed")
                text = (
                    f"Alternative {e['alt']} of {sym} failed. Everything it "
                    f"added to the tree is removed. The parser moves on to "
                    f"the next alternative, or gives up on {sym} if there "
                    f"is none."
                )
                title = f"Backtrack: {sym} alternative {e['alt']} failed"

            else:

                set_state(node_id, "trying")
                text = (
                    f"Alternative {e['alt']} of {sym} found a result, but "
                    f"the rest of the parse could not be completed with it. "
                    f"The parser asks {sym} for another way to match; parts "
                    f"of its subtree are replaced as its inner calls try "
                    f"their next alternatives."
                )
                title = f"Backtrack into {sym}"

            add_event("backtrack", node_id, title, text, e["pos"])

        elif kind == "blocked":

            node_id = bid(e["node"])
            set_state(node_id, "error")
            sym = nodes[node_id]["sym"]

            add_event(
                "blocked", node_id, f"Blocked: {sym} loops",
                f"{sym} was called again at the same position without "
                f"consuming any input (left recursion). The call is "
                f"blocked to avoid an infinite loop.",
                e["pos"],
            )

        elif kind == "depth_error":

            node_id = bid(e["node"])
            if node_id is not None:
                set_state(node_id, "error")

            add_event(
                "error", node_id, "Maximum depth reached",
                "The recursion became too deep, so this branch is abandoned.",
                e["pos"],
            )

        elif kind == "extra":

            add_event(
                "extra", 0 if nodes else None, "Extra input remains",
                f"The start symbol matched only part of the input; "
                f"{len(tokens) - e['pos']} token(s) are left over. That is "
                f"not a full parse, so the parser backtracks to look for a "
                f"different one.",
                e["pos"],
            )

        elif kind == "accept":

            accepted = True

            add_event(
                "accept", None, "Accept",
                "The whole input has been consumed by one complete parse. "
                "The tree on the left is the final parse tree.",
                e["pos"],
            )

        elif kind == "reject":

            add_event(
                "reject", None, "Reject",
                "Every alternative of the start symbol has been tried and "
                "none of them matches the whole input.",
                e["pos"],
            )

    return {
        "mode": "dynamic",
        "tokens": shown_tokens,
        "nodes": nodes,
        "events": events,
        "accepted": accepted,
        "labels": {
            "stack_title": "Active call path",
            "stack_hint": "Innermost call first. Each line shows the "
                          "alternative currently being tried.",
        },
    }


def _node_visible(node, step):
    return node["born"] <= step and (
        node["removed"] is None or step < node["removed"]
    )


def visible_tree(payload, step):
    """Tree as the player shows it at a step (mirrors the JS logic)."""

    nodes = payload["nodes"]

    def build(node_id):
        node = nodes[node_id]
        return {
            "symbol": node["sym"],
            "children": [
                build(c) for c in node["children"]
                if _node_visible(nodes[c], step)
            ],
        }

    if not nodes or not _node_visible(nodes[0], step):
        return None

    return build(0)


def strip_production(tree):
    """Parser trees carry an extra "production" key; drop it to compare."""

    if tree is None:
        return None

    return {
        "symbol": tree["symbol"],
        "children": [strip_production(c) for c in tree["children"]],
    }


# ======================================================================
# LR(0) / SLR(1) (bottom-up)
# ======================================================================
#
# Rebuilt from the trace only (lr.py is not touched). Every SHIFT creates a
# leaf; every REDUCE creates a parent that adopts the top k nodes of the
# forest. Nothing is ever removed, but a node's parent changes from "none"
# to the reduced symbol, so each node carries a "pars" timeline of
# [step, parent id or None].


def build_lr_events(trace_df, algorithm="LR"):
    """Rebuild bottom-up tree-growth events from an LR trace."""

    if trace_df is None or len(trace_df) == 0:
        return None

    rows = trace_df.to_dict("records")

    for needed in ("Stack", "Input", "Action"):
        if needed not in rows[0]:
            return None

    tokens = str(rows[0]["Input"]).split()

    nodes = []
    forest = []          # root node ids, left to right (= symbol stack)
    events = []
    accepted = False

    def make(symbol, kind, state):

        index = len(events)

        node = {
            "id": len(nodes),
            "sym": symbol,
            "kind": kind,
            "parent": None,
            "children": [],
            "born": index,
            "removed": None,
            "states": [[index, state]],
            "pars": [[index, None]],
            "cached": False,
        }
        nodes.append(node)

        return node["id"]

    def adopt(parent_id, child_ids, index):

        for child in child_ids:
            nodes[child]["parent"] = parent_id
            nodes[child]["pars"].append([index, parent_id])

        nodes[parent_id]["children"] = list(child_ids)

    def stack_items(text):
        return str(text).split()

    def add_event(kind, node_id, title, text, pos, stack_text,
                  production=None, related=None):

        events.append({
            "step": len(events),
            "kind": kind,
            "node": node_id,
            "related": related or [],
            "forest": list(forest),
            "production": production,
            "pos": min(pos, len(tokens)),
            "stack": stack_items(stack_text),
            "title": title,
            "text": text,
        })

    add_event(
        "start", None, "Start",
        f"{algorithm} reads the input from left to right. It builds the "
        f"tree from the bottom up: every SHIFT pushes a token as a leaf, "
        f"and every REDUCE gives the top symbols a new parent.",
        0, str(rows[0]["Stack"]),
    )

    for number, row in enumerate(rows):

        action = str(row["Action"]).strip()
        remaining = str(row["Input"]).split()
        pos = max(0, len(tokens) - len(remaining))
        lookahead = remaining[0] if remaining else "$"

        # the stack AFTER this action is the stack shown on the next row
        after = (
            rows[number + 1]["Stack"] if number + 1 < len(rows)
            else row["Stack"]
        )

        if action.startswith("SHIFT"):

            head, _, state_part = action.partition(", go to state")
            token = head[len("SHIFT"):].strip()
            state = state_part.strip()

            node_id = make(token, "t", "matched")
            forest.append(node_id)

            add_event(
                "shift", node_id, f"Shift {token}",
                f"The table says to shift on {token} in the current state. "
                f"{token} is pushed onto the stack together with state "
                f"{state}, and a new leaf appears in the tree. It has no "
                f"parent yet, because a reduction must claim it first.",
                pos + 1, after,
            )

        elif action.startswith("REDUCE"):

            production = action[len("REDUCE using"):].strip()
            lhs, _, rhs = production.partition("->")
            lhs = lhs.strip()
            rhs_symbols = rhs.strip().split()
            is_eps = _is_epsilon(rhs_symbols)
            count = 0 if is_eps else len(rhs_symbols)

            if count > len(forest):
                raise ValueError(
                    f"Trace is inconsistent: cannot reduce {production}."
                )

            children = forest[len(forest) - count:] if count else []

            if [nodes[c]["sym"] for c in children] != (
                [] if is_eps else rhs_symbols
            ):
                raise ValueError(
                    f"Trace is inconsistent: top of stack does not match "
                    f"{production}."
                )

            index = len(events)
            parent_id = make(lhs, "nt", "done")

            if is_eps:
                eps_id = make("ε", "eps", "epsilon")
                children_for_node = [eps_id]
            else:
                children_for_node = children

            adopt(parent_id, children_for_node, index)

            del forest[len(forest) - count:]
            forest.append(parent_id)

            if is_eps:
                text = (
                    f"{production}: the right side is empty, so nothing is "
                    f"popped. {lhs} is pushed right away, and an ε leaf is "
                    f"added under it."
                )
            else:
                text = (
                    f"The top {count} stack symbol"
                    f"{'s' if count != 1 else ''} ({' '.join(rhs_symbols)}) "
                    f"match the right side of {production}. They are popped "
                    f"and replaced by {lhs}. In the tree, {lhs} becomes the "
                    f"parent of those nodes (outlined)."
                )

            add_event(
                "reduce", parent_id, f"Reduce to {lhs}", text,
                pos, after, production, related=children,
            )

        elif action == "ACCEPT":

            accepted = True

            add_event(
                "accept", forest[-1] if forest else None, "Accept",
                "The input is fully consumed and the stack holds just the "
                "start symbol. The nodes have joined into one parse tree.",
                pos, row["Stack"],
            )

        elif action.startswith("ERROR"):

            add_event(
                "error", None, "Error",
                action.replace("ERROR:", "").strip()
                + f". The state on top of the stack has no action for the "
                f"lookahead {lookahead}, so the input is rejected. The "
                f"pieces built so far are left as they are.",
                pos, row["Stack"],
            )

        else:
            raise ValueError(f"Unknown LR trace action: {action!r}")

    return {
        "mode": "dynamic",
        "bottom_up": True,
        "tokens": tokens,
        "nodes": nodes,
        "events": events,
        "accepted": accepted,
        "labels": {
            "stack_title": "Parser stack (states and symbols)",
            "stack_hint": "Top of the stack is first. States and symbols "
                          "alternate.",
        },
    }


def visible_forest(payload, step):
    """Forest of nested nodes at a step, left to right (mirrors the JS)."""

    nodes = payload["nodes"]

    def parent_at(node):
        result = None
        for index, parent in node["pars"]:
            if index <= step:
                result = parent
        return result

    def build(node_id):
        return {
            "symbol": nodes[node_id]["sym"],
            "children": [
                build(c) for c in nodes[node_id]["children"]
                if nodes[c]["born"] <= step and parent_at(nodes[c]) == node_id
            ],
        }

    return [build(i) for i in payload["events"][step]["forest"]]


def drop_epsilon_leaves(tree):
    """Parser trees have no ε leaf for LR reductions; remove ours."""

    return {
        "symbol": tree["symbol"],
        "children": [
            drop_epsilon_leaves(c) for c in tree["children"]
            if c["symbol"] != "ε" or c["children"]
        ],
    }


def _unit_promotion_paths(grammar):
    """Return a function path(source, target) over unit productions.

    This mirrors the search the Operator Precedence parser itself uses
    (breadth first, parents in sorted order), so the chain F -> T -> E
    that the parser inserts silently can be drawn step by step.
    """

    non_terminals = set(grammar.non_terminals)
    reverse_unit = {nt: set() for nt in non_terminals}

    for lhs, alternatives in grammar.productions.items():
        for rhs in alternatives:
            if len(rhs) == 1 and rhs[0] in non_terminals:
                reverse_unit[rhs[0]].add(lhs)

    def path(source, target):

        if source == target:
            return [source]

        queue = [[source]]
        visited = {source}

        while queue:
            current_path = queue.pop(0)
            for parent in sorted(reverse_unit.get(current_path[-1], set())):
                if parent in visited:
                    continue
                new_path = current_path + [parent]
                if parent == target:
                    return new_path
                visited.add(parent)
                queue.append(new_path)

        return None

    return path


def build_op_events(grammar, trace_df):
    """Rebuild bottom-up tree-growth events from an Operator Precedence trace.

    `grammar` is the grammar the parser ran on. The parser records its
    stack AFTER every action. Unit promotions (a reduction that needs a T
    but finds an F) are not in the trace, so they are re-derived from the
    grammar and drawn as part of the same step.
    """

    if trace_df is None or len(trace_df) == 0:
        return None

    rows = trace_df.to_dict("records")

    for needed in ("Stack", "Input", "Action"):
        if needed not in rows[0]:
            return None

    path_of = _unit_promotion_paths(grammar)
    non_terminals = set(grammar.non_terminals)

    # the full token list: every shifted token plus what was left at the end
    shifted = [
        str(r["Action"]).strip()[len("SHIFT"):].strip()
        for r in rows if str(r["Action"]).strip().startswith("SHIFT")
    ]
    tokens = shifted + str(rows[-1]["Input"]).split()

    nodes = []
    forest = []
    events = []
    accepted = False

    def make(symbol, kind, state):
        index = len(events)
        node = {
            "id": len(nodes), "sym": symbol, "kind": kind, "parent": None,
            "children": [], "born": index, "removed": None,
            "states": [[index, state]], "pars": [[index, None]],
            "cached": False,
        }
        nodes.append(node)
        return node["id"]

    def adopt(parent_id, child_ids, index):
        for child in child_ids:
            nodes[child]["parent"] = parent_id
            nodes[child]["pars"].append([index, parent_id])
        nodes[parent_id]["children"] = list(child_ids)

    def promote(node_id, path, index):
        """Wrap node_id in the unit-production chain path[1:]."""
        for symbol in path[1:]:
            parent_id = make(symbol, "nt", "done")
            adopt(parent_id, [node_id], index)
            node_id = parent_id
        return node_id

    def add_event(kind, node_id, title, text, pos, stack_text,
                  production=None, related=None):
        events.append({
            "step": len(events), "kind": kind, "node": node_id,
            "related": related or [], "forest": list(forest),
            "production": production, "pos": min(pos, len(tokens)),
            "stack": str(stack_text).split(), "title": title, "text": text,
        })

    add_event(
        "start", None, "Start",
        "The parser keeps a stack of symbols, starting with $. It compares "
        "the top terminal on the stack with the next input token. < or = "
        "means shift; > means a handle is on top and must be reduced. The "
        "tree grows from the bottom up: every SHIFT adds a leaf, and every "
        "REDUCE gives the handle a new parent.",
        0, "$",
    )

    for row in rows:

        action = str(row["Action"]).strip()
        relation = str(row.get("Relation", "")).strip()
        remaining = str(row["Input"]).split()
        pos = max(0, len(tokens) - len(remaining))
        rel_text = f" (relation {relation})" if relation in ("<", "=", ">") else ""

        if action.startswith("SHIFT"):

            token = action[len("SHIFT"):].strip()
            node_id = make(token, "t", "matched")
            forest.append(node_id)

            add_event(
                "shift", node_id, f"Shift {token}",
                f"The precedence relation{rel_text} lets the parser shift. "
                f"{token} goes onto the stack and a new leaf appears. It has "
                f"no parent yet; a later reduction will claim it.",
                pos, row["Stack"],
            )

        elif action.startswith("REDUCE"):

            body = action[len("REDUCE"):].strip()
            rhs_text, _, lhs = body.rpartition(" -> ")
            lhs = lhs.strip()
            rhs_symbols = rhs_text.split()
            count = len(rhs_symbols)

            if count == 0 or count > len(forest):
                raise ValueError(f"Trace is inconsistent: cannot reduce {body}.")

            taken = forest[len(forest) - count:]
            index = len(events)
            children = []
            promoted = []

            for node_id, expected in zip(taken, rhs_symbols):

                current = nodes[node_id]["sym"]

                if expected in non_terminals:
                    path = path_of(current, expected)
                    if path is None:
                        raise ValueError(
                            f"Trace is inconsistent: {current} cannot "
                            f"become {expected}."
                        )
                    if len(path) > 1:
                        promoted.append(" -> ".join(reversed(path)))
                    children.append(promote(node_id, path, index))
                elif current != expected:
                    raise ValueError(
                        f"Trace is inconsistent: expected {expected}, "
                        f"found {current}."
                    )
                else:
                    children.append(node_id)

            parent_id = make(lhs, "nt", "done")
            adopt(parent_id, children, index)

            del forest[len(forest) - count:]
            forest.append(parent_id)

            production = f"{lhs} -> {rhs_text}"
            text = (
                f"The relation{rel_text} says the handle "
                f"{' '.join(rhs_symbols)} is on top of the stack. It is "
                f"popped and replaced by {lhs}, which becomes the parent of "
                f"those nodes."
            )
            if promoted:
                text += (
                    " Unit productions were applied first so each symbol "
                    "has the right type: " + "; ".join(promoted) + "."
                )

            add_event(
                "reduce", parent_id, f"Reduce to {lhs}", text,
                pos, row["Stack"], production, related=taken,
            )

        elif action.startswith("UNIT REDUCTION"):

            chain = [s.strip() for s in action[len("UNIT REDUCTION"):].split("->")]
            index = len(events)
            top = promote(forest[-1], chain, index)
            forest[-1] = top

            add_event(
                "reduce", top, f"Unit reduction to {chain[-1]}",
                f"Only one non-terminal is left and the input is finished, "
                f"but it is not the start symbol. Unit productions "
                f"({' -> '.join(reversed(chain))}) lift it to {chain[-1]}.",
                pos, row["Stack"], related=[],
            )

        elif action == "ACCEPT":

            accepted = True
            add_event(
                "accept", forest[-1] if forest else None, "Accept",
                "The stack is $ and the start symbol, and the input is "
                "finished. The nodes have joined into one parse tree.",
                pos, row["Stack"],
            )

        elif action.startswith("ERROR"):

            add_event(
                "error", None, "Error",
                action.replace("ERROR:", "").strip()
                + ". The input is rejected. The pieces built so far are "
                "left as they are.",
                pos, row["Stack"],
            )

        else:
            raise ValueError(f"Unknown Operator Precedence action: {action!r}")

    return {
        "mode": "dynamic",
        "bottom_up": True,
        "tokens": tokens,
        "nodes": nodes,
        "events": events,
        "accepted": accepted,
        "labels": {
            "stack_title": "Parser stack",
            "stack_hint": "Top of the stack is first. $ marks the bottom.",
        },
    }
