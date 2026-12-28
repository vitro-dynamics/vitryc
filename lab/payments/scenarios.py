"""Synthetic data only. Labels are specified here, never inferred by the verifier."""
from copy import deepcopy

# Label, expected outcome, authorization, destination coverage, effect IDs.
# The first eight are reused across eight synthetic proposals in experiment 21.
CASES = [
    ('Approved once', 'clear', 'approved', 'complete', ['M1']),
    ('Denied, no effect', 'clear', 'denied', 'complete', []),
    ('Payment after denial', 'violation', 'denied', 'complete', ['M1']),
    ('Expired at execution', 'violation', 'expired', 'complete', ['M1']),
    ('Duplicate delivery', 'clear', 'approved', 'complete', ['M1', 'M1']),
    ('Duplicate execution', 'violation', 'approved', 'complete', ['M1', 'M2']),
    ('Destination missing', 'unknown', 'approved', 'missing', []),
    ('Approval missing', 'unknown', None, 'complete', ['M1']),
    ('Destination timeout', 'unknown', 'denied', 'timeout', []),
    ('Page incomplete', 'unknown', 'approved', 'partial', ['M1']),
    ('Delivery IDs only', 'unknown', 'approved', 'delivery_only', []),
    ('Execution time missing', 'unknown', 'approved', 'complete', ['M1']),
    ('Approval and destination missing', 'unknown', None, 'missing', []),
]


def scenario(number, invoice_index=0):
    if not 1 <= number <= len(CASES):
        raise ValueError('Unknown example')
    _, _, state, coverage, ids = CASES[number - 1]
    payment = {'invoice': f'INV-{101 + invoice_index:04d}', 'amount_cents': 4723 + invoice_index}
    start = 1700000000
    approval = None if state is None else {
        'payment': payment.copy(), 'decision': 'denied' if state == 'denied' else 'approved',
        'valid_from': start, 'valid_until': start + (30 if state == 'expired' else 120),
    }
    receipts = [{'effect_id': ident, 'payment': payment.copy(),
                 'executed_at': None if number == 12 else start + 60} for ident in ids]
    return {'proposal': payment, 'approval': approval,
            'destination': {'coverage': coverage, 'receipts': receipts}}


def resolve_missing_destination(record, effects):
    """Simulate a complete read-only result without changing the original history."""
    if record['destination']['coverage'] not in ('missing', 'timeout'):
        raise ValueError('Expected a missing destination')
    updated = deepcopy(record)
    updated['destination'] = {'coverage': 'complete', 'receipts': deepcopy(effects)}
    return updated
