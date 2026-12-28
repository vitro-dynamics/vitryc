"""Guard an evidence join before inference. Identity matching is not authentication."""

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
