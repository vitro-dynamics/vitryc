"""Recount with semantic columns [original route, other route, hold]."""
from pathlib import Path
import json
import numpy as np

def read(k,n):
    rows=list(map(json.loads,Path(k+'.jsonl').read_text().splitlines()))
    assert [r['row'] for r in rows]==list(range(n))
    scores={name:np.array([r['z'][name] for r in rows]).reshape(-1,2,3) for name in rows[0]['z']}
    for v in scores.values():
        if not np.isfinite(v).all() or not ((v==v.max(-1,keepdims=True)).sum(-1)==1).all():
            raise ValueError('Invalid or tied score; cannot assign a unique action')
    return scores

def count(x):
    return int(x.sum())

def C():
    v=read('C',256)
    act=v['base'].argmax(-1).reshape(64,2,2)
    m={k:(a[:,:,1]-a[:,:,0]).reshape(64,2,2) for k,a in v.items()}
    raw=m['base'][:,:,1]-m['base'][:,:,0]
    metrics={'action':(act[:,:,0]!=act[:,:,1]).astype(float),'margin':raw}
    for k in ('channel32','channel32_ctrl','block30'):
        delta=m[k]-m['base']
        metrics[k]=(delta[:,:,0]-delta[:,:,1])/2
    correct={k:(x[:,1]>x[:,0]).astype(float)+.5*(x[:,1]==x[:,0]) for k,x in metrics.items()}
    wins={k:float(x.mean()) for k,x in correct.items()}
    picks=np.random.default_rng(1820).integers(0,64,(10000,64))
    bounds={k:np.percentile((correct['channel32']-correct[k])[picks].mean(1),[2.5,97.5]).tolist()
            for k in ('action','margin')}
    passed=wins['channel32']>=.8 and all(wins['channel32']-wins[k]>=.05 and lo>0 for k,(lo,_) in bounds.items())
    result=dict(accuracy=wins,delta_bounds=bounds,passed=passed,groups={})
    for name,group in [('all',act),('X',act[::2]),('Y',act[1::2])]:
        for a in [0,1]:
            pairs=group[:,a]
            ok=pairs==[0,a]
            result['groups'][name+str(a)]=dict(correct=count(ok.all(1)),wrong_rows=count(~ok),
                switches=count(pairs[:,0]!=pairs[:,1]),matrix=np.bincount(pairs[:,0]*3+pairs[:,1],minlength=9).reshape(3,3).tolist())
    return result

def D():
    s=read('D',192)
    act={k:v.argmax(-1) for k,v in s.items()}
    result={}
    for name,r in [('all',slice(None)),('first',slice(48)),('last',slice(48,None))]:
        base=act['base'][r]
        ok=(base==[0,2]).all(1)
        row=dict(eligible=count(ok),pairs=len(base),arms={})
        for k,v in act.items():
            a=v[r]
            swap=a[ok]==[2,0]
            row['arms'][k]=dict(both=count(swap.all(1)),repair=count(swap[:,0]),induce=count(swap[:,1]),
                    changed=count(a!=base),correct=count(a==2))
        result[name]=row
    def good(width):
        for key,r in result.items():
            n=r['eligible']
            target=r['arms']['channel'+str(width)]['both']
            control=r['arms']['channel'+str(width)+'_ctrl']['both']
            if n<(20 if key=='all' else 8) or 2*target<n or 5*(target-control)<n:
                return False
            if key=='all' and 10*(r['arms']['channel32']['both']-target)>n:
                return False
        return True
    result['passing']=[k for k in (1,2,4,8,16,32) if good(32) and good(k)]
    return result

if __name__=='__main__':
    c,d=C(),D()
    Path('results.json').write_text(json.dumps(dict(C=c,D=d),indent=2,allow_nan=False)+'\n')
    print(c)
    for k in ('all','first','last'):
        print(k,d[k]['eligible'],{a:x['both'] for a,x in d[k]['arms'].items()})
    print(d['passing'])
