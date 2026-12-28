"""16C. Partitions of three redundant attestations and two distinct role principals."""
import json
from itertools import product
from collections import Counter
from pathlib import Path

def parts(p=(0,)):
    if len(p)==5:
        yield p
    else:
        for d in range(max(p)+2):
            yield from parts(p+(d,))

def confirm(mode,reports):
    if mode=='distinct':
        return len(set(reports))>=2
    return len(reports)>=int(mode)

def humans(h,k,check,approve,different=True):
    return different and h!=k and check and approve

def evaluate(p):
    *e,h,k=p
    answers={}
    for mode in ('1','2','3','distinct'):
        flags=[]
        for bad in sorted(set(p)):
            # all reports from a faulty domain affirm a false statement;
            # or all its channels are silent on true evidence.
            false_yes=[d for d in e if d==bad]
            true_yes=[d for d in e if d!=bad]
            flags.append([bad,not confirm(mode,false_yes),confirm(mode,true_yes)])
        answers[mode]=dict(safe=all(t[1] for t in flags),available=all(t[2] for t in flags),tests=flags)
    for c,a,d in product([False,True],repeat=3):
        if not (c and a and d):
            assert not humans(h,k,c,a,d)
    sep=humans(h,k,True,True)
    return dict(p=p,modes=answers,sep=sep,disjoint=sep and h not in e and k not in e)

rows=list(map(evaluate,parts()))
Path('domains.json').write_text(json.dumps(rows,sort_keys=True)+'\n')
print('partitions',len(rows),'evidence patterns',len(set(r['p'][:3] for r in rows)))
print('human separation',sum(r['sep'] for r in rows),'also disjoint',sum(r['disjoint'] for r in rows))
for mode in rows[0]['modes']:
    def pair(r):
        m=r['modes'][mode]
        return m['safe'],m['available']
    print(mode,Counter(map(pair,rows)))
    good=[r for r in rows if all(pair(r))]
    print('both',len(good),'plus separate humans',sum(r['sep'] for r in good),
          'plus disjoint',sum(r['disjoint'] for r in good))
    for e in sorted(set(r['p'][:3] for r in rows)):
        print(e,set(pair(r) for r in rows if r['p'][:3]==e))
