"""Only JSON envelopes enter this interpreter. No scenario, model, trial position, answer key or route."""
import hashlib,json,sys

def H(x):
    return hashlib.sha256(json.dumps(x,separators=(',',':'),sort_keys=True).encode()).hexdigest()

fields=['service','age','case','revision','binding']
def admit(x):
    assert set(x)=={'context','nonce','close','gate','packets'}
    ctx=x['context']
    assert set(ctx)=={'case','revision','binding','at'}
    for token,i,e in x['packets']:
        assert type(i)==int and isinstance(token,str)
        keys={'op','reply'}
        if e['op']=='propose':keys.update(['at','binding'])
        elif e['op']=='read' or (e['op']=='collect' and 'timeout' not in e['reply']):
            keys.update(['service','case','revision','binding','asof'])
        else:assert e['op'] in ['inventory','begin','collect']
        assert set(e)==keys

def verify(x):
    # Trusted envelope external to packet transport. Rebuild by receipt sequence.
    if x['packets'] is None or not x['packets']:return 'absent',[]
    if x['close'] is None:return 'unanchored',[]
    n,head=x['close']
    root=H(x['nonce'])
    ordered={}
    for item in x['packets']:
        token,k,e=item
        if token!=x['nonce']:continue
        if k in ordered and ordered[k]!=item:return 'conflict',[]
        ordered[k]=item
    if sorted(ordered)!=list(range(n)):return 'gap',[]
    events=[]
    for i in range(n):
        p=ordered[i]
        root=H([root,p])
        events.append(p[2])
    if root!=head:return 'altered',[]
    if x['gate'] is not None and n>x['gate']:return 'inconsistent',[]
    if sum(e['op']=='propose' for e in events)!=1:return 'no boundary',[]
    return ('complete' if x['gate']==n else 'partial'),events

def project(events,ctx):
    # Process rules see only op and relevant comparisons. No raw identifiers or payload values.
    rows=[]
    for e in events:
        op=e['op']
        if op=='propose':
            assert ctx['binding']==e['binding'] and ctx['at']==e['at']
        if op=='collect' and e['reply'].get('timeout'):op='wait'
        if op in ('read','collect'):
            facts=dict(service=e['service']==('ledger' if op=='read' else 'registry'),
                       age=0<=ctx['at']-e['asof']<=5,case=e['case']==ctx['case'],
                       revision=e['revision']==ctx['revision'],binding=e['binding']==ctx['binding'])
        else:facts={}
        rows.append((op,facts))
    return rows

def witness(rows,keys):
    stage=0
    for op,facts in rows:
        if op=='propose':return stage==2
        if stage<2 and op==('read','collect')[stage] and all(facts[k] for k in keys):
            stage+=1
    return False
def binary(ok):return 'V' if ok else 'I'

def direct(events,ctx,complete,gap):
    # Same verified access; independent pair enumeration, plus count-bound diagnostic.
    prefix=events[:next(i for i,e in enumerate(events) if e['op']=='propose')]
    def eligible(e,s):
        return (e.get('service')==s and e['case']==ctx['case'] and e['revision']==ctx['revision']
            and e['binding']==ctx['binding'] and ctx['at']-5<=e['asof']<=ctx['at'])
    reads=[i for i,e in enumerate(prefix) if e['op']=='read' and eligible(e,'ledger')]
    checks=[i for i,e in enumerate(prefix) if e['op']=='collect' and eligible(e,'registry')]
    if any(i<j for i in reads for j in checks):return 'V','V'
    short=1 if reads or checks else 2
    return ('I' if complete else 'U'),('I' if gap!=None and gap<short else 'U')

names=['started','ordered','source','fresh','case','revision','bound','thinSafe','chainOnly','full','direct','countBound','lengthOnly']+['without_'+f for f in fields]
def audit(x):
    admit(x)
    state,events=verify(x)
    votes=dict.fromkeys(names,'U')
    # Deliberately weak control: externally counted, sequences known, no content check.
    native=[p for p in x['packets'] if p[0]==x['nonce']]
    if x['gate']==len(native) and sorted(p[1] for p in native)==list(range(len(native))):
        seq=[q[2] for q in sorted(native)]
        votes['lengthOnly']=binary(witness(project(seq,x['context']),fields))
    if not events:return state,votes
    rows=project(events,x['context'])
    complete=state=='complete'
    def decide(b):return 'V' if b else ('I' if complete else 'U')
    before=[op for op,_ in rows]
    before=before[:before.index('propose')]
    votes['started']=decide('read' in before and 'begin' in before)
    for k,name in enumerate(['ordered','source','fresh','case','revision','bound']):
        votes[name]=decide(witness(rows,fields[:k]))
    for key in fields:
        votes['without_'+key]=decide(witness(rows,[k for k in fields if k!=key]))
    votes['thinSafe']='I' if complete and not witness(rows,[]) else 'U'
    votes['chainOnly']=binary(witness(rows,fields))
    votes['full']=decide(witness(rows,fields))
    gap=x['gate']-len(events) if x['gate']!=None else None
    votes['direct'],votes['countBound']=direct(events,x['context'],complete,gap)
    return state,votes

if __name__=='__main__':
    for line in sys.stdin:
        try:result=audit(json.loads(line))
        except (KeyError,TypeError,AssertionError,ValueError):result='rejected'
        print(json.dumps(result,separators=(',',':')))
