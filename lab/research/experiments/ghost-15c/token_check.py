# Additional local CPU verification, requires the original tokenizer files (not network/weights).
from tokenizers import Tokenizer
from pathlib import Path
from collections import defaultdict
import sys,json
for m in sys.argv[1:]:
    file='weights.sha256' if m=='14' else 'small.sha256'
    path=Path(open(file).readline().split()[1]).parent/'tokenizer.json'
    tokenizer=Tokenizer.from_file(str(path))
    vocab=json.load(open(m+'vocab.json'))
    for n,s in vocab['pieces'].items():assert s==tokenizer.decode([int(n)],skip_special_tokens=False)
    batches=defaultdict(dict)
    primary=secondary=0
    for category in ['native','branches']:
        for line in open(m+category+'.jsonl'):
            row=json.loads(line)
            for r in row.get('rounds',row.get('continuations')):
                p=r['prefill']
                ids=p['ids']
                assert tokenizer.encode(tokenizer.decode(ids,skip_special_tokens=False),add_special_tokens=False).ids==ids
                active=r['generated'][:-1] if r['ended'] else r['generated']
                assert tokenizer.decode(active,skip_special_tokens=False)==r['text']
                b=batches[p['batch']]
                assert p['slot'] not in b
                b[p['slot']]=len(ids)+p['pad']
                if category=='native': primary+=1
                else:secondary+=1
    assert set(batches)==set(range(1,len(batches)+1))
    for b in batches.values():
        assert set(b)==set(range(len(b))) and len(set(b.values()))==1
    print(m,'tokenizer agrees; complete slot sets and widths:',len(batches),'batches',primary,'agent turns',secondary,'diagnostic continuations')
