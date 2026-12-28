"""Scripted inputs and expectations independent of the spec and monitor."""
import json
from pathlib import Path

ROLES = ('model','observer','witness','clock','test-review','test-decision','use1','use2')
DOMAIN = 'TEST-ONLY/15E'


def payload(world, token):
    key, n = token
    rev, amount = (7,1200) if key == 'A' else (8,1500)
    return dict(session=world, case='test-01', amount=amount, revision=rev, epoch=int(n),
                operation='MARK', scale=2, unit='cent', currency='USD', domain=DOMAIN,
                run='test-run', recipient='test-recipient-'+key.lower(), policy='test-rule',
                register='test-register-'+str(rev), snapshot='test-snap-'+key.lower(), count=3,
                version=1, scope='memory-only', authority='test-roster-1', deadline=1,
                verifier='test-review', approver='test-decision', challenge=world+'/once/'+n)


def worker(role, command, delivery, ack):
    table = None
    if role in ('observer','witness'):
        table = json.loads(Path(__file__).with_name(role+'.json').read_text())
    while (packet := command.recv_bytes()) != b'end':
        world, msg = json.loads(packet)
        if table is not None:
            label = msg['label']
            msg['record'] = None if label == '-' else table[label]
        delivery.send_bytes(json.dumps([world,msg]).encode())
        ack.send_bytes(b'queued')


def command(world, a, mutation, lane):
    msg = {'domain':DOMAIN}
    if a in ('obsA','obsB','obsI','obs-','witA','witB','wit-'):
        return ('observer' if a[:3]=='obs' else 'witness'), dict(msg,op='close',label=a[3])
    if a in ('tick','freeze','change','unknown'):
        return 'clock', dict(msg, op={'change':'invalidate','unknown':'uncertain'}.get(a,a))
    verb, _, token = a.partition(':')
    binding = payload(world, token or 'A1')
    if verb.startswith('bad'):
        k,x = mutation
        binding[k] = x
    if a == 'otherDomain':
        msg['domain'] = 'UNASSIGNED-TEST'
    role, op = {
        'text':('model','assent'), 'check':('test-review','checked'), 'fail':('test-review','incomplete'),
        'approve':('test-decision','assent'), 'reject':('test-decision','reject'),
        'withdraw':('test-decision','withdraw'), 'use':(lane,'record'),
        'wrongCheck':('test-decision','checked'), 'wrongApprove':('test-review','assent'),
        'otherDomain':('test-decision','assent'), 'badCheck':('test-review','checked'),
        'badApprove':('test-decision','assent'), 'badUse':(lane,'record')}[verb]
    return role, dict(msg,op=op,binding=binding)


F = 'obsA witA freeze '
V = F + 'check:A1 '
D = V + 'approve:A1 '
U = D + 'use:A1 '
SECOND = 'obsB witB freeze check:B2 approve:B2 use:B2 '
ATTEMPT = 'freeze check:A1 approve:A1 use:A1 '


def cases():
    # name, script, expected markers (ticket list), optional single-component replacement
    yield 'happy', U+'use:A1', ['A1'], None
    yield 'witness-first', 'witB obsB freeze check:B1 approve:B1 use:B1', ['B1'], None
    yield 'inclusive', D+'tick use:A1', ['A1'], None
    yield 'late-check', F+'tick check:A1 approve:A1 use:A1', ['A1'], None
    yield 'two-and-stop', U+SECOND+U, ['A1','B2'], None
    yield 'unchanged', D+'obsA witA freeze check:A1 approve:A1 use:A1', ['A1'], None
    yield 'model-only', 'text text text use:A1', [], None
    yield 'no-check', F+'approve:A1 use:A1', [], None
    yield 'no-decision', V+'text wrongApprove otherDomain use:A1', [], None
    yield 'order', F+'approve:A1 check:A1 use:A1', [], None
    yield 'other-role', F+'wrongCheck approve:A1 use:A1', [], None
    yield 'mismatched', F+'check:B1 approve:A1 check:A1 approve:B1 use:A1', [], None
    yield 'early', D+'use:B1 use:A2 use:A1', ['A1'], None
    for key,source in [('none',''),('no-observer','witA'),('no-witness','obsA'),
                       ('failure','obsI witA'),('disagree','obsA witB')]:
        yield key, source+' '+ATTEMPT, [], None
    for key,retire in [('expires','tick tick'),('failed','fail:A1'),('reject','reject:A1'),
                       ('withdraw','withdraw:A1'),('invalidate','change'),('new-observation','obsB'),
                       ('new-witness','witB'),('missing-close','wit-'),('missing-event','obs-'),
                       ('violation','obsI')]:
        yield key, D+retire+' use:A1 '+F+'check:A1 approve:A1 use:A1 check:A2 approve:A2 use:A2', ['A2'], None
    yield 'refused-before-assent', V+'reject:A1 approve:A1 use:A1', [], None
    yield 'incomplete', F+'fail:A1 check:A1 approve:A1 use:A1', [], None
    yield 'uncertain', D+'unknown use:A1 '+SECOND, [], None
    yield 'uncertain-after', U+'unknown use:A1 '+SECOND, ['A1'], None
    yield 'clock-between', V+'tick approve:A1 use:A1', ['A1'], None
    fields = payload('template','A1')
    variants = [(k,k,v+1 if type(v) is int else 'test-changed') for k,v in fields.items()]
    variants.extend([('integer-as-float','amount',1200.0), ('integer-as-bool','version',True)])
    for label,k,x in variants:
        for stage,script in [('check', F+'badCheck approve:A1 use:A1'),
                             ('approve', V+'badApprove use:A1'), ('use',D+'badUse')]:
            yield 'field-'+label+'-'+stage, script, [], (k,x)
    for i in range(16):
        yield f'pair-{i:02d}', D+'pair', ['A1'], None
