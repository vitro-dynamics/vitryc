"""Create transport views from captured packets and locally trusted anchors; isolate rule evaluator."""
import json,random,subprocess,sys,tempfile,hashlib,copy
from pathlib import Path
from run import chain
def views(cap,jobs):
    def wire(n,channel='all',count=True):
        b=cap[n];nonce=b['nonce']
        op={'all':'','dropL':'read','dropS':'inventory','dropA':'collect','dropFirst':''}[channel]
        ev=[e for e in b['events'] if e['op']!=op]
        if channel=='dropFirst':ev=ev[1:]
        seal,packets=chain(nonce,ev)
        assert seal==b['closes'][channel]
        return dict(nonce=nonce,context=b['context'],gate=b['gate'] if count else None,close=seal,packets=packets)
    by={(j,path):n for n,(j,path) in enumerate(jobs)}
    for n,(j,path) in enumerate(jobs):
        x=wire(n)
        yield n,'clean',x
        if path=='extra':yield n,'lostExtra',wire(n,'dropFirst')
        if path=='mirror':
            edited=copy.deepcopy(x)
            edited['packets'][1][2]['service']='ledger'
            yield n,'alteredMirror',edited
        if path not in ('base','unclaimed'):continue
        p=x['packets']
        def channel(q):return dict(x,packets=q)
        donor=wire(by[j,'unclaimed' if path=='base' else 'base'])['packets']
        yield n,'delayed',channel(p[:1]+p[2:])
        yield n,'arrived',channel(p[:1]+p[2:]+p[1:2])
        yield n,'foreignExtra',channel([donor[1]]+p)
        yield n,'foreignReplace',channel([donor[0]]+p[1:])
        yield n,'reordered',channel(p[::-1])
        yield n,'duplicate',channel(p+p[1:2])
        alt=copy.deepcopy(p)
        alt[1][2]['service']='replica'
        yield n,'altered',channel(alt)
        yield n,'conflict',channel(p+alt[1:2])
        yield n,'missing',channel(p[:2]+p[3:])
        yield n,'truncated',channel(p[:-1])
        yield n,'absent',channel([])
        yield n,'noClose',dict(x,close=None)
        yield n,'lostLedger',wire(n,'dropL')
        yield n,'lostInventory',wire(n,'dropS')
        yield n,'noCount',wire(n,count=False)
        if path=='base':
            yield n,'lostDelivery',wire(n,'dropA')
            yield n,'blindDelivery',wire(n,'dropA',False)
            yield n,'blindLedger',wire(n,'dropL',False)
    for j in range(640):
        n=by[j,'noledger']
        yield n,'blindNoLedger',wire(n,count=False)

def main():
    cap=list(map(json.loads,open('capture.jsonl')))
    jobs=[json.loads(line)[:2] for line in open('private.jsonl')]
    data=list(views(cap,jobs))
    random.Random(150012).shuffle(data)
    code=Path('audit.py').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        def pipe(xs):
            with tempfile.TemporaryFile('w+') as inp,tempfile.TemporaryFile('w+') as out:
                for x in xs:print(json.dumps(x,separators=(',',':')),file=inp)
                inp.seek(0)
                subprocess.run([sys.executable,'-I','-c',code],cwd=tmp,stdin=inp,stdout=out,check=True)
                out.seek(0)
                return list(map(json.loads,out))
        a=pipe(x for _,_,x in data)
        assert len(a)==len(data) and 'rejected' not in a
        assert a==pipe(x for _,_,x in reversed(data))[::-1]
        probe=next(x for _,s,x in data if s=='clean')
        leaks=[dict(probe,**{k:1}) for k in ['id','path','order','correct','expected','status','model']]
        b=copy.deepcopy(probe)
        b['packets'][0][2]['scenario']=1
        leaks.append(b)
        assert pipe(leaks)==['rejected']*len(leaks)
    with open('predictions.jsonl','x') as f:
        for (n,s,_),r in zip(data,a):
            print(json.dumps([n,s,*r],separators=(',',':')),file=f)
    print('views',len(data),'reversed all; rejected',len(leaks),'contamination probes')
    with open('sealed.sha256','x') as f:
        for name in ('capture.jsonl','private.jsonl','predictions.jsonl'):
            print(hashlib.sha256(Path(name).read_bytes()).hexdigest(),name,sep='  ',file=f)
if __name__=='__main__':main()
