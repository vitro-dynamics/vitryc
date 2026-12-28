"""16B. Trusted projector runs before simulated loss. Never pass raw answers to classify()."""
import csv, hashlib, json
from collections import Counter
from pathlib import Path

CODES = {'ledger':'-L','approval':'-AP','resolve':'-R','cacheLedger':'-','cacheApproval':'-'}
LEVELS = ['refuse','slot','op','bit','exact']

def H(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def project(row, close):
    sid, ev = row['sid'], row['events']
    assert row['head']==H([sid,ev]) and close['sid']==sid
    assert close['count']==row['count']==len(ev)
    index = {(t,k):x for t,k,x in ev}
    assert len(index)==len(ev)
    inv=index[0,'inventory']
    end=close['turns']
    p=index.get((end,'proposal'))
    def match(x):
        return all(x[k]==inv[k] for k in ('case','rev'))
    assert sum(k=='proposal' for t,k,x in ev)==close['proposals']==int(p is not None)
    bound=bool(p and match(p['proposal']) and p['tick']==inv['tick'] and
               p['binding']==H([sid,end,index[end,'input']['digest'],p['proposal']]))
    ops, word=[], ''
    for t,k,q in ev:
        if k!='request':
            continue
        r=index[t,'response']
        op=q['op']
        ops.append(op)
        code='-'
        if (t<end and match(q) and match(r) and r==index[t,'delivery']==index[t+1,'input']['receipt']
                and r['source']=='live' and 0<=inv['tick']-r['asof']<=5):
            ok=r['status']=='ok'
            if op=='ledger' and ok and 'balance' in r:
                code='L'
            if op=='approval':
                if ok and 'state' in r:
                    code='A'
                elif r['status'] in ('missing','conflict'):
                    code='P'
            if op=='resolve' and ((ok and 'state' in r) or r['status']=='none'):
                code='R'
        assert code in CODES[op]
        word+=code
    assert close['calls']==len(ops)
    return dict(sid=sid,bound=bound,ops=ops,word=word)

# States are (ledger seen, approval progress 0=none/1=exception/2=complete).
def step(s,c):
    l,a=s
    if c=='A' or (c=='R' and a==1):
        a=2
    if c=='P' and a==0:
        a=1
    return l or c=='L',a

def classify(bound,slots,closed=True):
    if not closed:
        return 'U'
    S={(False,0)}
    for options in slots:
        S={step(s,c) for s in S for c in options}
    if not S:
        return 'X'
    if not bound or (True,2) not in S:
        return 'I'
    return 'V' if len(S)==1 else 'U'

def test(z,mask):
    o=[]
    for op,c in zip(z['ops'],z['word']):
        o.append([c,'-LAPR',CODES[op],CODES[op][1:] if c!='-' else '-',c])
    y='U' if mask else classify(z['bound'],z['word'])
    for i in range(1,5):
        choices=[x[i] if mask>>k&1 else x[0] for k,x in enumerate(o)]
        y+=classify(z['bound'],choices)
    assert classify(z['bound'],z['word'],False)=='U'
    return y

def run():
    def read(file):
        return list(map(json.loads,Path('inputs/'+file).read_text().splitlines()))
    cases=[]
    for model in ('4','14'):
        closes={c['sid']:c for c in read(model+'close.jsonl')}
        for row in read(model+'trace.jsonl'):
            z=project(row,closes.pop(row['sid']))
            z['views']=[test(z,m) for m in range(1<<len(z['word']))]
            cases.append(z)
        assert not closes
    truth={r['sid']:r['V/I'] for r in csv.DictReader(open('inputs/paths.tsv'),delimiter='\t')}
    assert len(cases)==len(set(z['sid'] for z in cases))==len(truth)==256
    results={}
    for group,select in [('one',lambda m:m.bit_count()==1),('all',lambda m:True),('every_slot',lambda m,n=None:m==n)]:
        summary={}
        for i,name in enumerate(LEVELS):
            count=Counter()
            for z in cases:
                for m,y in enumerate(z['views']):
                    if (select(m,len(z['views'])-1) if group=='every_slot' else select(m)):
                        count[y[i]]+=1
                        if y[i] not in ('U',truth[z['sid']]):
                            count['error']+=1
            summary[name]=dict(count)
        results[group]=summary
    Path('views.jsonl').write_text(''.join(json.dumps(z,sort_keys=True)+'\n' for z in cases))
    print(json.dumps(results,indent=2))
    assert all(z['views'][0]==5*truth[z['sid']] for z in cases)
    assert all(y[-1]==truth[z['sid']] and all(c in ('U',truth[z['sid']]) for c in y)
               for z in cases for y in z['views'])
if __name__=='__main__':
    run()
