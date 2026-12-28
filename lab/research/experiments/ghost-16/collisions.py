"""Exploratory, post-score: can ANY fixed local binary approval code suffice?"""
from itertools import product,combinations
from collections import defaultdict
import json
data=list(map(json.loads,open('views.jsonl')))
witnesses={}
for bits in product('01',repeat=3):
    encode=dict(zip('-AP',bits))
    groups=defaultdict(list)
    for z in data:
        for j,op in enumerate(z['ops']):
            w=z['word']
            key=(z['bound'], tuple(z['ops']),j,w[:j],w[j+1:],encode[w[j]] if op=='approval' else w[j])
            groups[key].append((z['views'][0][-1],w[j],z['sid'],w))
    ambiguous=[g for g in groups.values() if len(set(r[0] for r in g))==2]
    assert ambiguous
    print(''.join(bits),'mixed views',sum(map(len,ambiguous)),'minimum forced errors',sum(min(sum(x[0]==v for x in g) for v in 'VI') for g in ambiguous))
    for g in ambiguous:
        for a,b in combinations(g,2):
            if a[0]!=b[0]:
                witnesses.setdefault(''.join(sorted([a[1],b[1]])),(a,b))
print(witnesses)
assert len(witnesses)==3
