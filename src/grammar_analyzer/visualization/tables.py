
"""
Table visualization utilities for Compiler Grammar Analyzer.

This module handles the presentation of grammar-related tables.
It does not calculate parsing algorithms or modify grammar data.
"""

import pandas as pd
from html import escape


# ============================================================
# HELPER: DISPLAY HTML
# ============================================================

def _display_html(content):

    try:
        from IPython.display import display, HTML
        display(HTML(content))

    except ImportError:
        print(content)


# ============================================================
# HELPER: DISPLAY DATAFRAME
# ============================================================

def display_professional_table(dataframe):

    if dataframe is None:
        return

    styled = (
        dataframe.style
        .hide(axis="index")
        .set_properties(**{
            "text-align": "center",
            "padding": "10px",
            "border": "1px solid #cbd5e1",
            "white-space": "pre-wrap"
        })
        .set_table_styles([
            {
                "selector": "th",
                "props": [
                    ("background-color", "#1e3a8a"),
                    ("color", "white"),
                    ("text-align", "center"),
                    ("padding", "11px"),
                    ("border", "1px solid #cbd5e1")
                ]
            },
            {
                "selector": "td",
                "props": [
                    ("border", "1px solid #cbd5e1")
                ]
            },
            {
                "selector": "table",
                "props": [
                    ("width", "100%"),
                    ("border-collapse", "collapse"),
                    ("margin-bottom", "15px")
                ]
            }
        ])
    )

    try:
        from IPython.display import display
        display(styled)
    except ImportError:
        print(dataframe.to_string(index=False))


# ============================================================
# 1. GRAMMAR TABLE
# ============================================================

def display_grammar(grammar, heading="Grammar"):

    if grammar is None:
        return

    rows = []

    for lhs, alternatives in grammar.productions.items():

        rhs_text = [
            " ".join(rhs) if rhs else "ε"
            for rhs in alternatives
        ]

        rows.append({
            "Non-Terminal": lhs,
            "Productions": " | ".join(rhs_text)
        })

    _display_html(
        f"<h3>{escape(str(heading))}</h3>"
    )

    display_professional_table(pd.DataFrame(rows))


# ============================================================
# 2. FIRST AND FOLLOW TABLE
# ============================================================

def display_first_follow(first_sets, follow_sets):

    rows = []

    for nt in sorted(first_sets):

        rows.append({
            "Non-Terminal": nt,
            "FIRST": "{ " + ", ".join(
                sorted(first_sets[nt])
            ) + " }",
            "FOLLOW": "{ " + ", ".join(
                sorted(follow_sets.get(nt, set()))
            ) + " }"
        })

    _display_html("<h3>FIRST and FOLLOW Sets</h3>")

    display_professional_table(pd.DataFrame(rows))


# ============================================================
# 3. LL(1) PARSING TABLE
# ============================================================

def display_ll1_parsing_table(table, grammar):

    if table is None or grammar is None:
        return

    _display_html("<h3>LL(1) Parsing Table</h3>")

    terminals = (
        sorted(grammar.terminals - {"$"}) + ["$"]
    )

    non_terminals = sorted(grammar.non_terminals)

    rows = []

    for nt in non_terminals:

        row = {"Non-Terminal": nt}

        for terminal in terminals:

            production = table.get(nt, {}).get(terminal)

            if production is None:

                row[terminal] = "—"

            else:

                if isinstance(production, (list, tuple)):
                    rhs = (
                        " ".join(production)
                        if production else "ε"
                    )
                else:
                    rhs = str(production).strip()

                if (
                    rhs.startswith(nt + " ->")
                    or rhs.startswith(nt + " →")
                ):
                    row[terminal] = rhs
                else:
                    row[terminal] = f"{nt} -> {rhs}"

        rows.append(row)

    dataframe = pd.DataFrame(
        rows,
        columns=["Non-Terminal"] + terminals
    )

    display_professional_table(dataframe)


# ============================================================
# 4. LR ACTION FORMATTING
# ============================================================

def format_lr_action(action):

    if action is None:
        return "—"

    kind = action[0].lower()

    if kind == "shift":
        return f"S{action[1]}"

    if kind == "reduce":
        return f"R{action[1]}"

    if kind == "accept":
        return "Accept"

    return str(action)


# ============================================================
# 5. LR(0) AND SLR(1) TABLE DISPLAY
# ============================================================

def display_lr_table(parsing_tables, heading="LR Parsing Table"):

    if parsing_tables is None:
        return

    _display_html(
        f"<h3>{escape(str(heading))}</h3>"
    )

    action_table = parsing_tables["action_table"]
    goto_table = parsing_tables["goto_table"]

    states = sorted(
        action_table.keys(),
        key=lambda value: int(value)
    )

    action_symbols = sorted({
        symbol
        for row in action_table.values()
        for symbol in row
    })

    goto_symbols = sorted({
        symbol
        for row in goto_table.values()
        for symbol in row
    })

    rows = []

    for state in states:

        row = {"State": state}

        for symbol in action_symbols:

            row[symbol] = format_lr_action(
                action_table.get(state, {}).get(symbol)
            )

        for symbol in goto_symbols:

            value = goto_table.get(state, {}).get(symbol)

            row[symbol] = (
                "—" if value is None else int(value)
            )

        rows.append(row)

    columns = (
        ["State"] + action_symbols + goto_symbols
    )

    dataframe = pd.DataFrame(rows, columns=columns)

    display_professional_table(dataframe)

    _display_html("""
        <p><b>ACTION:</b> S = Shift, R = Reduce,
        Accept = Successful parsing.</p>
        <p><b>GOTO:</b> Shows the next state after a reduction.</p>
    """)

    # Numbered productions

    production_rows = []

    for number, (lhs, rhs) in enumerate(
        parsing_tables["productions"]
    ):

        production_rows.append({
            "Production Number": number,
            "Production": (
                f"{lhs} -> {' '.join(rhs) if rhs else 'ε'}"
            )
        })

    _display_html("<h4>Numbered Productions</h4>")

    display_professional_table(
        pd.DataFrame(production_rows)
    )

    # Conflicts

    conflicts = parsing_tables.get("conflicts", [])

    if conflicts:

        _display_html("""
            <p style='color:#dc2626;'>
            <b>Parsing conflicts detected:</b></p>
        """)

        display_professional_table(
            pd.DataFrame(conflicts)
        )

    else:

        _display_html("""
            <p style='color:#15803d;'>
            <b>No parsing conflicts detected.</b></p>
        """)


# ============================================================
# 6. SLR(1) ACTION FORMATTING
# ============================================================

def format_slr_action(action):

    if action is None:
        return "—"

    if action[0] == "Shift":
        return f"S{action[1]}"

    elif action[0] == "Reduce":
        return f"R{action[1]}"

    elif action[0] == "Accept":
        return "Accept"

    return str(action)


# ============================================================
# 7. SLR(1) PARSING TABLES
# ============================================================

def display_slr1_parsing_tables(slr1_tables):

    if slr1_tables is None:
        return

    _display_html("<h3>SLR(1) Parsing Table</h3>")

    # ACTION TABLE

    _display_html("<h4>ACTION TABLE</h4>")

    action_df = pd.DataFrame.from_dict(
        slr1_tables["action_table"],
        orient="index"
    )

    action_df = action_df.reindex(
        sorted(action_df.columns),
        axis=1
    )

    action_df = action_df.fillna("—")

    for column in action_df.columns:

        action_df[column] = action_df[column].apply(
            format_slr_action
        )

    action_df.index.name = "State"

    display_professional_table(
        action_df.reset_index()
    )

    # GOTO TABLE

    _display_html("<h4>GOTO TABLE</h4>")

    goto_df = pd.DataFrame.from_dict(
        slr1_tables["goto_table"],
        orient="index"
    )

    goto_df = goto_df.reindex(
        sorted(goto_df.columns),
        axis=1
    )

    goto_df = goto_df.fillna("—")

    goto_df.index.name = "State"

    display_professional_table(
        goto_df.reset_index()
    )

    # CONFLICT ANALYSIS

    _display_html("<h4>CONFLICT ANALYSIS</h4>")

    if slr1_tables["conflicts"]:

        conflict_df = pd.DataFrame(
            slr1_tables["conflicts"]
        )

        display_professional_table(conflict_df)

    else:

        _display_html(
            "<p style='color:#15803d;'>"
            "<b>No conflicts found.</b></p>"
        )

    # FINAL RESULT

    _display_html("<h4>SLR(1) RESULT</h4>")

    if slr1_tables["is_slr1"]:
        _display_html(
            "<p style='color:#15803d;'>"
            "<b>Grammar is SLR(1).</b></p>"
        )
    else:
        _display_html(
            "<p style='color:#dc2626;'>"
            "<b>Grammar is NOT SLR(1).</b></p>"
        )


# ============================================================
# 8. SLR(1) PRODUCTION NUMBERING
# ============================================================

def display_slr1_productions(slr1_tables):

    if slr1_tables is None:
        return

    _display_html("<h3>NUMBERED PRODUCTIONS</h3>")

    production_rows = []

    for index, (lhs, rhs) in enumerate(
        slr1_tables["productions"]
    ):

        rhs_text = " ".join(rhs) if rhs else "ε"

        production_rows.append({
            "Production Number": index,
            "Production": f"{lhs} → {rhs_text}"
        })

    display_professional_table(
        pd.DataFrame(production_rows)
    )


# ============================================================
# 9. OPERATOR PRECEDENCE TABLE DISPLAY
# ============================================================


def display_operator_precedence_table(result):

    if result is None:
        return

    _display_html(
        "<h3>Operator Precedence Table</h3>"
    )

    # Check whether the result is a dictionary
    if isinstance(result, dict):

        # Display error if the table is invalid
        if not result.get("valid", False):

            error = result.get("error", "Unknown error")

            _display_html(
                f"<p style='color:#dc2626;'><b>{escape(str(error))}</b></p>"
            )

            return

        # Extract the actual precedence table
        dataframe = result.get("table")

    else:
        dataframe = result

    # Convert dictionary to DataFrame if necessary
    if not isinstance(dataframe, pd.DataFrame):

        dataframe = pd.DataFrame(dataframe)

    # Display the table
    display_professional_table(dataframe)

    _display_html(
        "<p><b>Legend:</b> &lt; = Yields precedence, "
        "= = Equal precedence, "
        "&gt; = Takes precedence.</p>"
    )
