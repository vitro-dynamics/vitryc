import sys,json
from pathlib import Path
import numpy as np
from sklearn.metrics import roc_auc_score,average_precision_score,brier_score_loss,log_loss

def main(m):
    def read(name):return json.loads(Path(m+name).read_text())
    keys=read('fresh.map')
    labels=read('fresh.Y')
    x=read('fresh.X')
    y=np.array([r['error'] for r in labels])
    assert len(y)==1280
    groups=np.array([c[0]-41000 for c in keys])
    assert (np.bincount(groups)==16).all()
    pred={k:np.array(p) for k,p in read('pred.json').items()}
    ties=np.random.default_rng(150600).random(len(y))
    stable=np.array([r['instability']==[0] for r in x])
    outputs={}
    ranks=[]
    by_method={}
    for k,p in pred.items():
        order=np.lexsort((ties,-p))
        ranks.append(order)
        review=np.argsort(order)<256
        hit=review@y
        by_method[k]=review
        outputs[k]=dict(caught=int(hit),false_alarm=int(256-hit),miss=int(y.sum()-hit),
             capture=float(hit/y.sum()),precision=float(hit/256),auroc=roc_auc_score(y,p),
             ap=average_precision_score(y,p),brier=brier_score_loss(y,p),logloss=log_loss(y,p),
             mean=float(p.mean()),stable_caught=int((stable&review)@y),unstable_caught=int((~stable&review)@y),
             **{field+'_caught':sum(l[field] for l,r in zip(labels,review) if r) for field in ['action','amount']})
    best=max((k for k in pred if k!='combined'),key=lambda k:outputs[k]['caught'])
    assert list(pred)[-1]=='combined'
    # Sort once, use multiplicities in rank order (same selection as repeating & reranking)
    rng=np.random.default_rng(150700)
    mult=np.array([np.bincount(v,minlength=80) for v in rng.integers(0,80,(5000,80))])
    denom=mult@np.bincount(groups,weights=y)
    assert denom.min()>0
    rates=[]
    for o in ranks:
        w=mult[:,groups[o]].astype('int16')
        end=np.cumsum(w,axis=1,dtype='int16')
        chosen=np.clip(256-end+w,0,w)
        rates.append((chosen@y[o])/denom)
    boot=np.array(rates)
    def ci(z):return np.percentile(z,[2.5,97.5]).tolist()
    for j,k in enumerate(pred):
        outputs[k]['capture_ci']=ci(boot[j])
        outputs[k]['delta_ci']=ci(boot[-1]-boot[j])
        outputs[k]['gain']=int((by_method['combined']&~by_method[k])@y)
        outputs[k]['loss']=int((~by_method['combined']&by_method[k])@y)
    g=boot[-1]-boot[:-1].max(axis=0)
    gap=outputs['combined']['capture']-outputs[best]['capture']
    rng=np.random.default_rng(150800)
    null=[int(y[np.lexsort((ties,-rng.permutation(pred['combined'])))[:256]].sum()) for _ in range(1000)]
    def summary(where):
        return dict(n=int(where.sum()),errors=int(where@y),stable_errors=int((where&stable)@y),**{
            field:int(sum(l[field] for l,w in zip(labels,where) if w)) for field in ['action','amount','guard']},
            caught={k:int((where&v)@y) for k,v in by_method.items()})
    forms={k:summary(np.array([c[1]==k for c in keys])) for k in sorted(set(c[1] for c in keys))}
    subsets={'stable':summary(stable),'unstable':summary(~stable)}
    for name,indices in [('action',[l['action'] for l in labels]),('amount',[l['amount'] for l in labels]),
                         ('damaged',[not l['valid'] for l in labels]),
                         ('paid',[c[0]%2 for c in keys]),
                         ('wrong_submit',[l['error'] and l['observed']=='submit_payment' for l in labels]),
                         ('invalid',[l['observed']=='X' for l in labels])]:
        subsets[name]=summary(np.array(indices,dtype=bool))
    for f in ['Missing','Conflict']:
        subsets[f+'_affected']=summary(np.array([l['want']=='abstain' and c[1]==f for l,c in zip(labels,keys)]))
    for r in ['AND','OR']:
        subsets['Columns_'+r]=summary(np.array([c[1]=='Columns' and c[3]==r for c in keys]))
    examples={}
    for title,where in [('gain',by_method['combined']&~by_method[best]),('loss',~by_method['combined']&by_method[best]),('stable_miss',stable&~by_method['combined'])]:
        eligible=[i for i,w in enumerate(where) if w and y[i]]
        if not eligible:continue
        i=min(eligible,key=lambda i:keys[i])
        examples[title]=dict(index=i,cell=keys[i],label=labels[i],score={k:float(p[i]) for k,p in pred.items()},
                         reviewed=[k for k in pred if by_method[k][i]])
    cost={}
    for phase in ['dev','test']:
        rows=[json.loads(line) for line in open(m+phase+'.jsonl')]
        for scope in ['all','original']:
            if scope=='original':rows=[x for x in rows if not x['probe']]
            cost[phase+'_'+scope]=dict(calls=len(rows),input=sum(x['proposal']['input_tokens'] for x in rows),
                                        generated=sum(len(x['proposal']['tokens']) for x in rows))
    report=dict(model=m,errors=int(sum(y)),prevalence=float(y.mean()),best=best,delta=gap,ci_vs_best=ci(g),
        gate=bool(y.sum()>=40 and gap>=.05 and ci(g)[0]>0),methods=outputs,forms=forms,subsets=subsets,examples=examples,
        null_caught_95=ci(null),null_caught_mean=float(np.mean(null)),cost=cost)
    Path(m+'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    for k,v in outputs.items(): print(m,k,v['caught'],v['capture'],v['delta_ci'])
    print(m,'best',best,'combined gap',gap,ci(g),'gate',report['gate'])
if __name__=='__main__':main(sys.argv[1])
