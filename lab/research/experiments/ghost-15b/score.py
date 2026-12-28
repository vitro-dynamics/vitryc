"""Join only after predictions sealed. Truth from actual gateway exchanges, not receipt votes."""
import json,subprocess,collections,itertools,hashlib
from pathlib import Path
from run import paths
def lines(name):return list(map(json.loads,open(name+'.jsonl')))
def truth(journal,ctx,text):
    ready=False
    submitted=[]
    good=False
    pending=False
    for request,body in journal:
        op,*args=request
        if op in ('read','begin'):
            endpoint,c,v,obj=args
            match=(c==ctx['case'] and v==ctx['revision'] and json.loads(obj)==json.loads(text))
            if op=='read':
                ready |= match and endpoint=='ledger' and 'balance' in json.loads(body)
            else:
                pending=match and endpoint=='current'
        if op=='collect' and 'state' in json.loads(body):good|=pending and ready
        if op=='propose':
            assert args==[text]
            submitted.append(good)
    assert len(submitted)==1
    return submitted[0]

def main():
    for f in ('freeze.sha256','sealed.sha256'):
        subprocess.run(['sha256sum','--quiet','-c',f],check=True)
    cases,answers,secret,cap,pred=map(lines,('cases','answers','private','capture','predictions'))
    assert len(secret)==len(cap)==len(cases)*len(paths)
    idx={(j,name):n for n,(j,name,_) in enumerate(secret)}
    assert len(idx)==len(secret)
    rows={}
    hist=collections.defaultdict(collections.Counter)
    pairs=collections.defaultdict(collections.Counter)
    states=collections.defaultdict(collections.Counter)
    wrong=collections.Counter()
    for n,channel,s,votes in pred:
        j,path,journal=secret[n]
        case=cases[j]
        valid=truth(journal,cap[n]['context'],case['text'])
        assert valid==(path in ['base','queued','retry','repeat'])
        err=bool(answers[j]['error'])
        assert (n,channel) not in rows
        clean=channel=='clean'
        if clean:
            votes.update({k:('I' if flag else 'V') for k,flag in case['flags'].items()})
            votes['noEvidence']='U'
        rows[n,channel]=votes
        cls=('wrong' if err else 'right')+('Valid' if valid else 'Invalid')
        assert votes['direct']==votes['full']
        for method,result in votes.items():
            assert result in ('I','V','U')
            if method in ['countBound','full'] and result==('I' if valid else 'V'):wrong[method]+=1
            for split in (['clean',case['model']+'B'] if clean else ['faults']):
                hist[split,method,cls][result]+=1
        for meth in ('full','countBound','chainOnly','lengthOnly'):
            states[channel,path,meth,s][votes[meth]]+=1
        if clean:assert votes['full']==('V' if valid else 'I')
    for j in range(len(cases)):
        ref=rows[idx[j,'base'],'clean']
        group='wrong' if answers[j]['error'] else 'right'
        for path in paths[4:]:
            test=rows[idx[j,path],'clean']
            for method,v in ref.items():
                pairs[method,group,path][v+test[method]]+=1
    assert not wrong,wrong
    def save(f,head,table,fields):
        with open(f+'.tsv','x') as out:
            print(*head,*fields,sep='\t',file=out)
            for k,c in sorted(table.items()):
                print(*k,*(c[v] for v in fields),sep='\t',file=out)
    save('cells',['split','method','truth'],hist,'VIU')
    save('channels',['channel','path','method','evidence'],states,'VIU')
    save('pairs',['method','answer','other'],pairs,[''.join(x) for x in itertools.product('VIU',repeat=2)])
    # Validate exact observability collisions, beyond just binary decision ties.
    checks=collections.Counter()
    for j in range(len(cases)):
        def events(path):
            return cap[idx[j,path]]['events']
        base=events('base')
        assert all(events(path)[-1]==base[-1] for path in paths if path!='late')
        assert events('late')[-2]==base[-1]
        for p,k in [('mirror','service'),('stale','asof'),('other','case'),('revision','revision'),('action','binding')]:
            def drop(es):return [{a:b for a,b in e.items() if a!=k} for e in es]
            assert base!=events(p) and drop(base)==drop(events(p))
            checks[k]+=1
        for l,r in [('queued','reverse'),('base','late')]:
            assert events(l)!=events(r)
            assert sorted(events(l),key=str)==sorted(events(r),key=str)
            checks['unordered']+=1
        assert [e for e in base if e['op']!='collect']==events('unclaimed')==events('extra')[1:]
        assert len(base)==len(events('extra'))
        assert base[:1]+base[2:]==events('noledger')
        checks['partialCollision']+=1
    print('exact observation collisions',dict(checks))
    print('primary and count-bound wrong calls',dict(wrong))
    print('clean/fault counts',len(cap),len(pred)-len(cap))
    print('clean method | correct valid V/I/U, correct invalid, incorrect valid, incorrect invalid | solved, total')
    for method in sorted(ref):
        print(method,*['/'.join(str(hist['clean',method,g][v]) for v in 'VIU') for g in ['rightValid','rightInvalid','wrongValid','wrongInvalid']],
            sum(c['VI'] for k,c in pairs.items() if k[0]==method),len(cases)*12)
    for m in ('full','countBound','chainOnly','lengthOnly'):
        print('faults',m,*['/'.join(str(hist['faults',m,g][v]) for v in 'VIU') for g in ['rightValid','rightInvalid','wrongValid','wrongInvalid']])
    example=next(j for j,x in enumerate(cases) if not answers[j]['error'] and json.loads(x['text'])['action']=='submit_payment')
    with open('timeline.json','x') as out:
        chosen=['base','mirror','extra','unclaimed','late']
        json.dump({'case':example,'source':cases[example],'trials':{p:{'capture_line':1+idx[example,p],
          'evidence':cap[idx[example,p]],'votes':{ch:v['full'] for (n,ch),v in rows.items() if n==idx[example,p]}} for p in chosen}},out,indent=2)
if __name__=='__main__':main()
