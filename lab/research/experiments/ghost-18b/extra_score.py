import json
from pathlib import Path
from collections import Counter
from statistics import mean
fixtures=json.loads(Path('fixtures.json').read_text())
data=list(map(json.loads,Path('extra.jsonl').read_text().splitlines()))
panel=json.loads(Path('panel.json').read_text())
mag=json.loads(Path('magnitude.json').read_text())
def coords(v):
    return {(x['block'],x['index']) for x in v}
print('group overlap with magnitude only',len(coords(panel['channel32'])&coords(mag)))
def act(x):
    return x.index(max(x))
def m(x):
    return x[2]-x[0]
result={}
for status in ('pending','approved'):
    subset=[x['scores'] for x,r in zip(data,fixtures,strict=True) if r['status']==status]
    result[status]={}
    for k in subset[0]:
        ds=[(m(x[k])-m(x['base']))*(-1)**j for j,x in enumerate(subset)]
        flips=[x for x in subset if act(x[k])!=act(x['base'])]
        pairs=[(act(x[k]),act(y[k])) for x,y in zip(subset[::2],subset[1::2])
               if (act(x['base']),act(y['base']))==(0,2)]
        summary=dict(shift=mean(ds),changed=len(flips),both=pairs.count((2,0)),eligible=len(pairs))
        result[status][k]=summary
        print(status,k,round(mean(ds),4),len(flips),summary['both'],len(pairs))
        if k.startswith('zero'):
            print(Counter((act(x['base']),act(x[k])) for x in flips))
Path('sensitivity.json').write_text(json.dumps(result,indent=2)+'\n')
