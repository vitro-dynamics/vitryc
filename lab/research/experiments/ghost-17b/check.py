"""Post-score consistency check. No new fits or policies."""
import json
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent / 'ghost-15a'


def verify(model):
    q = json.loads(Path(model+'-queues.json').read_text())
    result = json.loads(Path('results.json').read_text())[model]

    def read(name):
        return json.loads((ROOT / (model + name)).read_text())

    # Check the four-way map independently of the predictor's grouping.
    for archive, parts in [('dev', ['train', 'cal']), ('test', ['fresh'])]:
        raw = {}
        with (ROOT / (model + archive + '.jsonl')).open() as f:
            for line in f:
                row = json.loads(line)
                key = tuple(row['cell'])
                assert key not in raw
                raw[key] = row['probe'], json.loads(row['proposal']['text'])
        visited = set()
        for part in parts:
            cells = read(part+'.map')
            for i, cell in enumerate(cells):
                invoice, form, lang, rule, a, b, order = cell
                role, proposal = raw[tuple(cell)]
                stable = True
                for word in ('base', 'alt'):
                    for side in (0, 1):
                        other = (invoice, form, word, rule, a, b, side)
                        visited.add(other)
                        k, text = raw[other]
                        assert (role ^ k) == 2*(word != lang) + (side != order)
                        stable &= proposal == text
                if part == 'fresh':
                    assert role == 0 and stable == q['stable'][i]
        assert visited == raw.keys()

    ids = np.array([c[0]-41000 for c in cells])
    assert Counter(ids) == {i:16 for i in range(80)}
    wrong = {i for i,y in enumerate(read('fresh.Y')) if y['error']}
    fixed = {i for i,s in enumerate(q['stable']) if s}
    assert len(wrong) == result['errors'] and len(fixed & wrong) == result['stable_errors']
    y = np.array([int(i in wrong) for i in range(len(ids))])
    ties = np.random.default_rng(150600).random(1280)

    def rank(p):
        return sorted(range(len(p)), key=lambda i: (-p[i], ties[i]))

    archive = read('pred.json')
    chosen = set(q['review']['fields']) & wrong
    # Instead of replicating rows, walk one sorted list per method with weights.
    draws = np.random.default_rng(150700).integers(0, 80, (5000, 80))
    freq = np.array([np.bincount(d, minlength=80) for d in draws], dtype=np.int16)
    denom = freq @ np.bincount(ids[y == 1], minlength=80)
    hits = {}
    for method, p in q['scores'].items():
        order = rank(p)
        if method in ('output', 'instability'):
            assert rank(archive[method]) == order
            np.testing.assert_allclose(p, archive[method], atol=1e-10, rtol=0)
        assert q['review'][method] == order[:256]
        hit = set(order[:256]) & wrong
        summary = result['methods'][method]
        assert len(hit) == summary['caught']
        assert len((wrong & fixed) - hit) == summary['stable_miss']
        assert len(chosen - hit) == summary['gained_by_fields']
        assert len(hit - chosen) == summary['lost_by_fields']
        counts = freq[:, ids[order]]
        end = np.cumsum(counts, axis=1, dtype=np.int16)
        np.minimum(end, 256, out=end)
        n = np.diff(end, axis=1, prepend=np.int16(0))
        assert (n.sum(axis=1) == 256).all()
        hits[method] = n @ y[order]
    hits['best'] = np.maximum(hits['output'], hits['instability'])
    for name, delta in result['delta_pp'].items():
        diff = 100*(hits['fields']-hits[name])/denom
        np.testing.assert_allclose(np.percentile(diff, [2.5,97.5]), delta[1:], rtol=0, atol=1e-12)
    print(model+'B: all relative probe roles, stable masks, control rankings, queues, '
          'hits, swaps and 5,000-draw weighted bootstrap endpoints match.')


if __name__ == '__main__':
    for model in ('4', '14'):
        verify(model)
