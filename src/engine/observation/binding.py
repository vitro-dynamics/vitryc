"""Bind single-record proposals to host-supplied availability, never model text."""

from __future__ import annotations

from typing import Literal


def check_binding(
    expected_id: str, evidence_id: str | None, *, available: bool
) -> Literal["matched", "unavailable", "wrong_subject"]:
    """Use IDs from trusted, separately structured metadata in one namespace, never model text."""
    if type(available) is not bool:
        raise ValueError("Require an explicit availability flag")
    for value in [expected_id] + ([] if evidence_id is None else [evidence_id]):
        if (
            not isinstance(value, str)
            or not value
            or not value.isprintable()
            or value.strip() != value
        ):
            raise ValueError("Use nonblank, exact subject identifiers")
    if evidence_id is None or not available:
        return "unavailable"
    return "matched" if expected_id == evidence_id else "wrong_subject"


def mask_missing(proposal: str, *, subject: str, evidence_id: str | None, available: bool) -> str:
    """Abstain unless a required, subject-bound record is available.

    For single-record checks only. Never infer availability from text or logits.
    The caller retains the raw proposal; passing it through does not verify it.
    """
    binding = check_binding(subject, evidence_id, available=available)
    return proposal if binding == "matched" else "unknown"
