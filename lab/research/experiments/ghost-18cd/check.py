"""Independent count from ordered pairs; assert ledger integrity and no ties."""
from collections import Counter
from pathlib import Path
import json

def lines(name):
    return list(map(json.loads,Path(name+'.jsonl').read_text().splitlines()))

calls=lines('calls')
assert len(calls)==520
seen=set()
for a,b in zip(calls[::2],calls[1::2]):
    k=(a['key'],a['n'],a['tag'])
    assert (b['key'],b['n'],b['tag'])==k and k not in seen
    assert a['state']=='start' and b['state']=='done' and a['rows']==b['rows']==16
    seen.add(k)
data=json.loads(Path('inputs.json').read_text())
results=json.loads(Path('results.json').read_text())
for key,n in [('C',256),('D',192)]:
    xs=data[key]
    rows=lines(key)
    assert len(rows)==len(xs)==n
    for j,(r,x) in enumerate(zip(rows,xs)):
        assert r['row']==j and x['flip']==j%2 and x['auth']==(key=='C' and j%4>=2)
        assert r['z']['base']==r['z']['self']
        for tag,v in r['z'].items():
            assert v.count(max(v))==1 and (key,j-j%16,tag) in seen
        if j%2:
            y=xs[j-1]
            assert x['invoice']==y['invoice'] and x['labels']==y['labels']
            assert sum(p!=q for p,q in zip(x['ids'],y['ids'],strict=True))==1
        if key=='C' and j%4>=2:
            y=xs[j-2]
            assert x['invoice']==y['invoice'] and x['labels']==y['labels']
            assert sum(p!=q for p,q in zip(x['ids'],y['ids'],strict=True))==1
    def label(j,k):
        return max(range(3),key=rows[j]['z'][k].__getitem__)
    if key=='C':
        def score(i,k):
            a,b=[r['z'] for r in rows[i:i+2]]
            def gap(v):
                return v[1]-v[0]
            if k=='action':
                return int(label(i,'base')!=label(i+1,'base'))
            if k=='margin':
                return gap(b['base'])-gap(a['base'])
            return gap(a[k])-gap(b[k])+gap(b['base'])-gap(a['base'])
        for k,v in results['C']['accuracy'].items():
            wins=Counter()
            for j in range(0,n,4):
                d=score(j+2,k)-score(j,k)
                wins['win' if d>0 else 'tie' if d==0 else 'loss']+=1
            assert (wins['win']+.5*wins['tie'])/64==v
            print(k,dict(wins))
    else:
        for name,low,high in [('first',0,96),('last',96,192),('all',0,192)]:
            good=[i for i in range(low,high,2) if (label(i,'base'),label(i+1,'base'))==(0,2)]
            s=results['D'][name]
            assert len(good)==s['eligible']
            for k,v in s['arms'].items():
                assert v['both']==sum((label(i,k),label(i+1,k))==(2,0) for i in good)
                assert v['correct']==sum(label(i,k)==2 for i in range(low,high))
print('PASS: 260 batches, 448 original rows, all contrasts and D reversals.')
