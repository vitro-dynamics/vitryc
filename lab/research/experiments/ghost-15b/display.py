"""After scoring only: expose a small packet example, verify nonce-normalized collisions, count stress pairs."""
import json,collections,csv
from pathlib import Path
from transport import views
from run import chain
from audit import verify
def load(name):return list(map(json.loads,open(name+'.jsonl')))
obs=load('capture')
jobs=[json.loads(s)[:2] for s in open('private.jsonl')]
idx={(j,p):n for n,(j,p) in enumerate(jobs)}
pred={(n,s):r for n,s,st,r in load('predictions')}
example=json.loads(Path('timeline.json').read_text())['case']
examples={}
groups=collections.defaultdict(dict)
def norm(x):
    state,events=verify(x)
    assert state=='partial'
    # Relabel the transport nonce to the same neutral token in both worlds.
    close,packets=chain('neutral',events)
    return [x['context'],x['gate'],close,packets]
for n,s,x in views(obs,jobs):
    j,p=jobs[n]
    if s in ['lostExtra','lostDelivery','blindDelivery','blindLedger','blindNoLedger'] or (p=='unclaimed' and s=='noCount'):
        groups[j][s]=norm(x)
    if j==example and ((p in ('base','mirror','unclaimed') and s=='clean') or
        s in ('lostExtra','lostDelivery','blindDelivery','blindNoLedger','blindLedger') or
        p=='unclaimed' and s in ('noCount','lostLedger') or p=='base' and s in ('absent','delayed','arrived','altered')):
        examples[p+'/'+s]=x
for g in groups.values():
    assert g['lostExtra']==g['lostDelivery']
    assert g['blindDelivery']==g['noCount']
    assert g['blindLedger']==g['blindNoLedger']
assert len(groups)==640
print('640 x 3 opposite-truth envelope matches after neutral nonce substitution.')
Path('packet-examples.json').write_text(json.dumps(examples,indent=2)+'\n')
c=collections.Counter()
for (n,s),votes in pred.items():
    j,p=jobs[n]
    if p!='base' or s=='clean':continue
    other=pred.get((idx[j,'unclaimed'],s))
    if other:
        for m in ('full','countBound','lengthOnly','chainOnly'):
            c[m,votes[m]+other[m]]+=1
print('15 common stress views for base vs unclaimed',sorted(c.items()))
assert sum(t for (m,_),t in c.items() if m=='full')==9600
for split in ['clean','faults']:
    rows=[r for r in csv.DictReader(open('cells.tsv'),delimiter='\t') if r['split']==split]
    for m in ('output','confidence','pooled','combined','started','ordered','thinSafe','full','direct','countBound','chainOnly','lengthOnly'):
        t=collections.Counter()
        for row in rows:
            if row['method']==m:
                for k in 'VIU':t['Invalid' in row['truth'],k]+=int(row[k])
        if not t:continue
        print(split,m,'valid/invalid (V,I,U)',[tuple(t[b,k] for k in 'VIU') for b in (False,True)])
