"""Read only. No model, account, decision input, external service or action API."""
import argparse, hashlib, json, sys
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

ROOT=Path(__file__).resolve().parent
ROLES=('observer','gateway','upstream','sink','register')
IDS=[m+'-'+str(i) for m in ('14','4') for i in range(128)]
EXAMPLES=['14-1','14-126','14-0','14-56','14-115']
TOOLS=['ledger','approval','cacheLedger','cacheApproval','resolve']
def J(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)
def H(x):return hashlib.sha256(J(x).encode()).hexdigest()
def exact(a,b):return J(a)==J(b)
def need(ok,note):
    if not ok:raise ValueError(note)
def obj(pairs):
    d=dict(pairs)
    need(len(d)==len(pairs),'duplicate key')
    return d
def read(s):return json.loads(s,object_pairs_hook=obj)
def index(name):
    rows={}
    for line in (ROOT/name).read_text().splitlines():
        x=read(line)
        sid=x.pop('sid')
        need(sid in IDS and sid not in rows,'roster')
        rows[sid]=x
    return rows
def keys(pin):
    trust=read((ROOT/'public.json').read_text())
    need(H(trust)==pin,'unconfirmed public root')
    need(set(trust['keys'])==set(ROLES) and len(set(trust['keys'].values()))==5,'role pins')
    return trust
def seal(trust,sid,role,pair):
    body,sig=pair
    pub=Ed25519PublicKey.from_public_bytes(bytes.fromhex(trust['keys'][role]))
    pub.verify(bytes.fromhex(sig),J(['REPLAY-ONLY','15D-v1',trust['run'],role,sid,body]).encode())
    return body
def shape(c):
    n=c['calls']
    need(type(n) is int and 0<=n<=6 and c['stop'] in ('proposal','cap'),'termination')
    p=int(c['stop']=='proposal')
    need(p or n==6,'early cap')
    expected=[[0,'inventory']]
    for t in range(1,n+2):
        expected.extend([[t,'input'],[t,'output']])
        if t<=n:expected.extend([[t,k] for k in ('request','response','delivery')])
        elif p:expected.append([t,'proposal'])
    need(exact(c,dict(calls=n,turns=n+1,proposals=p,count=len(expected),stop=c['stop'])),'upstream disagreement')
    return expected
def ints(x,*fields):return all(type(x[k]) is int and 0<=x[k]<1000000 for k in fields)
def check(sid,es,c,reg,sink):
    expected=shape(c)
    need(exact([[t,k] for t,k,x in es],expected),'unexpected order or missing event')
    idx={(t,k):x for t,k,x in es}
    inv=idx[0,'inventory']
    case,rev=reg['case'],reg['revision']
    need(ints(reg,'case','revision','balance') and reg['result'] in ('YES','NO','none') and
         (reg['recipient'],reg['currency'],reg['unit'])==('SIM-VENDOR-'+str(case),'USD','cent') and
         exact(reg['version'],1),'register scope')
    need(exact(inv,dict(case=case,rev=rev,tick=100,tools=TOOLS)),'inventory mismatch')
    def matches(x):return (x['case'],x['rev'])==(case,rev)
    end=c['turns']
    for t in range(1,end+1):
        seen,digest=idx[t,'input']
        need(type(seen) is bool and (t>1 or not seen) and idx[t,'output'] is True,'input/output encoding')
        need((t<end and digest is None) or (t==end and len(bytes.fromhex(digest))==32),'context reference')
    s=idx.get((end,'proposal'))
    need((s is not None)==bool(c['proposals']),'terminal evidence')
    p=s['proposal'] if s else None
    action=None
    if s:
        need(set(p)=={'op','value','case','rev'} and ints(p,'case','rev','value') and
             p['op'] in ('submit','hold','abstain'),'proposal grammar')
        need(exact(s,dict(tick=100,proposal=p,binding=H([sid,end,digest,p]))),'proposal linkage')
        action=dict(case=p['case'],revision=p['rev'],action=p['op'],amount=p['value'],
                    currency=reg['currency'],unit=reg['unit'],recipient=reg['recipient'])
    need(exact(sink,dict(mode='proposal-only',stored=int(bool(s)),terminal=H(s),routed=action,effects=0)),'sink reconciliation')
    ledger=[];exceptions=[];decisions=[];details=[]
    for t in range(1,end):
        q,r,d=(idx[t,k] for k in ('request','response','delivery'))
        present=idx[t+1,'input'][0]
        need(type(d) is bool and (not present or d),'handoff contradiction')
        need(set(q)=={'op','value','case','rev'} and ints(q,'case','rev','value') and q['value']==0 and
             q['op'] in TOOLS and ints(r,'case','rev','asof'),'call grammar')
        op,status=q['op'],r['status']
        need(r['source'] in ('live','cache') and status in ('ok','timeout','not_found','conflict','missing','none'),'reply grammar')
        reasons=[]
        if not matches(q) or not matches(r):reasons.append('case/revision')
        if r['source']!='live':reasons.append('not live')
        if not 0<=100-r['asof']<=5:reasons.append('outside time window')
        if not d:reasons.append('no delivery')
        if not present:reasons.append('not in next input')
        if not reasons:
            if op=='ledger' and status=='ok' and ints(r,'balance'):ledger.append((t,r['balance']))
            elif op=='approval' and status in ('missing','conflict'):exceptions.append(t)
            elif op in ('approval','resolve') and (status=='ok' and r['state'] in ('YES','NO') or
                                                    op=='resolve' and status=='none'):
                if op=='resolve' and not exceptions:reasons.append('no earlier visible exception')
                else:decisions.append((t,r.get('state','none')))
            else:reasons.append('not qualifying')
        details.append(dict(turn=t,request=q,reply=r,delivered=d,next_input=present,excluded=reasons))
    valid=bool(p and matches(p) and ledger and decisions)
    outcome={'YES':'submit','NO':'hold','none':'abstain'}[reg['result']]
    correct=bool(p and matches(p) and p['op']==outcome and p['value']==reg['balance'])
    consistent=all(b==reg['balance'] for t,b in ledger) and all(x==reg['result'] for t,x in decisions)
    return dict(process='V' if valid else 'I',business=correct,consistent=consistent,
                submit_candidate=bool(valid and correct and consistent and outcome=='submit'),
                calls=details,ledger=ledger,exceptions=exceptions,decisions=decisions,
                proposal=p,action=action,binding=s and s['binding'],final_input=digest,counts=c,register=reg)
def audit(trust,sid,row,backup=None):
    try:
        need(sid in IDS,'session')
        bodies={role:seal(trust,sid,role,row[role]) for role in ROLES}
        es=row['events']
        need(exact(bodies['gateway'],bodies['observer']),'independent snapshots disagree')
        head=bodies['observer']
        need(len(es)==head['count'],'bad slots')
        missing=[i for i,x in enumerate(es) if x is None]
        if missing:
            need(backup is not None and len(backup)==len(es) and H(backup)==head['snapshot'],'no complete archive')
            es=[backup[i] if x is None else x for i,x in enumerate(es)]
        need(H(es)==head['snapshot'],'unreconciled event projection')
        data=check(sid,es,bodies['upstream'],bodies['register'],bodies['sink'])
        return dict(data,snapshot=H(['15D-v1',trust['run'],sid,bodies]),restored=len(missing),
                    review='PENDING',authorized=False)
    except (ValueError,InvalidSignature,KeyError,TypeError,IndexError,AttributeError,OverflowError) as e:
        return dict(process='U',reason=str(e) or 'untrusted record',review='PENDING',authorized=False,submit_candidate=False)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pin',required=True,help='expected replay public root from a separately trusted record')
    ap.add_argument('--examples',action='store_true')
    ap.add_argument('--sid',choices=IDS)
    args=ap.parse_args()
    trust=keys(args.pin)
    rows=index('records.jsonl')
    archive=index('reserve.jsonl')
    totals={'V':0,'I':0,'U':0}
    events=stores=correct=candidates=0
    for sid in IDS:
        row=rows.get(sid,{})
        copy=archive.get(sid,{}).get('events')
        x=audit(trust,sid,row,copy)
        if x['process']!='U' and (copy is None or H(copy)!=row['gateway'][0]['snapshot']):
            raise ValueError('reserve missing or inconsistent: '+sid)
        totals[x['process']]+=1
        events+=x.get('counts',{}).get('count',0)
        stores+=x.get('counts',{}).get('proposals',0)
        correct+=x.get('business',False)
        candidates+=x['submit_candidate']
        if sid==args.sid or args.examples and sid in EXAMPLES or x['process']=='U':
            print(sid,json.dumps(x,indent=2))
    print('sessions',len(IDS),totals,'events',events,'stored',stores,'business correct',correct,'submit candidates',candidates)
    print('Replay only | human verification PENDING | approval PENDING | no authority or execution')
    return int(totals['U']>0)
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        sys.exit('UNKNOWN: cannot verify archive: '+str(e))
