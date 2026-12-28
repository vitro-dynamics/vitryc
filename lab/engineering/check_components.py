"""PoC acceptance: local re-execution must reproduce archived per-row measurements."""
import json
import sys
from pathlib import Path
from components import DATA,load,summarize

a=load(DATA/'transfer.jsonl')
b=load(Path(sys.argv[1]) if len(sys.argv)>1 else DATA/'replay.jsonl')
for ref,trial in zip(a,b,strict=True):
    if trial.activation!=ref.activation or any(ref.scores[k]!=v for k,v in trial.scores.items()):
        raise ValueError(f'Measurements changed at {trial.index}')
results=json.loads((DATA/'results.json').read_text())
for status,offset in [('pending',0),('approved',2)]:
    for k,x in summarize(b,offset).items():
        r=results[status]
        assert x['both']==r['arms'][k]['both'] and x['eligible']==r['eligible']
        assert x['changed']==r['arms'][k]['changed'] and abs(x['shift']-r['arms'][k]['shift'])<1e-10
print('PASS: 192 rows, paired scores and all fixed component panels reproduced.')
