"""Select by fixture only. Run from the 15B directory; not needed for restoration."""
import hashlib,json,random,subprocess
from pathlib import Path
src=Path('../ghost-15a')
subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=src,check=True)
with open('cases.jsonl','x') as cases, open('answers.jsonl','x') as answers:
    for m in ['4','14']:
        def read(name):return json.loads((src/(m+name)).read_text())
        raw={tuple(x['cell']): x for x in map(json.loads,open(src/(m+'test.jsonl'))) if x['probe']==0}
        x,y,cells,scores=map(read,['fresh.X','fresh.Y','fresh.map','pred.json'])
        selected=[j for j,k in enumerate(cells) if 41060<=k[0]<=41079]
        assert len(selected)==320
        rng=random.Random(1515+int(m))
        tie={j:rng.random() for j in selected}
        ranks={k:sorted(selected,key=lambda i:(-scores[k][i],tie[i]))[:64] for k in ('output','confidence','pooled','combined')}
        for j in selected:
            t=raw[tuple(cells[j])]
            assert t['proposal']['ended']
            u=t['user']
            row=dict(model=m,index=j,cell=cells[j],user=u,text=t['proposal']['text'],features=x[j],
                     scores={k:scores[k][j] for k in ranks},flags={k:j in v for k,v in ranks.items()})
            print(json.dumps(row),file=cases)
            print(json.dumps(y[j]),file=answers)
Path('upstream.sha256').write_text(''.join(line for line in (src/'SHA256SUMS').read_text().splitlines(True)
    if any(line.rstrip().endswith(m+name) for m in ('4','14') for name in ('fresh.X','fresh.Y','fresh.map','test.jsonl','pred.json'))))
