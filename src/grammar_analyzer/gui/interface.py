import html

import streamlit as st
import streamlit.components.v1 as components
import sys
from pathlib import Path
import pandas as pd

# ==================================================
# PROJECT PATH AND IMPORTS
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SRC_PATH = PROJECT_ROOT / "src"

if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar_by_algorithm

from grammar_analyzer.algorithms.ll1 import parse_ll1
from grammar_analyzer.visualization.events import (
    build_ll1_events,
    build_rd_events,
    build_lr_events,
    build_op_events
)
from grammar_analyzer.visualization.live_tree import build_live_tree_html
from grammar_analyzer.visualization.table_data import build_table_views
from grammar_analyzer.core.analysis_workspace import build_workspace
from grammar_analyzer.core.transformation_plan import (
    build_transformation_plan
)

from grammar_analyzer.algorithms.recursive_descent import (
    parse_recursive_descent_backtracking
)

from grammar_analyzer.algorithms.lr import (
    parse_lr0,
    parse_slr1
)

from grammar_analyzer.algorithms.operator_precedence import (
    operator_precedence_parser,
    prepare_operator_precedence_grammar
)

from grammar_analyzer.input_generator import generate_random_string
from grammar_analyzer.core.parse_status import (
    ACCEPTED, REJECTED, LIMIT, ERROR, parse_status)

from grammar_analyzer.gui.theme import THEME_CSS


# ==================================================
# PARSER NAMES (must match the names used by analyzer.py)
# ==================================================

PARSER_OPTIONS = [
    "LL(1) Table-Driven Parsing",
    "Recursive Descent with Backtracking",
    "LR(0)",
    "SLR(1)",
    "Operator Precedence Parsing"
]

ALGORITHM_INFO = [
    (
        "LL(1) Table-Driven Parsing",
        "Top-down",
        "Predictive parser driven by a table built from FIRST and "
        "FOLLOW sets. The tree grows from the root to the leaves."
    ),
    (
        "Recursive Descent with Backtracking",
        "Top-down",
        "Tries each alternative of a production and backs up when "
        "one fails. Works on grammars that are not LL(1)."
    ),
    (
        "LR(0)",
        "Bottom-up",
        "Shift-reduce parser using LR(0) item sets and no lookahead."
    ),
    (
        "SLR(1)",
        "Bottom-up",
        "Shift-reduce parser that uses FOLLOW sets to decide when "
        "to reduce."
    ),
    (
        "Operator Precedence Parsing",
        "Bottom-up",
        "Shift-reduce parser that compares precedence relations "
        "between terminals."
    ),
]

# (page id, sidebar label, Material icon)
NAV_ITEMS = [
    ("dashboard", "Dashboard", ":material/home:"),
    ("grammar_input", "Grammar Input", ":material/edit_note:"),
    ("grammar_analysis", "Grammar Analysis", ":material/settings:"),
    ("first_follow", "FIRST & FOLLOW Sets",
     ":material/format_list_bulleted:"),
    ("firstvt_lastvt", "FIRSTVT & LASTVT Sets", ":material/layers:"),
    ("parsing_table", "Parsing Table", ":material/table_chart:"),
    ("input_parsing", "Input String Parsing", ":material/play_arrow:"),
    ("tree", "Tree Visualization", ":material/account_tree:"),
    ("results", "Algorithm Results", ":material/bar_chart:"),
]

PAGE_IDS = [item[0] for item in NAV_ITEMS]


# ==================================================
# SMALL HTML HELPERS (presentation only)
# ==================================================

def esc(value):
    return html.escape(str(value))


def inject_theme():

    st.markdown(
        f"<style>{THEME_CSS}</style>",
        unsafe_allow_html=True
    )


def page_header(icon, title, subtitle=""):

    st.markdown(
        '<div class="page-head">'
        f'<div class="badge">{esc(icon)}</div>'
        '<div>'
        f'<div class="title">{esc(title)}</div>'
        f'<div class="sub">{esc(subtitle)}</div>'
        '</div></div>',
        unsafe_allow_html=True
    )


def section_label(text):

    st.markdown(
        f'<div class="section-label">{esc(text)}</div>',
        unsafe_allow_html=True
    )


def empty_state(icon, title, text):

    st.markdown(
        '<div class="empty-state">'
        f'<div class="icon">{esc(icon)}</div>'
        f'<div class="title">{esc(title)}</div>'
        f'<div class="text">{esc(text)}</div>'
        '</div>',
        unsafe_allow_html=True
    )


def coming_soon(text):

    st.markdown(
        f'<div class="coming">🚧 {esc(text)}</div>',
        unsafe_allow_html=True
    )


def status_strip(cells):
    """cells: list of (label, value, css_class) tuples."""

    markup = "".join(
        '<div class="status-cell">'
        f'<div class="label">{esc(label)}</div>'
        f'<div class="value {esc(css)}">{esc(value)}</div>'
        '</div>'
        for label, value, css in cells
    )

    st.markdown(
        f'<div class="status-strip">{markup}</div>',
        unsafe_allow_html=True
    )


def html_table(headers, rows, first_column_is_symbol=True,
               multiline=False):
    """Render a table. Cells in rows must already be HTML-safe.

    multiline=True keeps line breaks inside cells (used for productions).
    """

    head = "".join(f"<th>{esc(h)}</th>" for h in headers)

    body = []

    for row in rows:

        cells = []

        for index, cell in enumerate(row):

            css = (
                ' class="nt"'
                if index == 0 and first_column_is_symbol
                else ""
            )

            cells.append(f"<td{css}>{cell}</td>")

        body.append("<tr>" + "".join(cells) + "</tr>")

    st.markdown(
        '<div class="table-wrap"><table class="dt'
        f'{" multiline" if multiline else ""}">'
        f"<thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody>"
        "</table></div>",
        unsafe_allow_html=True
    )


def symbol_set(elements):
    """Render a set of grammar symbols as {chip, chip, ...}."""

    chips = []

    for symbol in sorted(elements):

        if symbol == "ε":
            css = "e"
        elif symbol == "$":
            css = "d"
        else:
            css = "t"

        chips.append(f'<span class="sym {css}">{esc(symbol)}</span>')

    inner = "".join(chips) if chips else '<span class="sym e">∅</span>'

    return f'<span class="brace">{{</span>{inner}<span class="brace">}}</span>'


# ==================================================
# NAVIGATION AND PERSISTENT STATE
# ==================================================
# Streamlit deletes the value of a keyed widget when that widget is not
# drawn in a run (for example when another section is open). The text the
# user typed is therefore also kept under a separate "store" key and
# copied back into the widget key before the widget is drawn.

def go_to(page):
    st.session_state["nav"] = page


def goto_button(label, page, key):

    st.button(
        label,
        key=key,
        on_click=go_to,
        args=(page,)
    )


def sync_saved_input_string():

    # Streamlit calls this callback after the text widget changes and before
    # the next script run. Keep the durable value separate from the widget key,
    # because Streamlit may discard widget state when its page is not rendered.
    st.session_state["saved_input_string"] = st.session_state.get(
        "parser_input", ""
    )


def restore_widget_value(widget_key, store_key):

    # A widget key can be removed by Streamlit when its widget is not rendered.
    # Restore it from the non-widget session key without overwriting a saved
    # empty string (which may be an intentional user clear).
    if widget_key not in st.session_state:
        st.session_state[widget_key] = st.session_state.get(store_key, "")


def require_valid_analysis(result):
    """Show an empty state and return False when there is nothing to show."""

    if result is None:

        empty_state(
            "🧪",
            "No grammar analyzed yet",
            "Open Grammar Input, enter a grammar and press "
            "Analyze Grammar."
        )

        goto_button("Go to Grammar Input", "grammar_input", "goto_gi_a")

        return False

    if not result["valid"]:

        empty_state(
            "⚠️",
            "The grammar is invalid",
            "Fix the errors shown in Grammar Input, then analyze again."
        )

        goto_button("Go to Grammar Input", "grammar_input", "goto_gi_b")

        return False

    return True


# ==================================================
# RANDOM INPUT GENERATOR CALLBACK
# ==================================================

def generate_input_callback():

    result = st.session_state.get("analysis_result")

    if result:
        try:
            generated = generate_random_string(result["grammar"])
            st.session_state["saved_input_string"] = generated
            st.session_state["parser_input"] = generated
            st.session_state["input_text"] = generated
            st.session_state.pop("generation_error", None)

        except Exception as error:
            st.session_state["generation_error"] = str(error)


def clear_grammar_callback():

    st.session_state["grammar_input"] = ""
    st.session_state["grammar_text"] = ""
    st.session_state["saved_input_string"] = ""
    st.session_state["parser_input"] = ""
    st.session_state["input_text"] = ""

    for key in ("analysis_result", "parse_result", "generation_error"):
        st.session_state.pop(key, None)


# ==================================================
# TRACE CONVERSION
# ==================================================

def convert_trace_to_dataframe(trace):

    if isinstance(trace, pd.DataFrame):
        return trace.copy()

    if isinstance(trace, list):
        return pd.DataFrame(trace)

    if isinstance(trace, dict):
        return pd.DataFrame(trace)

    return pd.DataFrame()


# ==================================================
# GRAMMAR FORMATTING
# ==================================================

def format_grammar(grammar):

    if grammar is None:
        return "Grammar is not available."

    lines = []

    for lhs, alternatives in grammar.productions.items():

        rhs_list = []

        for rhs in alternatives:

            if isinstance(rhs, (list, tuple)):
                rhs_text = " ".join(rhs) if rhs else "ε"
            else:
                rhs_text = str(rhs)

            rhs_list.append(rhs_text)

        lines.append(f"{lhs} -> {' | '.join(rhs_list)}")

    return "\n".join(lines)


# ==================================================
# PARSE TREE AS TEXT
# ==================================================

def tree_to_text(node):
    """Render a parse-tree dictionary as an indented text tree."""

    if not isinstance(node, dict):
        return ""

    lines = [str(node.get("symbol", ""))]

    def walk(children, prefix):

        valid_children = [
            child for child in children
            if isinstance(child, dict)
        ]

        for index, child in enumerate(valid_children):

            is_last = index == len(valid_children) - 1

            connector = "└── " if is_last else "├── "

            lines.append(
                f"{prefix}{connector}{child.get('symbol', '')}"
            )

            walk(
                child.get("children", []),
                prefix + ("    " if is_last else "│   ")
            )

    walk(node.get("children", []), "")

    return "\n".join(lines)


# ==================================================
# LIVE TREE PLAYER DATA
# ==================================================

LIVE_PLAYER_ALGORITHMS = (
    PARSER_OPTIONS[0],
    PARSER_OPTIONS[1],
    PARSER_OPTIONS[2],
    PARSER_OPTIONS[3],
    PARSER_OPTIONS[4],
)


def build_live_tree(selected_parser, result, trace_df, raw_events=None):
    """HTML for the live tree player, or None if not available.

    Built at parse time from the trace the parser returned, so the Tree
    Visualization page always matches the parse it shows even if the
    grammar is analysed again later.
    """

    if selected_parser not in LIVE_PLAYER_ALGORITHMS:
        return None

    try:
        if selected_parser == PARSER_OPTIONS[1]:
            payload = build_rd_events(raw_events)
        elif selected_parser in (PARSER_OPTIONS[2], PARSER_OPTIONS[3]):
            payload = build_lr_events(trace_df, selected_parser)
        elif selected_parser == PARSER_OPTIONS[4]:
            payload = build_op_events(
                result["operator_precedence_grammar"], trace_df
            )
        else:
            payload = build_ll1_events(result["grammar"], trace_df)

        if payload is None:
            return None

        return build_live_tree_html(payload)

    except Exception:
        return None


# ==================================================
# RUN THE SELECTED PARSER (existing algorithm calls)
# ==================================================

STATUS_CSS = {ACCEPTED: "ok", REJECTED: "bad", LIMIT: "warn", ERROR: "bad"}


def result_status(parse_result):
    """Accepted / Rejected / Step limit reached / Internal error."""
    return parse_status(parse_result["accepted"], parse_result["message"])


def show_parse_banner(parse_result):
    """One clear message for the four possible outcomes."""
    status = result_status(parse_result)
    message = parse_result["message"]

    if status == ACCEPTED:
        st.success("✓ ACCEPTED — " + message)
    elif status == LIMIT:
        st.warning("⚠ NOT DECIDED — " + message
                   + " This is not a syntax error: the string was neither "
                   "accepted nor rejected.")
    elif status == ERROR:
        st.error("✗ INTERNAL PARSER ERROR — " + message)
    else:
        st.error("✗ REJECTED — " + message)


def run_selected_parser(
    selected_parser, result, parser_input, event_sink=None
):

    # LL(1)

    if selected_parser == PARSER_OPTIONS[0]:

        trace, accepted, parse_tree = parse_ll1(
            result["grammar"],
            result["table"],
            parser_input
        )

        message = (
            "Input accepted by LL(1)."
            if accepted
            else "Input rejected by LL(1)."
        )

    # RECURSIVE DESCENT

    elif selected_parser == PARSER_OPTIONS[1]:

        (
            trace,
            accepted,
            message,
            parse_tree
        ) = parse_recursive_descent_backtracking(
            result["grammar"],
            parser_input,
            event_sink=event_sink
        )

    # LR(0)

    elif selected_parser == PARSER_OPTIONS[2]:

        (
            trace,
            accepted,
            message,
            parse_tree
        ) = parse_lr0(
            parser_input,
            result["lr0_tables"]
        )

    # SLR(1)

    elif selected_parser == PARSER_OPTIONS[3]:

        (
            trace,
            accepted,
            message,
            parse_tree
        ) = parse_slr1(
            parser_input,
            result["slr1_tables"]
        )

    # OPERATOR PRECEDENCE

    else:

        op_output = operator_precedence_parser(
            result["operator_precedence_grammar"],
            result["precedence_result"],
            parser_input
        )

        accepted = op_output["accepted"]
        message = op_output["message"]
        trace = op_output["trace"]
        parse_tree = op_output["parse_tree"]

    return trace, accepted, message, parse_tree




# ==================================================
# SIDEBAR (left portion)
# ==================================================

def render_sidebar():

    current = st.session_state.get("nav", "dashboard")

    with st.sidebar:

        st.markdown(
            '<div class="brand">'
            '<div class="logo">&lt;/&gt;</div>'
            '<div class="name">Automatic<br>Grammar Analyzer</div>'
            '<div class="tag">Compiler Education Tool</div>'
            '</div>',
            unsafe_allow_html=True
        )

        for page_id, label, icon in NAV_ITEMS:

            st.button(
                label,
                key=f"nav_{page_id}",
                icon=icon,
                type="primary" if page_id == current else "secondary",
                on_click=go_to,
                args=(page_id,),
                width="stretch"
            )

        st.markdown(
            '<div class="sidebar-foot">'
            '<b>Learn • Analyze • Visualize</b><br>'
            'Understand compiler construction better'
            '</div>',
            unsafe_allow_html=True
        )


# ==================================================
# 1. DASHBOARD
# ==================================================

def render_dashboard(result):

    page_header(
        "🏠",
        "Automatic Grammar Analyzer",
        "Analyze context-free grammars and compare five parsing "
        "algorithms."
    )

    if result is None:
        grammar_cell = ("Grammar status", "Not analyzed", "warn")
        algorithm_cell = ("Algorithms available", "—", "")
    elif result["valid"]:
        grammar_cell = ("Grammar status", "Valid", "ok")
        algorithm_cell = (
            "Algorithms available",
            f"{len(result.get('algorithms', []))} of 5",
            ""
        )
    else:
        grammar_cell = ("Grammar status", "Invalid", "bad")
        algorithm_cell = ("Algorithms available", "—", "")

    parse_result = st.session_state.get("parse_result")

    if parse_result is None:
        parse_cell = ("Last parse", "None yet", "")
    else:
        last_status = result_status(parse_result)
        parse_cell = ("Last parse", last_status, STATUS_CSS[last_status])

    status_strip([grammar_cell, algorithm_cell, parse_cell])

    section_label("Supported parsing algorithms")

    columns = st.columns(len(ALGORITHM_INFO))

    for column, (name, direction, text) in zip(columns, ALGORITHM_INFO):

        with column:

            st.markdown(
                '<div class="card">'
                f'<div class="card-title">{esc(name)}</div>'
                f'<div class="chip">{esc(direction)}</div>'
                f'<div class="card-text">{esc(text)}</div>'
                '</div>',
                unsafe_allow_html=True
            )

    section_label("Workflow")

    steps = [
        ("1", "Enter a grammar", "Type productions in Grammar Input."),
        ("2", "Analyze", "Validation, transformations, FIRST/FOLLOW."),
        ("3", "Pick an algorithm", "Only compatible parsers are offered."),
        ("4", "Parse a string", "Run the parser and read its trace."),
        ("5", "Inspect the tree", "See the resulting parse tree."),
    ]

    st.markdown(
        '<div class="steps">'
        + "".join(
            '<div class="step">'
            f'<div class="n">STEP {esc(n)}</div>'
            f'<div class="t">{esc(title)}</div>'
            f'<div class="d">{esc(text)}</div>'
            '</div>'
            for n, title, text in steps
        )
        + '</div>',
        unsafe_allow_html=True
    )

    section_label("Quick access")

    quick = st.columns(4)

    shortcuts = [
        ("Grammar Input", "grammar_input", "qa_gi"),
        ("Input String Parsing", "input_parsing", "qa_ip"),
        ("Tree Visualization", "tree", "qa_tv"),
        ("Algorithm Results", "results", "qa_ar"),
    ]

    for column, (label, page, key) in zip(quick, shortcuts):

        with column:
            goto_button(label, page, key)


# ==================================================
# 2. GRAMMAR INPUT
# ==================================================

GRAMMAR_INPUT_RULES_MD = """
**1. Non-terminals**

A non-terminal is a name that **starts with an uppercase letter**. After
that it may contain letters, digits, `_` and `'`.

- Examples: `S`, `E`, `Expr`, `T1`, `E'`
- Every non-terminal must appear on the **left side** of at least one rule.
  Using an undefined one on the right side gives an `Undefined non-terminal`
  error.

**2. Terminals**

A terminal is **any symbol on the right side that is not a non-terminal**.
Uppercase names are always non-terminals, so use lowercase for words.

- Examples: `a`, `id`, `num`, `+`, `*`, `(`, `)`, `1`
- `ID` is read as a non-terminal. Write `id` instead.

**3. Production arrow (`->`)**

The arrow separates the left side (LHS) from the right side (RHS). The LHS
is one non-terminal. You can type `->` or `→`, and each line needs exactly
one arrow.

```text
S -> a A
```

**4. Alternatives (`|`)**

Use `|` to give several choices for the same non-terminal.

```text
S -> a A | b
```

To use a literal pipe as a terminal, write `\\|`.

**5. Epsilon (`ε`)**

Write `ε` for an empty production. `epsilon`, `eps` and `epi` are also
accepted, in any letter case. Epsilon must be **alone** in its alternative
(`A -> a ε` is an error). Do not use those words as terminal names.

```text
A -> a A | ε
```

**6. Multiple production rules**

Write one rule per line. Blank lines are ignored. The same non-terminal may
appear on several lines, and its alternatives are combined. **The first rule
defines the start symbol.**

```text
E  -> T E'
E' -> + T E' | ε
T  -> F T'
T' -> * F T' | ε
F  -> ( E ) | id
```

Start symbol: `E`. Terminals: `+`, `*`, `(`, `)`, `id`.

**7. Spacing and input format**

- Spaces around `->` and `|` are optional: `S->a|b` equals `S -> a | b`.
- Spaces between symbols on the right side are **recommended**. If an
  alternative contains a space, each space-separated word is one symbol.
- Compact input such as `F->(E)|id` also works when an alternative has no
  spaces. Then `ab` is **one** terminal named `ab`. Write `a b` for two.
- Use one style per alternative: `a+ b` gives the terminals `a+` and `b`.
- Do not leave the right side empty or write an empty alternative
  (`S -> a |`). Use `ε` instead.
"""


def render_grammar_input():

    page_header(
        "📝",
        "Grammar Input",
        "Enter productions, one rule per line, then analyze."
    )

    restore_widget_value("grammar_input", "grammar_text")

    grammar_text = st.text_area(
        "Grammar Rules",
        height=300,
        placeholder="Example:\nS -> a A | b\nA -> c",
        key="grammar_input"
    )

    st.session_state["grammar_text"] = grammar_text

    analyze_column, clear_column, _ = st.columns([1, 1, 4])

    with analyze_column:
        analyze_clicked = st.button("Analyze Grammar", type="primary")

    with clear_column:
        st.button("Clear", on_click=clear_grammar_callback)

    if analyze_clicked:

        if not grammar_text.strip():

            st.warning("Please enter grammar rules first.")
            st.session_state.pop("analysis_result", None)
            st.session_state.pop("parse_result", None)

        else:

            try:
                grammar = Grammar(grammar_text)

                with st.spinner("Analyzing grammar..."):

                    result = analyze_grammar_by_algorithm(grammar)

                st.session_state["analysis_result"] = result

                st.session_state.pop("parse_result", None)
                st.session_state.pop("generation_error", None)

            except Exception as error:

                st.error("An error occurred during grammar analysis.")
                st.exception(error)

                st.session_state.pop("analysis_result", None)
                st.session_state.pop("parse_result", None)

    section_label("Formatting guide")

    st.markdown(
        '<div class="guide">'
        'Write one rule per line with <code>-&gt;</code> or '
        '<code>→</code> between the sides. Separate alternatives with '
        '<code>|</code>. Write <code>ε</code>, <code>epsilon</code>, '
        '<code>eps</code> or <code>epi</code> for the empty string. '
        'The <b>first rule defines the start symbol</b>.<br>'
        'Example: <code>S -&gt; a A | b</code> then '
        '<code>A -&gt; c</code>'
        '</div>',
        unsafe_allow_html=True
    )

    with st.expander("User Manual: Grammar Input Rules"):
        st.markdown(GRAMMAR_INPUT_RULES_MD)

    result = st.session_state.get("analysis_result")

    if result is None:
        return

    section_label("Grammar validation")

    original = result.get("original_grammar")
    start_symbol = getattr(original, "start_symbol", None)

    if result["valid"]:
        st.success(
            "Grammar is VALID."
            + (f" Start symbol: {start_symbol}" if start_symbol else "")
        )
    else:
        st.error("Grammar is INVALID.")

    for error in result.get("errors", []):
        st.error(error)

    for warning in result.get("warnings", []):
        st.warning(warning)


# ==================================================
# 3. GRAMMAR ANALYSIS
# ==================================================

COMPAT_CLASS = {
    "Compatible": "ok",
    "Not compatible": "bad",
    "Error": "err",
}


def render_compatibility(result):
    """Compatibility of the grammar with all five algorithms."""

    report = result.get("compatibility") or []

    if not report:
        st.info("No compatibility results are available.")
        return

    rows = []

    for entry in report:

        css = COMPAT_CLASS.get(entry["status"], "")

        issues = entry["issues"]
        issue_html = (
            "<ul class='issues'>"
            + "".join(f"<li>{esc(i)}</li>" for i in issues)
            + "</ul>"
            if issues else "None"
        )

        reason_html = esc(entry["reason"])

        if entry.get("note"):
            reason_html += f"<div class='note'>{esc(entry['note'])}</div>"

        rows.append([
            f"<b>{esc(entry['algorithm'])}</b>",
            f"<span class='badge {css}'>{esc(entry['status'])}</span>",
            reason_html,
            issue_html,
        ])

    html_table(
        ["Algorithm", "Compatibility", "Reason", "Conflicts / Issues"],
        rows,
    )


def render_workspace_section(section):
    """One section of an algorithm's analysis tab."""

    kind = section["kind"]

    section_label(section["title"])

    if kind == "table":

        if section.get("caption"):
            st.caption(section["caption"])

        html_table(
            section["headers"],
            [[esc(cell) for cell in row] for row in section["rows"]],
            first_column_is_symbol=False
        )

    elif kind == "sets":

        set_table(section["header"], section["sets"])

    elif kind == "na":

        st.info("Not applicable. " + section["text"])

    else:

        if "No conflicts" in section["text"]:
            st.success(section["text"])
        else:
            st.info(section["text"])


def render_algorithm_analysis(workspace):
    """One algorithm's tab in the Grammar Analysis workspace."""

    entry = workspace["entry"]
    css = COMPAT_CLASS.get(entry["status"], "")

    st.markdown(
        f"<div class='status-badges'><b>{esc(entry['algorithm'])}</b> "
        f"&nbsp; Compatibility: "
        f"<span class='badge {css}'>{esc(entry['status'])}</span></div>",
        unsafe_allow_html=True
    )

    st.write(entry["reason"])

    if entry.get("note"):
        st.caption(entry["note"])

    if workspace["facts"]:

        html_table(
            ["Property", "Value"],
            [[esc(label), esc(value)] for label, value in workspace["facts"]],
            first_column_is_symbol=False
        )

    for section in workspace["sections"]:
        render_workspace_section(section)


def render_grammar_overview(result, workspace):

    info = workspace["overview"]

    section_label("Compatibility with the five algorithms")
    render_compatibility(result)

    section_label("Grammar summary")

    html_table(
        ["Property", "Value"],
        [[esc(label), esc(value)] for label, value in info["facts"]],
        first_column_is_symbol=False
    )

    for warning in info["warnings"]:
        st.warning(warning)

    left, right = st.columns(2)

    with left:
        section_label("Original grammar")
        st.code(format_grammar(result.get("original_grammar")), language="text")

    with right:
        section_label("Numbered productions")
        html_table(["No.", "Production"],
                   [[esc(n), esc(p)] for n, p in info["production_rows"]],
                   first_column_is_symbol=False)


def render_transformations(result):

    section_label("Transformed grammar (top-down parsers)")
    st.code(format_grammar(result.get("grammar")), language="text")

    section_label("Transformation summary")

    messages = result.get("messages", [])

    if messages:

        for message in messages:
            st.write("•", message)

    else:
        st.info("No grammar transformations were required.")

    render_transformation_steps(result)


def render_transformation_steps(result):
    """Step tables, shown only when a transformation was needed."""

    plan = build_transformation_plan(result)

    section_label("Transformation steps")

    if not plan["available"]:
        st.info(plan["message"])
        return

    if not plan["needed"]:
        st.success(plan["message"])
        return

    st.caption(
        "A transformation is applied only when the grammar as typed is "
        "not compatible with LL(1) or Recursive Descent."
    )

    html_table(
        ["Condition", "Found in", "Handling"],
        [[esc(cell) for cell in row] for row in plan["conditions"]],
        first_column_is_symbol=False
    )

    tables = [
        ("Left recursion elimination", plan["left_recursion_rows"]),
        ("Left factoring", plan["left_factoring_rows"]),
    ]

    for title, rows in tables:

        if not rows:
            continue

        section_label(title)

        html_table(
            plan["headers"],
            [[esc(cell) for cell in row] for row in rows],
            multiline=True
        )

    if not plan["factoring_consistent"]:
        st.warning(
            "The left factoring steps could not be matched with the final "
            "grammar, so they are not shown."
        )

    if plan["message"]:
        st.warning(plan["message"])

    for note in plan["after_notes"]:
        st.caption(note)


def render_grammar_analysis(result):

    page_header(
        "⚙️",
        "Grammar Analysis",
        "Compatibility and analysis for all five parsing algorithms."
    )

    if not require_valid_analysis(result):
        return

    original_grammar = result.get("original_grammar")

    status_strip([
        ("Grammar status", "Valid", "ok"),
        (
            "Start symbol",
            getattr(original_grammar, "start_symbol", "—"),
            ""
        ),
        (
            "Non-terminals / terminals",
            f"{len(original_grammar.non_terminals)} / "
            f"{len(original_grammar.terminals)}",
            ""
        ),
        (
            "Transformed",
            "Yes" if result.get("changed") else "No",
            ""
        ),
    ])

    workspace = build_workspace(result)

    names = [w["entry"]["algorithm"] for w in workspace["algorithms"]]

    tabs = st.tabs(["Overview"] + names + ["Transformations"])

    with tabs[0]:
        render_grammar_overview(result, workspace)

    for tab, algorithm in zip(tabs[1:-1], workspace["algorithms"]):
        with tab:
            render_algorithm_analysis(algorithm)

    with tabs[-1]:
        render_transformations(result)


# ==================================================
# 4. FIRST AND FOLLOW
# ==================================================

def set_table(title_header, sets):

    rows = [
        [esc(name), symbol_set(elements)]
        for name, elements in sets.items()
    ]

    html_table(["Non-terminal", title_header], rows)


def render_first_follow(result):

    page_header(
        "📋",
        "FIRST & FOLLOW Sets",
        "Computed on the transformed grammar used by the top-down "
        "parsers."
    )

    if not require_valid_analysis(result):
        return

    first_sets = result.get("FIRST", {})
    follow_sets = result.get("FOLLOW", {})

    left, right = st.columns(2)

    with left:

        section_label("FIRST sets")

        if first_sets:
            set_table("FIRST", first_sets)
        else:
            st.info("FIRST sets are not available.")

    with right:

        section_label("FOLLOW sets")

        if follow_sets:
            set_table("FOLLOW", follow_sets)
        else:
            st.info("FOLLOW sets are not available.")


# ==================================================
# 5. FIRSTVT AND LASTVT
# ==================================================

def render_firstvt_lastvt(result):

    page_header(
        "🧱",
        "FIRSTVT & LASTVT Sets",
        "Used to build the operator precedence relations."
    )

    if not require_valid_analysis(result):
        return

    vt_result = result.get("firstvt_lastvt")

    if not vt_result:

        st.warning(
            "FIRSTVT and LASTVT are not available because this grammar "
            "cannot be used for operator precedence parsing."
        )

        try:
            preparation = prepare_operator_precedence_grammar(
                result["original_grammar"]
            )

            for reason in preparation.get("errors", []):
                st.error(reason)

        except Exception as error:
            st.info(f"The reason could not be determined: {error}")

        return

    op_grammar = result.get("operator_precedence_grammar")

    if op_grammar is not None:

        with st.expander("Operator precedence grammar used"):
            st.code(format_grammar(op_grammar), language="text")

    left, right = st.columns(2)

    with left:

        section_label("FIRSTVT sets")
        set_table("FIRSTVT", vt_result.get("FIRSTVT", {}))

    with right:

        section_label("LASTVT sets")
        set_table("LASTVT", vt_result.get("LASTVT", {}))


# ==================================================
# 6. PARSING TABLE
# ==================================================

TABLE_STATUS_CLASS = {
    "Generated": "ok",
    "Not generated": "bad",
    "Not applicable": "na",
    "Error": "err",
}


def cell_html(text, highlight=None):

    markup = esc(text).replace("\n", "<br>")

    if highlight and str(text).startswith(highlight):
        return f"<span class='badge bad'>{markup}</span>"

    return markup


def render_section(section):
    """Table or note for one section of a parsing-table view."""

    section_label(section["title"])

    if section.get("caption"):
        st.caption(section["caption"])

    if not section["headers"]:
        return

    highlight = section.get("highlight")

    head = "".join(f"<th>{esc(h)}</th>" for h in section["headers"])

    if section.get("groups"):
        group_row = "".join(
            f'<th colspan="{span}" class="grp">{esc(name)}</th>'
            for name, span in section["groups"] if span
        )
        head = f"<tr>{group_row}</tr><tr>{head}</tr>"
    else:
        head = f"<tr>{head}</tr>"

    body = "".join(
        "<tr>" + "".join(
            f'<td{" class=nt" if i == 0 else ""}>'
            f"{cell_html(c, highlight)}</td>"
            for i, c in enumerate(row)
        ) + "</tr>"
        for row in section["rows"]
    )

    st.markdown(
        '<div class="table-wrap"><table class="dt multiline">'
        f"<thead>{head}</thead><tbody>{body}</tbody></table></div>",
        unsafe_allow_html=True
    )


def render_table_view(view):
    """One algorithm's tab on the Parsing Table page."""

    compat_css = COMPAT_CLASS.get(view["compatibility"], "")
    table_css = TABLE_STATUS_CLASS.get(view["table_status"], "")

    st.markdown(
        f"<div class='status-badges'><b>{esc(view['algorithm'])}</b> "
        f"&nbsp; Grammar compatibility: "
        f"<span class='badge {compat_css}'>{esc(view['compatibility'])}</span>"
        f" &nbsp; Parsing table: "
        f"<span class='badge {table_css}'>{esc(view['table_status'])}</span>"
        "</div>",
        unsafe_allow_html=True
    )

    st.write(view["reason"])

    if view.get("note"):
        st.caption(view["note"])

    if view["issues"]:

        section_label(
            "Conflicts / issues"
            if view["compatibility"] == "Not compatible"
            else "Notes"
        )

        for issue in view["issues"]:
            st.write("•", issue)

    if view["table_status"] == "Generated":
        st.success(view["explanation"])
    elif view["table_status"] == "Not applicable":
        st.info(view["explanation"])
    elif view["table_status"] == "Error":
        st.error(view["explanation"])
    else:
        st.warning(view["explanation"])

    for section in view["sections"]:
        render_section(section)


def render_parsing_table(result):

    page_header(
        "▦",
        "Parsing Table",
        "The table or structure each parsing algorithm actually uses."
    )

    if not require_valid_analysis(result):
        return

    views = build_table_views(
        result,
        last_parse=st.session_state.get("parse_result")
    )

    tabs = st.tabs([v["algorithm"] for v in views])

    for tab, view in zip(tabs, views):
        with tab:
            render_table_view(view)


# ==================================================
# 7. INPUT STRING PARSING
# ==================================================

def render_input_parsing(result):

    page_header(
        "▶",
        "Input String Parsing",
        "Choose a parser and test whether a string is in the language."
    )

    if not require_valid_analysis(result):
        return

    algorithms = result.get("algorithms", [])

    section_label("Detected parsing algorithms")

    if algorithms:

        st.markdown(
            "".join(
                f'<span class="chip">✓ {esc(name)}</span>'
                for name in algorithms
            ),
            unsafe_allow_html=True
        )

    else:
        st.info("No parsing algorithm was detected.")

    section_label("Input string")

    restore_widget_value("parser_input", "saved_input_string")

    st.text_input(
        "Input String",
        placeholder="Example: a c",
        key="parser_input",
        on_change=sync_saved_input_string
    )

    # Keep the legacy mirror for any existing code that reads input_text.
    st.session_state["input_text"] = st.session_state.get(
        "saved_input_string", ""
    )

    st.button(
        "Generate Valid Input",
        on_click=generate_input_callback
    )

    if st.session_state.get("generation_error"):

        st.error(st.session_state["generation_error"])
        st.session_state.pop("generation_error", None)

    available_parsers = [
        parser for parser in PARSER_OPTIONS
        if parser in algorithms
    ]

    if not available_parsers:
        return

    if st.session_state.get("selected_parser") not in available_parsers:

        stored_choice = st.session_state.get("parser_choice")

        if stored_choice in available_parsers:
            st.session_state["selected_parser"] = stored_choice
        else:
            st.session_state.pop("selected_parser", None)

    selected_parser = st.selectbox(
        "Select Parsing Algorithm",
        available_parsers,
        key="selected_parser"
    )

    st.session_state["parser_choice"] = selected_parser


    if st.button("Parse Input", type="primary"):

        parser_input = st.session_state.get(
            "saved_input_string",
            st.session_state.get("parser_input", "")
        ).strip()

        if not parser_input:

            st.warning("Please enter an input string first.")

        else:

            try:

                with st.spinner(
                    "Parsing input using " + selected_parser + "..."
                ):

                    raw_events = []

                    (
                        trace,
                        accepted,
                        message,
                        parse_tree
                    ) = run_selected_parser(
                        selected_parser,
                        result,
                        parser_input,
                        event_sink=raw_events.append
                    )

                trace_df = convert_trace_to_dataframe(trace)

                st.session_state["parse_result"] = {
                    "parser": selected_parser,
                    "input": parser_input,
                    "accepted": accepted,
                    "message": message,
                    "trace": trace_df,
                    "parse_tree": parse_tree,
                    "live_tree_html": build_live_tree(
                        selected_parser,
                        result,
                        trace_df,
                        raw_events
                    ),
                }

            except Exception as error:

                st.error("Internal parser error: an error occurred "
                         "during parsing.")
                st.exception(error)

    parse_result = st.session_state.get("parse_result")
    current_input = st.session_state.get("saved_input_string", "")
    parse_result_matches_input = (
        parse_result is not None and parse_result.get("input") == current_input.strip()
    )

    section_label("Parsing result")

    if not parse_result:

        st.info("Run a parser to see its result and trace here.")
        return

    if not parse_result_matches_input:
        st.warning(
            "The input has changed since the last parse. The previous result "
            "is retained, but it does not belong to the current input. "
            "Parse again to generate an updated result and tree."
        )
        return

    status_strip([
        ("Algorithm", parse_result["parser"], ""),
        ("Input string", parse_result["input"], ""),
        (
            "Status",
            result_status(parse_result),
            STATUS_CSS[result_status(parse_result)]
        ),
        ("Steps", str(len(parse_result["trace"])), ""),
    ])

    show_parse_banner(parse_result)

    section_label("Parsing trace")

    trace_df = parse_result["trace"]

    if not trace_df.empty:
        st.dataframe(trace_df, hide_index=True)
    else:
        st.warning(
            "The parser completed, but it did not return any trace steps."
        )


# ==================================================
# 8. TREE VISUALIZATION
# ==================================================

def render_tree_visualization(result):

    page_header(
        "🌳",
        "Tree Visualization",
        "Parse tree of the most recent parse."
    )

    parse_result = st.session_state.get("parse_result")

    if parse_result is None:

        empty_state(
            "🌳",
            "No parse tree yet",
            "Run a parser in Input String Parsing to see its parse "
            "tree here."
        )

        goto_button(
            "Go to Input String Parsing",
            "input_parsing",
            "goto_ip_tree"
        )

        return

    current_input = st.session_state.get("saved_input_string", "")
    if parse_result.get("input") != current_input.strip():
        st.warning(
            "The input string has changed since this tree was generated. "
            "The previous parse tree is retained in session state but is "
            "hidden to avoid showing a tree for a different input. Return to "
            "Input String Parsing and parse the current input again."
        )
        goto_button(
            "Go to Input String Parsing",
            "input_parsing",
            "goto_ip_tree_stale"
        )
        return

    valid = bool(result and result.get("valid"))

    status_strip([
        (
            "Grammar status",
            "Valid" if valid else "Invalid",
            "ok" if valid else "bad"
        ),
        ("Input string", parse_result["input"], ""),
        ("Algorithm", parse_result["parser"], ""),
        (
            "Result",
            result_status(parse_result),
            STATUS_CSS[result_status(parse_result)]
        ),
    ])

    parse_tree = parse_result["parse_tree"]
    live_html = parse_result.get("live_tree_html")

    if live_html:

        section_label("Live tree player")

        components.html(live_html, height=770, scrolling=False)

        if parse_tree:

            with st.expander("Show the finished tree as text"):
                st.code(tree_to_text(parse_tree), language="text")

        return

    if parse_tree:
        st.code(tree_to_text(parse_tree), language="text")
    else:
        st.info("No parse tree is available.")

    coming_soon(
        "The live step-by-step tree player is available for all five "
        "parsing algorithms, but no player could be built for this "
        "parse. This section shows the finished tree as text."
    )


# ==================================================
# 9. ALGORITHM RESULTS
# ==================================================

def render_results(result):

    page_header(
        "📊",
        "Algorithm Results",
        "Summary of the most recent parse."
    )

    parse_result = st.session_state.get("parse_result")

    if parse_result is None:

        empty_state(
            "📊",
            "No results yet",
            "Run a parser in Input String Parsing to see its summary."
        )

        goto_button(
            "Go to Input String Parsing",
            "input_parsing",
            "goto_ip_results"
        )

        return

    current_input = st.session_state.get("saved_input_string", "")
    if parse_result.get("input") != current_input.strip():
        st.warning(
            "The input string has changed since this tree was generated. "
            "The previous parse tree is retained in session state but is "
            "hidden to avoid showing a tree for a different input. Return to "
            "Input String Parsing and parse the current input again."
        )
        goto_button(
            "Go to Input String Parsing",
            "input_parsing",
            "goto_ip_tree_stale"
        )
        return

    current_input = st.session_state.get("saved_input_string", "")
    if parse_result.get("input") != current_input.strip():
        st.warning(
            "The input string has changed since this result was generated. "
            "The previous result is retained but is not shown as the result "
            "for the current input. Parse the current input again."
        )
        goto_button(
            "Go to Input String Parsing",
            "input_parsing",
            "goto_ip_results_stale"
        )
        return

    valid = bool(result and result.get("valid"))

    status_strip([
        ("Algorithm", parse_result["parser"], ""),
        (
            "Grammar validity",
            "Valid" if valid else "Invalid",
            "ok" if valid else "bad"
        ),
        ("Input string", parse_result["input"], ""),
        (
            "Parsing status",
            result_status(parse_result),
            STATUS_CSS[result_status(parse_result)]
        ),
        ("Steps", str(len(parse_result["trace"])), ""),
    ])

    section_label("Explanation")

    show_parse_banner(parse_result)

    conflicts = (result or {}).get("conflicts", [])

   

   

   

# ==================================================
# MAIN APPLICATION
# ==================================================

PAGE_RENDERERS = {
    "dashboard": render_dashboard,
    "grammar_input": lambda result: render_grammar_input(),
    "grammar_analysis": render_grammar_analysis,
    "first_follow": render_first_follow,
    "firstvt_lastvt": render_firstvt_lastvt,
    "parsing_table": render_parsing_table,
    "input_parsing": render_input_parsing,
    "tree": render_tree_visualization,
    "results": render_results,
}


def launch():

    st.set_page_config(
        page_title="Automatic Grammar Analyzer",
        page_icon="🌳",
        layout="wide"
    )

    inject_theme()

    # Canonical input value survives navigation even when Streamlit removes
    # the text_input widget's own key from session state.
    if "saved_input_string" not in st.session_state:
        st.session_state["saved_input_string"] = st.session_state.get(
            "input_text", st.session_state.get("parser_input", "")
        )

    if st.session_state.get("nav") not in PAGE_IDS:
        st.session_state["nav"] = "dashboard"

    render_sidebar()

    # The Grammar Input page can create or clear the analysis, so the
    # result is read after the sidebar but inside the page function when
    # needed. For all other pages the stored result is passed in.

    page = st.session_state["nav"]

    if page == "grammar_input":
        render_grammar_input()
        return

    PAGE_RENDERERS[page](st.session_state.get("analysis_result"))


# ==================================================
# RUN APPLICATION
# ==================================================

if __name__ == "__main__":
    launch()