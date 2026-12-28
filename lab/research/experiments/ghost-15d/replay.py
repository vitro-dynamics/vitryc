"""One-shot generation into empty working directory. Run with Python -B. No external services."""
import sys, time, hashlib, secrets, json, subprocess, statistics, math
from pathlib import Path
from collections import Counter,defaultdict
from verify import J,H,read,IDS,ROLES,audit,need
from fixtures import dry_tests,temporal_tests
SOURCE=Path(sys.argv[1]).resolve()
HERE=Path(__file__).resolve().parent
def nano():return time.perf_counter_ns()
def write(name,content):
    with open(name,'x') as f:f.write(content)
def lines(name):return [read(x) for x in (SOURCE/name).read_text().splitlines()]
def describe(ns):
    a=sorted(ns)
    return dict(n=len(a),median_us=round(statistics.median(a)/1000,2),p95_us=round(a[math.ceil(.95*len(a))-1]/1000,2),
                total_ms=round(sum(a)/1e6,2))
def store(name,d):
    write(name,''.join(J(dict(sid=k,**v))+'\n' for k,v in d.items()))
paths=['cases.jsonl','answers.jsonl','predictions.jsonl']+[m+k for m in ('14','4') for k in ('trace.jsonl','close.jsonl','native.jsonl','vocab.json')]
files={name:hashlib.sha256((SOURCE/name).read_bytes()).hexdigest() for name in paths}
for name in paths:need(files[name]+'  '+name in (SOURCE/'SHA256SUMS').read_text().splitlines(),'15C manifest')
write('sources.sha256',''.join(f'{files[k]}  {k}\n' for k in files))
trust=dict(run=secrets.token_hex(16),keys={})
records={sid:{} for sid in IDS}
archive={sid:{} for sid in IDS}
stats={}; timings=defaultdict(list)
def worker(role):
    start=nano()
    out=subprocess.run([sys.executable,'-B',str(HERE/'worker.py'),role,trust['run'],str(SOURCE)],
                       check=True,stdout=subprocess.PIPE,text=True).stdout.splitlines()
    stats[role+'_wall_ms']=round((nano()-start)/1e6,2)
    public=read(out[0])
    results={}
    for line in out[1:]:
        sid,pair,events,prep,seal=read(line)
        need(sid not in results,'duplicate')
        results[sid]=(pair,events)
        timings[role+'_projection'].append(prep)
        timings[role+'_sign_with_encoding'].append(seal)
    need(set(results)==set(IDS),'roster')
    return public,results
start=nano()
for role in ROLES:
    public,results=worker(role)
    trust['keys'][role]=public
    for sid,(pair,es) in results.items():
        records[sid][role]=pair
        if role=='observer':records[sid]['events']=es
        if role=='gateway':archive[sid]['events']=es
need(len(set(trust['keys'].values()))==5,'role identities')
write('public.json',J(trust)+'\n')
store('records.jsonl',records)
store('reserve.jsonl',archive)
stats['build_wall_ms']=round((nano()-start)/1e6,2)
print('replay public root:',H(trust),flush=True)
# Standalone test configuration ONLY; never install this key into the public root.
early_key,early=worker('early_fixture')
# Exercise a count disagreement with a genuine test-only premature close.
# Worker uses its own role label, so verify its seal independently then check the
# same shape gate as the monitor; no trusted role is impersonated.
from verify import seal,shape
et=dict(run=trust['run'],keys={'early_fixture':early_key})
def omitted(es,view):
    first=next((i for i,r in enumerate(es) if r[1]=='response'),-1)
    return [None if (view=='empty' or view=='first' and i==first or
               view=='inputs' and k=='input' or view in ('inventory','proposal') and k==view) else x
            for i,x in enumerate(es) for k in [x[1]]]
views=['first','inputs','proposal','inventory','noclose','empty']
claims=defaultdict(dict)
def timed(tag,*args):
    t=nano()
    x=audit(*args)
    timings[tag].append(nano()-t)
    need(not x['authorized'] and x['review']=='PENDING','scope')
    return x
snapshot={}
for sid,row in records.items():
    copy=archive[sid]['events']
    x=timed('clean_check',trust,sid,row)
    snapshot[sid]=x
    claims[sid]['clean']=x['process']
    need(row['events']==copy,'independent projections disagree')
    for v in views:
        reduced=dict(row,events=omitted(row['events'],v))
        if v=='noclose':del reduced['upstream']
        for mode,b in [('primary',None),('repaired',copy)]:
            got=timed(mode+'_'+v,trust,sid,reduced,b)
            claims[sid][mode+'_'+v]=got['process']
    for role in ('observer','gateway','register','sink'):
        reduced=row.copy()
        del reduced[role]
        claims[sid]['no_'+role]=audit(trust,sid,reduced,copy)['process']
    partial=omitted(row['events'],'first')
    claims[sid]['both_incomplete']=audit(trust,sid,dict(row,events=partial),omitted(copy,'first'))['process']
    claims[sid]['absent_session']=audit(trust,sid,{},copy)['process']
    claims[sid]['trust_unavailable']=audit(dict(trust,keys={}),sid,row,copy)['process']
    short=seal(et,sid,'early_fixture',early[sid][0])
    try:shape(short)
    except ValueError:claims[sid]['early_shape_only']='U'
    else:claims[sid]['early_shape_only']='unexpected'
store('verdicts.jsonl',claims)
# Only now join prior outcomes and answer labels.
priorrows=lines('predictions.jsonl')
prior=dict(priorrows)
need(len(priorrows)==len(prior)==len(IDS) and set(prior)==set(IDS),'prior roster')
answers=lines('answers.jsonl')
mat=defaultdict(Counter)
business=Counter()
events=effects=stored=no_proposal=correct_mismatch=0
for sid,x in snapshot.items():
    truth=prior[sid]['clean']['full']
    for k,r in claims[sid].items():mat[k][truth+r]+=1
    for v in views:mat['15C_'+v][truth+prior[sid][v]['full']]+=1
    if x['process']=='U':continue
    events+=x['counts']['count']
    sink=records[sid]['sink'][0]
    effects+=sink['effects']; stored+=sink['stored']; no_proposal+=1-sink['stored']
    correct=x['proposal']==answers[int(sid.split('-')[1])]
    correct_mismatch+=int(correct!=x['business'])
    business[('correct_' if correct else 'wrong_')+x['process']]+=1
    if x['submit_candidate']:business['candidate']+=1
    if not x['consistent']:business['inconsistent']+=1
for mode in ('15C','primary','repaired'):
    mat[mode+'_six']=sum((mat[mode+'_'+v] for v in views),Counter())
dry=dry_tests(trust['run'],snapshot['14-1'])
temporal=temporal_tests(records['14-0'])
for sid in ('4-74','4-82'):temporal['cap_'+sid]=claims[sid]['clean']=='I' and not snapshot[sid].get('proposal')
controls=['no_observer','no_gateway','no_sink','no_register','both_incomplete','absent_session','trust_unavailable','early_shape_only']
gates=dict(clean=mat['clean']==Counter(VV=106,II=150),
           no_false=all(not c['IV'] and not c['VI'] for c in mat.values()),
           source=not correct_mismatch and events==4507 and stored==254 and no_proposal==2 and effects==0,
           primary=all(mat['primary_'+v]==mat['15C_'+v] for v in views),
           recover=all(mat['repaired_'+v]==(Counter(VU=106,IU=150) if v=='noclose' else mat['clean']) for v in views),
           incomplete=all(mat[k]==Counter(VU=106,IU=150) for k in controls),
           state=all(dry.values()) and all(temporal.values()))
size={k:Path(k).stat().st_size for k in ('records.jsonl','reserve.jsonl','public.json')}
for kind in ('native','trace','close'):
    size['15C_'+kind]=sum((SOURCE/(m+kind+'.jsonl')).stat().st_size for m in ('14','4'))
results=dict(root=H(trust),gates=gates,events=events,effects=effects,stored=stored,no_proposal=no_proposal,
             business=business,matrix=mat,dry=dry,temporal=temporal,storage_bytes=size,
             timing=dict(stats,**{k:describe(v) for k,v in timings.items()}),python=sys.version)
write('results.json',json.dumps(results,sort_keys=True,indent=2)+'\n')
print('gates',gates)
need(all(gates.values()),'gate failure')
