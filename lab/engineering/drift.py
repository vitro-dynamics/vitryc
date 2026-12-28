"""19B: verify a declared hidden-channel reindexing in a dense tanh network.

Offline trusted snapshots only. Order[new] = old; no fitted alignment, training,
error screen, or claim about what code produced an external decision.
"""
import argparse
import json
import math
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / 'research/experiments/ghost-19bc'


def vector(v, n):
    if (not isinstance(v, list) or len(v) != n or
            any(type(x) not in (int, float) or not math.isfinite(x) for x in v)):
        raise ValueError('expected finite numeric vector of declared width')


def dimensions(net):
    if not isinstance(net, dict) or set(net) != {'rows', 'bias', 'out', 'offset'}:
        raise ValueError('expected one dense tanh layer and scalar affine head')
    rows = net['rows']
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], list) or not rows[0]:
        raise ValueError('empty layer')
    n, d = len(rows), len(rows[0])
    for row in rows:
        vector(row, d)
    vector(net['bias'], n)
    vector(net['out'], n)
    vector([net['offset']], 1)
    return n, d


def verified_lookup(base, candidate, order):
    """Return old→new indices only after checking the full parameter relation."""
    n, d = dimensions(base)
    if (dimensions(candidate) != (n, d) or not isinstance(order, list) or
            any(type(i) is not int for i in order) or sorted(order) != list(range(n))):
        raise ValueError('shape mismatch or not a permutation')
    if (base['offset'] != candidate['offset'] or
            any(candidate[k] != [base[k][i] for i in order] for k in ('rows', 'bias', 'out'))):
        raise ValueError('not the declared exact reindexing; revalidate instrumentation')
    inverse = [0] * n
    for new, old in enumerate(order):
        inverse[old] = new
    return inverse


def affine(w, x, b):
    value = math.sumprod(w, x) + b
    if not math.isfinite(value):
        raise ValueError('nonfinite affine output')
    return value


def forward(net, x):
    h = [math.tanh(affine(w, x, b)) for w, b in zip(net['rows'], net['bias'], strict=True)]
    return h, affine(net['out'], h, net['offset'])


def replay(data):
    old, new = data['base'], data['reordered']
    inverse = verified_lookup(old, new, data['order'])
    n, d = dimensions(old)
    w, b = data['probe']
    vector(w, n)
    vector([b], 1)
    i = data['watch']
    if type(i) is not int or not 0 <= i < n or not data['records'] or d < 2:
        raise ValueError('invalid watch index or paired records')
    drift = max_logit = max_score = max_activation = 0.
    flips = raw = corrected = total = 0
    for record in data['records']:
        vector(record, d)
        for hint in (-1., 1.):
            x = [record[0], hint, *record[2:]]
            h, z = forward(old, x)
            ph, pz = forward(new, x)
            aligned = [ph[j] for j in inverse]
            s = affine(w, h, b)
            fixed = affine(w, aligned, b)
            drift += (h[i]-ph[i])**2
            max_logit = max(max_logit, abs(z-pz))
            max_activation = max(max_activation, max(map(abs, (a-c for a, c in zip(h, aligned)))))
            max_score = max(max_score, abs(s-fixed))
            flips += (z >= 0) != (pz >= 0)
            raw += (s >= 0) != (affine(w, ph, b) >= 0)
            corrected += (s >= 0) != (fixed >= 0)
            total += 1
    return dict(watch=i, mapped_to=inverse[i], rows=total, logit_max=max_logit, flips=flips,
                watch_rms=math.sqrt(drift/total), raw_change=raw/total, corrected_max=max_activation,
                score_max=max_score, corrected_flips=corrected)


def regression():
    rows = json.loads((ARCHIVE / 'results.json').read_text())['trials']
    if [r['seed'] for r in rows] != list(range(1901, 1906)):
        raise ValueError('incomplete trial set')
    for row in rows:
        data = json.loads((ARCHIVE / f"{row['seed']}.json").read_text())
        out = replay(data)
        if (out['rows'] != 4096 or out['watch'] != row['watch'] or out['watch_rms'] < .1 or
                out['flips'] or out['corrected_flips'] or
                max(out['logit_max'], out['corrected_max'], out['score_max']) > 1e-10):
            raise ValueError(out)
        for key, value in row['channel'].items():
            if key != 'identity' and abs(out[key]-value) > 1e-10:
                raise ValueError((key, value, out))
        base, new, p = data['base'], data['reordered'], data['order']
        identity = list(range(len(p)))
        if verified_lookup(base, base, identity) != identity:
            raise ValueError('identity lookup failed')
        for model, order in ((new, identity), (new, [0]*len(p)), (data['updated'], identity),
                             ({**new, 'offset': new['offset']+1}, p), ({**new, 'out': base['out']}, p)):
            try:
                verified_lookup(base, model, order)
            except ValueError:
                continue
            raise ValueError('accepted an invalid reindexing')
    print('19B OK: 5 snapshots, 20480 paired rows, 25 invalid transfers rejected')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--check', action='store_true', help='replay all archived trials and negative tests')
    group.add_argument('--fixture', type=Path, default=ARCHIVE / '1901.json')
    args = parser.parse_args()
    if args.check:
        regression()
    else:
        print(json.dumps(replay(json.loads(args.fixture.read_text())), indent=2, allow_nan=False))
