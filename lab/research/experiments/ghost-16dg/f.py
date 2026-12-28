"""Minimax evidence retrieval. Decisions see uncertainty sets, never actual erased values."""
from pathlib import Path
from functools import cache
from itertools import product, combinations
from collections import Counter
import json
OPTIONS={'ledger':'-L','approval':'-AP','resolve':'-R','cacheLedger':'-','cacheApproval':'-'}

@cache
def verdict(q):
    flags={'L' in w and ('A' in w or ('P' in w and 'R' in w[w.index('P')+1:]))
           for w in product(*q)}
    return None if len(flags)>1 else flags.pop()

def setslot(q,i,x):
    return q[:i]+(x,)+q[i+1:]

@cache
def plan(q,optimal):
    if verdict(q) is not None:
        return 0,None
    choices=[]
    for i,opts in enumerate(q):
        if len(opts)>1:
            high=max(plan(setslot(q,i,x),optimal)[0] for x in opts)
            choices.append((1+high,i))
            if not optimal:
                break
    return min(choices)

def run(q,w,optimal):
    steps=[]
    while verdict(q) is None:
        _,i=plan(q,optimal)
        steps.append(i)
        q=setslot(q,i,w[i])
    return steps,verdict(q)

def hindsight(q,w):
    ids=[i for i,x in enumerate(q) if len(x)>1]
    for n in range(len(ids)+1):
        for group in combinations(ids,n):
            r=list(q)
            for i in group:
                r[i]=w[i]
            if verdict(tuple(r)) is not None:
                return n

def score(z,m):
    w=z['word']
    q=tuple(OPTIONS[o] if m>>i&1 else w[i] for i,o in enumerate(z['ops']))
    label=z['views'][m][-1]=='V'
    if not z['bound']:
        assert not label
        return [m.bit_count(),0,0,0,0,0]
    cs=[]
    for opt in (False,True):
        indices,answer=run(q,w,opt)
        assert answer==label
        cs.append(len(indices))
    hc=hindsight(q,w)
    a,b=(plan(q,x)[0] for x in (False,True))
    assert hc<=min(cs) and b<=a and cs[0]<=a and cs[1]<=b
    assert (z['views'][m][2]=='U')==(b>0)
    return [m.bit_count(),*cs,hc,a,b]
if __name__=='__main__':
    rows=[]
    for line in (Path(__file__).resolve().parent.parent/'ghost-16/views.jsonl').read_text().splitlines():
        z=json.loads(line)
        for m in range(len(z['views'])):
            rows.append((z['sid'],m,score(z,m)))
    for subset in [rows,[r for r in rows if r[-1][1]>0],[r for r in rows if r[-1][0]==1]]:
        print('views, totals: all chrono minimax hindsight chrono-worst minimax-worst',len(subset),
              list(map(sum,zip(*(r[-1] for r in subset)))))
        print('chrono-minus-minimax',sorted(Counter(x[1]-x[2] for _,_,x in subset).items()))
    for sign in [1,-1]:
        print('example',next((r for r in rows if (r[2][1]-r[2][2])*sign>0),None))
    print('strict worst-case gains',sum(x[4]>x[5] for _,_,x in rows))
    Path('costs.json').write_text(json.dumps(rows)+'\n')
