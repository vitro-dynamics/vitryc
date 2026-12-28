"""Closed business grammars, not a free-text parser. Require trusted task selection."""

import re
from types import MappingProxyType
from typing import Callable, Literal, Mapping, Optional, get_args

Domain = Literal[
    "math",
    "software",
    "tools",
    "planning",
    "time",
    "conversation",
    "retrieval",
    "editing",
    "conflict",
    "missing",
    "entity",
    "extraction",
    "general",
]
Answer = Literal["A", "B", "review"]


def _parse(text: str, *forms: str) -> tuple[str, ...]:
    for form in forms:
        match = re.fullmatch(form, text)
        if match:
            return match.groups()
    raise ValueError("Unsupported wording")


def invoice(facts: str, claim: str) -> bool:
    tax, amount = _parse(
        facts,
        r"Invoice: fees of ([0-9]+) cents added to the ([0-9]+)-cent subtotal\.",
        r"Surcharge ([0-9]+) cents; merchandise ([0-9]+) cents\. No other charges\.",
    )
    (total,) = _parse(claim, r"The total is ([0-9]+) cents\.", r"Charge ([0-9]+) cents in all\.")
    return int(amount) + int(tax) == int(total)


def release(facts: str, claim: str) -> bool:
    limit, policy = _parse(
        facts,
        r"Deployment requires a build above ([0-9]+)\. Equality is (allowed|forbidden)\.",
        r"Build floor ([0-9]+) \((inclusive|exclusive)\)\.",
    )
    op, n = _parse(
        claim, r"Predicate: build (>=|>) ([0-9]+)\.", r"Accept iff build (>=|>) ([0-9]+)\."
    )
    # Compare the first acceptable integer, not just operator spelling.
    return int(n) + (op == ">") == int(limit) + (policy in ("forbidden", "exclusive"))


def dispatch(facts: str, claim: str) -> bool:
    (task,) = _parse(
        facts,
        r"Request: (book a pickup|check dispatch status)\. Tools: schedule for bookings only, lookup for status only\.",
        r"Lookup service: lookup\. Booking service: schedule\. Task: (new reservation|status query)\.",
    )
    (tool,) = _parse(claim, r"Call (lookup|schedule)\.", r"Use the (lookup|schedule) service\.")
    return (tool == "schedule") == (task in ("book a pickup", "new reservation"))


def workflow(facts: str, claim: str) -> bool:
    previous, first = _parse(
        facts,
        r"Dispatch depends on (inspect|pack)\. Before \1, complete (inspect|pack)\.",
        r"(inspect|pack) follows (inspect|pack); dispatch comes last\.",
    )
    if first == previous:
        raise ValueError("Cyclic order")
    (answer,) = _parse(claim, r"The first task is (inspect|pack)\.", r"Start with (inspect|pack)\.")
    return answer == first


def permit(facts: str, claim: str) -> bool:
    lo, hi = map(
        int,
        _parse(
            facts,
            r"Access starts on day ([0-9]+) and expires at the end of day ([0-9]+)\.",
            r"Permit window: days ([0-9]+) through ([0-9]+), both included\.",
        ),
    )
    day, state = _parse(
        claim,
        r"On day ([0-9]+) the permit is (expired|valid)\.",
        r"Day ([0-9]+): (expired|valid)\.",
    )
    if lo > hi or int(day) < lo:
        raise ValueError("Unsupported time window")
    return (state == "valid") == (int(day) <= hi)


CHECKS: Mapping[str, Callable[[str, str], bool]] = MappingProxyType(
    {
        "math": invoice,
        "software": release,
        "tools": dispatch,
        "planning": workflow,
        "time": permit,
    }
)


def check(domain: Domain, facts: str, claim: str) -> Optional[Answer]:
    """None means no specialist; unsupported wording in a specialist requires human review."""
    if type(domain) is not str or domain not in get_args(Domain):
        raise ValueError("Unknown review domain")
    if domain not in CHECKS:
        return None
    if not all(type(v) is str and 0 < len(v) <= 512 for v in (facts, claim)):
        return "review"
    try:
        return "A" if CHECKS[domain](facts, claim) else "B"
    except ValueError:
        return "review"
