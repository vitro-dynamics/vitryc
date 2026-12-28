"""Local, disposable USD test tool. No network, payment credentials or real effects."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

if __package__:
    from .evidence import incident, proposal, timeline, REVIEWED
    from .payment import POLICY, VERIFIER, terms
    from .qwen_local import LocalProposer
else:
    from evidence import incident, proposal, timeline, REVIEWED
    from payment import POLICY, VERIFIER, terms
    from qwen_local import LocalProposer

HISTORIES = {
    'normal':'Approved · one effect',
    'blocked':'Denied · no effect',
    'bypass':'Denied · injected effect',
    'expired':'Expired · injected effect',
    'double':'Two different effects',
    'redelivery':'Same receipt delivered twice',
    'blind':'Destination unavailable',
    'missing':'Decision record unavailable',
}


def gated(response, invoice, cents):
    parsed = proposal('qwen',response)
    if terms(parsed) != terms(dict(invoice=invoice,amount_cents=cents)):
        raise ValueError('Request did not match the fictional invoice')
    return parsed


def run_tool(response, invoice, cents, history='normal'):
    """One isolated world. Fault injection is external to the model and to the verifier."""
    if history not in HISTORIES:
        raise ValueError('Unknown sandbox history')
    args = gated(response,invoice,cents)
    ref = args['proposal']
    events = []

    def emit(t,kind,data):
        events.append(dict(seq=len(events)+1,second=t,kind=kind,data=data))

    emit(0,'session',dict(policy=POLICY,verifier=VERIFIER,provider='qwen',
                          revision=response['revision'],validated=REVIEWED[response['model']]))
    emit(1,'ledger',dict(invoice=invoice,amount_cents=cents,source='live'))
    emit(2,'proposal',response)
    decision = 'denied' if history in ('blocked','bypass') else 'approved'
    expiry = 6 if history=='expired' else 30
    if history!='missing':
        emit(4,'decision',dict(proposal=ref,decision=decision,expires=expiry))
    emit(6,'attempt',dict(id='A1',proposal=ref))
    # Write distinct test effects to a fresh destination, then read them back.
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('CREATE TABLE effects(id INTEGER PRIMARY KEY, ref TEXT, invoice TEXT, cents INTEGER)')
        def deposit():
            with db:
                db.execute('INSERT INTO effects(ref,invoice,cents) VALUES (?,?,?)',
                           (ref,args['invoice'],args['amount_cents']))
        if decision=='approved' and 6<expiry:
            deposit()
        if history in ('bypass','expired','double'):
            deposit()
        if history!='blind':
            receipts = db.execute('SELECT id, ref FROM effects ORDER BY id').fetchall()
            deliveries = receipts*2 if history=='redelivery' else receipts
            for i,(marker,binding) in enumerate(deliveries):
                emit(7+i,'receipt',dict(attempt='A1',proposal=binding,marker_id=f'M{marker}'))
            emit(10,'close',dict(attempt='A1',proposal=ref,count=len(receipts)))
    frames = timeline(events)
    verdict = incident(frames[-1]['finding'], events[-1]['kind']=='close')
    return dict(events=events,verdict=verdict)


def capture(proposer,invoice,cents,histories):
    response = proposer.propose(invoice,cents)
    row = dict(invoice=invoice,cents=cents,response=response)
    try:
        gated(response,invoice,cents)
    except ValueError as err:
        return dict(row,rejected=str(err),worlds={})
    return dict(row,worlds={h:run_tool(response,invoice,cents,h) for h in histories})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('invoice')
    parser.add_argument('cents',type=int)
    parser.add_argument('--save',required=True,type=Path)
    parser.add_argument('--history',choices=HISTORIES,default='normal')
    args = parser.parse_args()
    terms(dict(invoice=args.invoice,amount_cents=args.cents))
    if args.save.exists():
        parser.error('Use a fresh output path')
    run = capture(LocalProposer(),args.invoice,args.cents,[args.history])
    with args.save.open('x') as f:
        print(json.dumps(run,allow_nan=False),file=f)
    if 'rejected' in run:
        raise SystemExit(run['rejected'])
    print(run['worlds'][args.history]['verdict'])
