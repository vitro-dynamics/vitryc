import json,sys,subprocess,tempfile,hashlib
from pathlib import Path
m=sys.argv[1]
def load(s): return json.loads(Path(m+s).read_text())
d={k:load(k+'.X') for k in ('train','cal','fresh')}
for k in ('train','cal'): d['y'+k]=[r['error'] for r in load(k+'.Y')]
script=Path('blind.py').read_text()
def score(payload,fail=False):
    with tempfile.TemporaryDirectory() as root:
        assert not list(Path(root).iterdir())
        p=subprocess.run([sys.executable,'-I','-c',script],cwd=root,input=json.dumps(payload),capture_output=True,text=True)
        assert not list(Path(root).iterdir())
        if not fail:
            if p.returncode: raise RuntimeError(p.stderr)
            return json.loads(p.stdout)
        assert p.returncode and 'ValueError' in p.stderr
for k in ['required','id','verdict','seed','input','label','rule','filename']:
    score({**d,'fresh':[{**d['fresh'][0],k:1}]},True)
score({**d,'yfresh':[0]},True)
p=score(d)
a=score({**d,'fresh':d['fresh'][::-1]})
assert all(max(abs(u-v) for u,v in zip(p[k],a[k][::-1]))<1e-12 for k in p)
print('9 contamination attempts rejected; order reversal scores invariant')
Path(m+'pred.json').write_text(json.dumps(p))
with open(m+'locked.sha256','w') as out:
    for s in ('pred.json','fresh.X','fresh.map','test.jsonl','train.X','train.Y','cal.X','cal.Y'):
        print(hashlib.sha256(Path(m+s).read_bytes()).hexdigest(),' '+m+s,file=out)
