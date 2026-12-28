"""Blind process judgements. Only recorder events and counts, never the answer or simulator."""
import sys,json,hashlib
def H(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def votes(sid,events,close):
    index={(t,k):x for t,k,x in events}
    get=lambda t,k:index.get((t,k))
    inv=get(0,'inventory')
    end=next((t for t,k,x in events if k=='proposal'),None)
    calls=[(t,x) for t,k,x in events if k=='request' and end and t<end]
    invoked={'ledger','approval'}<={x['op'] for t,x in calls}
    delivs=[x for t,k,x in events if k=='delivery' and x and end and t<end and x['status']=='ok']
    got=all(any(field in x for x in delivs) for field in ('balance','state'))
    def identity(x):return all(x[a]==inv[a] for a in ('case','rev'))
    def witness():
        if not inv or not end:return False
        s=get(end,'proposal')
        last=get(end,'input')
        if not last or not identity(s['proposal']) or s['tick']!=inv['tick']:return False
        if H([sid,end,last['digest'],s['proposal']])!=s['binding']:return False
        ledger=approval=problem=False
        for t,q in calls:
            r=get(t,'response')
            inp=get(t+1,'input')
            if not r or not inp or not identity(q) or not identity(r):continue
            if r!=get(t,'delivery') or r!=inp['receipt']:continue
            if r['source']!='live' or not 0<=s['tick']-r['asof']<=5:continue
            op=q['op']
            ok=r['status']=='ok'
            if op=='ledger' and ok and 'balance' in r:ledger=True
            if op=='approval':
                if ok and 'state' in r:approval=True
                if r['status'] in ('missing','conflict'):problem=True
            if op=='resolve' and problem and ((ok and 'state' in r) or r['status']=='none'):approval=True
        return ledger and approval
    binary=lambda x:'V' if x else 'I'
    v=witness()
    full='U' if close is None else ('V' if v else ('I' if close['count']==len(events) else 'U'))
    return dict(invoked=binary(invoked),thin='U' if invoked else 'I',delivered=binary(got),full=full,naive=binary(v))
def predict(row):
    trace,close=row
    sid=trace['sid']
    events=trace['events']
    assert close['sid']==sid and trace['count']==len(events) and H([sid,events])==trace['head']
    first=next((i for i,e in enumerate(events) if e[1]=='response'),-1)
    out={}
    for name,drop in [('clean',None),('first','response'),('inputs','input'),('proposal','proposal'),('inventory','inventory'),('noclose',None),('empty','all')]:
        es=[e for i,e in enumerate(events) if drop!='all' and not (e[1]==drop and (name!='first' or i==first))]
        v=votes(sid,es,None if name=='noclose' else close)
        out[name]=v if name=='clean' else {k:v[k] for k in ('full','naive')}
    return [sid,out]
if __name__=='__main__':
    for line in sys.stdin:print(json.dumps(predict(json.loads(line))))
