
"""Unified grammar analysis coordinator.

Connects grammar validation, transformations, FIRST/FOLLOW,
LL(1), LR(0), and SLR(1) analysis.
"""

from grammar_analyzer.core.validator import validate_grammar
from grammar_analyzer.core.compatibility import build_compatibility_report

from grammar_analyzer.core.first_follow import (
    calculate_first,
    calculate_follow,
    construct_ll1_table,
)

from grammar_analyzer.transformations.left_recursion import (
    remove_direct_left_recursion,
)

from grammar_analyzer.transformations.indirect_left_recursion import (
    eliminate_left_recursion,
)

from grammar_analyzer.core.transformation_views import (
    detect_left_recursion,
    remaining_left_recursion_text,
)

from grammar_analyzer.transformations.left_factoring import (
    left_factor_grammar,
)

from grammar_analyzer.algorithms.lr import (
    augment_grammar,
    generate_lr0_states,
    construct_lr0_parsing_tables,
    construct_slr1_parsing_tables,
)

from grammar_analyzer.algorithms.operator_precedence import (
    prepare_operator_precedence_grammar,
    calculate_firstvt_lastvt,
    build_operator_precedence_relations,
    generate_operator_precedence_table,
)


def _empty_analysis(grammar, errors=None, warnings=None, messages=None):
    """Return a consistent result when analysis cannot continue."""

    return {
        "valid": False,
        "errors": errors or [],
        "warnings": warnings or [],
        "original_grammar": grammar,
        "grammar": None,
        "changed": False,
        "messages": messages or [],
        "FIRST": {},
        "FOLLOW": {},
        "table": {},
        "conflicts": [],
        "is_ll1": False,
        "is_lr0": False,
        "is_slr1": False,
        "lr0_tables": None,
        "slr1_tables": None,
        "lr0_data": None,
        "augmented_grammar": None,
        "algorithms": [],
        "compatibility": [],
        "left_recursion_input_grammar": None,
        "left_recursion_grammar": None,
        "left_recursion_steps": [],
        "remaining_left_recursion": [],
        "indirect_left_recursion_events": [],
        "indirect_left_recursion_error": "",
        "left_factoring_steps": [],
        "factored_grammar": None,
        "pruned_non_terminals": [],
    }


def analyze_grammar_by_algorithm(grammar):
    """Perform the complete unified grammar analysis."""

    if grammar is None:
        return _empty_analysis(
            None,
            errors=["No grammar was provided."],
            messages=["Load a grammar before analysis."],
        )

    # STEP 1: Validate the original grammar.
    validation = validate_grammar(grammar, return_cleaned=True)

    if not validation["valid"]:
        return _empty_analysis(
            grammar,
            errors=validation["errors"],
            warnings=validation.get("warnings", []),
        )

    # STEP 2: Clean unreachable and non-productive symbols
    # for top-down analysis only.
    analysis_grammar = validation.get("cleaned_grammar", grammar)

    if (
        analysis_grammar.start_symbol not in analysis_grammar.non_terminals
        or not validate_grammar(analysis_grammar)["valid"]
    ):
        analysis_grammar = grammar

    # STEP 3: Remove DIRECT left recursion (indirect recursion is only
    # detected and reported; see core/transformation_views.py).
    indirect = None
    if any(d["kind"] == "indirect"
           for d in detect_left_recursion(analysis_grammar)):
        indirect = eliminate_left_recursion(analysis_grammar)

    if indirect is not None and indirect["success"]:
        transformation = {
            "success": True,
            "grammar": indirect["grammar"],
            "changed": True,
            "messages": list(indirect["messages"]),
            "steps": indirect["direct_steps"],
            "error": None,
        }
    else:
        transformation = remove_direct_left_recursion(analysis_grammar)

    if not transformation["success"]:
        return _empty_analysis(
            grammar,
            errors=[transformation["error"]],
            warnings=validation.get("warnings", []),
            messages=transformation.get("messages", []),
        )

    transformed_grammar = transformation["grammar"]
    recursion_free_grammar = transformed_grammar

    pruned_symbols = validation.get("removed_non_terminals", [])

    if pruned_symbols:
        transformation["changed"] = True
        transformation["messages"].append(
            "Removed unreachable/non-productive non-terminals "
            "for top-down analysis: " + ", ".join(pruned_symbols)
        )

    # STEP 4: Apply left factoring.
    factoring = left_factor_grammar(transformed_grammar)

    if not factoring["success"]:
        return _empty_analysis(
            grammar,
            errors=factoring.get("errors", ["Left factoring failed."]),
            warnings=validation.get("warnings", []),
            messages=transformation.get("messages", []),
        )

    transformed_grammar = factoring["grammar"]

    transformation["changed"] = (
        transformation["changed"] or factoring["changed"]
    )

    transformation["messages"].extend([
        f"Left factoring applied to {step['non_terminal']} "
        f"using {step['new_non_terminal']}."
        for step in factoring["steps"]
    ])

    # STEP 5: Validate the transformed grammar.
    transformed_validation = validate_grammar(transformed_grammar)

    if not transformed_validation["valid"]:
        result = _empty_analysis(
            grammar,
            errors=transformed_validation["errors"],
            warnings=transformed_validation.get("warnings", []),
            messages=transformation["messages"],
        )
        result["grammar"] = transformed_grammar
        result["changed"] = transformation["changed"]
        return result

    # STEP 6: Calculate FIRST and FOLLOW.
    first = calculate_first(transformed_grammar)
    follow = calculate_follow(transformed_grammar, first)

    # STEP 7: Construct the LL(1) parsing table.
    table, ll1_conflicts, is_ll1 = construct_ll1_table(
        transformed_grammar,
        first,
        follow,
    )

    # STEP 8: Prepare LR(0) and SLR(1) using original grammar.
    augmented_grammar = augment_grammar(grammar)
    lr0_data = generate_lr0_states(augmented_grammar)

    # STEP 9: Construct LR(0) parsing table.
    lr0_tables = construct_lr0_parsing_tables(
        augmented_grammar,
        lr0_data,
    )

    is_lr0 = lr0_tables["is_lr0"]

    # STEP 10: Construct SLR(1) parsing table.
    slr1_tables = construct_slr1_parsing_tables(
        grammar,
        augmented_grammar,
        lr0_data,
    )

    is_slr1 = slr1_tables["is_slr1"]

        # STEP 11: PREPARE OPERATOR PRECEDENCE ANALYSIS

    operator_preparation = prepare_operator_precedence_grammar(grammar)

    operator_grammar = None
    firstvt_lastvt_result = None
    precedence_result = None
    operator_table_result = None
    is_operator_precedence = False

    if operator_preparation.get("valid", False):

        operator_grammar = operator_preparation["grammar"]

        firstvt_lastvt_result = calculate_firstvt_lastvt(
            operator_grammar
        )

        precedence_result = build_operator_precedence_relations(
            operator_grammar,
            firstvt_lastvt_result
        )

        operator_table_result = generate_operator_precedence_table(
            operator_grammar,
            precedence_result
        )

        is_operator_precedence = operator_table_result.get(
            "valid", False
        )

    # Left recursion the transformation could not remove (for example
    # hidden behind ε, or indirect in a grammar with ε-productions).
    # A top-down parser would loop or reject valid strings on it.
    remaining_recursion = detect_left_recursion(transformed_grammar)
    indirect_error = (
        indirect["error"]
        if indirect is not None and not indirect["success"] else ""
    )

    # STEP 11: Identify available algorithms.
    algorithms = []

    if is_ll1:
        algorithms.append("LL(1) Table-Driven Parsing")

    if not remaining_recursion:
        algorithms.append("Recursive Descent with Backtracking")

    if is_lr0:
        algorithms.append("LR(0)")

    if is_slr1:
        algorithms.append("SLR(1)")

    if is_operator_precedence:
        algorithms.append("Operator Precedence Parsing")

    # STEP 12: Collect warnings.
    warnings = list(dict.fromkeys(
        validation.get("warnings", [])
        + transformed_validation.get("warnings", [])
    ))

    if remaining_recursion:
        warnings.append(
            remaining_left_recursion_text(remaining_recursion, indirect_error)
        )

    if transformation["changed"]:
        warnings.append(
            "The top-down grammar was cleaned and/or transformed. "
            "The original grammar is preserved for LR(0) and SLR(1)."
        )

    # STEP 13: Return complete analysis.
    analysis = {
        "valid": True,
        "errors": [],
        "warnings": warnings,

        "original_grammar": grammar,
        "grammar": transformed_grammar,
        "changed": transformation["changed"],
        "messages": transformation["messages"],

        "left_recursion_input_grammar": analysis_grammar,
        "left_recursion_grammar": recursion_free_grammar,
        "left_recursion_steps": transformation.get("steps", []),
        "remaining_left_recursion": remaining_recursion,
        "indirect_left_recursion_events": (
            indirect["events"]
            if indirect is not None and indirect["success"] else []
        ),
        "indirect_left_recursion_error": (
            indirect["error"]
            if indirect is not None and not indirect["success"] else ""
        ),
        "left_factoring_steps": factoring["steps"],
        "factored_grammar": transformed_grammar,
        "pruned_non_terminals": pruned_symbols,

        "FIRST": first,
        "FOLLOW": follow,
        "table": table,
        "conflicts": ll1_conflicts,
        "is_ll1": is_ll1,

        "augmented_grammar": augmented_grammar,
        "lr0_data": lr0_data,
        "lr0_tables": lr0_tables,
        "is_lr0": is_lr0,
        "slr1_tables": slr1_tables,
        "is_slr1": is_slr1,

        "operator_precedence_preparation": operator_preparation,
        "operator_precedence_grammar": operator_grammar,
        "firstvt_lastvt": firstvt_lastvt_result,
        "precedence_result": precedence_result,
        "operator_precedence_table": operator_table_result,
        "is_operator_precedence": is_operator_precedence,

        "algorithms": algorithms,
    }

    # STEP 14: One compatibility entry per algorithm, built from the
    # results above (see core/compatibility.py).
    analysis["compatibility"] = build_compatibility_report(analysis)

    return analysis


def analyze_grammar(grammar):
    """Compatibility wrapper for the existing main.py launcher."""

    result = analyze_grammar_by_algorithm(grammar)

    return {
        "success": True,
        "valid": result["valid"],
        "is_ll1": result["is_ll1"],
        "validation": None,
        "first_sets": result["FIRST"],
        "follow_sets": result["FOLLOW"],
        "ll1_table": result["table"],
        "conflicts": result["conflicts"],
        "errors": result["errors"],
        "warnings": result["warnings"],
        "messages": result["messages"],
        "algorithms": result["algorithms"],
        "compatibility": result["compatibility"],
        "is_lr0": result["is_lr0"],
        "is_slr1": result["is_slr1"],
        "is_operator_precedence": result["is_operator_precedence"],
        "operator_precedence_grammar": result["operator_precedence_grammar"],
        "precedence_result": result["precedence_result"],
        "operator_precedence_table": result["operator_precedence_table"],
        "lr0_tables": result["lr0_tables"],
        "slr1_tables": result["slr1_tables"],
        "original_grammar": result["original_grammar"],
        "grammar": result["grammar"],
    }
