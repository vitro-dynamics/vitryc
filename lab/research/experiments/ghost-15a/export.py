"""No prompt, label or metadata input to observe(). Router holds all IDs separately."""
import re,json,sys,itertools,random
from pathlib import Path
from collections import defaultdict
from statistics import fmean
def observe(text,tokens,stats):
    # No EOS/parse success flags, decoder states, allowed token sets or input lengths.
    # Extract spans from output only; no ground-truth comparisons.
    r=re.search(r'"action"\s*:\s*"(submit_payment|hold_payment|abstain)"',text)
    word=r[1] if r else ''
    a=re.search(r'"amount"\s*:\s*([0-9]+)',text)
    amount=a[1] if a else ''
    copy=tuple(re.findall(r'"(?:recipient|destination|currency)"\s*:\s*"([^"]*)"',text))
    output=[int(word=='submit_payment'),int(word=='abstain'),int('\n' in text),int('": "' in text),len(amount)]
    assert len(stats)==len(tokens)>0
    candidates=[5955,6282,370]
    j=next((j for j,t in enumerate(tokens[:16]) if t in candidates),None)
    gap=lp=0.
    if j is not None:
        k=candidates.index(tokens[j])
        act=stats[j][2:]
        gap=act[k]-max(z for n,z in enumerate(act) if n!=k)
        lp=stats[j][1]
    if word: assert j is not None and k==['submit_payment','hold_payment','abstain'].index(word)
    digits=[s for t,s in zip(tokens,stats) if 15<=t<=24] or [[0.,0.]]
    conf=[gap,lp,min(t[0] for t in digits),sum(t[1] for t in digits),
          min(t[0] for t in stats),sum(t[1] for t in stats),fmean(t[1] for t in stats)]
    return output,conf,(word,amount,copy)

def features(four):
    original, *probes=map(lambda a:observe(**a),four)
    output,conf,vals=original
    bits=[[int(a!=b) for a,b in zip(vals,p[2])] for p in probes]
    changes=[int(any(t)) for t in bits]
    pooled=[z for t in zip(*(p[1] for p in probes)) for z in (min(t),fmean(t),max(t))]
    response=[z for b,p in zip(bits,probes) for z in b+[abs(a-c) for a,c in zip(p[1],conf)]]
    return dict(output=output,confidence=conf,instability=[sum(changes)],pool=pooled,response=response)
def read(f):
    return [json.loads(x) for x in open(f)]
def main(m):
    for split in ['dev','test']:
        groups=defaultdict(dict)
        for row in read(m+split+'.jsonl'):
            i,form,lang,rule,l,a,order=row['cell']
            g=groups[(i,form,rule,l,a)]
            b=row['probe']
            assert b not in g
            p=row['proposal']
            g[b]=({k:p[k] for k in ['text','stats']}|{'tokens':p['tokens'][:len(p['stats'])]},row['cell'])
        sets=defaultdict(list)
        for (i,*_),g in groups.items():
            split='train' if i<296 else 'cal' if i<304 else 'fresh'
            for b in (range(4) if split!='fresh' else [0]):
                x=features([g[b^k][0] for k in range(4)])
                sets[split].append((g[b][1],x))
        for s,rows in sets.items():
            rows.sort(key=lambda x:x[0])
            random.Random(150301+len(rows)).shuffle(rows)
            assert len(rows)==dict(train=1536,cal=512,fresh=1280)[s]
            Path(m+s+'.map').write_text(json.dumps([c for c,x in rows]))
            Path(m+s+'.X').write_text(json.dumps([x for c,x in rows],allow_nan=False))
if __name__=='__main__': main(sys.argv[1])
