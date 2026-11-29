
"""Main entry point for Compiler Grammar Analyzer.

This is a temporary command-line interface.
The browser-based interface will be integrated later.
"""

import sys
from pathlib import Path
from pprint import pprint

# Add the src directory to Python's module search path.
PROJECT_ROOT = Path(__file__).resolve().parent
SRC_PATH = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_PATH))

from grammar_analyzer.core.grammar import Grammar
from grammar_analyzer.core.analyzer import analyze_grammar


def display_results(result):
    """Display grammar analysis results."""

    print("\n" + "=" * 55)
    print("             GRAMMAR ANALYSIS RESULTS")
    print("=" * 55)

    if not result["success"]:
        print("\nAnalysis could not be completed.")
        for message in result.get("messages", []):
            print("-", message)
        return

    if not result["valid"]:
        print("\nGrammar is INVALID.")

        for error in result["errors"]:
            print("ERROR:", error)

        return

    print("\nGrammar is VALID.")

    for warning in result["warnings"]:
        print("WARNING:", warning)

    print("\nFIRST SETS:")
    pprint(result["first_sets"])

    print("\nFOLLOW SETS:")
    pprint(result["follow_sets"])

    print("\nLL(1) PARSING TABLE:")
    pprint(result["ll1_table"])

    print("\nLL(1) STATUS:")
    print("LL(1)" if result["is_ll1"] else "Not LL(1)")

    if result["conflicts"]:
        print("\nLL(1) CONFLICTS:")
        pprint(result["conflicts"])

    print("\nANALYSIS MESSAGES:")
    for message in result["messages"]:
        print("-", message)

    print("\n" + "=" * 55)


def main():
    """Start the command-line application."""

    print("=" * 55)
    print("             COMPILER GRAMMAR ANALYZER")
    print("=" * 55)
    print("\nEnter your grammar one production per line.")
    print("Example:")
    print("S -> a A | b")
    print("A -> c")
    print("\nPress Enter on an empty line to finish.\n")

    lines = []

    while True:
        line = input("Grammar> ")

        if not line.strip():
            break

        lines.append(line)

    if not lines:
        print("\nNo grammar was entered. Exiting.")
        return

    grammar_text = "\n".join(lines)

    try:
        grammar = Grammar(grammar_text)
        result = analyze_grammar(grammar)
        display_results(result)

    except Exception as error:
        print("\nAn unexpected error occurred:")
        print(error)


if __name__ == "__main__":
    main()
