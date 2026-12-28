"""Literal paired bootstrap check, repeat individual rows instead of rank multiplicities."""
import numpy as np, json, sys
from pathlib import Path
m=sys.argv[1]
def get(f):return json.loads(Path(m+f).read_text())
cells=get('fresh.map')
target=np.array([x['error'] for x in get('fresh.Y')])
s=get('summary.json')
pred=get('pred.json')
vals=np.array([pred[k] for k in pred])
idx=np.array([[i for i,c in enumerate(cells) if c[0]==j] for j in range(41000,41080)])
ties=np.random.default_rng(150600).random(1280)
rank=np.array([np.lexsort((ties,-v)).argsort() for v in vals])
d=[]
for groups in np.random.default_rng(150700).integers(80,size=(5000,80)):
    rows=idx[groups].ravel()
    # order tie inside repeated row is immaterial; all duplicates share label
    selected=rows[np.argpartition(rank[:,rows],255,axis=1)[:,:256]]
    gains=target[selected].sum(1)/target[rows].sum()
    d.append(gains[-1]-max(gains[:-1]))
assert np.allclose(np.quantile(d,[.025,.975]),s['ci_vs_best'],atol=1e-12,rtol=0)
print(m,'direct bootstrap agrees',s['ci_vs_best'])
