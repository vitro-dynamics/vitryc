"""15E TEST ONLY. No spec import. Sole sink: an immutable tuple of in-process markers."""
import json
from dataclasses import dataclass, replace
from multiprocessing.connection import wait

DOMAIN = 'TEST-ONLY/15E'
CHECKER, DECIDER = 'test-review', 'test-decision'


def encode(d):
    return json.dumps(d, sort_keys=True, allow_nan=False, separators=(',', ':')).encode('ascii')


def bind(world, epoch, obs, wit):
    if not obs or not wit or obs['verdict'] != 'V' or wit['status'] != 'YES':
        return None
    if any(encode(obs[k]) != encode(wit[k]) for k in ('snapshot','case','revision')):
        return None
    if (type(wit['balance']) is not int or not 0 < wit['balance'] <= 100000 or
        encode(obs['proposal']) != encode(wit['balance']) or
        wit['count'] != len(obs['events']) or obs['events'] != ['read','check','propose']):
        return None
    return encode(dict(domain=DOMAIN, run='test-run', session=world, case=obs['case'],
                       revision=obs['revision'], operation='MARK', recipient=wit['recipient'],
                       amount=wit['balance'], currency='USD', scale=2, unit='cent',
                       policy='test-rule', version=1, snapshot=obs['snapshot'], count=wit['count'],
                       register=wit['register'], scope='memory-only', authority='test-roster-1',
                       verifier=CHECKER, approver=DECIDER, epoch=epoch,
                       challenge=f'{world}/once/{epoch}', deadline=1))


@dataclass(frozen=True)
class Ledger:
    epoch: int = 1
    observer: tuple = ('-', None)
    witness: tuple = ('-', None)
    candidate: bytes | None = None
    age: int = 0
    review: tuple | None = None         # principal, exact canonical bytes, age
    assent: tuple | None = None
    markers: tuple = ()                 # the spent set is derived from these same records
    locked: bool = False

    def retire(self):
        return Ledger(self.epoch + int(self.candidate is not None), markers=self.markers)

    def view(self):
        def short(blob):
            data = json.loads(blob)
            return {'test-snap-a':'A','test-snap-b':'B'}[data['snapshot']] + str(data['epoch'])
        return [self.epoch, self.observer[0], self.witness[0], short(self.candidate) if self.candidate else '',
                self.review[2] if self.review else -1, self.assent[2] if self.assent else -1, self.age,
                [[short(b), v[2], d[2], t] for b,v,d,t in self.markers], self.locked]


def handle(s, world, channel, msg):
    if msg.get('domain') != DOMAIN or channel == 'model':
        return s
    op = msg['op']
    if channel == 'clock' and op == 'uncertain':
        return Ledger(3, markers=s.markers, locked=True)
    if s.locked or s.epoch > 2:
        return s
    if channel in ('observer', 'witness'):
        source = (msg['label'], msg['record'])
        if s.candidate and encode(source) != encode(getattr(s,channel)):
            return s.retire()          # require both fresh records after invalidation
        return replace(s, **{channel:source})
    if channel == 'clock':
        if op == 'invalidate':
            return s.retire()
        if op == 'freeze' and not s.candidate:
            return replace(s, candidate=bind(world,s.epoch,s.observer[1],s.witness[1]))
        if op == 'tick' and s.candidate:
            return s.retire() if s.age >= 1 else replace(s, age=s.age+1)
        return s
    b = s.candidate
    if b is None or encode(msg.get('binding')) != b:
        return s
    if b != bind(world, s.epoch, s.observer[1], s.witness[1]):
        return s.retire()
    if channel == CHECKER:
        if op == 'incomplete':
            return s.retire()
        if op == 'checked' and not s.review:
            return replace(s, review=(channel,b,s.age))
    if channel == DECIDER:
        if op in ('reject','withdraw'):
            return s.retire()
        if (op == 'assent' and s.review and s.review[:2] == (CHECKER,b)
                and channel != s.review[0] and not s.assent):
            return replace(s, assent=(channel,b,s.age))
    if channel in ('use1','use2') and op == 'record' and s.review and s.assent:
        v, d = s.review, s.assent
        current = json.loads(b)
        if (v[:2] != (CHECKER,b) or d[:2] != (DECIDER,b) or v[0] == d[0]
                or not 0 <= v[2] <= d[2] <= s.age <= current['deadline']
                or any(json.loads(row[0])['challenge'] == current['challenge'] for row in s.markers)):
            return s
        return replace(s.retire(), markers=s.markers + ((b,v,d,s.age),))
    return s


def serve(inputs, scheduler, output):
    # The trusted test scheduler starts a dispatch after the worker(s) queued their requests.
    origins = {conn:role for role,conn in inputs.items()}
    worlds = {}
    while (size := scheduler.recv_bytes()) != b'end':
        ready = wait(list(origins))
        if len(ready) != int(size):
            raise RuntimeError('incomplete dispatch batch')
        for conn in ready:
            role = origins[conn]         # never learned from the payload
            world, msg = json.loads(conn.recv_bytes())
            before = worlds.get(world, Ledger())
            after = handle(before, world, role, msg)
            worlds[world] = after        # one commit: retired cycle and marker together
            marker = None
            if len(after.markers) > len(before.markers):
                b,v,d,t = after.markers[-1]
                marker = [json.loads(b),v[0],v[2],d[0],d[2],t]
            output.send_bytes(encode([world,role,msg,after.view(),marker]))
