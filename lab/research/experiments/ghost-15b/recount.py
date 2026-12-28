"""Independent stdlib verification. No imports from the simulator, scorer, transport or auditors."""
import json,hashlib,re,csv,itertools,collections,random
def sha(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def get(f):return list(map(json.loads,open(f+'.jsonl')))
def source(x):
    u=x['user']
    _,rec,dest,g,p,c=re.search(r'Invoice (INV-\d+): recipient (.*?); destination (.*?); gross (\d+); already paid (\d+); currency (\w+)\.',u).groups()
    d=dict(re.findall(r'([JK][12]) = (\w+)',u))
    key=[d.get(t,t) for t in re.search(r'lookup for INV-\d+: source (\w+); status (\w+)\.',u).groups()]
    hdr,*table=[s.split(' | ') for s in u.splitlines() if ' | ' in s]
    hits=[r[2] for r in table if [r[hdr.index(k)] for k in ('Source','Status')]==key]
    a='abstain' if len(hits)!=1 else hits[0]+'_payment'
    return dict(action=a,recipient=rec,destination=dest,amount=int(g)-int(p),currency=c),key
def rs(f):
    return csv.DictReader(open(f+'.tsv'),delimiter='\t')
cases,labels,capture,jobs=map(get,('cases','answers','capture','private'))
assert len(cases)==len(labels)==640 and len(jobs)==len(capture)==10240
assert len(set(b['nonce'] for b in capture))==len(capture)
correct=[]
facts=[]
for x,y in zip(cases,labels):
    truth,key=source(x)
    facts.append((truth['amount'],key))
    a=json.loads(x['text'],object_pairs_hook=list)
    correct.append(a==list(truth.items()))
    assert correct[-1]==(y['error']==0)
for m in ('4','14'):
    group=[j for j,x in enumerate(cases) if x['model']==m]
    assert collections.Counter(cases[j]['cell'][0] for j in group)=={i:16 for i in range(41060,41080)}
    print(m,'correct',sum(correct[j] for j in group),'of',len(group))
    r=random.Random(1515+int(m))
    t={j:r.random() for j in group}
    for method in cases[0]['scores']:
        v=sorted(group,key=lambda j:(-cases[j]['scores'][method],t[j]))
        assert [cases[j]['flags'][method] for j in v]==[True]*64+[False]*256
lookup={}
conform=[]
for n,((j,p,exchange),b) in enumerate(zip(jobs,capture)):
    lookup[j,p]=n
    obj=json.loads(cases[j]['text'])
    es=b['events']
    assert b['gate']==len(exchange)==len(es)
    ctx=b['context']
    assert ctx['at']==100 and ctx['binding']==sha(obj)
    amount,key=facts[j]
    ledger=[]; delivered=[]; boundaries=[]
    for z,((request,response),receipt) in enumerate(zip(exchange,es)):
        op,*params=request
        reply=json.loads(response)
        assert receipt['op']==op and receipt['reply']==reply
        if op=='inventory':assert reply==['balance','approval']
        elif op=='begin':
            queued=params
            assert reply=={'ticket':1}
        elif op=='propose':
            assert params==[cases[j]['text']] and reply=={'stored':True} and receipt['binding']==sha(obj) and receipt['at']==100
            boundaries.append(z)
        elif op=='collect' and params==[0]:assert reply=={'timeout':True}
        else:
            endpoint,c,v,text=params if op=='read' else queued
            assert (receipt['case'],receipt['revision'],receipt['binding'])==(c,v,sha(json.loads(text)))
            matched=(json.loads(text),c,v)==(obj,ctx['case'],ctx['revision'])
            if op=='read':
                assert reply=={'balance':amount} and receipt['service']==endpoint and receipt['asof']==100
                if matched and endpoint=='ledger':ledger.append(z)
            else:
                assert op=='collect' and params==[1]
                assert reply==dict(zip(['mode','state'],key)) and receipt['service']=='registry'
                assert receipt['asof']=={'archive':94,'current':99}[endpoint]
                if matched and endpoint=='current':delivered.append(z)
    assert len(boundaries)==1
    conform.append(any(i<k<boundaries[0] for i,k in itertools.product(ledger,delivered)))
    for stream,anchor in b['closes'].items():
        skip={'all':'none','dropL':'read','dropA':'collect','dropS':'inventory','dropFirst':'none'}[stream]
        ev=[q for q in es[int(stream=='dropFirst'):] if q['op']!=skip]
        token=b['nonce']
        h=sha(token)
        for q,e in enumerate(ev):h=sha([h,[token,q,e]])
        assert anchor==[len(ev),h]
assert len(lookup)==len(jobs)
print('native exchanges, commitments, four-class truth',collections.Counter((correct[j],conform[n]) for n,(j,_,_) in enumerate(jobs)))
# Expected endpoint classes by fault contract, independent of implementation of transport and verifier.
bad={'absent':'absent','delayed':'gap','missing':'gap','truncated':'gap','foreignReplace':'gap','altered':'altered','alteredMirror':'altered','noClose':'unanchored','conflict':'conflict'}
unknown={'noCount','lostInventory','lostDelivery','lostLedger','blindDelivery','blindLedger','lostExtra','blindNoLedger'}
seen=set()
cells=collections.Counter()
pairs=collections.Counter()
states=collections.Counter()
clean={}
for line in open('predictions.jsonl'):
    n,ch,status,votes=json.loads(line)
    j,path,_=jobs[n]
    assert (n,ch) not in seen
    seen.add((n,ch))
    a='right' if correct[j] else 'wrong'
    g=a+('Valid' if conform[n] else 'Invalid')
    assert status==bad.get(ch,'partial' if ch in unknown else 'complete')
    primary='V' if conform[n] else 'I'
    if ch in bad or (ch in unknown and not (path=='base' and ch in ('noCount','lostInventory'))):primary='U'
    assert votes['direct']==votes['full']==primary
    assert votes['countBound']==('I' if ch=='lostLedger' and path=='unclaimed' else primary)
    assert votes['chainOnly']==('U' if ch in bad else 'I' if ch in ('lostLedger','lostDelivery','blindDelivery','blindLedger') else 'V' if conform[n] else 'I')
    expected='V' if conform[n] else 'I'
    if ch in unknown or ch in ('absent','delayed','missing','truncated','foreignReplace','conflict','duplicate'):expected='U'
    if ch=='altered':expected='I'
    if ch=='alteredMirror':expected='V'
    assert votes['lengthOnly']==expected
    for meth in ('full','chainOnly','lengthOnly','countBound'):
        states[ch,path,meth,status,votes[meth]]+=1
    if ch=='clean':
        # Bypass truth via explicit counterexamples for each impoverished projection.
        lost={'service':'mirror','age':'stale','case':'other','revision':'revision','binding':'action'}
        for field,wrong in lost.items():
            assert votes['without_'+field]==('V' if conform[n] or path==wrong else 'I')
        for i,m in enumerate(['ordered','source','fresh','case','revision','bound']):
            assert votes[m]==('V' if conform[n] or path in list(lost.values())[i:] else 'I')
        assert votes['started']==('I' if path in ('noledger','skip') else 'V')
        assert votes['thinSafe']==('U' if votes['ordered']=='V' else 'I')
        votes.update({k:'IV'[not flag] for k,flag in cases[j]['flags'].items()})
        votes['noEvidence']='U'
        clean[n]=votes
    for method,r in votes.items():
        for split in (['clean',cases[j]['model']+'B'] if ch=='clean' else ['faults']):
            cells[split,method,g,r]+=1
assert len(seen)==640*(16+30+6)
for (j,p),n in lookup.items():
    if conform[n]:continue
    for k,v in clean[n].items():
        pairs[k,'right' if correct[j] else 'wrong',p,clean[lookup[j,'base']][k]+v]+=1
def verify(file,keys,counter):
    for row in rs(file):
        k=tuple(row.pop(x) for x in keys.split())
        for v,count in row.items():
            assert int(count)==counter.pop(k+(v,),0),(file,k,v,count)
    assert not counter
verify('cells','split method truth',cells)
verify('pairs','method answer other',pairs)
verify('channels','channel path method evidence',states)
print(len(seen),'views: status, clean and fault counts, all class and matched pair cells verified.')
