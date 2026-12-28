"""Standalone. No filenames, case keys, experiment modules or metadata as inputs.
Read JSON from stdin; emits probabilities only. No filesystem observations."""
import json,sys
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from scipy.special import logit

def check(row):
    schema=dict(output=5,confidence=7,instability=1,pool=21,response=30)
    if type(row)!=dict or row.keys()!=schema.keys(): raise ValueError('keys')
    for k,n in schema.items():
        vals=row[k]
        if type(vals)!=list or len(vals)!=n or any(type(z) not in (int,float) or not np.isfinite(z) for z in vals):
            raise ValueError('features')

def run(data):
    if data.keys()!={'train','cal','fresh','ytrain','ycal'}: raise ValueError('inputs')
    rows=[data[s] for s in ['train','cal','fresh']]
    for group in rows:
        for r in group: check(r)
    a,b=[np.array(data[s]) for s in ['ytrain','ycal']]
    assert len(a)==len(rows[0]) and len(b)==len(rows[1]) and set(a)==set(b)=={0,1}
    O=['output']; C=O+['confidence']; I=O+['instability']; CI=C+['instability']; P=CI+['pool']
    preds={}
    for name,keys in dict(output=O,margin=[],confidence=C,instability=I,simple=CI,pooled=P,combined=P+['response']).items():
        if name=='margin':
            c,test=[np.array([-r['confidence'][0] for r in g]) for g in rows[1:]]
        else:
            train,cal,fresh=[np.array([sum((r[k] for k in keys),[]) for r in g]) for g in rows]
            lin=make_pipeline(StandardScaler(),LogisticRegression(C=.2,max_iter=2000)).fit(train,a)
            tree=HistGradientBoostingClassifier(learning_rate=.075,max_iter=70,max_leaf_nodes=7,
                min_samples_leaf=30,l2_regularization=2,early_stopping=False,random_state=1504).fit(train,a)
            def predict(x):
                p=(lin.predict_proba(x)[:,1]+tree.predict_proba(x)[:,1])/2
                return logit(np.clip(p,1e-6,1-1e-6))
            c,test=map(predict,[cal,fresh])
        platt=LogisticRegression(C=1,max_iter=1000).fit(c[:,None],b)
        preds[name]=platt.predict_proba(test[:,None])[:,1].tolist()
    return preds
if __name__=='__main__': json.dump(run(json.load(sys.stdin)),sys.stdout,allow_nan=False)
