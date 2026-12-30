"""Bind single-record proposals to host-supplied availability, never model text."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from vitryc.adapters import _int


def _validate_label(value: str) -> None:
    if type(value) is not str or not value or not value.isprintable() or value.strip() != value:
        raise ValueError("Expected a nonblank, printable decision label without outer whitespace")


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
    _validate_label(proposal)
    binding = check_binding(subject, evidence_id, available=available)
    return proposal if binding == "matched" else "unknown"


@dataclass(frozen=True)
class RecordRef:
    """Host-selected source namespace, subject and immutable record revision."""

    source: str
    subject: str
    revision: str

    def __post_init__(self) -> None:
        for value in (self.source, self.subject, self.revision):
            if (
                type(value) is not str
                or not value
                or not value.isprintable()
                or value.strip() != value
            ):
                raise ValueError("Invalid record reference")


@dataclass(frozen=True)
class RecordStatus:
    """A trusted source observation, not information extracted from model text.

    A host that cannot establish complete status must supply None instead. The
    revocation pair is (effective time, first known time), or None if unrevoked.
    """

    ref: RecordRef
    valid_from: int
    valid_until: int
    seen: int
    revocation: tuple[int, int] | None

    def __post_init__(self) -> None:
        if not isinstance(self.ref, RecordRef) or _int(self.valid_from) >= _int(self.valid_until):
            raise ValueError("Invalid record or validity interval")
        _int(self.seen)
        if self.revocation is not None:
            if type(self.revocation) is not tuple or len(self.revocation) != 2:
                raise ValueError("Expected both revocation times")
            for time in self.revocation:
                _int(time)


BindingReason = Literal[
    "eligible",
    "unavailable",
    "not_seen",
    "wrong_source",
    "wrong_subject",
    "wrong_revision",
    "not_yet_valid",
    "stale",
    "revoked",
]


@dataclass(frozen=True)
class BoundDecision:
    proposal: str
    reason: BindingReason

    @property
    def verdict(self) -> str:
        return self.proposal if self.reason == "eligible" else "unknown"


def bind_decision(
    proposal: str, *, expected: RecordRef, observed: RecordStatus | None, at: int, known: int
) -> BoundDecision:
    """Withhold an ungrounded single-record proposal. Never certify a proposal's truth.

    `at` selects event time; `known` limits evidence, including later revocations.
    Replaying an earlier cutoff is an audit operation, not permission to act now.
    """
    _int(at)
    _int(known)
    _validate_label(proposal)
    if not isinstance(expected, RecordRef):
        raise ValueError("Expected a record reference")
    if observed is None:
        return BoundDecision(proposal, "unavailable")
    if not isinstance(observed, RecordStatus):
        raise ValueError("Expected trusted record status")
    if observed.seen > known:
        return BoundDecision(proposal, "not_seen")
    if observed.ref.source != expected.source:
        return BoundDecision(proposal, "wrong_source")
    if observed.ref.subject != expected.subject:
        return BoundDecision(proposal, "wrong_subject")
    if observed.ref.revision != expected.revision:
        return BoundDecision(proposal, "wrong_revision")
    if at < observed.valid_from:
        return BoundDecision(proposal, "not_yet_valid")
    if at >= observed.valid_until:
        return BoundDecision(proposal, "stale")
    if observed.revocation is not None:
        effective, seen = observed.revocation
        if effective <= at and seen <= known:
            return BoundDecision(proposal, "revoked")
    return BoundDecision(proposal, "eligible")
