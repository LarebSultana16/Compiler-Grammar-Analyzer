"""Grammar representation and shared input tokenizer.

This module is independent of the GUI so UI changes cannot affect grammar logic.
"""
import re
from collections import defaultdict

# CELL 2: Grammar Reader

class Grammar:

    # Accepted spellings of the empty string (case-insensitive)
    EPSILON_WORDS = {"ε", "epsilon", "eps", "epi"}

    def __init__(self, grammar_text):

        self.grammar_text = grammar_text
        self.productions = defaultdict(list)
        self.non_terminals = set()
        self.terminals = set()
        self.start_symbol = None
        self.errors = []

        self.read_grammar()

    def is_non_terminal(self, symbol):
        return bool(re.fullmatch(r"[A-Z][A-Za-z0-9_']*", symbol))

    def read_grammar(self):

        # Accept both "->" and "→" as the production arrow
        lines = [
            line.replace("→", "->")
            for line in self.grammar_text.strip().splitlines()
        ]

        if not lines:
            self.errors.append("Grammar cannot be empty.")
            return

        # First pass: identify all left-hand-side symbols
        for line_number, line in enumerate(lines, start=1):

            line = line.strip()

            if not line:
                continue

            if line.count("->") != 1:
                self.errors.append(
                    f"Line {line_number}: Each production must contain exactly one ->."
                )
                continue

            lhs, rhs = line.split("->")

            lhs = lhs.strip()

            if not lhs or not self.is_non_terminal(lhs):
                self.errors.append(
                    f"Line {line_number}: Invalid non-terminal on left side."
                )
                continue

            self.non_terminals.add(lhs)

            if self.start_symbol is None:
                self.start_symbol = lhs

        # Second pass: read production alternatives
        for line_number, line in enumerate(lines, start=1):

            line = line.strip()

            if not line or line.count("->") != 1:
                continue

            lhs, rhs = line.split("->")
            lhs = lhs.strip()
            rhs = rhs.strip()

            if lhs not in self.non_terminals:
                continue

            if not rhs:
                self.errors.append(
                    f"Line {line_number}: Production body cannot be empty. "
                    "Use ε, epsilon, eps or epi for epsilon."
                )
                continue

            # Split only unescaped alternative separators. A literal
            # terminal pipe is written as \| and restored after tokenization.
            alternatives = re.split(r"(?<!\\)\|", rhs)

            def tokenize_alternative(alternative):
                text = alternative.strip()
                if not text:
                    return []

                # Explicit whitespace separates complete symbols.
                if re.search(r"\s", text):
                    raw_tokens = text.split()
                    return [
                        "ε" if token.lower() in self.EPSILON_WORDS
                        else "|" if token == r"\|"
                        else token
                        for token in raw_tokens
                    ]

                # In compact input, match declared non-terminals first.
                known_non_terminals = sorted(
                    self.non_terminals, key=len, reverse=True
                )
                tokens = []
                position = 0

                while position < len(text):
                    if text.startswith(r"\|", position):
                        tokens.append("|")
                        position += 2
                        continue

                    matched_nt = next(
                        (nt for nt in known_non_terminals
                         if text.startswith(nt, position)),
                        None
                    )
                    if matched_nt is not None:
                        tokens.append(matched_nt)
                        position += len(matched_nt)
                        continue

                    remaining = text[position:]
                    epsilon_match = re.match(
                        r"(?:epsilon|eps|epi|ε)", remaining, re.IGNORECASE
                    )
                    if epsilon_match:
                        tokens.append("ε")
                        position += len(epsilon_match.group(0))
                        continue

                    terminal_match = re.match(r"[a-z][a-z0-9_]*", remaining)
                    if terminal_match:
                        tokens.append(terminal_match.group(0))
                        position += len(terminal_match.group(0))
                        continue

                    identifier_match = re.match(
                        r"[A-Z][A-Za-z0-9_']*", remaining
                    )
                    if identifier_match:
                        tokens.append(identifier_match.group(0))
                        position += len(identifier_match.group(0))
                        continue

                    tokens.append(text[position])
                    position += 1

                return tokens

            for alternative in alternatives:

                symbols = tokenize_alternative(alternative)

                if not symbols:
                    self.errors.append(
                        f"Line {line_number}: Empty alternative. Use ε, epsilon, eps or epi."
                    )
                    continue

                if "ε" in symbols and len(symbols) > 1:
                    self.errors.append(
                        f"Line {line_number}: ε must appear alone."
                    )
                    continue

                self.productions[lhs].append(symbols)

        # Identify terminals
        for lhs, alternatives in self.productions.items():

            for alternative in alternatives:

                for symbol in alternative:

                    if symbol == "ε":
                        continue

                    if symbol not in self.non_terminals:

                        if self.is_non_terminal(symbol):
                            self.errors.append(
                                f"Undefined non-terminal: {symbol}"
                            )
                        else:
                            self.terminals.add(symbol)

        if self.start_symbol is None:
            self.errors.append("No valid start symbol found.")

        self.terminals.discard("ε")

    def show_grammar(self):

        print("START SYMBOL:", self.start_symbol)
        print("\nNON-TERMINALS:", sorted(self.non_terminals))
        print("TERMINALS:", sorted(self.terminals))

        print("\nPRODUCTIONS:")

        for lhs, alternatives in self.productions.items():

            right_sides = [
                " ".join(alt) for alt in alternatives
            ]

            print(f"{lhs} -> {' | '.join(right_sides)}")

# ============================================================
# SHARED INPUT TOKENIZER
# Supports both explicitly spaced input and compact input.
# ============================================================
def tokenize_input_string(input_string, known_terminals):
    """Tokenize input using explicit spaces or longest-terminal matching.

    Unmatched characters are retained as unknown tokens so each parser/UI
    can report them through its existing validation path.
    """
    text = str(input_string or "").strip()
    if not text:
        return []

    # Explicitly spaced input already identifies token boundaries.
    if any(char.isspace() for char in text):
        return text.split()

    terminals = sorted(
        {str(token) for token in known_terminals if str(token) and str(token) != "$"},
        key=lambda token: (-len(token), token)
    )

    # A final end marker is a separate parser token.
    has_end_marker = text.endswith("$")
    body = text[:-1] if has_end_marker else text

    result = []
    position = 0
    while position < len(body):
        match = next(
            (terminal for terminal in terminals
             if body.startswith(terminal, position)),
            None
        )
        if match is not None:
            result.append(match)
            position += len(match)
        else:
            # Keep an unrecognized run together for a clear error message.
            end = position + 1
            while end < len(body) and not any(
                body.startswith(terminal, end) for terminal in terminals
            ):
                end += 1
            result.append(body[position:end])
            position = end

    if has_end_marker:
        result.append("$")
    return result
