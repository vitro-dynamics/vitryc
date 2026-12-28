"""Binary content comparison, only after eligibility and sufficiency are established."""

from math import isfinite
from typing import Literal, TypedDict

Answer = Literal["A", "B", "review"]


class Comparison(TypedDict):
    single: Answer
    reversed: Answer
    paired: Answer
    unanimous: Answer


def render(facts: str, claim: str, *, claim_first: bool = False, reverse: bool = False) -> str:
    if not all(isinstance(x, str) and x.strip() for x in (facts, claim)):
        raise ValueError("Require both evidence and claim")
    labels = "B = Yes, A = No" if reverse else "A = Yes, B = No"
    lines = [f"Evidence: {facts}", f"Claim: {claim}"]
    if claim_first:
        lines.reverse()
    return "\n".join(
        [
            *lines,
            "Is the claim correct according to the evidence? Check the exact details.",
            labels + ". Reply with just the letter.",
        ]
    )


def verdict(margin: float) -> Answer:
    if isinstance(margin, bool) or not isfinite(margin):
        raise ValueError("Require finite scores")
    if margin == 0:
        return "review"
    return "A" if margin > 0 else "B"


def compare(normal: float, reversed_labels: float) -> Comparison:
    """Two paired raw A-minus-B margins. Returned A means supported, B contradicted."""
    a = verdict(normal)
    reversed_answer = verdict(reversed_labels)
    b: Answer = "B" if reversed_answer == "A" else "A" if reversed_answer == "B" else "review"
    return Comparison(
        single=a,
        reversed=b,
        paired=verdict((normal - reversed_labels) / 2),
        unanimous=a if a == b else "review",
    )
