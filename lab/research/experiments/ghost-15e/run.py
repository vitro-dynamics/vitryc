"""Run in this directory. No network; writes graph, trace and results only to requested new directory."""
import json
import multiprocessing as mp
from collections import Counter
from pathlib import Path
import sys

from check import explore
from spec import State, next_state
from fixtures import ROLES, worker, cases, command, payload
from monitor import serve


def wire(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'))


def receive(c):
    if not c.poll(10):
        raise TimeoutError('local process did not respond')
    return c.recv_bytes()


def execute(out):
    ctx = mp.get_context('spawn')
    children = []
    commands, acks, inputs = {}, {}, {}
    for role in ROLES:
        r,commands[role] = ctx.Pipe(False)
        inputs[role],send = ctx.Pipe(False)
        acks[role],ack = ctx.Pipe(False)
        p = ctx.Process(target=worker,args=(role,r,send,ack))
        p.start()
        children.append(p)
        r.close(); send.close(); ack.close()
    schedule, gate = ctx.Pipe(False)
    results, output = ctx.Pipe(False)
    server = ctx.Process(target=serve,args=(inputs,schedule,output))
    server.start()
    children.append(server)
    for conn in [*inputs.values(),schedule,output]:
        conn.close()
    counts = Counter()
    seen = set()
    try:
        assert len({p.pid for p in children}) == len(ROLES)+1
        with (out/'traces.jsonl').open('x') as log:
            for world, script, expected, mutation in cases():
                assert world not in seen
                seen.add(world)
                s = State()
                counts['worlds'] += 1
                counts['field_worlds'] += mutation is not None
                counts['pairs'] += world.startswith('pair-')
                for step,word in enumerate(script.split()):
                    a = 'use:A1' if word=='pair' else word
                    lanes = ('use1','use2') if word=='pair' else ('use1',)
                    pending = dict(command(world,a,mutation,lane) for lane in lanes)
                    assert len(pending) == len(lanes)
                    for role,msg in pending.items():
                        commands[role].send_bytes(wire([world,msg]).encode())
                    for role in pending:
                        assert receive(acks[role]) == b'queued'
                    gate.send_bytes(str(len(pending)).encode())
                    for _ in lanes:
                        w,role,msg,view,marker = json.loads(receive(results))
                        issued = pending.pop(role)
                        assert world == w and all(wire(msg[k]) == wire(x) for k,x in issued.items())
                        log.write(wire(dict(world=w,step=step,batch=len(lanes),letter=a,role=role,
                                            msg=msg,state=view,marker=marker,expected=expected))+'\n')
                        z = next_state(s,a)
                        want = None
                        if s.history != z.history:
                            b,v,d,t = z.history[-1]
                            want = [payload(world,b),'test-review',v,'test-decision',d,t]
                        assert wire([view,marker]) == wire([z,want]), (world,step,a,view,z,marker,want)
                        counts['transitions'] += 1
                        counts['markers'] += marker is not None
                        counts['use_requests'] += role in ('use1','use2')
                        s = z
                assert [row[0] for row in s.history] == expected, (world,s,expected)
        gate.send_bytes(b'end')
        for conn in commands.values():
            conn.send_bytes(b'end')
        for p in children:
            p.join(10)
            assert p.exitcode == 0
        return dict(counts)
    finally:
        for p in children:
            if p.is_alive():
                p.terminate()
                p.join()


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit('run without -O: run.py NEW_DIRECTORY')
    dest = Path(sys.argv[1])
    dest.mkdir(mode=0o700)
    report = dict(model=explore(dest),monitor=execute(dest))
    (dest/'results.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(wire(report))
