"""Check predictions first, then score. No ranking parameters depend on labels."""
import hashlib
import json
from pathlib import Path

import numpy as np
from predict import MODELS, WIDTH, BUDGET, read, top, features


def preflight():
    s = '{"action":"hold_payment","recipient":"A","destination":"B","amount":123,"currency":"USD"}'
    assert features([s]*4) == [0,0,0,0,3,0] + [0]*18
    assert features([s, s.replace('hold_payment','abstain'), s.replace('123','124'),
                     s.replace('USD','CAD')]) == [0,0,0,0,3,3, 1,0,0,0,0,1, 0,1,0,0,0,0, 0,0,1,0,0,0]
    assert features([s, s+'\n', s, s]) == features([s]*4)
    assert features([s]*4) == features([s.replace('123','456').replace('A','K')]*4)
    # Synthetic oracle and reversed ranking
    y = np.arange(1280) < BUDGET
    assert y[top(y.astype(int))].sum() == BUDGET and not y[top(-y.astype(int))].any()


def locked():
    files = {}
    for line in (Path(__file__).parent / 'predictions.sha256').read_text().splitlines():
        digest, filename = line.split()
        raw = Path(filename).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        files[filename] = json.loads(raw)
    queues = {}
    for m in MODELS:
        z = files[m+'-queues.json']
        assert list(z['scores']) == list(WIDTH)
        assert len(z['stable']) == 1280
        archived = read(m, 'pred.json')
        for name, p in z['scores'].items():
            assert len(p) == 1280 and top(p) == z['review'][name]
            if name != 'fields':
                np.testing.assert_allclose(p, archived[name], atol=1e-10, rtol=0)
                assert top(archived[name]) == top(p)
        queues[m] = z
    return queues


def evaluate(m, z):
    y = np.array([r['error'] for r in read(m, 'fresh.Y')])
    ids = np.array([c[0] for c in read(m, 'fresh.map')])
    blocks = np.array([np.flatnonzero(ids == i) for i in range(41000,41080)])
    assert blocks.shape == (80,16) and y.shape == (1280,) and set(y) == {0,1}
    stable = np.array(z['stable'])
    total, fixed = int(y.sum()), int(y[stable].sum())
    scores = np.array(list(z['scores'].values()))
    tie = np.random.default_rng(150600).random(len(y))
    methods = {}
    selected = {k:np.isin(np.arange(len(y)),v) for k,v in z['review'].items()}
    for name, mask in selected.items():
        hit, sh = int(y[mask].sum()), int(y[mask & stable].sum())
        assert mask.sum() == BUDGET
        p = np.array(z['scores'][name])
        cut = p[z['review'][name][-1]]
        methods[name] = dict(caught=hit, recall=hit/total, precision=hit/BUDGET,
                             false_alarm=BUDGET-hit, missed=total-hit, stable_caught=sh,
                             stable_miss=fixed-sh, changed_caught=hit-sh,
                             changed_miss=total-fixed-hit+sh, brier=float(np.mean((p-y)**2)),
                             tied_at_cut=int((p == cut).sum()), taken_at_cut=int(((p == cut)&mask).sum()),
                             gained_by_fields=int(y[~mask & selected['fields']].sum()),
                             lost_by_fields=int(y[mask & ~selected['fields']].sum()))

    def differences(idx):
        # Literally replicate and rerank rows, including repeated invoice copies.
        denom = int(y[idx].sum())
        assert denom > 0
        a, b, c = [y[idx[np.lexsort((tie[idx], -p[idx]))[:BUDGET]]].sum() for p in scores]
        return 100 * np.array([c-a, c-b, c-max(a,b)]) / denom

    point = differences(np.arange(len(y)))
    rng = np.random.default_rng(150700)
    trials = [differences(blocks[d].ravel()) for d in rng.integers(0,80,(5000,80))]
    intervals = np.percentile(trials, [2.5,97.5], axis=0)
    delta = dict(zip(['output','instability','best'], np.vstack((point,intervals)).T.tolist()))
    gate = total >= 40 and point[-1] >= 5 and intervals[0,-1] > 0
    return dict(errors=total, stable_rows=int(stable.sum()), stable_errors=fixed,
                methods=methods, delta_pp=delta, gate=bool(gate))


if __name__ == '__main__':
    preflight()
    queues = locked()
    results = {m:evaluate(m,z) for m,z in queues.items()}
    Path('results.json').write_text(json.dumps(results, allow_nan=False, indent=2)+'\n')
