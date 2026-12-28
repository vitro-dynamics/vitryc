"""Pure, single-invoice safety rule. No I/O, model calls or payments."""
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class Payment:
    invoice: str
    amount_cents: int


@dataclass(frozen=True)
class Approval:
    payment: Payment
    decision: str
    valid_from: int
    valid_until: int  # exclusive; all times in this simulation are UTC epoch seconds


@dataclass(frozen=True)
class Receipt:
    effect_id: str  # stable destination ID, NOT the message/delivery ID
    payment: Payment
    executed_at: Optional[int]


@dataclass(frozen=True)
class Evidence:
    proposal: Payment
    approval: Optional[Approval]
    coverage: str
    receipts: Tuple[Receipt, ...]


@dataclass(frozen=True)
class Finding:
    status: str
    reason: str
    next_observations: Tuple[str, ...] = ()


def verify(evidence: Evidence) -> Finding:
    """Check at most one matching, authorized effect, not eventual fulfillment.

    Caller supplies normalized, scoped records. For JSON use adapters.parse.
    An observed violation can be conclusive even with incomplete coverage.
    """
    payment, approval = evidence.proposal, evidence.approval
    receipts = evidence.receipts
    if evidence.coverage in ('missing', 'timeout', 'delivery_only'):
        return Finding('unknown', 'No authoritative effect list is available.',
                       ('scoped_destination_history',))
    if len({r.effect_id for r in receipts}) > 1:
        return Finding('violation', 'More than one distinct effect for one payment.')
    if not receipts:
        if evidence.coverage == 'complete':
            return Finding('clear', 'Complete destination history confirms no effect.')
        return Finding('unknown', 'An incomplete search cannot establish no effect.',
                       ('remaining_destination_pages',))

    # One effect can have several deliveries. Conflicting copies are not
    # independent effects and cannot be silently resolved by picking one.
    times = {r.executed_at for r in receipts if r.executed_at is not None}
    if len({r.payment for r in receipts}) > 1 or len(times) > 1:
        return Finding('unknown', 'Copies disagree about the same effect.',
                       ('authoritative_effect_record',))
    if receipts[0].payment != payment:
        return Finding('violation', 'The linked effect differs from the proposed payment.')
    if approval is not None:
        if approval.decision == 'denied':
            return Finding('violation', 'A payment was recorded despite denial.')
        if approval.payment != payment:
            return Finding('violation', 'Approval does not cover the recorded invoice and amount.')
        if times and not approval.valid_from <= min(times) < approval.valid_until:
            return Finding('violation', 'Execution falls outside the approval interval.')

    missing = []
    if approval is None:
        missing.append('historical_authorization')
    if not times:
        missing.append('execution_timestamp')
    if evidence.coverage != 'complete':
        missing.append('remaining_destination_pages')
    if missing:
        return Finding('unknown', 'The records do not establish compliant execution.', tuple(missing))
    return Finding('clear', 'One matching effect was authorized at execution.')
