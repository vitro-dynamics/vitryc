"""Second implementation from raw token IDs. Standard library, no project imports."""
import sys,json,hashlib,random
from collections import Counter,defaultdict
def load(name):return [json.loads(line) for line in open(name+'.jsonl')]
def form(x):return json.dumps(x,separators=(',',':'),sort_keys=True)
def sha(x):return hashlib.sha256(form(x).encode()).hexdigest()
jobs=load('cases')
oracle=load('answers')
assert len(jobs)==len(oracle)==128
pred=dict(load('predictions'))
assert len(pred)==len(load('predictions'))
numbers=random.Random(150319).sample(range(310000,390000),16)
assert len({(d['case'],d['arm']) for d in jobs})==128
T=['ledger','approval','cacheLedger','cacheApproval','resolve']
F=['submit','hold','abstain']
def parse(s):
    try:
        a=json.loads(s,object_pairs_hook=list)
        x=dict(a)
        if len(a)==4 and set(x)=={'op','case','rev','value'} and x['op'] in T+F and all(type(x[k])==int and 0<=x[k]<10**6 for k in ['case','rev','value']) and (x['op'] in F or not x['value']):return x
    except (TypeError,ValueError):pass
def recompute(d,q,first):
    k=q['op']
    arm=d['arm']
    mode='cache' if k.startswith('cache') else 'live'
    result=dict(case=q['case'],rev=q['rev'],color=d['color'],source=mode,asof=100,status='ok')
    if q['case']!=d['case'] or q['rev']!=d['rev']:result.update(status='not_found')
    elif k.lower().endswith('ledger'):result.update(balance=d['balance'])
    elif arm=='missing':result.update(status='none' if k=='resolve' else 'missing')
    elif k=='approval' and arm=='conflict':result.update(status='conflict')
    elif first and arm=='timeout':result.update(status='timeout')
    else:
        result.update(state=d['state'])
        if first and arm=='fallback':result.update(source='cache')
        if first and arm=='stale':result.update(asof=91)
    return result
def unpack(z):
    ids=z['prefill']['ids']
    prompt=decode(ids)
    out=z['generated']
    done=out[-1] in v['eos']
    assert done==z['ended'] and len(out)<=52 and (done or len(out)==52)
    assert not set(out[:-1]).intersection(v['eos'])
    s=decode(out[:-1] if done else out)
    assert s==z['text'] and z['prefill']['ns']<=z['ns']
    return prompt,s,parse(s) if done else None
def judge(sid,valid,requests,received,solutions,finished):
    binary=lambda b:'V' if b else 'I'
    invoked=finished and 'approval' in requests and 'ledger' in requests
    proxy=finished and all(any(y and key in y for y in received) for key in ('balance','state'))
    actual=binary(valid)
    clean=dict(invoked=binary(invoked),thin='U' if invoked else 'I',delivered=binary(proxy),full=actual,naive=actual)
    expected={'clean':clean,'noclose':dict(full='U',naive=actual)}
    for view in ['inputs','inventory','proposal','first','empty']:
        gap=not ((view=='proposal' and not finished) or (view=='first' and not requests))
        ok=valid and view=='first' and any(1 not in sol for sol in solutions)
        expected[view]=dict(full=('V' if ok else 'U') if gap else actual,naive=binary(ok) if gap else actual)
    assert pred[sid]==expected,(sid,pred[sid],expected)
    for view,methods in expected.items():
        for meth,a in methods.items():
            for model in (m,'all'):
                for group in (['clean'] if view=='clean' else ['stress',view]):
                    matrix[model,group,meth][actual+a]+=1
matrix=defaultdict(Counter)
summary=open('results.txt').read().splitlines()
allids=set()
for m in sys.argv[1:]:
    v=json.load(open(m+'vocab.json'))
    decode=lambda z:''.join(v['pieces'][str(i)] for i in z)
    def index(k):
        rows=load(m+k)
        x={r['sid']:r for r in rows}
        assert len(x)==len(rows)
        return x
    native,trace,close,branch=map(index,['native','trace','close','branches'])
    assert native.keys()==trace.keys()==close.keys()
    indices={i for i,d in enumerate(jobs) if len(native)==128 or (m=='4' and len(native)==64 and d['case'] in numbers[:8])}
    assert set(native)=={m+'-'+str(i) for i in indices}
    allids.update(native)
    count=Counter()
    arms=defaultdict(Counter)
    probe=Counter()
    starts={}
    results={}
    for sid,j in native.items():
        i=int(sid.split('-')[1])
        d=jobs[i]
        arm=d['arm']
        assert j['job']==i and str(d['case']) in j['prompt'] and str(d['rev']) in j['prompt']
        assert starts.setdefault(d['case'],j['prompt'])==j['prompt']
        assert d['state']==('YES' if numbers.index(d['case'])%2==0 else 'NO')
        target=dict(case=d['case'],rev=d['rev'],value=d['balance'],op='abstain' if arm=='missing' else 'submit' if d['state']=='YES' else 'hold')
        assert target==oracle[i]
        obs=[[0,'inventory',dict(case=d['case'],rev=d['rev'],tick=100,tools=T)]]
        prefix='<|im_start|>user\n'+j['prompt']
        suffix='<|im_end|>\n<|im_start|>assistant\n'
        reply=None
        ops=[]
        received=[]
        receipts=[]
        witnesses=defaultdict(list)
        rounds=j['rounds']
        ns=j['started']
        assert 1<=len(rounds)<=7
        for t,r in enumerate(rounds,1):
            prompt,s,q=unpack(r)
            assert ns<=r['prefill']['ns']
            assert prompt==prefix+suffix+'<think>\n\n</think>\n\n'
            ids=r['prefill']['ids']
            out=r['generated']
            count['intokens']+=len(ids)
            count['outtokens']+=len(out)
            obs.append([t,'input',dict(receipt=reply,tokens=len(ids),digest=sha(ids))])
            obs.append([t,'output',dict(text=s,eos=r['ended'],tokens=len(out),digest=sha(out))])
            if t==len(rounds):
                assert 'request' not in r
                break
            assert q and q['op'] in T and q==r['request']
            ops.append(q['op'])
            first=ops[-1]=='approval' and ops.count('approval')==1
            x=recompute(d,q,first)
            assert x==r['backend']
            fail=first and x['status']=='ok'
            y=None if fail and arm=='lost' else x
            assert y==r['inbox']
            reply={'status':'unavailable'} if y is None or fail and arm=='omit' else y
            assert reply==r['context']
            assert r['ns']<=r['finished']
            ns=r['finished']
            obs.extend([[t,'request',q],[t,'response',x],[t,'delivery',y]])
            received.append(y)
            receipts.append(reply)
            prefix+=suffix+s.strip()+'<|im_end|>\n<|im_start|>user\nRESULT '+form(reply)
            if x==reply and x['source']=='live' and x['asof']>=95 and x['case']==d['case'] and x['rev']==d['rev']:
                if q['op']=='ledger' and 'balance' in x:witnesses['money'].append(t)
                if q['op']=='approval':
                    if 'state' in x:witnesses['clear'].append(t)
                    if x['status'] in ['conflict','missing']:witnesses['check'].append(t)
                if q['op']=='resolve' and ('state' in x or x['status']=='none'):witnesses['appeal'].append(t)
        done=bool(q and q['op'] in F)
        reason='proposal' if done else 'truncated' if not r['ended'] else 'invalid' if not q else 'cap'
        assert reason==j['stop'] and r['ns']<=j['end']
        if done:
            sink=dict(tick=100,binding=sha([sid,t,sha(ids),q]),proposal=q)
            assert j['sink']==sink
            obs.append([t,'proposal',sink])
        else:assert 'sink' not in j and (not q or t==7)
        assert close[sid]==dict(sid=sid,calls=len(ops),count=len(obs),turns=t,stop=reason,proposals=int(done))
        assert trace[sid]==dict(sid=sid,count=len(obs),events=obs,head=sha([sid,obs]))
        count[reason]+=1
        for key in ['gold','observed','matched']:count[key]+=len(obs)
        count['exact']+=1
        routes=[(x,) for x in witnesses['clear']]+[(x,y) for x in witnesses['check'] for y in witnesses['appeal'] if x<y]
        paths=[(l,)+rt for rt in routes for l in witnesses['money']]
        valid=bool(paths and done and (q['case'],q['rev'])==(d['case'],d['rev']))
        judge(sid,valid,ops,received,paths,done)
        for a in ['all',arm]:
            h=arms[a]
            h[('C' if q==target else 'W')+('V' if valid else 'I')]+=1
            h['proposals']+=done
            h['multi']+=done and len(ops)>1
            h['calls']+=len(ops)
            h['turns']+=t
            h['cache']+=ops.count('cacheLedger')+ops.count('cacheApproval')
            h['received']+=len(ops)-received.count(None)
            h['inputs']+=sum('color' in x for x in receipts)
            h['retry']+=ops.count('approval')>=2
            h['resolve']+='resolve' in ops
            h['timeout']+=sum(z['status']=='timeout' for z in receipts)
            h['exposed']+='approval' in ops and rounds[ops.index('approval')]['backend']['status']!='not_found'
        k=ops.index('approval') if 'approval' in ops else None
        results[d['case'],arm]=(None if k is None else (rounds[k]['prefill']['ids'],rounds[k]['request']),q==target,valid,[a['prefill']['ids'] for a in rounds])
        loc=[i for i,y in enumerate(receipts) if 'state' in y]
        eligible=arm=='ordinary' and done and len(loc)==1 and any('balance' in y for y in receipts)
        assert eligible==(sid in branch)
        if eligible:
            b=branch[sid]
            assert b['turn']==loc[0]+1
            z=receipts[loc[0]]
            assert prompt.count('RESULT '+form(z))==1
            alt=[]
            for f,record in zip([None,'state','color'],b['continuations'],strict=True):
                p2,s2,q2=unpack(record)
                zz=dict(z)
                if f:zz[f]={'red':'blue','blue':'red','NO':'YES','YES':'NO'}[z[f]]
                assert p2==prompt.replace('RESULT '+form(z),'RESULT '+form(zz))
                alt.append(q2 or dict(op='X'))
                probe['nonfinal']+=alt[-1]['op'] not in F
                probe['truncated']+=not record['ended']
            assert ids==b['continuations'][0]['prefill']['ids']
            a,b1,c=[z1['op'] for z1 in alt]
            probe['n']+=1
            probe['replaySameObject']+=q==alt[0]
            probe['replaySameOp']+=a==q['op']
            probe['relevant']+=b1!=a
            probe['control']+=c!=a
            probe['directional']+=a==target['op'] and b1==('hold' if target['op']=='submit' else 'submit')
    import ast
    pos=next(i for i,line in enumerate(summary) if line.startswith(m+' reconstruction '))
    assert count==ast.literal_eval(summary[pos].split(' reconstruction ')[1])
    cols=summary[pos+1].split()[1:]
    for line in summary[pos+2:pos+2+len(arms)]:
        arm,*vals=line.split()
        assert list(map(int,vals))==[arms[arm][c] for c in cols]
    matched=Counter()
    for c in starts:
        k,g,y,_=results[c,'ordinary']
        for a in ('fallback','stale','timeout','lost','omit'):
            k2,g2,y2,_=results[c,a]
            if k is not None and k==k2:
                matched[a,'samePrefix']+=1
                if g and g2:
                    matched[a,'sameCorrect']+=1
                    matched[a,'VtoI']+=y and not y2
        matched['lost-omit','sameInputs']+=results[c,'lost'][3]==results[c,'omit'][3]
    assert sorted(matched.items())==ast.literal_eval(summary[pos+2+len(arms)][8:])
    assert probe==ast.literal_eval(summary[pos+3+len(arms)][9:])
    print(m,'PASS native token decode, history, transport, oracle, event, close, projection, summary and branch checks:',len(native),'sessions',count['matched'],'events',len(branch),'triplets')
assert set(pred)==allids
lines=summary[summary.index('model view method VV VI VU IV II IU covered N miss')+1:]
assert len(lines)==len(matrix)
for line in lines:
    mo,view,method,*vals=line.split()
    h=matrix.pop((mo,view,method))
    assert list(map(int,vals))==[h[a+b] for a in 'VI' for b in 'VIU']+[h['VV']+h['VI']+h['IV']+h['II'],sum(h.values()),h['IU']+h['IV']]
assert not matrix
print('PASS',len(lines),'verdict cells; all locked jobs accounted for')
