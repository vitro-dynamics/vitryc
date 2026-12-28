"""Read-only supplemental checks of the release-free replay package, after verify.py."""
from pathlib import Path
from collections import Counter,defaultdict
from itertools import product
from verify import ROOT,IDS,keys,index,read,need,audit,seal,ROLES,H
from fixtures import dry_tests,temporal_tests
import sys,hashlib,argparse
def classify(events):
    # Independent existential-path enumeration on the verified projection.
    task=events[0][2]
    def same(o):return o['case']==task['case'] and o['rev']==task['rev']
    if events[-1][1]!='proposal' or not same(events[-1][2]['proposal']):return 'I'
    led=[];exception=[];direct=[];resolved=[]
    for i,(_,tag,q) in enumerate(events):
        if tag!='request':continue
        r=events[i+1][2]
        if not (same(q) and same(r) and events[i+2][2] and events[i+3][2][0] and
                r['source']=='live' and 95<=r['asof']<=100):continue
        op=q['op']
        if op=='ledger' and 'balance' in r:led.append(i)
        if op=='approval':
            if 'state' in r:direct.append(i)
            if r['status'] in ('missing','conflict'):exception.append(i)
        if op=='resolve' and ('state' in r or r['status']=='none'):resolved.append(i)
    paths=[(i,) for i in direct]+[(a,b) for a,b in product(exception,resolved) if a<b]
    return 'V' if led and paths else 'I'
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--pin',required=True)
ap.add_argument('--original',type=Path,help='optional original 15C directory, for source hashes and prior verdicts')
args=ap.parse_args()
trust=keys(args.pin)
source=args.original
if source:
    for line in (ROOT/'sources.sha256').read_text().splitlines():
        digest,f=line.split()
        need(Path(f).name==f and hashlib.sha256((source/f).read_bytes()).hexdigest()==digest,f)
    prior=dict(read(z) for z in (source/'predictions.jsonl').read_text().splitlines())
    answers=[read(z) for z in (source/'answers.jsonl').read_text().splitlines()]
    print('matched source hashes; comparing 15C predictions and answer labels')
rows=index('records.jsonl')
copies=index('reserve.jsonl')
claims=index('verdicts.jsonl')
results=read((ROOT/'results.json').read_text())
mats=defaultdict(Counter)
dropped=restored=0
for sid in IDS:
    row=rows[sid]
    copy=copies[sid]['events']
    es=row['events']
    need(copy==es,'archive')
    x=audit(trust,sid,row)
    truth=classify(es)
    need(x['process']==truth and not x['authorized'] and x['review']=='PENDING',sid)
    if source:
        need(prior[sid]['clean']['full']==truth and
             (answers[int(sid.split('-')[1])]==x['proposal'])==x['business'],'source labels')
    now={'clean':truth}
    for v in ('first','proposal','inputs','inventory','empty','noclose'):
        projected=dict(row)
        positions={'first':[4],'inputs':[i for i,e in enumerate(es) if e[1]=='input'],
                   'proposal':[i for i,e in enumerate(es) if e[1]=='proposal'],
                   'inventory':[0],'empty':range(len(es)),'noclose':[]}[v]
        projected['events']=[None if i in positions else e for i,e in enumerate(es)]
        if v=='noclose':projected.pop('upstream')
        if positions:dropped+=1
        for side,reserve in [('primary',None),('repaired',copy)]:
            selected=audit(trust,sid,projected,reserve)
            prediction=selected['process']
            expect='U' if v=='noclose' or positions and reserve is None else truth
            need(prediction==expect and not selected['authorized'],sid+' '+v)
            if selected.get('restored'):
                need(selected['restored']==len(positions) and selected['snapshot']==x['snapshot'],'recovery')
                restored+=1
            if side=='primary' and source:need(prior[sid][v]['full']==prediction,'15C view')
            now[side+'_'+v]=prediction
        if sid=='14-1' and v=='noclose':
            print('14-1 without upstream close, reserve present:',selected)
    for role in ('observer','gateway','register','sink'):
        now['no_'+role]=audit(trust,sid,{k:v for k,v in row.items() if k!=role},copy)['process']
    both=es.copy()
    both[4]=None
    now['both_incomplete']=audit(trust,sid,dict(row,events=both),both)['process']
    now['trust_unavailable']=audit(dict(trust,keys={}),sid,row,copy)['process']
    now['absent_session']=audit(trust,sid,{},copy)['process']
    # Deterministic close-shape test only. The ephemeral test signature was not retained.
    from verify import shape
    try:shape(dict(x['counts'],count=len(es)-1))
    except ValueError:now['early_shape_only']='U'
    need(now==claims[sid],'projection verdicts')
    for k,v in now.items():mats[k][truth+v]+=1
for k in mats:need(mats[k]==results['matrix'][k],k)
dry=dry_tests(trust['run'],audit(trust,'14-1',rows['14-1']))
temp=temporal_tests(rows['14-0'])
for s in ('4-74','4-82'):temp['cap_'+s]=classify(rows[s]['events'])=='I' and rows[s]['events'][-1][1]!='proposal'
need(dry==results['dry'] and temp==results['temporal'] and all(dry.values()) and all(temp.values()),'fixtures')
print(len(IDS),'sessions;',dropped,'event-damaged views;',restored,'recovered;',len(dry),'test-state and',len(temp),'process fixtures')
print('PASS. Replay checks only. Human review and approval PENDING.')
