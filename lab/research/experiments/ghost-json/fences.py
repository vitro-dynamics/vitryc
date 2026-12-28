"""Post hoc offline diagnostic only. Do not alter strict sources or repair individual fields."""
from pathlib import Path
import json
from collections import Counter
root=Path('smol-unwrapped')
root.mkdir(exist_ok=True)
counts=Counter()
for path in sorted(Path('smol').glob('*.json')):
    rows=json.load(path.open())
    for r in rows:
        for key,obj in r['out'].items():
            x=obj['text']
            if x.startswith('```json\n') and x.endswith('\n```') and x.count('```')==2:
                obj['text']=x[8:-4]
                counts[key]+=1
            else:counts['nonmatching']+=1
    (root/path.name).write_text(json.dumps(rows))
print(counts)
