# Compiler Grammar Analyzer

Compiler Grammar Analyzer is a browser-based tool for studying **context-free grammars (CFGs)**. You type a grammar, and the program shows what is wrong or right with it, which parsing algorithms can handle it, and how each algorithm parses a string, step by step, with tables and parse trees.

The program is written in **Python**. Its interface is built with **[Streamlit](https://streamlit.io)**, so it runs in your web browser, and no knowledge of web development is needed to use it.

---

## Contents

1. [What the program does](#1-what-the-program-does)
2. [Installation and running](#2-installation-and-running)
3. [A first walk-through](#3-a-first-walk-through)
4. [Grammar input format](#4-grammar-input-format)
5. [The five parsing algorithms](#5-the-five-parsing-algorithms)
6. [Grammar analysis features](#6-grammar-analysis-features)
7. [Running the tests](#7-running-the-tests)
8. [Project structure](#8-project-structure)
9. [Known limitations](#9-known-limitations)

---

## 1. What the program does

- Reads and validates a grammar, and reports errors and warnings.
- Lists the terminals, non-terminals and the start symbol.
- Removes unreachable and non-productive symbols for the top-down analysis.
- Calculates **FIRST** and **FOLLOW** sets, and **FIRSTVT** and **LASTVT** sets.
- Detects and removes **left recursion** (direct and indirect, when possible).
- Applies **left factoring**.
- Checks whether the grammar is **compatible** with each of five parsing algorithms and explains the verdict.
- Builds the **parsing tables** (LL(1), LR(0), SLR(1), Operator Precedence).
- Parses an input string with any compatible algorithm, showing a step-by-step trace.
- Draws a **parse tree** with a live, step-by-step player (Play, Pause, Previous, Next, Replay, zoom and speed controls).
- Generates a random valid input string for your grammar.

**Technologies used:** Python, Streamlit (user interface) and Pandas (tables).

---

## 2. Installation and running

These steps assume you have never used the project before.

### Step 1: Install Python

1. Go to <https://www.python.org/downloads/> and download Python (the project was tested with Python 3.13; a recent 3.x version is recommended).
2. Run the installer. **On Windows, tick "Add Python to PATH"** on the first screen of the installer.
3. Check the installation by opening a terminal (Command Prompt or PowerShell on Windows, Terminal on macOS or Linux) and typing:

   ```bash
   python --version
   ```

   If this prints a version number, Python is installed. (On some macOS or Linux systems the command is `python3` instead of `python`. If so, use `python3` everywhere below.)

### Step 2: Open the project folder in the terminal

Unzip the project, then move into the folder that contains `app.py` and `requirements.txt`:

```bash
cd path/to/Compiler_Grammar_Analyzer
```

Replace `path/to/` with the real location, for example `cd C:\Users\You\Downloads\Compiler_Grammar_Analyzer`.

### Step 3: Install the dependencies

```bash
python -m pip install -r requirements.txt
```

This installs Streamlit, Pandas and the other packages listed in `requirements.txt`.

### Step 4: Run the application

```bash
python -m streamlit run app.py
```

Streamlit starts a small local server and opens the application in your browser, usually at <http://localhost:8501>. If it does not open by itself, copy that address into your browser.

To stop the program, press `Ctrl + C` in the terminal.

> **Important:** run the command from the project folder (the one containing `app.py`). If you see "File does not exist: app.py", you are in the wrong folder.

---

## 3. A first walk-through

The sidebar on the left has nine pages:

| Page | What it is for |
|---|---|
| **Dashboard** | Overview of the current grammar and its status. |
| **Grammar Input** | Type the grammar and press **Analyze Grammar**. |
| **Grammar Analysis** | Compatibility with the five algorithms, plus a detailed workspace for each algorithm and the grammar transformations. |
| **FIRST & FOLLOW Sets** | FIRST and FOLLOW tables. |
| **FIRSTVT & LASTVT Sets** | The sets used by Operator Precedence. |
| **Parsing Table** | One tab per algorithm with its table (Recursive Descent has none and says so). |
| **Input String Parsing** | Choose an algorithm, enter a string and parse it. |
| **Tree Visualization** | The parse tree of the most recent parse, with the live player. |
| **Algorithm Results** | Summary of the results for all algorithms. |

Quick start:

1. Open **Grammar Input** and type:

   ```text
   S -> ( S ) | a
   ```

2. Press **Analyze Grammar**.
3. Open **Grammar Analysis** to see which algorithms can parse this grammar.
4. Open **Input String Parsing**, type `( ( a ) )` (or press **Generate Valid Input**), pick an algorithm and press **Parse Input**.
5. Open **Tree Visualization** to watch the parse tree being built.

---

## 4. Grammar input format

Write **one production rule per line**.

```text
S -> a A | b
A -> c
```

### The rules

| Element | Rule |
|---|---|
| **Arrow** | `->` separates the left side from the right side. The Unicode arrow `→` is accepted too. Each line must contain exactly one arrow. |
| **Alternatives** | `\|` separates alternatives on the right side: `A -> a \| b \| c`. |
| **Several rules for one non-terminal** | Allowed: either put all alternatives on one line, or repeat the left side on several lines. |
| **Non-terminals** | Symbols that start with an **uppercase letter**: `S`, `E`, `Expr`, `A1`, `E'`. |
| **Terminals** | Everything else: lowercase words such as `a`, `id`, `num`, and symbols such as `+`, `*`, `(`, `)`, `=`. |
| **Start symbol** | The left side of the **first** rule. |
| **Epsilon (empty string)** | Write `ε`, or `epsilon`, `eps` or `epi` (not case-sensitive). It must be alone in its alternative: `A -> ε`. |

To use the pipe character itself as a terminal, write a backslash before it (`\|`, with spaces around it) so it is not read as an alternative separator.

### Spacing: separate symbols with spaces

Put **spaces between the symbols** of a right side. Spacing is how the program knows where one symbol ends and the next begins.

```text
E -> E + T | T
T -> T * F | F
F -> ( E ) | id
```

Without spaces the program has to guess. For example, `S -> aSb | ab` is read with a terminal called `ab`, not as the two terminals `a` and `b`. Write `S -> a S b | a b` to avoid surprises.

### Supported formatting

- Blank lines are ignored.
- Extra spaces around `->` and `|` do not matter.
- A grammar needs at least one rule, and every non-terminal that is used must have a rule of its own. Errors are listed on the page after you press **Analyze**, with the line number.

### Examples that work

```text
S -> a A | b
A -> c
```

```text
S -> ( S ) | a
```

```text
E -> E + T | T
T -> T * F | F
F -> ( E ) | id
```

```text
S -> a A
A -> b A | ε
```

### Input strings

For parsing, enter the tokens of the string you want to test, for example `id + id * id`. Put spaces between tokens, or write the string without spaces. All five parsers accept both forms: `id + id` (spaced) and `id+id` (compact). Compact input is split using the grammar's own terminals, longest match first, so a multi-character terminal such as `id` stays one token. Do not mix the two styles inside one string (`id +id` is read as the unknown symbol `+id`).

### Parse results

After **Parse Input**, the result is always one of four things, shown with different colours and wording:

| Result | Meaning |
|---|---|
| **Accepted** (green) | The string belongs to the language of the grammar. |
| **Rejected** (red) | The string does not belong to the language (a syntax error in the input). |
| **Not decided: step limit reached** (yellow) | `Parsing stopped: step limit reached. The parser could not complete within the allowed number of steps.` The safety limit stopped the parser, so nothing is known about the string. This is **not** a syntax error. |
| **Internal parser error** (red) | The parser's own tables or stacks were inconsistent. This points to a problem in the program, not in your input. |

---

## 5. The five parsing algorithms

The program first checks every algorithm against your grammar and shows **Compatible**, **Not compatible** or an error, together with the reason. Only the algorithms that can handle the grammar are offered on the **Input String Parsing** page.

### 5.1 LL(1): table-driven predictive parsing

- **How it works:** a top-down parser reads the input from left to right and builds a leftmost derivation. It uses a stack and a **parsing table**. With the top of the stack and **one** lookahead token, the table says which production to use. No guessing and no going back.
- **Grammars supported:** LL(1) grammars: no left recursion, no common prefixes between alternatives, and no overlapping choices.
- **Compatibility check:** the program removes left recursion and applies left factoring, calculates FIRST and FOLLOW, then builds the table. If any cell needs two productions, the grammar is **not** LL(1). A strict "as typed" verdict (no transformation applied) is shown in the status summary on the Grammar Analysis page.
- **Parsing table:** yes, rows are non-terminals and columns are terminals and `$`.
- **Parsing an input string:** step by step, the trace has the columns Step, Stack, Input and Action.
- **Visual output:** the LL(1) table, the step trace and a live parse tree.

### 5.2 Recursive Descent with Backtracking

- **How it works:** a top-down parser with one function per non-terminal. A function tries its alternatives in order. If an alternative fails, the parser **backtracks** and tries the next one.
- **Grammars supported:** most grammars, including ones that are not LL(1), such as grammars with common prefixes. **Left recursion is the exception**: a recursive descent parser would call itself forever on it.
- **Compatibility check:** left recursion and common prefixes are removed or factored first. If left recursion **remains** after the transformation (for example, indirect left recursion combined with ε-productions, which the automatic removal cannot handle), the grammar is reported as **Not compatible** with a clear reason, and the parser is not offered for it. LL(1) conflicts do not make the grammar incompatible; they only mean the parser has to backtrack.
- **Parsing table:** no. Recursive descent decides by trying alternatives, so no table is built.
- **Parsing an input string:** the trace has the columns Step, Function, Remaining Input, Position, Depth and Action, listing every attempted function call and every backtrack. Safety limits (5000 steps, recursion depth 200) stop runaway parses; when one is hit, the result is "step limit reached", not "rejected".
- **Visual output:** the step trace and a live parse tree.

### 5.3 LR(0)

- **How it works:** a bottom-up (shift-reduce) parser. It builds the **canonical collection of LR(0) item sets** (the states) and a table of **ACTION** and **GOTO** entries. It shifts input onto a stack and reduces when a right side is complete. It uses **no lookahead** to decide.
- **Grammars supported:** the small class of LR(0) grammars: no state may contain both a complete item and another item that needs a decision.
- **Compatibility check:** the program builds the LR(0) states on the original grammar (augmented with `S'`) and reports every shift/reduce or reduce/reduce conflict.
- **Parsing table:** yes, ACTION and GOTO, built from the states.
- **Parsing an input string:** the trace has the columns Step, Stack, Input and Action (shift, reduce, accept).
- **Visual output:** the item-set states, the ACTION/GOTO table, the step trace and a live bottom-up parse tree.

### 5.4 SLR(1)

- **How it works:** the same machine as LR(0), but a reduction `A -> α` is only placed under the terminals in **FOLLOW(A)**. That single lookahead token resolves many conflicts that LR(0) cannot.
- **Grammars supported:** SLR(1) grammars, which include all LR(0) grammars and most expression grammars with left recursion.
- **Compatibility check:** the program builds the SLR(1) table on the original grammar. If any cell receives two different actions, the grammar is **not** SLR(1).
- **Parsing table:** yes, ACTION and GOTO.
- **Parsing an input string:** same trace as LR(0).
- **Visual output:** the states, the ACTION/GOTO table, the step trace and a live bottom-up parse tree.

### 5.5 Operator Precedence

- **How it works:** a bottom-up parser for **operator grammars**. It does not use item sets. It compares the **terminal on top of the stack** with the **next input terminal** using a table of precedence relations: `<` (shift), `>` (reduce, the handle ends here) and `=` (same handle). When it reduces, it finds the handle on the stack and replaces it by a non-terminal.
- **Grammars supported:** operator grammars: no ε-productions and no two non-terminals next to each other on a right side. Every right side must identify one production (two productions with the same right side are rejected). An ambiguous grammar such as `E -> E + E | E * E | ( E ) | id` is accepted, because conflicts between the operators `+ - * / % ^ **` are resolved by the built-in precedence (`^` highest, then `* / %`, then `+ -`) and associativity (`^` and `**` are right-associative, the others left-associative).
- **Compatibility check:** the program checks the operator-grammar shape, calculates FIRSTVT and LASTVT, builds the relation table, and reports every pair of terminals that still has more than one relation after precedence and associativity have been applied.
- **Parsing table:** yes, the precedence relation table (rows and columns are the terminals and `$`).
- **Parsing an input string:** the trace has the columns Step, Stack, Input, Relation and Action. Input may be spaced (`id + id`) or compact (`id+id`).
- **Visual output:** the relation table, the FIRSTVT and LASTVT sets, the step trace and a live parse tree.

### Quick comparison

| Algorithm | Direction | Table | Lookahead | Left recursion |
|---|---|---|---|---|
| LL(1) | Top-down | Yes (LL(1) table) | 1 token | Must be removed |
| Recursive Descent | Top-down | No | None (backtracks) | Must be removed |
| LR(0) | Bottom-up | Yes (ACTION/GOTO) | None | Allowed |
| SLR(1) | Bottom-up | Yes (ACTION/GOTO) | 1 token (FOLLOW) | Allowed |
| Operator Precedence | Bottom-up | Yes (relations) | Compares terminals | Allowed |

---

## 6. Grammar analysis features

All of these are implemented and available in the interface.

| Feature | Where to find it | What it does |
|---|---|---|
| **Grammar input and validation** | Grammar Input | Reads the rules and reports errors (bad arrows, empty bodies, undefined non-terminals) and warnings (unreachable or non-productive symbols). |
| **Terminals and non-terminals** | Dashboard, Grammar Analysis | Lists both sets and the start symbol. |
| **FIRST and FOLLOW** | FIRST & FOLLOW Sets | Standard FIRST and FOLLOW sets of the top-down grammar. |
| **FIRSTVT and LASTVT** | FIRSTVT & LASTVT Sets | The terminal sets used to build Operator Precedence relations. |
| **Compatibility checking** | Grammar Analysis, Algorithm Results | One verdict and one explanation for each algorithm. |
| **Left recursion detection** | Grammar Analysis (transformations) | Finds direct, indirect and ε-hidden left recursion and shows the recursive path. |
| **Left recursion elimination** | Grammar Analysis (transformations) | Rewrites `A -> A α \| β` to `A -> β A'` and `A' -> α A' \| ε`; indirect recursion is removed by substitution first. When recursion cannot be removed, the program says so and shows a warning. |
| **Left factoring** | Grammar Analysis (transformations) | Factors common prefixes into a new non-terminal. |
| **Parsing tables** | Parsing Table | LL(1) table, LR(0) and SLR(1) ACTION/GOTO tables, Operator Precedence relation table. |
| **Parse trees** | Tree Visualization | The tree of the most recent parse, also available as text. |
| **Step-by-step parsing** | Input String Parsing, Tree Visualization | A full trace table, and a live player that builds the tree one step at a time. |
| **Random input generation** | Input String Parsing | **Generate Valid Input** creates a string the grammar can derive. |

Top-down analysis (LL(1) and Recursive Descent) works on a cleaned and transformed copy of the grammar. LR(0), SLR(1) and Operator Precedence use the grammar exactly as typed. The pages say which version was used.

---

## 7. Running the tests

The automated tests are in the `tests/` folder. From the project folder:

```bash
python -m unittest discover -s tests -v
```

If you have `pytest` installed (`python -m pip install pytest`), you can also run:

```bash
python -m pytest tests
```

---

## 8. Project structure

```text
Compiler_Grammar_Analyzer/
│
├── app.py                  # Starts the Streamlit application
├── main.py                 # Small command-line version (FIRST/FOLLOW, LL(1))
├── requirements.txt        # Python dependencies
├── README.md
│
├── .streamlit/config.toml  # Streamlit theme
├── examples/               # Sample grammars
│
├── src/grammar_analyzer/
│   ├── core/               # Grammar reader, validator, FIRST/FOLLOW,
│   │                       # analyzer, compatibility checker
│   ├── algorithms/         # LL(1), Recursive Descent, LR(0)/SLR(1),
│   │                       # Operator Precedence
│   ├── transformations/    # Left-recursion removal, left factoring
│   ├── visualization/      # Tables, parse trees, live tree player
│   ├── gui/                # Streamlit interface and theme
│   └── input_generator.py  # Random valid input strings
│
└── tests/                  # Automated tests
```

---

## 9. Known limitations

- Grammar symbols are recognised by their spelling: non-terminals start with an uppercase letter, everything else is a terminal. Separate symbols with spaces to avoid mistakes.
- Left recursion hidden behind ε-productions, or indirect left recursion in a grammar with ε-productions, cannot be removed automatically. The program then marks Recursive Descent as not compatible and shows a warning instead of giving a misleading result.
- Input strings must be either fully spaced or fully compact; mixing the two (`id +id`) is read as an unknown symbol.
- Operator precedence and associativity are built in for the operators `+ - * / % ^ **`. Other operators in an ambiguous grammar cannot be ranked, and the conflict is reported.
- Every parser has a safety limit that stops an endless loop. The LR and Operator Precedence limits grow with the length of the input (at least 1000 and 500 steps, and 50 steps per token for long strings). Recursive Descent uses 5000 steps and a recursion depth of 200. A string stopped by a limit is reported as *not decided*, never as rejected.
