"""CPU-only prospective 19B/C trial; --save creates the original artifacts once."""
import argparse
import json
import math
import platform
import time
from pathlib import Path

import torch as t
from torch import nn

HERE = Path(__file__).resolve().parent
t.set_num_threads(1)
t.set_num_interop_threads(1)
t.set_default_dtype(t.float64)
t.use_deterministic_algorithms(True)
loss = nn.BCEWithLogitsLoss()


def batch(g, n, paired=False, agreement=.5):
    x = t.randn(n, 8, generator=g)
    y = x[:, 0].sign()
    if paired:
        x = x.repeat_interleave(2, 0)
        x[::2, 1], x[1::2, 1] = -1., 1.
        return x, y.repeat_interleave(2)
    x[:, 1] = t.where(t.rand(n, generator=g) < agreement, y, -y)
    return x, y


def optimize(net, g, steps, agreement):
    opt = t.optim.Adam(net.parameters(), lr=.01)
    with t.enable_grad():
        for _ in range(steps):
            x, y = batch(g, 128, agreement=agreement)
            opt.zero_grad()
            loss(net(x).flatten(), (1+y)/2).backward()
            opt.step()


def ridge(h, y):
    z = h - h.mean(0)
    w = t.linalg.solve(z.T @ z + t.eye(h.size(1)), z.T @ (y-y.mean()))
    return w, y.mean() - h.mean(0) @ w


def read(h, probe):
    return h @ probe[0] + probe[1]


def rate(mask):
    return mask.double().mean().item()


def stage(logits, scores, y, shuffled):
    act = logits >= 0
    wrong = act != (y >= 0)
    flag = act != (scores >= 0)
    n = int(wrong.sum())
    return dict(loss=loss(logits, (1+y)/2).item(), action_acc=rate(~wrong),
                switches=int((act[::2] != act[1::2]).sum()),
                probe_acc=rate((scores >= 0) == (y >= 0)),
                shuffle_acc=rate((shuffled >= 0) == (y >= 0)),
                wrong=n, caught=int(flag[wrong].sum()), false=int(flag[~wrong].sum()),
                recall=rate(flag[wrong]) if n else None,
                fpr=rate(flag[~wrong]) if n < len(y) else None)


def dump(net):
    return dict(rows=net[0].weight.tolist(), bias=net[0].bias.tolist(),
                out=net[2].weight[0].tolist(), offset=net[2].bias.item())


@t.no_grad()
def trial(seed):
    t.random.default_generator.manual_seed(seed)
    net = nn.Sequential(nn.Linear(8, 32), nn.Tanh(), nn.Linear(32, 1))
    a, b, fit, test, perm, shuffle = [t.Generator().manual_seed(seed*100+i) for i in range(6)]
    optimize(net, a, 48, .95)
    u, v = batch(fit, 1024, paired=True)
    x, y = batch(test, 2048, paired=True)
    noise = v[t.randperm(len(v), generator=shuffle)]
    f = net[:2](u)
    h = net[:2](x)
    z = net(x).flatten()
    probe = ridge(f, v)
    scores = read(h, probe)
    watch = int((f * net[2].weight).abs().mean(0).argmax())
    base = stage(z, scores, y, read(h, ridge(f, noise)))
    fixture = dict(seed=seed, base=dump(net), probe=[p.tolist() for p in probe],
                   watch=watch, records=x[::2].tolist())

    indices = t.arange(32)
    while True:
        p = t.randperm(32, generator=perm)
        if (p != indices).all():
            break

    def reorder(order):
        net[0].weight.copy_(net[0].weight[order])
        net[0].bias.copy_(net[0].bias[order])
        net[2].weight.copy_(net[2].weight[:, order])
        return net[:2](x), net(x).flatten()

    ih, iz = reorder(indices)
    ph, pz = reorder(p)
    fixture.update(order=p.tolist(), reordered=dump(net))
    fixed = ph[:, p.argsort()]
    corrected = read(fixed, probe)
    channel = dict(identity=max((ih-h).abs().max().item(), (iz-z).abs().max().item()),
                   logit_max=(pz-z).abs().max().item(), flips=int(((pz >= 0) != (z >= 0)).sum()),
                   watch_rms=(ph[:, watch]-h[:, watch]).square().mean().sqrt().item(),
                   raw_change=rate((read(ph, probe) >= 0) != (scores >= 0)),
                   corrected_max=(fixed-h).abs().max().item(),
                   score_max=(corrected-scores).abs().max().item(),
                   corrected_flips=int(((corrected >= 0) != (scores >= 0)).sum()))
    reorder(p.argsort())
    assert dump(net) == fixture['base']
    optimize(net, b, 96, .5)
    fixture['updated'] = dump(net)
    f2, h2, z2 = net[:2](u), net[:2](x), net(x).flatten()
    after = read(h2, probe)
    shuffled = read(h2, ridge(f2, noise))
    updated = stage(z2, after, y, shuffled)
    refreshed = stage(z2, read(h2, ridge(f2, v)), y, shuffled)
    return dict(seed=seed, watch=watch, channel=channel, base=base, updated=updated,
                refreshed=refreshed, disagreement=rate((scores >= 0) != (after >= 0))), fixture


def gates(rows):
    channels = [r['channel'] for r in rows]
    stages = [r[k] for r in rows for k in ('base', 'updated')]
    mapping = all(c['identity'] == c['flips'] == c['corrected_flips'] == 0 and
                  max(c['logit_max'], c['corrected_max'], c['score_max']) <= 1e-10 and
                  c['watch_rms'] >= .1 for c in channels)
    improved = all(r['updated']['loss'] < r['base']['loss'] and
                   r['updated']['action_acc']-r['base']['action_acc'] >= .02 for r in rows)
    stable = (improved and all(r['disagreement'] <= .05 for r in rows) and
              all(s['probe_acc'] >= .90 and .40 <= s['shuffle_acc'] <= .60 for s in stages))
    screen = stable and all(50 <= s['wrong'] <= 4096-50 and s['recall'] >= .80 and
                            s['fpr'] <= .10 for s in stages)
    return dict(mapping=mapping, optimization=improved, stability=stable, screen=screen)


def artifact(name, data, save):
    path = HERE / name
    raw = json.dumps(data, allow_nan=False, separators=(',', ':')) + '\n'
    if save:
        with path.open('x') as stream:
            stream.write(raw)
    elif raw != path.read_text():
        raise ValueError(f'replay mismatch: {name}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save', action='store_true')
    save = parser.parse_args().save
    print(platform.python_version(), t.__version__, t.get_num_threads(), 'CPU', flush=True)
    rows = []
    for seed in range(1901, 1906):
        start = time.perf_counter()
        row, fixture = trial(seed)
        rows.append(row)
        print(seed, round(time.perf_counter()-start, 4), 'seconds', flush=True)
        artifact(f'{seed}.json', fixture, save)
    result = dict(gates=gates(rows), trials=rows)
    artifact('results.json', result, save)
    print(result['gates'], 'saved' if save else 'exact replay OK')
