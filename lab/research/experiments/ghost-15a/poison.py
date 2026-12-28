"""Black-box metadata leakage negative control: preserve proposal-only payloads,
globally relabel entities, reverse archived input rows, replace secrets with poison.
Re-align only by external map; scoring must never see it."""
import json,subprocess,sys,tempfile,random,shutil
from pathlib import Path
m=sys.argv[1]
with tempfile.TemporaryDirectory() as root:
    work=Path(root)
    shutil.copy('export.py',work)
    decoder={}
    for split in ('dev','test'):
        rid={}
        for a,b in [(272,296),(296,304),(41000,41080)]:
            rid.update({i:a+b-1-i for i in range(a,b)})
        with (work/(m+split+'.jsonl')).open('w') as out:
            for x in reversed(list(map(json.loads,open(m+split+'.jsonl')))):
                cell=x['cell']
                new=[rid[cell[0]],'poison'+cell[1],cell[2], 'poison'+cell[3],1-cell[4],1-cell[5],cell[6]]
                decoder[tuple(new)]=tuple(cell)
                p=x['proposal']
                p.update(ended=not p['ended'],input_tokens=99999,verdict='poison',answer=0,filename='poison')
                print(json.dumps(dict(cell=new,probe=x['probe'],proposal=p,
                    user='forbidden',schema=-1,target=-1,verdict='poison',error=1)),file=out)
    subprocess.run([sys.executable,'-I','export.py',m],cwd=work,check=True)
    for s in ('train','cal','fresh'):
        def load(r):return {tuple(k):v for k,v in zip(*[json.loads((r/(m+s+t)).read_text()) for t in ['.map','.X']],strict=True)}
        got=load(work)
        true=load(Path('.'))
        assert len(true)==len(got) and all(true[decoder[k]]==v for k,v in got.items())
        print(m,s,len(true),'exports invariant to non-observation poison')
