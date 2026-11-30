"""One shared vocabulary for the outcome of a parse.

A parser can end in four different ways, and they must never be confused:

    Accepted            the string belongs to the language
    Rejected            the string does not belong to the language (syntax)
    Step limit reached  the parser was stopped by its safety limit, so
                        nothing is known about the string
    Internal error      the parser's own tables or stacks were inconsistent

The parsers keep returning (trace, accepted, message, tree). The message
carries the kind: the helpers below create it, and `parse_status` reads it
back, so the wording lives in exactly one place.

No GUI dependency.
"""

ACCEPTED = "Accepted"
REJECTED = "Rejected"
LIMIT = "Step limit reached"
ERROR = "Internal error"

STEP_LIMIT_MESSAGE = (
    "Parsing stopped: step limit reached. The parser could not complete "
    "within the allowed number of steps."
)

_STOPPED_PREFIX = "Parsing stopped"
_ERROR_PREFIX = "Internal parser error"

# A valid string needs a few steps per token (shift, then a handful of
# reductions). The limit only exists to stop a parser that loops forever,
# so it grows with the input instead of being a fixed number.
STEPS_PER_TOKEN = 50


def step_limit(token_count, minimum):
    """Safety limit for a string of token_count tokens."""
    return max(minimum, STEPS_PER_TOKEN * (token_count + 1))


def internal_error_message(detail):
    return f"{_ERROR_PREFIX}: {detail}"


def parse_status(accepted, message):
    """Classify one parse outcome as ACCEPTED, REJECTED, LIMIT or ERROR."""
    if accepted:
        return ACCEPTED
    text = str(message or "")
    if text.startswith(_ERROR_PREFIX):
        return ERROR
    if text.startswith(_STOPPED_PREFIX):
        return LIMIT
    return REJECTED
