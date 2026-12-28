"""Recount frozen 19C metrics from the stored networks. Python stdlib only."""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def score(net, probe, x):
    def dot(a, b):
        return math.fsum(i*j for i, j in zip(a, b, strict=True))
    h = [math.tanh(dot(w, x)+b) for w, b in zip(net['rows'], net['bias'], strict=True)]
    return dot(h, net['out']) + net['offset'], dot(h, probe[0]) + probe[1] >= 0


def recount(data, stage):
    decisions, losses = [], []
    switches = wrong = caught = false = 0
    for row in data['records']:
        actions = []
        truth = row[0] >= 0
        for hint in (-1., 1.):
            z, readout = score(data[stage], data['probe'], [row[0], hint, *row[2:]])
            decisions.append(readout)
            action = z >= 0
            actions.append(action)
            losses.append(math.log1p(math.exp(-z if truth else z)))
            if action != truth:
                wrong += 1
                caught += readout == truth
            else:
                false += readout != truth
        switches += actions[0] != actions[1]
    n = len(decisions)
    if n != 4096 or not 0 < wrong < n:
        raise ValueError('unexpected sample')
    return decisions, dict(loss=math.fsum(losses)/n, action_acc=1-wrong/n, switches=switches,
                           probe_acc=1-(wrong-caught+false)/n, wrong=wrong, caught=caught,
                           false=false, recall=caught/wrong, fpr=false/(n-wrong))


def check():
    results = json.loads((HERE / 'results.json').read_text())
    if [r['seed'] for r in results['trials']] != list(range(1901, 1906)):
        raise ValueError('unexpected seed list')
    for r in results['trials']:
        seed = r['seed']
        data = json.loads((HERE / f'{seed}.json').read_text())
        if data['seed'] != seed or len({tuple(x) for x in data['records']}) != 2048:
            raise ValueError('fixture mismatch')
        before, a = recount(data, 'base')
        after, b = recount(data, 'updated')
        for key, values in [('base', a), ('updated', b)]:
            for name, value in values.items():
                if not math.isclose(value, r[key][name], rel_tol=0, abs_tol=1e-12):
                    raise ValueError((seed, key, name, value))
        changed = sum(i != j for i, j in zip(before, after, strict=True))
        if not (changed/4096 == r['disagreement'] > .05 and b['wrong'] < 50 and
                b['loss'] < a['loss'] and b['action_acc'] >= a['action_acc']+.02):
            raise ValueError('expected optimization gain and audit failures not reproduced')
        print(f"{seed}: {changed}/4096 changed; caught {b['caught']}/{b['wrong']}, "
              f"false alarms {b['false']}/{4096-b['wrong']}")
    if results['gates'] != dict(mapping=True, optimization=True, stability=False, screen=False):
        raise ValueError('unexpected gate summary')
    print('19C frozen readout recount OK; stability and error screen FAILED as recorded')


if __name__ == '__main__':
    check()
