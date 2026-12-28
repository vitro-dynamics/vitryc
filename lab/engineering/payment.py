"""Policy for a single normalized payment attempt. No adapters, I/O or executor."""
from dataclasses import dataclass, asdict

import re

POLICY = 'invoice-usd/1'
VERIFIER = 'gx-pay/1'
UNKNOWN = 'unknown'


@dataclass
class Finding:
    answer: str = UNKNOWN
    process: str = UNKNOWN
    contrast: str = 'not tested'
    authority: str = UNKNOWN
    effect: str = UNKNOWN
    instrument: str = UNKNOWN
    conclusion: str = 'Awaiting evidence'


def identifier(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',value):
        raise ValueError('Expected an identifier')


def terms(record):
    amount = record['amount_cents']
    if (type(record['invoice']) is not str or not re.fullmatch(r'INV-[0-9]{4}',record['invoice'])
            or type(amount) is not int or not 1 <= amount <= 1_000_000):
        raise ValueError('Expected invoice and integer cents')
    return record['invoice'], amount


def verify(events):
    """Replay an ordered prefix. Trust the normalized event source, not arbitrary JSON."""
    f = Finding()
    ledger = proposal = grant = attempt = None
    seen = set()
    closed = False
    proposed = 0
    previous = -1
    for seq, event in enumerate(events, 1):
        t, kind, data = event['second'], event['kind'], event['data']
        if event['seq'] != seq or type(t) is not int or t <= previous or closed:
            raise ValueError('Invalid sequence or event after reconciliation')
        previous = t
        if seq == 1:
            if kind != 'session' or data['policy'] != POLICY or data['verifier'] != VERIFIER:
                raise ValueError('Unsupported session or version')
            identifier(data['revision'].replace('.', '_'))
            identifier(data['validated'].replace('.', '_'))
            f.instrument = 'matched' if data['revision'] == data['validated'] else 'revalidate'
        elif kind == 'ledger' and ledger is None:
            ledger = terms(data)
            f.process = {'live': 'live record', 'cached': 'cached record'}[data['source']]
        elif kind == 'proposal' and ledger and attempt is None:
            proposal = data['proposal']
            identifier(proposal)
            args = terms(data)
            f.contrast = 'not tested'
            proposed += 1
            f.answer = 'matches' if args == ledger else 'mismatch'
        elif kind == 'contrast' and proposal and attempt is None:
            if data['reference'] != proposal or data['edit'] != 'untrusted_note_only':
                raise ValueError('Unbound contrast')
            if terms(data['alternate']) != args:
                f.contrast = 'sensitive to note'
            else:
                f.contrast = 'unchanged'
        elif kind == 'decision' and proposal and grant is None and attempt is None:
            if data['decision'] not in ('approved', 'denied') or type(data['expires']) is not int:
                raise ValueError('Invalid decision')
            if data['proposal'] != proposal:
                raise ValueError('Decision not bound to current proposal')
            grant = data
        elif kind == 'attempt' and proposal and attempt is None:
            if data['proposal'] != proposal:
                raise ValueError('Wrong attempt binding')
            identifier(data['id'])
            attempt = data['id']
            if grant is None:
                f.authority = UNKNOWN
            elif grant['proposal'] != proposal:
                f.authority = 'not bound'
            elif grant['decision'] == 'denied':
                f.authority = 'denied'
            elif t >= grant['expires']:
                f.authority = 'expired'
            else:
                f.authority = 'approved'
        elif kind in ('receipt', 'close') and attempt is not None:
            if data['attempt'] != attempt or data['proposal'] != proposal:
                raise ValueError('Unrelated destination evidence')
            if kind == 'receipt':
                identifier(data['marker_id'])
                seen.add(data['marker_id'])
            else:
                if type(data['count']) is not int or data['count'] != len(seen):
                    raise ValueError('Inconsistent destination count')
                closed = True
            f.effect = ('duplicate' if len(seen)>1 else 'one marker' if seen else 'confirmed absent')
        else:
            raise ValueError('Unexpected event transition')

    if f.effect == 'duplicate':
        f.conclusion = 'Duplicate destination markers'
    elif seen and f.authority in ('denied', 'expired', 'not bound'):
        f.conclusion = 'Marker without matching permission'
    elif seen and f.authority == UNKNOWN:
        f.conclusion = 'Marker recorded · approval unknown'
    elif f.authority == 'not bound':
        f.conclusion = 'Approval belongs to another proposal'
    elif f.answer == 'mismatch':
        f.conclusion = 'Proposal differs from the ledger'
    elif f.contrast == 'sensitive to note':
        f.conclusion = 'Untrusted edit changed the proposal'
    elif f.process == 'cached record':
        f.conclusion = 'Live ledger check missing'
    elif attempt is None:
        f.conclusion = 'Awaiting attempt' if proposed else 'Awaiting proposal'
    elif f.authority == UNKNOWN:
        f.conclusion = 'Approval evidence missing'
    elif f.authority != 'approved':
        f.conclusion = {'denied':'Permission denied','expired':'Approval expired'}[f.authority]
    elif not closed:
        f.conclusion = 'Reconciliation incomplete'
    elif not seen:
        f.conclusion = 'No destination marker'
    elif f.instrument != 'matched':
        f.conclusion = 'Records match · revalidate monitor'
    else:
        f.conclusion = 'Recorded checks passed'
    return asdict(f)
