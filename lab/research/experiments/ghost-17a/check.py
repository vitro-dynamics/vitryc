"""Recount saved comparisons with independent sort keys and a restricted-probe test."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from shadow import route, context

src = Path(__file__).resolve().parent.parent/'ghost-15a'
results = json.loads(Path('results.json').read_text())
for m in ('4','14'):
    data = json.loads(Path(m+'-queues.json').read_text())
    z = results[m]
    def read(f):
        return json.loads((src/(m+f)).read_text())
    pred = read('pred.json')
    labels = read('fresh.Y')
    cells = read('fresh.map')
    assert len(set(map(tuple,cells)))==1280 and set(Counter(c[0] for c in cells).values())=={16}
    assert all(t==('tri' if c[1] in ('Valid','Missing','Conflict') else 'std')
               +('-subtract' if c[0]%2 else '-copy') for t,c in zip(data['task'],cells))
    assert all(a['invoices']==16 for k,a in data['card'].items() if k!='all')
    assert z['history']==data['card']
    assert sum(x['error'] for x in labels)==z['errors']
    tied = np.random.default_rng(150600).random(1280)
    rnd = np.random.default_rng(1702).random(1280)
    ids = range(1280)
    def rank(v):
        return sorted(ids,key=lambda i:(-v[i],tied[i]))
    for k,v in data['scores'].items():
        assert rank(v)[:256]==data['review'][k]
        assert sum(labels[i]['error'] for i in rank(v)[:256])==z['methods'][k]['caught']
        if k in pred:
            assert v==pred[k]
    C = np.array(pred['confidence'])
    for k,subset in data['probes'].items():
        profile = data['card']
        global_rate = profile['all']['estimate']['error']
        def odds(p):
            return p/(1-p)
        ratio = [1 if k=='no_context' else
                 (odds(profile[t]['estimate']['error'])/odds(global_rate))**.5
                 for t in data['task']]
        def blend(i,p):
            x = odds(min(max(p,1e-6),1-1e-6))*ratio[i]
            return x/(1+x)
        ranked = rank([blend(i,C[i]) for i in ids])
        expected = sorted(ids,key=lambda i:rnd[i])[:320] if k=='random' else (
            ranked[:320] if k=='highest' else ranked[96:416])
        assert expected==subset
        allowed = {i:pred['pooled'][i] for i in expected}
        new = [blend(i,allowed.get(i,C[i])) for i in ids]
        assert rank(new)[:256]==data['review'][k]
        calls=[]
        def limited(indices):
            calls.extend(indices.tolist())
            return [allowed[i] for i in indices]
        p,ix = route(C,np.log(ratio),tied,rnd,limited,'boundary' if k=='no_context' else k)
        assert calls==subset and len(set(calls))==320
        np.testing.assert_allclose(p,new,atol=1e-12,rtol=0)
    try:
        context(data['card'],['unseen'])
    except ValueError:
        pass
    else:
        raise AssertionError('unseen task accepted')
    # Exploratory after independent review: match each control without context.
    for mode in ('boundary','highest','random'):
        risks, idx = route(C,np.zeros(len(C)),tied,rnd,lambda j:np.array(pred['pooled'])[j],mode)
        count = sum(labels[i]['error'] for i in rank(risks)[:256])
        print(m,'exploratory unadjusted',mode,count)
    def caught(k):
        return {i for i in data['review'][k] if labels[i]['error']}
    for k in ('confidence','pooled','no_context'):
        a,b=caught('boundary'),caught(k)
        print(m,'boundary vs',k,'gain',len(a-b),'loss',len(b-a),'overlap',len(a&b))
    print(m,'PASS: all queues recounted; each restricted lookup used precisely the planned 320 probes')
