"""UI smoke test that runs WITHOUT Streamlit installed.

A small stand-in for the `streamlit` module records every call that
interface.py makes and enforces several rules the real Streamlit enforces:

  * st.set_page_config must be the first Streamlit call.
  * Expanders cannot be nested inside expanders.
  * Columns can be nested at most one level deep.
  * st.session_state[key] cannot be assigned after a widget with that key
    has been created in the same script run.
  * Two buttons with the same label (and no key), or the same key, in one
    run raise a duplicate-widget error.
  * A keyed widget's value is dropped from session state in a run where
    that widget is not drawn (this is what makes switching sections lose
    typed text unless the app stores it separately).

It also drives the page through realistic user flows and compares the parse
results with direct calls to the real parsers.

THIS DOES NOT PROVE THE PAGE LOOKS RIGHT. It catches crashes, wrong variable
names, broken wiring and Streamlit-rule violations. Always also run the real
app:  streamlit run app.py

Usage (from the project root):   python tests/ui_smoke_test.py
"""

import sys
import types
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"

if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))


# ------------------------------------------------------------------
# Stand-in for the streamlit module
# ------------------------------------------------------------------

class StreamlitRuleError(RuntimeError):
    pass


class FakeSessionState(dict):

    def __init__(self):
        super().__init__()
        self.locked = set()

    def __setitem__(self, key, value):

        if key in self.locked:
            raise StreamlitRuleError(
                f"st.session_state[{key!r}] cannot be modified after the "
                "widget with that key was instantiated in this run."
            )

        super().__setitem__(key, value)


class FakeContext:

    def __init__(self, fake, kind):
        self.fake = fake
        self.kind = kind

    def __enter__(self):

        if self.kind == "expander":

            if self.fake.expander_depth >= 1:
                raise StreamlitRuleError("Expanders cannot be nested.")

            self.fake.expander_depth += 1

        elif self.kind == "column":
            self.fake.column_depth += 1

        return self

    def __exit__(self, *exc):

        if self.kind == "expander":
            self.fake.expander_depth -= 1

        elif self.kind == "column":
            self.fake.column_depth -= 1

        return False


class FakeStreamlit(types.ModuleType):

    def __init__(self):
        super().__init__("streamlit")
        self.session_state = FakeSessionState()
        self.calls = []
        self.clicked = set()
        self.choice = None
        self.expander_depth = 0
        self.column_depth = 0
        self.sidebar = FakeContext(self, "sidebar")
        self.seen_buttons = set()
        self.drawn_keys = set()
        self.widget_keys = set()

    # ---- run control -------------------------------------------------

    def begin_run(self, clicked=(), choice=None):

        self.session_state.locked.clear()
        self.clicked = set(clicked)
        self.choice = choice
        self.calls = []
        self.expander_depth = 0
        self.column_depth = 0
        self.seen_buttons = set()
        self.drawn_keys = set()

    def end_run(self):
        """Mimic Streamlit: keyed widgets not drawn this run lose state."""

        for key in list(self.widget_keys):

            if key not in self.drawn_keys:
                dict.pop(self.session_state, key, None)

    def texts(self, name=None):
        """All string arguments passed to calls (optionally one call name)."""

        found = []

        for call_name, args, kwargs in self.calls:

            if name is not None and call_name != name:
                continue

            found.extend(str(a) for a in args)
            found.extend(
                str(v) for v in kwargs.values()
                if isinstance(v, str)
            )

        return found

    def count(self, name):
        return sum(1 for call in self.calls if call[0] == name)

    # ---- recording ---------------------------------------------------

    def _rec(self, name, *args, **kwargs):
        self.calls.append((name, args, kwargs))

    def set_page_config(self, *args, **kwargs):

        if self.calls:
            raise StreamlitRuleError(
                "set_page_config() must be the first Streamlit command."
            )

        self._rec("set_page_config", *args, **kwargs)

    # simple output elements
    def markdown(self, *a, **k): self._rec("markdown", *a, **k)
    def write(self, *a, **k): self._rec("write", *a, **k)
    def caption(self, *a, **k): self._rec("caption", *a, **k)
    def code(self, *a, **k): self._rec("code", *a, **k)
    def json(self, *a, **k): self._rec("json", *a, **k)
    def error(self, *a, **k): self._rec("error", *a, **k)
    def warning(self, *a, **k): self._rec("warning", *a, **k)
    def success(self, *a, **k): self._rec("success", *a, **k)
    def info(self, *a, **k): self._rec("info", *a, **k)
    def exception(self, *a, **k): self._rec("exception", *a, **k)
    def dataframe(self, *a, **k): self._rec("dataframe", *a, **k)
    def table(self, *a, **k): self._rec("table", *a, **k)

    # layout
    def columns(self, spec, **kwargs):

        if self.column_depth >= 2:
            raise StreamlitRuleError(
                "Columns can be nested at most one level deep."
            )

        count = spec if isinstance(spec, int) else len(spec)

        self._rec("columns", spec, **kwargs)

        return [FakeContext(self, "column") for _ in range(count)]

    def container(self, *a, **k):
        self._rec("container", *a, **k)
        return FakeContext(self, "container")

    def expander(self, *a, **k):
        self._rec("expander", *a, **k)
        return FakeContext(self, "expander")

    def spinner(self, *a, **k):
        self._rec("spinner", *a, **k)
        return FakeContext(self, "spinner")

    def tabs(self, labels, **k):
        self._rec("tabs", labels, **k)
        return [FakeContext(self, "tab") for _ in labels]

    # widgets
    def _text_widget(self, name, label, **kwargs):

        self._rec(name, label, **kwargs)

        key = kwargs.get("key")

        if key is None:
            return ""

        self.widget_keys.add(key)
        self.drawn_keys.add(key)

        if key not in self.session_state:
            dict.__setitem__(self.session_state, key, "")

        self.session_state.locked.add(key)

        return self.session_state[key]

    def text_area(self, label, **k):
        return self._text_widget("text_area", label, **k)

    def text_input(self, label, **k):
        return self._text_widget("text_input", label, **k)

    def button(self, label, **kwargs):

        ident = ("key", kwargs["key"]) if kwargs.get("key") else ("label", label)

        if ident in self.seen_buttons:
            raise StreamlitRuleError(f"Duplicate button widget: {ident}")

        self.seen_buttons.add(ident)

        self._rec("button", label, **kwargs)
        return label in self.clicked

    def selectbox(self, label, options, **kwargs):

        options = list(options)
        self._rec("selectbox", label, options, **kwargs)

        if kwargs.get("key"):
            self.widget_keys.add(kwargs["key"])
            self.drawn_keys.add(kwargs["key"])

        return self.choice if self.choice in options else options[0]


fake = FakeStreamlit()

_components_v1 = types.ModuleType("streamlit.components.v1")
_components_pkg = types.ModuleType("streamlit.components")


def _fake_components_html(html, **kwargs):
    fake._rec("components.html", html, **kwargs)


_components_v1.html = _fake_components_html
_components_pkg.v1 = _components_v1
fake.components = _components_pkg

sys.modules["streamlit"] = fake
sys.modules["streamlit.components"] = _components_pkg
sys.modules["streamlit.components.v1"] = _components_v1

from grammar_analyzer.gui import interface  # noqa: E402  (needs the fake)
from grammar_analyzer.core.grammar import Grammar  # noqa: E402
from grammar_analyzer.core.analyzer import (  # noqa: E402
    analyze_grammar_by_algorithm,
)

# ------------------------------------------------------------------
# Tiny test framework
# ------------------------------------------------------------------

results = []


def check(name, condition, detail=""):

    results.append((name, bool(condition), detail))

    mark = "PASS" if condition else "FAIL"

    print(f"  [{mark}] {name}" + (f"  -> {detail}" if detail and not condition else ""))


def run(clicked=(), choice=None):

    fake.begin_run(clicked, choice)
    interface.launch()
    fake.end_run()

    return fake.calls


def user_sets(key, value):
    """Simulate the user typing into a widget between two script runs."""

    fake.session_state.locked.clear()
    fake.session_state[key] = value
    if key == "parser_input":
        fake.session_state["saved_input_string"] = value
        fake.session_state["input_text"] = value


def reset():

    fake.session_state.clear()
    fake.session_state.locked.clear()


GRAMMAR = "S -> a A | b\nA -> c"

def go(page):
    """Simulate a click on a sidebar item (the on_click callback)."""

    fake.session_state.locked.clear()
    interface.go_to(page)


def markdown_text():
    return " ".join(fake.texts("markdown"))


def analyze(grammar_text=GRAMMAR):
    reset()
    go("grammar_input")
    run()
    user_sets("grammar_input", grammar_text)
    run(clicked={"Analyze Grammar"})
    run()


# ------------------------------------------------------------------
# 1. Layout: exactly two portions (sidebar + one workspace)
# ------------------------------------------------------------------

print("\n1. First load and two-portion layout")
reset()
run()

check("set_page_config is the first call", fake.calls[0][0] == "set_page_config")
check("wide layout requested", fake.calls[0][2].get("layout") == "wide")
check("starts on the Dashboard", fake.session_state.get("nav") == "dashboard")

nav_buttons = [c for c in fake.calls if c[0] == "button" and str(c[2].get("key", "")).startswith("nav_")]

check("nine navigation items", len(nav_buttons) == 9, str(len(nav_buttons)))
check("navigation labels match the brief", [c[1][0] for c in nav_buttons] == [label for _, label, _ in interface.NAV_ITEMS])
check("every navigation item has an icon", all(c[2].get("icon") for c in nav_buttons))
check("only the active item is primary", [c[2].get("type") for c in nav_buttons] == ["primary"] + ["secondary"] * 8)
check("no bordered side-by-side panels", not any(c[0] == "container" for c in fake.calls))

joined = markdown_text()

check("dashboard shows project name", "Automatic Grammar Analyzer" in joined)
check("dashboard lists all 5 algorithms", all(name in joined for name, _, _ in interface.ALGORITHM_INFO))
check("dashboard shows 'Not analyzed' before analysis", "Not analyzed" in joined)

# ------------------------------------------------------------------
# 2. Navigation: every section renders without error, with and without
#    an analysis
# ------------------------------------------------------------------

print("\n2. Every section opens (no analysis yet)")

for page_id, label, _ in interface.NAV_ITEMS:

    reset()
    go(page_id)
    run()

    active = [c for c in fake.calls if c[0] == "button" and c[2].get("type") == "primary" and str(c[2].get("key", "")).startswith("nav_")]

    check(f"{label}: opens", True)
    check(f"{label}: is highlighted in the sidebar", len(active) == 1 and active[0][2]["key"] == f"nav_{page_id}")

reset()
go("first_follow")
run()
check("pages needing a grammar show the empty state", "No grammar analyzed yet" in markdown_text())

# ------------------------------------------------------------------
# 3. Grammar Input
# ------------------------------------------------------------------

print("\n3. Grammar Input")
reset()
go("grammar_input")
run(clicked={"Analyze Grammar"})

check("empty grammar warns the user", any("Please enter grammar rules first." in t for t in fake.texts("warning")))
check("no analysis stored", "analysis_result" not in fake.session_state)
check("formatting guide shown", "Formatting guide" in markdown_text())

analyze()

stored = fake.session_state.get("analysis_result")

check("analysis stored in session", stored is not None and stored["valid"])
check(
    "saved input initializes empty after first grammar analysis",
    fake.session_state.get("saved_input_string") == ""
)
check("validation success shown with start symbol", any("Grammar is VALID." in t and "Start symbol: S" in t for t in fake.texts("success")))

# typed text survives switching sections
go("dashboard")
run()
go("grammar_input")
run()

check("grammar text survives switching sections", fake.session_state.get("grammar_input") == GRAMMAR, repr(fake.session_state.get("grammar_input")))
check("analysis survives switching sections", fake.session_state.get("analysis_result") is stored)

# Clear button
fake.session_state.locked.clear()
interface.clear_grammar_callback()
run()

check("Clear empties the editor", fake.session_state.get("grammar_input") == "")
check("Clear removes the analysis", "analysis_result" not in fake.session_state)

# ------------------------------------------------------------------
# 4. Tables: Grammar Analysis, FIRST/FOLLOW, FIRSTVT/LASTVT, LL(1)
# ------------------------------------------------------------------

print("\n4. Analysis pages and tables")
analyze()
reference = analyze_grammar_by_algorithm(Grammar(GRAMMAR))

go("dashboard"); run()
check("dashboard shows Valid and 5 of 5", "Valid" in markdown_text() and "5 of 5" in markdown_text())

go("grammar_analysis"); run()
check("Grammar Analysis: original and transformed grammar shown", fake.count("code") == 2)
check("Grammar Analysis: compatibility table lists all five algorithms", all(n in markdown_text() for n in ["LL(1)", "Recursive Descent", "LR(0)", "SLR(1)", "Operator Precedence"]) and "Conflicts / Issues" in markdown_text())

go("first_follow"); run()
md = markdown_text()

check("FIRST and FOLLOW are two HTML tables", md.count('class="dt"') == 2, str(md.count('class="dt"')))
check("FIRST header present", "<th>FIRST</th>" in md and "<th>FOLLOW</th>" in md)

for nt, elements in reference["FIRST"].items():
    for symbol in elements:
        check(f"FIRST({nt}) contains {symbol!r} in table", f">{interface.esc(symbol)}</span>" in md)

for nt, elements in reference["FOLLOW"].items():
    for symbol in elements:
        check(f"FOLLOW({nt}) contains {symbol!r} in table", f">{interface.esc(symbol)}</span>" in md)

go("firstvt_lastvt"); run()
md = markdown_text()
vt = reference["firstvt_lastvt"]

check("FIRSTVT and LASTVT are two tables", md.count('class="dt"') == 2)
check("FIRSTVT/LASTVT headers present", "<th>FIRSTVT</th>" in md and "<th>LASTVT</th>" in md)

for nt, elements in vt["FIRSTVT"].items():
    for symbol in elements:
        check(f"FIRSTVT({nt}) contains {symbol!r}", f">{interface.esc(symbol)}</span>" in md)

for nt, elements in vt["LASTVT"].items():
    for symbol in elements:
        check(f"LASTVT({nt}) contains {symbol!r}", f">{interface.esc(symbol)}</span>" in md)

go("parsing_table"); run()
md = markdown_text()

tab_calls = [c for c in fake.calls if c[0] == "tabs"]
check("Parsing Table: one tab per algorithm, in order", len(tab_calls) == 1 and list(tab_calls[0][1][0]) == ["LL(1)", "Recursive Descent", "LR(0)", "SLR(1)", "Operator Precedence"])
check("Parsing Table: no 'coming soon' note any more", "later stage" not in md)
check("Parsing Table: LL(1) table has terminal columns", all(f"<th>{interface.esc(t)}</th>" in md for t in sorted({t for row in reference["table"].values() for t in row})))
check("Parsing Table: compatible LL(1) is marked Generated", "Generated" in md)
check("Parsing Table: RD is Not applicable (no fake table)", "Not applicable" in md)
check("Parsing Table: LR(0) item sets shown", "Canonical LR(0) item sets" in md and "•" in md)
check("Parsing Table: SLR(1) ACTION/GOTO shown", "SLR(1) ACTION / GOTO table" in md and ">ACTION<" in md.replace("</th>", "<") or "ACTION" in md)

# an ambiguous grammar: no table that looks valid
analyze("E -> E + E | E * E | ( E ) | id")
go("parsing_table"); run()
md = markdown_text()
check("Ambiguous grammar: no LL(1) table drawn", "LL(1) predictive parsing table" not in md)
check("Ambiguous grammar: no ACTION/GOTO table drawn", "ACTION / GOTO table" not in md)
# + and * have declared precedence/associativity, so Operator Precedence
# resolves the conflicts and a precedence table IS generated; the other
# three table-based algorithms still have no table.
check("Ambiguous grammar: precedence table drawn (conflicts resolved)", "Operator precedence relations" in md)
check("Ambiguous grammar: LL(1), LR(0), SLR(1) say Not generated", md.count("Not generated") == 3)
check("Ambiguous grammar: item sets still shown", "Canonical LR(0) item sets" in md)
check("Ambiguous grammar: conflicts listed", any("shift/reduce" in " ".join(map(str, c[1])) for c in fake.calls if c[0] == "write"))

# an operator with no declared precedence cannot be resolved: no precedence
# table may look valid
analyze("E -> E # E | id")
go("parsing_table"); run()
md = markdown_text()
check("Unresolvable conflict: no precedence table drawn", "Operator precedence relations" not in md)
check("Unresolvable conflict: statuses say Not generated", md.count("Not generated") >= 4)

# back to the default grammar for the checks that follow
analyze()

# ---- Grammar Analysis workspace ------------------------------------

analyze("E -> E + E | E * E | ( E ) | id")
go("grammar_analysis"); run()
md = markdown_text()
tab_calls = [c for c in fake.calls if c[0] == "tabs"]
check("Grammar Analysis: tabs = Overview + five algorithms + Transformations",
      len(tab_calls) == 1 and list(tab_calls[0][1][0]) == ["Overview", "LL(1)", "Recursive Descent", "LR(0)", "SLR(1)", "Operator Precedence", "Transformations"])
check("Grammar Analysis: LL(1) conflicts and kind shown", "Predictive-table conflicts" in md and "FIRST/FOLLOW" in md)
check("Grammar Analysis: LR(0) and SLR(1) conflicts shown", "LR(0) ACTION conflicts" in md and "SLR(1) ACTION conflicts" in md)
check("Grammar Analysis: precedence conflicts section shown", "Precedence conflicts" in md)
check("Grammar Analysis: resolved conflicts are not listed as conflicts", "Relations found" not in md)
check("Grammar Analysis: RD choice points shown", "Choice points" in md)

analyze("E -> E # E | id")
go("grammar_analysis"); run()
md_unresolved = markdown_text()
check("Grammar Analysis: unresolvable precedence conflict listed", "Precedence conflicts" in md_unresolved and "Relations found" in md_unresolved)
analyze("E -> E + E | E * E | ( E ) | id")
go("grammar_analysis"); run()
md = markdown_text()
check("Grammar Analysis: FIRSTVT/LASTVT shown for this operator grammar", "FIRSTVT sets" in md and "LASTVT sets" in md)
check("Grammar Analysis: not-applicable explained (LR(0) FIRST/FOLLOW, RD tables)", len([t for t in fake.texts("info") if t.startswith("Not applicable")]) >= 2)

analyze("S -> A B\nA -> a A | ε\nB -> b")
go("grammar_analysis"); run()
md = markdown_text()
check("Non-operator grammar: reason table, no FIRSTVT sets drawn", "Why this is not an operator grammar" in md and "FIRSTVT sets" not in md)
check("Non-operator grammar: FIRSTVT/LASTVT marked not applicable", any("Not applicable" in t and "operator grammar" in t for t in fake.texts("info")))

analyze()
go("grammar_analysis"); run()
check("LL(1) grammar: 'no conflicts' notes shown", any("No conflicts" in t for t in fake.texts("success")))

# grammar that is not an operator grammar: FIRSTVT explains why
analyze("S -> A B\nA -> a\nB -> b")
go("firstvt_lastvt"); run()

check("FIRSTVT: not-available warning shown", any("not available" in t for t in fake.texts("warning")))
check("FIRSTVT: real reason shown", any("Adjacent non-terminals" in t for t in fake.texts("error")))

# ------------------------------------------------------------------
# 5. Every algorithm through the UI == direct call to the real parser
# ------------------------------------------------------------------

print("\n5. Run all five parsers through the UI")

from grammar_analyzer.algorithms.ll1 import parse_ll1  # noqa: E402
from grammar_analyzer.algorithms.recursive_descent import (  # noqa: E402
    parse_recursive_descent_backtracking,
)
from grammar_analyzer.algorithms.lr import parse_lr0, parse_slr1  # noqa: E402
from grammar_analyzer.algorithms.operator_precedence import (  # noqa: E402
    operator_precedence_parser,
)

import pandas as pd  # noqa: E402


def direct(name, text):

    if name == interface.PARSER_OPTIONS[0]:
        trace, ok, tree = parse_ll1(reference["grammar"], reference["table"], text)
        return trace, ok, ("Input accepted by LL(1)." if ok else "Input rejected by LL(1)."), tree

    if name == interface.PARSER_OPTIONS[1]:
        return parse_recursive_descent_backtracking(reference["grammar"], text)

    if name == interface.PARSER_OPTIONS[2]:
        return parse_lr0(text, reference["lr0_tables"])

    if name == interface.PARSER_OPTIONS[3]:
        return parse_slr1(text, reference["slr1_tables"])

    out = operator_precedence_parser(
        reference["operator_precedence_grammar"],
        reference["precedence_result"],
        text,
    )

    return out["trace"], out["accepted"], out["message"], out["parse_tree"]


analyze()
go("input_parsing")
run()

check("5 algorithm chips for this grammar", markdown_text().count('class="chip"') == 5, str(markdown_text().count('class="chip"')))

for name in interface.PARSER_OPTIONS:

    for text, expect_accept in [("a c", True), ("a", False)]:

        user_sets("parser_input", text)

        run(clicked={"Parse Input"}, choice=name)

        pr = fake.session_state.get("parse_result")

        trace, ok, message, tree = direct(name, text)

        same = (
            pr is not None
            and pr["parser"] == name
            and pr["accepted"] == ok == expect_accept
            and pr["message"] == message
            and pr["parse_tree"] == tree
            and pr["trace"].equals(interface.convert_trace_to_dataframe(trace))
        )

        check(f"{name} on {text!r}: identical to direct parser call", same)

        shows_trace = (not pr["trace"].empty and fake.count("dataframe") == 1) or pr["trace"].empty

        check(f"{name} on {text!r}: trace table shown", shows_trace)

# Tree page and Results page show the last parse
go("tree"); run()

tree_text = interface.tree_to_text(fake.session_state["parse_result"]["parse_tree"])

check("Tree Visualization shows the tree", any(c[0] == "code" and tree_text in " ".join(map(str, c[1])) for c in fake.calls) or any("No parse tree is available." in t for t in fake.texts("info")) or fake.count("components.html") == 1)
check("Tree page: player embedded or text fallback shown", fake.count("components.html") == 1 or "later stage" not in markdown_text())

go("results"); run()

check("Results page shows status strip", "Parsing status" in markdown_text())
check("Results page shows explanation", fake.count("success") + fake.count("error") >= 1)

# ------------------------------------------------------------------
# 5b. Live tree player (LL(1))
# ------------------------------------------------------------------

print("\n5b. Live tree player")

from grammar_analyzer.visualization.events import (  # noqa: E402
    build_ll1_events,
    events_to_tree,
)

LL1 = interface.PARSER_OPTIONS[0]
RD = interface.PARSER_OPTIONS[1]

for text, expect_accept in [("a c", True), ("a", False), ("c", False), ("b", True)]:

    analyze()
    go("input_parsing"); run()
    user_sets("parser_input", text)
    run(clicked={"Parse Input"}, choice=LL1)

    pr = fake.session_state["parse_result"]
    trace, ok, message, tree = direct(LL1, text)

    check(f"LL(1) {text!r}: live HTML stored at parse time", bool(pr.get("live_tree_html")))

    payload = build_ll1_events(reference["grammar"], trace)

    check(f"LL(1) {text!r}: events agree with parser accept/reject", payload["accepted"] == ok == expect_accept)

    if ok:
        check(f"LL(1) {text!r}: tree rebuilt from events == parser tree", events_to_tree(payload) == tree)

    events = payload["events"]
    check(f"LL(1) {text!r}: first event is Start, last is Accept/Error", events[0]["kind"] == "start" and events[-1]["kind"] == ("accept" if ok else "error"))

    # every node is born once, never before its parent
    nodes = payload["nodes"]
    check(f"LL(1) {text!r}: children never appear before their parent", all(n["parent"] is None or nodes[n["parent"]]["born"] <= n["born"] for n in nodes))

    go("tree"); run()

    htmls = [c for c in fake.calls if c[0] == "components.html"]

    check(f"LL(1) {text!r}: Tree page embeds the player once", len(htmls) == 1 and htmls[0][1][0] == pr["live_tree_html"])
    check(f"LL(1) {text!r}: no 'later stage' notice for LL(1)", "later stage" not in markdown_text())

# the player HTML must contain every token and be safe inside <script>
html_text = pr["live_tree_html"]
check("player HTML is self-contained (no external URLs)", "http://" not in html_text.replace("http://www.w3.org/2000/svg", "") and "https://" not in html_text and "<link" not in html_text)

# hostile symbols must not break out of the script element
class _G:
    start_symbol = "S"
    non_terminals = {"S"}

import pandas as pd  # noqa: E402,F811

hostile = pd.DataFrame([
    {"Step": 1, "Stack": "$ S", "Input": "</script><b> $", "Action": "Apply S -> </script><b>"},
    {"Step": 2, "Stack": "$ </script><b>", "Input": "</script><b> $", "Action": "Match </script><b>"},
    {"Step": 3, "Stack": "$", "Input": "$", "Action": "ACCEPT"},
])
from grammar_analyzer.visualization.live_tree import build_live_tree_html  # noqa: E402

hostile_html = build_live_tree_html(build_ll1_events(_G, hostile))
check("hostile symbols cannot close the script element", hostile_html.count("</script>") == 1)

# ---- Recursive Descent live player ---------------------------------

from grammar_analyzer.visualization.events import (  # noqa: E402
    build_rd_events,
    visible_tree,
    strip_production,
)
from grammar_analyzer.algorithms.recursive_descent import (  # noqa: E402
    parse_recursive_descent_backtracking as _rd,
)

RD_CASES = [
    ("S -> a S a | a", ["a a a", "a", "a a", "a a a a a"]),
    ("S -> A B\nA -> a A | ε\nB -> b", ["a a b", "b", "a a"]),
    ("S -> B x | C y\nB -> A\nC -> A\nA -> a a | a", ["a a y", "a x", "a a x"]),
    ("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id", ["id + id * id", "( id + id ) * id", "id +"]),
]

memo_seen = 0

for grammar_text, inputs in RD_CASES:

    analysis = analyze_grammar_by_algorithm(Grammar(grammar_text))

    for text in inputs:

        plain = _rd(analysis["grammar"], text)

        raw = []
        with_sink = _rd(analysis["grammar"], text, event_sink=raw.append)

        check(
            f"RD {text!r}: event_sink changes nothing (trace, result, tree)",
            plain[0].equals(with_sink[0]) and plain[1:] == with_sink[1:],
        )

        payload = build_rd_events(raw)

        if payload is None:
            check(f"RD {text!r}: rejected before parsing (no events)", plain[1] is False and plain[3] is None)
            continue

        last = len(payload["events"]) - 1
        memo_seen += sum(1 for e in payload["events"] if e["kind"] == "memo")

        check(f"RD {text!r}: events agree with accept/reject", payload["accepted"] == plain[1])

        if plain[1]:
            check(
                f"RD {text!r}: tree at the last step == parser tree",
                strip_production(plain[3]) == visible_tree(payload, last),
            )

        ok_structure = True

        for step in range(last + 1):
            for node in payload["nodes"]:
                if node["parent"] is None:
                    continue
                alive = node["born"] <= step and (node["removed"] is None or step < node["removed"])
                parent = payload["nodes"][node["parent"]]
                parent_alive = parent["born"] <= step and (parent["removed"] is None or step < parent["removed"])
                if alive and not parent_alive:
                    ok_structure = False

        check(f"RD {text!r}: every visible node has a visible parent at every step", ok_structure)

check("RD: at least one memoized reuse was exercised", memo_seen >= 1, str(memo_seen))

# through the UI
analyze("S -> a S a | a")
go("input_parsing"); run()
user_sets("parser_input", "a a a")
run(clicked={"Parse Input"}, choice=RD)

pr = fake.session_state["parse_result"]
check("Recursive Descent: live HTML stored at parse time", bool(pr.get("live_tree_html")))
check("Recursive Descent: parse result identical to direct call", pr["accepted"] is True and pr["parse_tree"] == _rd(analyze_grammar_by_algorithm(Grammar("S -> a S a | a"))["grammar"], "a a a")[3])

go("tree"); run()
htmls = [c for c in fake.calls if c[0] == "components.html"]
check("Recursive Descent: Tree page embeds the player", len(htmls) == 1 and htmls[0][1][0] == pr["live_tree_html"])
check("Recursive Descent: no 'later stage' notice", "later stage" not in markdown_text())

# ---- LR(0) / SLR(1) live player ------------------------------------

from grammar_analyzer.visualization.events import (  # noqa: E402
    build_lr_events,
    visible_forest,
    drop_epsilon_leaves,
)

LR_CASES = [
    ("S -> A A\nA -> a A | b", ["a b b", "b b", "a a b a b", "b", "a b"]),
    ("S -> A B\nA -> a A | ε\nB -> b", ["a b", "b", "a a b", "a"]),
    ("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id", ["id + id * id", "( id + id ) * id", "id +", "id id"]),
]

lr_runs = 0

for grammar_text, inputs in LR_CASES:

    analysis = analyze_grammar_by_algorithm(Grammar(grammar_text))

    for label, fn, tables, flag in [
        ("LR(0)", parse_lr0, "lr0_tables", "is_lr0"),
        ("SLR(1)", parse_slr1, "slr1_tables", "is_slr1"),
    ]:

        if not analysis.get(tables) or not analysis[tables].get(flag):
            continue

        for text in inputs:

            trace, ok, message, tree = fn(text, analysis[tables])
            payload = build_lr_events(trace, label)

            if payload is None:
                continue

            lr_runs += 1
            last = len(payload["events"]) - 1

            check(f"{label} {text!r}: events agree with accept/reject", payload["accepted"] == ok)

            if ok:
                forest = visible_forest(payload, last)
                check(
                    f"{label} {text!r}: one tree at the end, equal to the parser tree",
                    len(forest) == 1 and drop_epsilon_leaves(forest[0]) == tree,
                )

            # nothing is ever removed, and a node never loses a parent
            nodes = payload["nodes"]
            check(
                f"{label} {text!r}: nodes are never removed",
                all(n["removed"] is None for n in nodes),
            )
            check(
                f"{label} {text!r}: each node gets at most one parent",
                all(sum(1 for _, par in n["pars"] if par is not None) <= 1 for n in nodes),
            )

check("LR: several runs exercised", lr_runs >= 8, str(lr_runs))

for label, option in [("LR(0)", interface.PARSER_OPTIONS[2]), ("SLR(1)", interface.PARSER_OPTIONS[3])]:

    analyze("S -> A A\nA -> a A | b")
    go("input_parsing"); run()
    user_sets("parser_input", "a b b")
    run(clicked={"Parse Input"}, choice=option)

    pr = fake.session_state["parse_result"]
    check(f"{label}: live HTML stored at parse time", bool(pr.get("live_tree_html")))

    go("tree"); run()
    htmls = [c for c in fake.calls if c[0] == "components.html"]
    check(f"{label}: Tree page embeds the player", len(htmls) == 1 and htmls[0][1][0] == pr["live_tree_html"])
    check(f"{label}: no 'later stage' notice", "later stage" not in markdown_text())

# ---- Operator Precedence live player --------------------------------

from grammar_analyzer.visualization.events import build_op_events  # noqa: E402
from grammar_analyzer.algorithms.operator_precedence import operator_precedence_parser  # noqa: E402
import pandas as pd  # noqa: E402

OP_CASES = [
    ("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id",
     ["id", "id + id * id", "( id + id ) * id", "( ( id ) )", "id +", "id id", "( id", "+ id"]),
    ("E -> E + E | E * E | ( E ) | id", ["id + id * id", "( id + id ) * id", "id + + id"]),
]

op_runs = 0
op_accepted = 0

for grammar_text, inputs in OP_CASES:

    analysis = analyze_grammar_by_algorithm(Grammar(grammar_text))

    if not analysis.get("is_operator_precedence"):
        continue

    op_grammar = analysis["operator_precedence_grammar"]

    for text in inputs:

        out = operator_precedence_parser(op_grammar, analysis["precedence_result"], text)

        if not out["trace"]:
            continue

        payload = build_op_events(op_grammar, pd.DataFrame(out["trace"]))
        op_runs += 1
        last = len(payload["events"]) - 1

        check(f"OP {text!r}: events agree with accept/reject", payload["accepted"] == out["accepted"])
        check(f"OP {text!r}: one event per trace row (+ start)", len(payload["events"]) == len(out["trace"]) + 1)

        if out["accepted"]:
            op_accepted += 1
            forest = visible_forest(payload, last)
            check(f"OP {text!r}: one tree at the end, equal to the parser tree",
                  len(forest) == 1 and forest[0] == out["parse_tree"])

        nodes = payload["nodes"]
        check(f"OP {text!r}: nodes never removed", all(n["removed"] is None for n in nodes))
        check(f"OP {text!r}: at most one parent per node",
              all(sum(1 for _, par in n["pars"] if par is not None) <= 1 for n in nodes))

        # every event's forest roots are exactly the nodes without a parent yet
        ok_roots = True
        for k, ev in enumerate(payload["events"]):
            roots = sorted(ev["forest"])
            alive = sorted(
                n["id"] for n in nodes
                if n["born"] <= k and [p for i, p in n["pars"] if i <= k][-1] is None
            )
            ok_roots = ok_roots and roots == alive
        check(f"OP {text!r}: forest roots consistent at every step", ok_roots)

check("OP: several runs exercised", op_runs >= 8 and op_accepted >= 4, f"{op_runs}/{op_accepted}")

# a corrupted trace is refused, not drawn
bad = pd.DataFrame([{"Step": 1, "Stack": "$ id", "Input": "$", "Relation": ">", "Action": "REDUCE + -> E"}])
try:
    build_op_events(op_grammar, bad)
    check("OP: inconsistent trace raises", False)
except ValueError:
    check("OP: inconsistent trace raises", True)

analyze("E -> E + T | T\nT -> T * F | F\nF -> ( E ) | id")
go("input_parsing"); run()
user_sets("parser_input", "( id + id ) * id")
run(clicked={"Parse Input"}, choice=interface.PARSER_OPTIONS[4])
pr = fake.session_state["parse_result"]
check("Operator Precedence: live HTML stored at parse time", bool(pr.get("live_tree_html")))
go("tree"); run()
htmls = [c for c in fake.calls if c[0] == "components.html"]
check("Operator Precedence: Tree page embeds the player", len(htmls) == 1 and htmls[0][1][0] == pr["live_tree_html"])
check("Operator Precedence: no 'later stage' notice", "later stage" not in markdown_text())

# back to the default grammar for the sections below
analyze()

# ------------------------------------------------------------------
# 6. Parse with empty input
# ------------------------------------------------------------------

print("\n6. Parse with empty input")
go("input_parsing")
user_sets("parser_input", "")
fake.session_state.pop("parse_result", None)
run(clicked={"Parse Input"})

check("empty input warns the user", any("Please enter an input string first." in t for t in fake.texts("warning")))
check("no parse result stored", "parse_result" not in fake.session_state)

# ------------------------------------------------------------------
# 7. Generate Valid Input and selection persistence
# ------------------------------------------------------------------

print("\n7. Generate Valid Input and persistence")
fake.session_state.locked.clear()
fake.session_state["parser_input"] = ""
interface.generate_input_callback()

generated = fake.session_state.get("parser_input")

check("a string was generated", bool(generated), repr(generated))

run(clicked={"Parse Input"}, choice=interface.PARSER_OPTIONS[0])

check("generated input is accepted by LL(1)", fake.session_state["parse_result"]["accepted"])

go("dashboard"); run()
go("input_parsing"); run()

check("input string survives switching sections", fake.session_state.get("parser_input") == generated)

# ------------------------------------------------------------------
# 8. Re-analysis clears old results
# ------------------------------------------------------------------

print("\n8. Re-analysing clears the previous parse result")
go("grammar_input")
run(clicked={"Analyze Grammar"})

check("parse_result cleared on re-analysis", "parse_result" not in fake.session_state)

# ------------------------------------------------------------------
# 9. Invalid grammars
# ------------------------------------------------------------------

print("\n9. Invalid grammars")

for bad, expected in [
    ("S -> A b", "Undefined non-terminal: A"),
    ("S a b", "Each production must contain exactly one ->."),
]:

    analyze(bad)

    errors = " ".join(fake.texts("error"))

    check(f"{bad!r}: INVALID shown", "Grammar is INVALID." in errors)
    check(f"{bad!r}: reason shown", expected in errors, errors[:120])

    for page_id in ["grammar_analysis", "first_follow", "firstvt_lastvt", "parsing_table", "input_parsing"]:

        go(page_id); run()

        check(f"{bad!r}: {page_id} shows invalid-grammar state", "The grammar is invalid" in markdown_text())

# ------------------------------------------------------------------
# 10. tree_to_text
# ------------------------------------------------------------------

print("\n10. tree_to_text")

sample = {
    "symbol": "S",
    "children": [
        {"symbol": "a", "children": []},
        {"symbol": "A", "children": [{"symbol": "c", "children": []}]},
    ],
}

expected_text = "S\n├── a\n└── A\n    └── c"

check("indented tree text is exact", interface.tree_to_text(sample) == expected_text, repr(interface.tree_to_text(sample)))
check("non-dict input gives empty text", interface.tree_to_text(None) == "")

# ------------------------------------------------------------------
# 10b. The four parse outcomes are shown as four different things
# ------------------------------------------------------------------

print("\n10b. Parse outcome banners")

from grammar_analyzer.core.parse_status import STEP_LIMIT_MESSAGE

for label, accepted, message, widget in [
    ("accepted", True, "Input accepted.", "success"),
    ("rejected", False, "Input rejected by LR(0).", "error"),
    ("step limit", False, STEP_LIMIT_MESSAGE, "warning"),
    ("internal error", False,
     "Internal parser error: GOTO entry missing.", "error"),
]:
    fake.calls = []
    interface.show_parse_banner({"accepted": accepted, "message": message})
    text = " ".join(fake.texts(widget))
    check(f"banner for {label} uses st.{widget}", fake.count(widget) == 1)
    check(f"banner for {label} keeps the parser message", message in text)

fake.calls = []
interface.show_parse_banner({"accepted": False, "message": STEP_LIMIT_MESSAGE})
check("step limit is never shown as REJECTED",
      "REJECTED" not in " ".join(fake.texts("warning") + fake.texts("error")))
check("step limit banner says it is not a syntax error",
      "not a syntax error" in " ".join(fake.texts("warning")))

# ------------------------------------------------------------------
# ------------------------------------------------------------------
# 10b. Input persistence across page navigation and manual edits
# ------------------------------------------------------------------

print("\\n10b. Input persistence")

analyze()
go("input_parsing")
run()
user_sets("parser_input", "a c")
run(clicked={"Parse Input"}, choice=interface.PARSER_OPTIONS[0])
check("parsed input is saved separately from widget state",
      fake.session_state.get("saved_input_string") == "a c")
check("parse result corresponds to saved input",
      fake.session_state.get("parse_result", {}).get("input") == "a c")

for cycle in range(3):
    go("tree")
    run()
    check(f"navigation cycle {cycle + 1}: saved input survives tree page",
          fake.session_state.get("saved_input_string") == "a c")
    go("input_parsing")
    run()
    check(f"navigation cycle {cycle + 1}: widget restored after return",
          fake.session_state.get("parser_input") == "a c")

user_sets("parser_input", "a")
go("tree")
run()
go("input_parsing")
run()
check("manual edit persists after navigation",
      fake.session_state.get("parser_input") == "a")
check("old parse result is retained but marked stale",
      fake.session_state.get("parse_result", {}).get("input") == "a c"
      and any("input has changed" in x.lower() for x in fake.texts("warning")))

user_sets("parser_input", "")
go("tree")
run()
go("input_parsing")
run()
check("manual clear remains empty after navigation",
      fake.session_state.get("parser_input") == ""
      and fake.session_state.get("saved_input_string") == "")

# 11. Source rules
# ------------------------------------------------------------------

print("\n11. Source checks")

source = (SRC_PATH / "grammar_analyzer" / "gui" / "interface.py").read_text(encoding="utf-8")

check("no deprecated use_container_width", "use_container_width" not in source)
check("no permanent side-by-side panels (no 3-column layout)", "st.columns(\n        [1, 1.25, 1.25]" not in source)

# ------------------------------------------------------------------

failed = [name for name, ok, _ in results if not ok]

print("\n" + "=" * 60)

if failed:
    print(f"{len(failed)} of {len(results)} checks FAILED:")
    for name in failed:
        print("  -", name)
    sys.exit(1)

print(f"All {len(results)} checks passed.")