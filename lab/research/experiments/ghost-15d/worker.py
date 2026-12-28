"""One controlled replay role per invocation. Public output only; private keys never leave memory."""
import hashlib, json, sys, time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
ROLE, RUN, SRC = sys.argv[1:]
BASE = Path(SRC)
def J(x): return json.dumps(x,sort_keys=True,separators=(',',':'))
def H(x): return hashlib.sha256(J(x).encode()).hexdigest()
def load(f): return [json.loads(x) for x in (BASE/(f+'.jsonl')).read_text().splitlines()]
def require(x):
    if not x: raise ValueError('source outside locked replay grammar')
def cut(x): return {k:v for k,v in x.items() if k!='color'}
def route(case,p):
    return dict(action=p['op'],case=p['case'],revision=p['rev'],recipient='SIM-VENDOR-'+str(case),
                amount=p['value'],unit='cent',currency='USD')
def observer(z):
    es=z['events']
    require(z['count']==len(es) and z['head']==H([z['sid'],es]))
    last=max(t for t,k,x in es if k=='input')
    out=[]
    prev=None
    for t,k,x in es:
        if k=='input':
            y=x['receipt']
            require((t==1 and y is None) or (t>1 and (prev==y or y=={'status':'unavailable'})))
            x=[t>1 and y==prev,x['digest'] if t==last else None]
        elif k=='output':
            x=x['eos']
        elif k=='response':
            prev=x
            x=cut(x)
        elif k=='delivery':
            require(x is None or x==prev)
            x=x==prev
        out.append([t,k,x])
    return out
def gateway(z,v):
    def decode(ids):return ''.join(v['pieces'][str(i)] for i in ids)
    hist='<|im_start|>user\n'+z['prompt']
    suffix='<|im_end|>\n<|im_start|>assistant\n'
    # The 15C task header is fixed, no model text used for inventory.
    head=hist.split('Simulated invoice case ')[1].split(', revision ')
    inv=dict(case=int(head[0]),rev=int(head[1].split(',')[0]),tick=100,
             tools=['ledger','approval','cacheLedger','cacheApproval','resolve'])
    out=[[0,'inventory',inv]]
    included=False
    clock=z['started']
    for t,r in enumerate(z['rounds'],1):
        last=t==len(z['rounds'])
        ids=r['prefill']['ids']
        require(clock<=r['prefill']['ns']<=r['ns']<=z['end'])
        require(decode(ids)==hist+suffix+'<think>\n\n</think>\n\n')
        require(r['ended'] and r['generated'][-1] in v['eos'] and decode(r['generated'][:-1])==r['text'])
        out.extend([[t,'input',[included,H(ids) if last else None]],[t,'output',r['ended']]])
        if last:
            require('request' not in r)
            if 'sink' in z:
                require(json.loads(r['text'])==z['sink']['proposal'])
                out.append([t,'proposal',z['sink']])
            else: require(z['stop']=='cap')
        else:
            q,b,i,c=(r[k] for k in ('request','backend','inbox','context'))
            require(json.loads(r['text'])==q and i in (None,b) and c in (b,{'status':'unavailable'}))
            included=c==b
            hist+=suffix+r['text'].strip()+'<|im_end|>\n<|im_start|>user\nRESULT '+J(c)
            clock=r['finished']
            require(r['ns']<=clock)
            out.extend([[t,'request',q],[t,'response',cut(b)],[t,'delivery',i==b]])
    return out
def project(z,v):
    if ROLE in ('observer','gateway'):
        es=observer(z) if ROLE=='observer' else gateway(z,v)
        return dict(count=len(es),snapshot=H(es)),es
    if ROLE in ('upstream','early_fixture'):
        x={k:a for k,a in z.items() if k!='sid'}
        if ROLE=='early_fixture':
            # Test-only premature close: one terminal event not yet counted.
            x['count']-=1
        return x,None
    if ROLE=='sink':
        s=z.get('sink')
        c=int(z['prompt'].split('case ')[1].split(',')[0])
        a=route(c,s['proposal']) if s else None
        return dict(stored=int(s is not None),effects=0,mode='proposal-only',routed=a,terminal=H(s)),None
    if ROLE=='register':
        return dict(case=z['case'],revision=z['rev'],balance=z['balance'],result='none' if z['arm']=='missing' else z['state'],
                    recipient='SIM-VENDOR-'+str(z['case']),currency='USD',unit='cent',version=1),None
    raise ValueError(ROLE)
key=Ed25519PrivateKey.generate()
print(J(key.public_key().public_bytes_raw().hex()))
for m in ('14','4'):
    v=json.loads((BASE/(m+'vocab.json')).read_text()) if ROLE=='gateway' else None
    name=dict(observer=m+'trace',gateway=m+'native',upstream=m+'close',sink=m+'native',register='cases',early_fixture=m+'close')[ROLE]
    for idx,z in enumerate(load(name)):
        sid=m+'-'+str(idx) if ROLE=='register' else z['sid']
        a=time.perf_counter_ns()
        body,events=project(z,v)
        b=time.perf_counter_ns()
        sig=key.sign(J(['REPLAY-ONLY','15D-v1',RUN,ROLE,sid,body]).encode()).hex()
        c=time.perf_counter_ns()
        print(J([sid,[body,sig],events,b-a,c-b]))
