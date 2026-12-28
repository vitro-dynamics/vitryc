"""Post-gate time comparison only; run on the original host with trusted 15C source."""
from verify import keys,index,IDS,audit,need
from pathlib import Path
from time import perf_counter_ns as ns
import importlib.util,json,statistics,math,sys
src=Path(sys.argv[1])
trust=keys(sys.argv[2])
rows=index('records.jsonl')
spec=importlib.util.spec_from_file_location('prior',src/'audit.py')
prior=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
def read(kind):
    return {r['sid']:r for m in ('14','4') for r in map(json.loads,(src/(m+kind+'.jsonl')).read_text().splitlines())}
a,b=read('trace'),read('close')
def old(s):
    r=a[s]
    need(len(r['events'])==r['count'] and prior.H([s,r['events']])==r['head'],'head')
    return prior.votes(s,r['events'],b[s])['full']
def replay(s):return audit(trust,s,rows[s])['process']
samples={old:[],replay:[]}
for i,s in enumerate(IDS):
    got=[]
    for fun in ([old,replay] if i%2 else [replay,old]):
        start=ns()
        x=fun(s)
        samples[fun].append((ns()-start)/1000)
        got.append(x)
    need(got[0]==got[1],'prior mismatch')
for fun,series in samples.items():
    print(fun.__name__,len(series),'p50 us',round(statistics.median(series),2),
          'p95 us',round(sorted(series)[math.ceil(.95*len(series))-1],2),'total ms',round(sum(series)/1000,2))
print('paired delta p50 us',round(statistics.median(x-y for x,y in zip(samples[replay],samples[old])),2))
