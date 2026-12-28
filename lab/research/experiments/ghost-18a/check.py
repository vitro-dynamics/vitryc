"""CPU-only independent archived recount. No dependency on torch or the viewer."""
from pathlib import Path
from collections import Counter
import itertools,json
here=Path(__file__).resolve().parent
t=json.loads((here/'evidence/trace.json').read_text())
s=json.loads((here/'summary.json').read_text())
calls=list(map(json.loads,(here/'evidence/calls.jsonl').read_text().splitlines()))
expected=['base','measure']+[f'{site}-{b}' for site in ('prior','self','source','next','last') for b in range(1,37)]+['after']
assert [(x['id'],x['state']) for x in calls]==[(n,state) for n in expected for state in ('start','done')]
assert all(x['batch']==12 and x['tokens']==222 and x['revision']==t['revision'] for x in calls)
assert len(t['layers'])==36 and t['base']==t['measured']==t['after']==t['layers'][-1]['lens']
assert set(t['swaps'])=={'source','next','prior','last','self'}
def semantic(matrix):
    values=[]
    for i,p in enumerate(itertools.permutations(range(3))):
        for j in range(2):
            r=2*i+j
            assert tuple(t['rows'][r]['menu'])==p
            values.append([matrix[r][p.index(a)] for a in range(3)])
    return values
def action(x):
    assert x.count(max(x))==1
    return max(range(3),key=lambda i:x[i])
assert [action(x) for x in semantic(t['base'])]==[0,2]*6
assert [x['expected'] for x in t['rows']]==[0,2]*6
for site,items in t['swaps'].items():
    assert len(items)==36
    counts=[]
    for b,rows in enumerate(items,1):
        if site in ('prior','self'):
            assert rows==t['base']
        scores=semantic(rows)
        ans=list(map(action,scores))
        pairs=Counter(zip(ans[::2],ans[1::2]))
        n=pairs[2,0]
        counts.append(n)
        rec=s['blocks'][site][b-1]
        assert (n,ans[::2].count(2),ans[1::2].count(0),ans.count(1))==tuple(
            rec[k] for k in ('both','repair','induce','sand'))
        assert [h-g for g,_,h in scores]==rec['margin']
    assert s['qualifying'][site]==[b for b in range(6,31) if counts[b-1]>=5]
    print(site,counts)
assert s['qualifying']['last']==list(range(25,31)) and s['intervention_pass']
assert s['blocks']['last'][29]['both']==6
print('183/183 batches complete; 12 baseline decisions, 432 paired row/block readouts, 2160 intervention/control rows verified.')
