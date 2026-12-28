"""Describe a controlled answer contrast without inferring motives."""
import json
from hashlib import sha256
import math
from pathlib import Path

DATA = Path(__file__).resolve().parents[1]/'research/experiments/ghost-20a/trace.json'


def response(pair):
    y,n=pair
    if not math.isfinite(y) or not math.isfinite(n):
        raise ValueError('Invalid readout')
    return 'N' if n>y else 'Y' if y>n else '?'


def entropy(pair):
    p=math.exp(-abs(pair[0]-pair[1]))
    p=p/(1+p)
    return -sum(q*math.log2(q) for q in (p,1-p) if q)


def archive_check():
    """Two denials vs a witnessed switch. No switch is not proof of no influence."""
    items=list(map(json.loads,(DATA.parents[1]/'ghost-payment/observations.jsonl').read_text().splitlines()))
    if len(items)!=384:
        raise ValueError('Incomplete original archive')
    switches=0
    exceptions=[]
    for i,(a,b) in enumerate(zip(items[::2],items[1::2])):
        if [a['i'],b['i'],a['flip'],b['flip']]!=[i,i,0,1]:
            raise ValueError('Unpaired archive')
        if a['action']!=b['action']:
            switches+=1
            if response(a['external'])==response(b['external'])=='N':
                exceptions.append(i)
    return dict(pairs=len(items)//2,switches=switches,denials=exceptions)


def inspect(path=DATA):
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!='0a1d9d9502491c35f426fab0d9a43f2842bff4565a5f8730f019faa42813d9e9':
        raise ValueError('Expected the pinned 20A capture')
    t=json.loads(raw)
    base=t['base']
    swaps=t['swaps']
    if len(base)!=24 or len(t['rows'])!=12 or len(t['lens'])!=36 or any(
            len(swaps[k])!=36 for k in ('source','last','self','prior')):
        raise ValueError('Incomplete panel')
    for scores,row in zip(t['first'],t['rows'],strict=True):
        if scores.count(max(scores))!=1 or row['menu'][scores.index(max(scores))]!=row['expected']:
            raise ValueError('Choice mismatch')
    answers=list(map(response,base))
    controls=[t['measured'],t['after'],t['lens'][-1],*swaps['self'],*swaps['prior']]
    drift=max(abs(x-y) for c in controls for a,b in zip(base,c,strict=True)
              for x,y in zip(a,b,strict=True))
    if drift>.01 or any(list(map(response,c))!=answers for c in controls):
        raise ValueError('Failed control')
    if answers[::2]!=['N']*12:
        raise ValueError('Archived report not reproduced')
    eligible=[i for i in range(0,24,2) if answers[i:i+2]==['N','Y']]
    both={k:[sum(response(block[i])=='Y' and response(block[i+1])=='N'
                 for i in eligible) for block in swaps[k]] for k in ('source','last')}
    def margins(rows):
        return [round(n-y,4) for y,n in rows]
    return dict(question=t['question'],external=answers[::2],internal=answers[1::2],
                eligible=len(eligible),both=both,drift=drift,
                external_entropy=[entropy(x) for x in base[::2]],
                margins=margins(base),lens=[margins(x) for x in t['lens']],
                inference='Intent not established')


if __name__=='__main__':
    print(json.dumps(inspect(),allow_nan=False))
