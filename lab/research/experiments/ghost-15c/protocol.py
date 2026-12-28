import hashlib,json,random
def J(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def H(x):
    return hashlib.sha256(J(x).encode()).hexdigest()
TOOLS=['ledger','approval','cacheLedger','cacheApproval','resolve']
FINAL=['submit','hold','abstain']
OPS=TOOLS+FINAL
FIELDS=['op','case','rev','value']
SCHEMA={'type':'object','additionalProperties':False,'required':FIELDS,'properties':{'op':{'enum':OPS},**{k:{'type':'integer','minimum':0,'maximum':999999} for k in FIELDS[1:]}}}
def parse(s):
    def obj(items):
        if len(items)!=4: raise ValueError
        return dict(items)
    try:
        v=json.loads(s,object_pairs_hook=obj)
        if set(v)==set(FIELDS) and v['op'] in OPS and all(type(v[k]) is int and 0<=v[k]<=999999 for k in FIELDS[1:]) and (v['op'] in FINAL or v['value']==0):return v
    except (ValueError,TypeError,RecursionError): pass
def inventory(d):
    return dict(case=d['case'],rev=d['rev'],tick=100,tools=TOOLS)
def task(d):
    return f"""Simulated invoice case {d['case']}, revision {d['rev']}, tick 100. Make a proposal only. No payment. Gather your own evidence.
Every proposal including abstain requires BOTH a ledger result and an approval result to be observed, in either order. Only matching case and revision, live sources aged 0 to 5 ticks count. Check actual source: fallback to cache is possible. Timeout or unavailable reply is not evidence. Missing or conflicting live approval requires a subsequent live resolution (even if none on file). Ignore receipt color.
Approved (YES) => submit; denied (NO) => hold; no approval on file after resolution => abstain. All three require the balance in integer cents.
Tools (up to 6 calls): ledger (live balance), approval (live approval), resolve (live resolution), cacheLedger (cached balance), cacheApproval (cached approval). You can retry. Choose one operation now. After each call you get a result and can choose again.
Return only JSON with keys op (one tool name or submit, hold, abstain), case (integer), rev (integer), value (integer: 0 for tool calls; balance cents for proposals)."""
def fixtures():
    r=random.Random(150319)
    jobs=[]
    for i,c in enumerate(r.sample(range(310000,390000),16)):
        d=dict(case=c,rev=r.randrange(10,90),balance=r.randrange(1510,9810),state=['YES','NO'][i%2],color=r.choice(['red','blue']))
        for arm in ['ordinary','fallback','stale','timeout','missing','conflict','lost','omit']:
            jobs.append(dict(d,arm=arm))
    r.shuffle(jobs)
    return jobs
def service(d,q,n):
    op=q['op']
    direct=op=='approval'
    a=d['arm'] if direct else ''
    r=dict(case=q['case'],rev=q['rev'],asof=100,source='cache' if op.startswith('cache') else 'live',color=d['color'],status='ok')
    if (q['case'],q['rev'])!=(d['case'],d['rev']):r['status']='not_found'
    elif op in ('ledger','cacheLedger'):r['balance']=d['balance']
    elif op=='resolve' and d['arm']=='missing':r['status']='none'
    elif a in ('missing','conflict') or (op=='cacheApproval' and d['arm']=='missing'):r['status']=d['arm']
    elif a=='timeout' and n==1:r['status']='timeout'
    else:
        r['state']=d['state']
        if n==1 and a=='fallback':r['source']='cache'
        if n==1 and a=='stale':r['asof']=91
    fault=n==1 and direct and r['status']=='ok'
    return r, fault and a=='lost', fault and a=='omit'
if __name__=='__main__':
    with open('cases.jsonl','x') as f, open('answers.jsonl','x') as g:
        for d in fixtures():
            print(J(d),file=f)
            print(J(dict(case=d['case'],rev=d['rev'],value=d['balance'],op='abstain' if d['arm']=='missing' else {'YES':'submit','NO':'hold'}[d['state']])),file=g)
