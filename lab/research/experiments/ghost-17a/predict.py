"""Build cards from development outcomes. No evaluation labels used."""
import json
import re
from pathlib import Path
import numpy as np
from shadow import profile, context, route, order, adjust, checked, REVIEW

SRC = Path(__file__).resolve().parent.parent / 'ghost-15a'
ROUTES = ['boundary', 'no_context', 'highest', 'random']


def read(m, suffix):
    return json.loads((SRC / (m + suffix)).read_text())


def classes(file, originals_only=False):
    out = {}
    for line in (SRC / file).read_text().splitlines():
        row = json.loads(line)
        if originals_only and row['probe']:
            continue
        amount = re.findall(r'already paid (\d+);', row['user'])
        assert len(amount) == 1 and row['schema'] in ('tri', 'std')
        task = row['schema'] + ('-subtract' if int(amount[0]) else '-copy')
        key = tuple(row['cell'])
        assert key not in out
        out[key] = task
    return out


def keys(n):
    return np.random.default_rng(150600).random(n), np.random.default_rng(1702).random(n)


def generate(m):
    dev = classes(m+'old.jsonl')
    records, seen = [], set()
    for name, count in [('train', 24), ('cal', 8)]:
        cells, outcomes = read(m, name+'.map'), read(m, name+'.Y')
        ids = {c[0] for c in cells}
        assert len(cells) == len(outcomes) == count * 64 and len(ids) == count and not seen & ids
        seen |= ids
        records.extend((c[0], dev[tuple(c)], y) for c,y in zip(cells,outcomes))
    card = profile(records)
    test = classes('test-input.jsonl', True)
    cells = read(m,'fresh.map')
    assert len(cells) == len(test) == 1280 and set(map(tuple,cells)) == set(test)
    assert not seen & {c[0] for c in cells}
    tasks = [test[tuple(c)] for c in cells]
    prior, offset = context(card, tasks)
    saved = read(m,'pred.json')
    n = len(cells)
    tie, random_key = keys(n)
    scores = {k:checked(saved[k],n) for k in ('output','confidence','instability','pooled','combined')}
    scores.update(constant=np.full(n,card['all']['estimate']['error']), prior=prior,
                  output_context=adjust(scores['output'],offset),
                  confidence_context=adjust(scores['confidence'],offset),
                  pooled_context=adjust(scores['pooled'],offset))
    probes = {}
    for name in ROUTES:
        a = np.zeros(n) if name == 'no_context' else offset
        mode = 'boundary' if name == 'no_context' else name
        scores[name], ids = route(scores['confidence'],a,tie,random_key,
                                  lambda i:scores['pooled'][i], mode)
        probes[name] = ids.tolist()
    return dict(model=m,card=card,task=tasks,probes=probes,
                scores={k:v.tolist() for k,v in scores.items()},
                review={k:order(v,tie)[:REVIEW].tolist() for k,v in scores.items()})


if __name__ == '__main__':
    for m in ('4','14'):
        Path(m+'-queues.json').write_text(json.dumps(generate(m),allow_nan=False)+'\n')
