"""Open outcomes only after freezing predictions. Paired resampling by invoice."""
from pathlib import Path
import json
import numpy as np
from shadow import REVIEW, PROBE, order, context, route, FIELDS
from predict import keys, read, ROUTES


def evaluate(m):
    z = json.loads(Path(m+'-queues.json').read_text())
    scores = {k:np.array(x) for k,x in z['scores'].items()}
    outcomes = read(m,'fresh.Y')
    y = np.array([x['error'] for x in outcomes],int)
    tasks = np.array(z['task'])
    ids = np.array([c[0] for c in read(m,'fresh.map')])
    blocks = np.array([np.flatnonzero(ids==i) for i in sorted(set(ids))])
    assert blocks.shape == (80,16)
    stable = np.array([x['instability']==[0] for x in read(m,'fresh.X')])
    tie, rk = keys(len(y))
    summary = {}
    for name,p in scores.items():
        selected = np.array(z['review'][name])
        assert np.array_equal(selected,order(p,tie)[:REVIEW])
        hit = int(y[selected].sum())
        spent = PROBE if name in ROUTES else len(y) if name in ('instability','pooled','combined','pooled_context') else 0
        summary[name] = dict(calls=len(y)+3*spent,caught=hit,miss=int(y.sum()-hit),
                             false=REVIEW-hit,recall=hit/y.sum(),precision=hit/REVIEW,
                             brier=np.mean((p-y)**2),mean_risk=p.mean(),
                             stable_caught=int((stable*y)[selected].sum()))
    slices = {}
    for t in sorted(set(tasks)):
        a = np.flatnonzero(tasks==t)
        slices[str(t)] = dict(n=len(a),invoices=len(set(ids[a])),
            **{k:sum(outcomes[i][k] for i in a) for k in FIELDS})
    _, offset = context(z['card'],tasks)
    def trial(rows):
        rate = {}
        for k in ['confidence','pooled','combined']+ROUTES:
            if k in ROUTES:
                mode = 'boundary' if k=='no_context' else k
                a = np.zeros(len(y)) if k=='no_context' else offset[rows]
                p,_ = route(scores['confidence'][rows], a, tie[rows], rk[rows],
                            lambda idx:scores['pooled'][rows[idx]], mode)
            else:
                p = scores[k][rows]
            choose = order(p, tie[rows])[:REVIEW]
            rate[k] = y[rows[choose]].sum()/y[rows].sum()
        return {k:100*(rate['boundary']-r) for k,r in rate.items() if k!='boundary'}
    point = trial(np.arange(len(y)))
    rng = np.random.default_rng(1703)
    boot = [trial(blocks[s].ravel()) for s in rng.integers(0,80,(2000,80))]
    delta = {k:[v,*np.percentile([b[k] for b in boot],[2.5,97.5]).tolist()] for k,v in point.items()}
    a = summary['boundary']['caught']
    gate = a>=.90*summary['pooled']['caught'] and delta['confidence'][1]>0 and all(
           a>summary[k]['caught'] for k in ('highest','random'))
    return dict(errors=int(y.sum()),stable_errors=int(stable@y),history=z['card'],test=slices,
                methods=summary,delta_pp=delta,gate=bool(gate),context_gain=a-summary['no_context']['caught'])


if __name__ == '__main__':
    results = {m:evaluate(m) for m in ['4','14']}
    Path('results.json').write_text(json.dumps(results,allow_nan=False,indent=2)+'\n')
    for m,z in results.items():
        print(m,'errors',z['errors'],'stable',z['stable_errors'],'gate',z['gate'],'context gain',z['context_gain'])
        for k,v in z['methods'].items():
            print(k, v['calls'], v['caught'], v['stable_caught'], round(v['brier'],4))
        for k,v in z['delta_pp'].items():
            print('delta pp',k,*[round(x,2) for x in v])
        for k,v in z['test'].items():
            print(k,round(z['history'][k]['estimate']['error'],3),v)
