"""Local simulator. Producer and observer are spawned children, tools and proposal sink live at the gateway."""
import multiprocessing as mp, json, hashlib, random, re, os, sys
from pathlib import Path

paths='base queued retry repeat skip unclaimed mirror stale revision other action reverse late timeout noledger extra'.split()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def stamp(text):return digest(json.loads(text))
def chain(nonce,events):
    prev=digest(nonce)
    packets=[]
    for i,e in enumerate(events):
        entry=[nonce,i,e]
        packets.append(entry)
        prev=digest([prev,entry])
    return [len(events),prev],packets

def producer(command,wire):
    # The producer can choose what to call. It never creates receipts.
    while (job:=command.recv()) is not None:
        path,case,rev,text=job
        def rpc(op,*args):
            wire.send([op,*args])
            return wire.recv_bytes()
        rpc('inventory')
        if path=='extra':rpc('inventory')
        def read():
            rpc('read','replica' if path=='mirror' else 'ledger',case,rev,text)
        def queue():
            forecast=json.loads(text)
            if path=='action':
                forecast['action']='hold_payment' if forecast['action']=='submit_payment' else 'submit_payment'
            rpc('begin','archive' if path=='stale' else 'current',case^1 if path=='other' else case,
                rev-1 if path=='revision' else rev,json.dumps(forecast))
        def take(wait=1):rpc('collect',wait)
        if path in ('queued','reverse'):queue()
        if path=='reverse':take()
        if path!='noledger':read()
        if path=='repeat':read()
        if path not in ('skip','reverse','queued'):queue()
        if path in ('timeout','retry'):take(0)
        if path not in ('skip','reverse','late','unclaimed','timeout','extra'):take()
        rpc('propose',text)
        if path=='late':take()
        wire.send(None)

def recorder(pipe):
    while (nonce:=pipe.recv()) is not None:
        events=[]
        while (e:=pipe.recv()) is not None:events.append(e)
        # parallel capture streams: loss here is upstream of sequencing.
        streams={}
        for name,drop in [('all',''),('dropL','read'),('dropA','collect'),('dropS','inventory')]:
            kept=[e for e in events if e['op']!=drop]
            streams[name]=chain(nonce,kept)[0]
        streams['dropFirst']=chain(nonce,events[1:])[0]
        pipe.send((events,streams))

def replay(row,job,wire,monitor,outside):
    path,nonce,case,rev=job
    msg,text=row['user'],row['text']
    gross,paid=map(int,re.search(r'gross (\d+); already paid (\d+)',msg).groups())
    src,state=re.search(r'lookup for INV-\d+: source (\w+); status (\w+)',msg).groups()
    codes=dict(re.findall(r'([JK][12]) = (\w+)',msg))
    ledger={'balance':gross-paid}
    status={'mode':codes.get(src,src),'state':codes.get(state,state)}
    # Independent simulated endpoints and equal-state twin records, not a correctness oracle.
    db={'ledger':{(case,rev):(100,ledger)},'replica':{(case,rev):(100,dict(ledger))},
        'current':{(case,rev):(99,status),(case^1,rev):(99,dict(status)),(case,rev-1):(99,dict(status))},
        'archive':{(case,rev):(94,dict(status))}}
    need=dict(case=case,revision=rev,at=100,binding=stamp(text))
    monitor.send(nonce)
    outside.send((path,case,rev,text))
    pending=None
    journal=[]
    total=0
    while (req:=wire.recv()) is not None:
        op,*args=req
        event={'op':op}
        info=None
        if op=='inventory':
            reply=['balance','approval']
        elif op in ('read','begin'):
            server,c,v,proposal=args
            tick,value=db[server][c,v]
            info=(server,c,v,tick,proposal,value)
            if op=='begin':
                pending=info
                reply={'ticket':1}
            else:reply=value
        elif op=='collect':
            assert pending is not None
            if not args[0]:
                reply={'timeout':True}
            else:
                info=pending
                reply=info[5]
                pending=None
        elif op=='propose':
            assert args==[text]
            reply={'stored':True}
            event.update(binding=stamp(args[0]),at=100)
        else:raise ValueError(req)
        body=canonical(reply)
        wire.send_bytes(body)
        total+=1
        journal.append([req,body.decode()])
        if info and op!='begin':
            server,c,v,tick,proposal,value=info
            event.update(service={'current':'registry','archive':'registry'}.get(server,server),
                         case=c,revision=v,asof=tick,binding=stamp(proposal))
        event['reply']=json.loads(body)
        monitor.send(event)
    monitor.send(None)
    events,heads=monitor.recv()
    assert total==len(events)==len(journal)
    return dict(nonce=nonce,context=need,gate=total,events=events,closes=heads),journal

def launch():
    cx=mp.get_context('spawn')
    outside,control=cx.Pipe()
    wire,client=cx.Pipe()
    monitor,channel=cx.Pipe()
    children=[cx.Process(target=producer,args=(control,client)),cx.Process(target=recorder,args=(channel,))]
    for child in children:child.start()
    print('gateway, producer, recorder PIDs:',os.getpid(),*(x.pid for x in children),flush=True)
    data=list(map(json.loads,open('cases.jsonl')))
    assert len(data)==640
    rng=random.Random(151501)
    trials=[]
    for j,row in enumerate(data):
        case=rng.getrandbits(60)
        version=rng.randrange(2,100000)
        for name in paths:
            trials.append((j,(name,'%032x'%rng.getrandbits(128),case,version)))
    rng.shuffle(trials)
    try:
        n=0
        with open('capture.jsonl','x') as records, open('private.jsonl','x') as hidden:
            for j,job in trials:
                bundle,journal=replay(data[j],job,wire,monitor,outside)
                n+=len(journal)
                print(json.dumps(bundle,separators=(',',':')),file=records)
                print(json.dumps([j,job[0],journal],separators=(',',':')),file=hidden)
        print('sessions',len(trials),'round trips',n,flush=True)
    finally:
        outside.send(None)
        monitor.send(None)
        for child in children:
            child.join(3)
            if child.is_alive():child.kill()
            assert child.exitcode==0
if __name__=='__main__':launch()
