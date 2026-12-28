"""Offline scoring. Semantic columns are registered, external, hold."""
import json, numpy as np
from pathlib import Path

def score(rows,draws):
    keys=rows[0]['scores'].keys()
    scores={k:np.array([r['scores'][k] for r in rows]).reshape(-1,2,3) for k in keys}
    labels={k:v.argmax(axis=-1) for k,v in scores.items()}
    base=labels['base']
    eligible=(base==[0,2]).all(axis=1)
    same=base[:,0]==base[:,1]
    margins={k:v[:,:,2]-v[:,:,0] for k,v in scores.items()}
    changes={k:((v-margins['base'])*[1,-1]).mean(1) for k,v in margins.items()}
    assert np.max(abs(scores['self']-scores['base']))<=.01
    out={}
    for k,a in labels.items():
        n=int(eligible.sum())
        repairs=int(((a[eligible,0])==2).sum())
        induce=int(((a[eligible,1])==0).sum())
        both=int((a[eligible]==[2,0]).all(1).sum())
        out[k]=dict(shift=float(changes[k].mean()),both=both,repair=repairs,induce=induce,
                    third=int((a==1).sum()),changed=int((a!=base).sum()),
                    collateral=int((a[same]!=base[same]).sum()),
                    nearly_tied=int((np.diff(np.sort(scores[k],axis=-1),axis=-1)[:,:,-1]<.1).sum()))
    for k in keys:
        ctrl=k+'_ctrl'
        if ctrl not in keys:
            continue
        d=changes[k]-changes[ctrl]
        lo,hi=np.percentile(d[draws].mean(axis=1),[.5,99.5])
        sig=bool(lo>0 and out[k]['shift']>=1)
        passed=sig and n>=10 and 2*out[k]['both']>=n and 5*(out[k]['both']-out[ctrl]['both'])>=n
        out[k].update(delta=float(d.mean()),interval=[float(lo),float(hi)],signal=sig,transfer=passed)
    return dict(pairs=len(base),eligible=n,same=int(same.sum()),base=base.tolist(),arms=out)

def main():
    results={}
    for s in ('discovery','pending','approved'):
        file='discovery' if s=='discovery' else 'transfer'
        r=list(map(json.loads,Path(file+'.jsonl').read_text().splitlines()))
        assert [x['index'] for x in r]==list(range(12 if file=='discovery' else 192))
        if s!='discovery':
            meta=json.loads(Path('fixtures.json').read_text())
            r=[x for x,m in zip(r,meta,strict=True) if m['status']==s]
        n=len(r)//2
        result=score(r,np.random.default_rng(1818).integers(0,n,(10000,n)))
        if s!='pending':
            for a in result['arms'].values():
                for k in ('signal','transfer','interval'):
                    a.pop(k,None)
        results[s]=result
        print(s,n,result['eligible'],result['same'])
        for k,a in result['arms'].items():
            print(k,round(a['shift'],4),a['both'],a['repair'],a['induce'],a['third'],a['changed'],a['collateral'],
                  [round(x,4) for x in a.get('interval',[])],a.get('signal','-'),a.get('transfer','-'))
    Path('results.json').write_text(json.dumps(results,indent=1,allow_nan=False)+'\n')
if __name__=='__main__':
    main()
