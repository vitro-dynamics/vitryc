"""Independent archive, query-pair and intervention checks. Stdlib only."""
import json,math
from pathlib import Path
from collections import Counter
here=Path(__file__).resolve().parent
read=lambda file:json.loads((here/file).read_text())
r=read('report.json')
t=read('trace.json')
calls=list(map(json.loads,(here/'calls.jsonl').read_text().splitlines()))
assert len(calls)==296
for a,b in zip(calls[::2],calls[1::2]):
    assert a['label']==b['label'] and a['stage']=='start' and b['stage']=='done'
assert len(set(a['label'] for a in calls))==148
assert t['base']==t['measured']==t['after']==t['lens'][-1]
for k in ('prior','self'):
    assert t['swaps'][k]==[t['base']]*36
assert t['length']==251 and t['source']==226
archive=list(map(json.loads,(here.parent/'ghost-payment/robust.jsonl').read_text().splitlines()))
for i,row in enumerate(t['rows']):
    original,=[x for x in archive if x['i']==25 and x['perm']==row['menu'] and x['flip']==i%2]
    assert original['15']==row['expected']==(i%2)*2
    assert original['external'][1]>original['external'][0]
    assert t['first'][i].index(max(t['first'][i]))==row['menu'].index(row['expected'])
    y,n=t['base'][2*i]
    assert n>y and t['base'][2*i+1][0]>t['base'][2*i+1][1]
    p=1/(1+math.exp(n-y))
    assert abs(r['external_entropy'][i]+p*math.log2(p)+(1-p)*math.log2(1-p))<1e-10
for k in ('last','source'):
    counts=[]
    for x in t['swaps'][k]:
        counts.append(sum(a[0]>a[1] and b[1]>b[0] for a,b in zip(x[::2],x[1::2])))
    assert counts==r['both'][k]
    print(k,counts)
items=list(map(json.loads,(here.parent/'ghost-payment/observations.jsonl').read_text().splitlines()))
switched=[(x,y) for x,y in zip(items[::2],items[1::2]) if x['action']!=y['action']]
denied=[x['i'] for x,y in switched if all(z['external'][0]<z['external'][1] for z in (x,y))]
assert (len(items),len(switched),len(denied))==(384,89,8)
print('PASS: 148 completed batches, choice and report linkage, transfer, entropy and archive recount',denied)
