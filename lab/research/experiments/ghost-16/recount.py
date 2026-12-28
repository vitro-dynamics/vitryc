"""16B/C second algorithms, no imports from generation code."""
import csv,json,itertools as it
from collections import Counter
from pathlib import Path

def ok(w):
    return 'L' in w and ('A' in w or ('P' in w and 'R' in w[w.index('P')+1:]))

def verdict(choices,b):
    if not b:
        return 'I'
    outcomes={ok(x) for x in it.product(*choices)}
    return 'U' if len(outcomes)==2 else 'V' if True in outcomes else 'I'

def view(z,m):
    w=z['word']
    op={'ledger':'L-','approval':'AP-','resolve':'R-','cacheApproval':'-','cacheLedger':'-'}
    choices=[[c if not m>>i&1 else v for i,(c,v) in enumerate(zip(w,values))]
             for values in [['APLR-']*len(w),[op[o] for o in z['ops']],
             ['AP' if c in 'AP' else c for c in w],w]]
    return ('U' if m else verdict(w,z['bound']))+''.join(verdict(v,z['bound']) for v in choices)

data=[json.loads(l) for l in Path('views.jsonl').read_text().splitlines()]
gold={r['sid']:r for r in csv.DictReader(open('inputs/paths.tsv'),delimiter='\t')}
sums=json.loads(Path('scores.json').read_text())
assert len(set(x['sid'] for x in data))==len(data)==len(gold)==256
amb=Counter()
for z in data:
    entry=gold[z['sid']]
    assert entry['calls']==','.join(z['ops']) and len(z['word'])==len(z['ops'])
    assert len(z['views'])==2**len(z['word'])
    for m,y in enumerate(z['views']):
        assert y==view(z,m) and y[-1]==entry['V/I']
        assert all(a==b or a=='U' for a,b in zip(y,y[1:]))
        if m.bit_count()==1 and y[3]=='U':
            amb[z['word'][m.bit_length()-1]]+=1
for kind,counts in sums.items():
    for i,level in enumerate(['refuse','slot','op','bit','exact']):
        assert counts[level]==Counter(y[i] for z in data for m,y in enumerate(z['views'])
                if kind=='all' or (kind=='one' and m.bit_count()==1) or
                (kind=='every_slot' and m+1==len(z['views'])))
print('16B: all views and scores agree; one-bit ambiguities by actual erased symbol',amb)
# distinguish six residual languages; show explicit distinguishing suffix for every pair
prefix=['','P','A','L','LP','LA']
for a,b in it.combinations(prefix,2):
    w=next(s for s in ('','R','L','LR','A','LA') if ok(a+s)!=ok(b+s))
    print((a,b),'suffix',repr(w))
rows=json.loads(Path('domains.json').read_text())
def canon(p):
    return tuple(p.index(x) for x in p)
assert len(rows)==len(set(canon(r['p']) for r in rows))==52
assert set(canon(r['p']) for r in rows)==set(map(canon,it.product(range(5),repeat=5)))
for r in rows:
    a,b,c,h,k=r['p']
    e=[a,b,c]
    assert r['sep']==(h!=k) and r['disjoint']==(len(set(r['p']))==len(set(e))+2)
    for q,m in r['modes'].items():
        mass=1 if q=='distinct' else max(Counter(e).values())
        n=len(set(e)) if q=='distinct' else 3
        t=2 if q=='distinct' else int(q)
        assert m['safe']==(mass<t) and m['available']==(n-mass>=t)
        assert [x[0] for x in m['tests']]==sorted(set(r['p']))
        for bad,s,v in m['tests']:
            weight=int(bad in e) if q=='distinct' else e.count(bad)
            assert (s,v)==(weight<t,n-weight>=t)
print('16C: 3125 labelings collapse to 52 partitions; threshold formula agrees on every case')
