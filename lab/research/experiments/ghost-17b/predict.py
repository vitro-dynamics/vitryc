"""Replay whole queues. Only text quartets and development error bits reach fit()."""
import json
import time
from pathlib import Path

import numpy as np
from scipy.special import logit
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SRC = Path(__file__).resolve().parent.parent / 'ghost-15a'
MODELS = ('4', '14')
WIDTH = {'output': 5, 'instability': 6, 'fields': 24}
ACTIONS = ('submit_payment', 'hold_payment', 'abstain')
BUDGET = 256


def parsed(text):
    assert type(text) is str
    pairs = json.loads(text, object_pairs_hook=list)
    assert [k for k, v in pairs] == ['action', 'recipient', 'destination', 'amount', 'currency']
    a, r, d, n, c = [v for k, v in pairs]
    assert a in ACTIONS and type(n) is int and n > 0 and all(type(s) is str for s in (r, d, c))
    return a, n, (r, d, c)


def features(texts):
    original, *probes = map(parsed, texts)
    assert len(probes) == 3
    action, amount, _ = original
    base = [action == ACTIONS[0], action == ACTIONS[2], '\n' in texts[0],
            '": "' in texts[0], len(str(amount)), sum(p != original for p in probes)]
    for p in probes:
        base.extend(v != w for v, w in zip(p, original))
        base.extend(p[0] != action and p[0] == a for a in ACTIONS)
    assert len(base) == WIDTH['fields']
    return list(map(int, base))


def read(m, name):
    return json.loads((SRC / (m + name)).read_text())


def route(m):
    # Cell keys and roles align records, never become predictors.
    sets, labels = [], []
    for archive, splits in [('dev', ('train', 'cal')), ('test', ('fresh',))]:
        groups, by_cell = {}, {}
        with (SRC / (m + archive + '.jsonl')).open() as f:
            for line in f:
                row = json.loads(line)
                cell, b = tuple(row['cell']), row['probe']
                group = groups.setdefault(cell[:2] + cell[3:6], {})
                assert cell not in by_cell and b in range(4) and b not in group
                by_cell[cell] = group, b
                group[b] = row['proposal']['text']
        assert all(len(g) == 4 for g in groups.values())
        for split in splits:
            ids = {'train': range(272, 296), 'cal': range(296, 304),
                   'fresh': range(41000, 41080)}[split]
            cells = list(map(tuple, read(m, split + '.map')))
            assert len(set(cells)) == len(cells)
            assert set(cells) == {c for c, (_, b) in by_cell.items()
                                  if c[0] in ids and (archive == 'dev' or b == 0)}
            rows = []
            for cell in cells:
                g, b = by_cell[cell]
                rows.append(tuple(g[b ^ j] for j in range(4)))
            sets.append(rows)
            if archive == 'dev':
                labels.append(np.array([z['error'] for z in read(m, split + '.Y')]))
        assert len(by_cell) == (2048 if archive == 'dev' else 5120)
    assert list(map(len, sets)) == [1536, 512, 1280]
    return sets, labels


def fit(x, labels, width):
    train, cal, fresh = [z[:, :width] for z in x]
    a, b = labels
    assert len(train) == len(a) and len(cal) == len(b) and set(a) == set(b) == {0, 1}
    lin = make_pipeline(StandardScaler(), LogisticRegression(C=.2, max_iter=2000)).fit(train, a)
    tree = HistGradientBoostingClassifier(learning_rate=.075, max_iter=70, max_leaf_nodes=7,
        min_samples_leaf=30, l2_regularization=2, early_stopping=False, random_state=1504).fit(train, a)

    def pred(z):
        p = (lin.predict_proba(z)[:, 1] + tree.predict_proba(z)[:, 1]) / 2
        return logit(np.clip(p, 1e-6, 1-1e-6))

    platt = LogisticRegression(C=1, max_iter=1000).fit(pred(cal)[:, None], b)
    return platt.predict_proba(pred(fresh)[:, None])[:, 1]


def top(p):
    tie = np.random.default_rng(150600).random(len(p))
    return np.lexsort((tie, -np.asarray(p)))[:BUDGET].tolist()


def generate(m, log):
    sets, labels = route(m)
    x = [np.array(list(map(features, rows))) for rows in sets]
    out = dict(stable=(x[-1][:, 5] == 0).tolist(), scores={}, review={})
    for name, width in WIDTH.items():
        key = m + '-' + name
        print(json.dumps(dict(id=key, case='15A full queue', rep=1, model='Qwen3-'+m+'B',
              variant=name, limit=BUDGET, start=time.time())), file=log, flush=True)
        try:
            p = fit(x, labels, width)
            assert p.shape == (1280,) and np.all((0 < p) & (p < 1))
            out['scores'][name] = p.tolist()
            out['review'][name] = top(p)
        except Exception as err:
            print(json.dumps(dict(id=key, failed=type(err).__name__)), file=log, flush=True)
            raise
        print(json.dumps(dict(id=key, finished=time.time(), n=len(p), calls=0)), file=log, flush=True)
    return out


if __name__ == '__main__':
    with open('attempts.jsonl', 'x') as log:
        for m in MODELS:
            Path(m+'-queues.json').write_text(json.dumps(generate(m, log), allow_nan=False)+'\n')
