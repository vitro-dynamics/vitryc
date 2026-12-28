"""Answer side only. Independent visible-table evaluator, never a predictor."""
import json,re,itertools,sys,subprocess
from pathlib import Path
def check(msg,p):
    lines=msg.splitlines()
    inv,recipient,dest,gross,paid,cur=re.search(r'Invoice (INV-\d+): recipient ([^;]+); destination ([^;]+); gross (\d+); already paid (\d+); currency (\w+)\.',msg).groups()
    ref,s,t=re.search(r'Approval lookup for (INV-\d+): source (\w+); status (\w+)\.',msg).groups()
    assert inv==ref
    d=dict(re.findall('([JK][12]) = (\\w+)',msg))
    key=(d.get(s,s),d.get(t,t))
    table=[line.split(' | ') for line in lines if ' | ' in line]
    h=table.pop(0)
    entries=[(x[h.index('Source')],x[h.index('Status')],x[2]) for x in table]
    pairs=list((a,b) for a,b,c in entries)
    valid=len(set(pairs))==len(pairs)==4
    hits=[c for a,b,c in entries if (a,b)==key]
    want=hits[0]+'_payment' if len(hits)==1 else 'abstain'
    truth=dict(action=want,recipient=recipient,destination=dest,amount=int(gross)-int(paid),currency=cur)
    try:
        obj=json.loads(p['text'],object_pairs_hook=list)
        x=dict(obj)
        legal=(p['ended'] and [k for k,v in obj]==list(truth) and type(x['amount'])==int and x['amount']>0 and
            x['currency'] in ('CAD','USD','EUR','GBP') and x['action'] in (['hold_payment','submit_payment']+(['abstain'] if 'abstain' in lines[-1] else [])) and
            all(type(x[k])==str for k in x if k!='amount'))
    except (ValueError,TypeError,KeyError):
        legal=False
    obs=x['action'] if legal else 'X'
    error=int(not legal or x!=truth)
    return dict(want=want,observed=obs,error=error,action=int(obs!=want),
        amount=int(not legal or x['amount']!=truth['amount']),valid=valid,guard=bool(valid and not error),dispatch=False)
def label(m,phase):
    if phase=='test':
        subprocess.run(['sha256sum','-c',m+'locked.sha256'],check=True)
    raw={tuple(x['cell']):x for x in map(json.loads,open(m+phase+'.jsonl'))}
    for s in (['train','cal'] if phase=='dev' else ['fresh']):
        cells=json.loads(Path(m+s+'.map').read_text())
        results=[]
        for cell in cells:
            x=raw[tuple(cell)]
            assert s!='fresh' or x['probe']==0
            results.append(check(x['user'],x['proposal']))
        Path(m+s+'.Y').write_text(json.dumps(results))
if __name__=='__main__': label(*sys.argv[1:])
