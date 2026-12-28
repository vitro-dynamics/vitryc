"""111–113: held-out scope, visible warnings and competing restorations."""

from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
from random import Random

from . import domains
from .check_domains import delta
from .scope_cases import roster

KEYS = ("small", "four")
ROOT = domains.ROOT.parent / "scope-111"
PAIRS = list(combinations(range(4), 2))
OPTIONS = [(i,) for i in range(4)] + PAIRS


def select(gold, native, dev):
    best = "native"
    wins = 0
    for k in ("conservative", "plain"):
        d = delta(gold, native, dev[k])
        if (
            d["gains"] > wins
            and not d["losses"]
            and d["false_support"] <= delta(gold, native, native)["false_support"]
        ):
            best = k
            wins = d["gains"]
    return best


def challenge(source, dev, clean, fold):
    import torch
    from .domain_fit import anchor, letters, parts, restore, tensor_id, train

    x, y, z, _, _ = source
    vx, _, vz, _, _ = dev
    reference = letters(vz + vx @ clean)
    rng = Random(113 + fold)
    for sites in PAIRS + [()]:
        changed = clean.clone()
        if sites:
            mask = torch.cat([parts(torch.arange(len(clean)))[i] for i in sites])
            changed[mask] += train(x[:, mask], 1 - y, z + x @ clean, 60)
        order = rng.sample(OPTIONS, len(OPTIONS))
        choices = {}
        for j, option in enumerate(order):
            candidate = changed
            for i in option:
                candidate = restore(clean, candidate, i)
            choices[str(j)] = candidate
        strings = {j: letters(vz + vx @ w) for j, w in choices.items()}
        damaged = letters(vz + vx @ changed)
        pick = anchor(reference, damaged, strings)
        approved = pick is not None and tensor_id(choices[pick]) == tensor_id(clean)
        yield (
            dict(
                sites=sites,
                order=order,
                choices=strings,
                damaged=damaged,
                selected=pick,
                verified=approved,
            ),
            changed,
            choices[pick] if approved else changed,
        )


def fit(data, fold, private, **_):
    import torch
    from .domain_fit import letters, subset, tensor_id, train

    source = subset(data, "train", fold)
    dev = subset(data, "dev", fold)
    x, y, z, h, _ = source
    vx, vy, vz, _, _ = dev
    native = letters(vz)
    gold = "".join("AB"[i] for i in vy)
    heads = {"plain": train(x, y, z), "conservative": train(x, y, z, conservative=True)}
    preds = {k: letters(vz + vx @ w) for k, w in heads.items()}
    selected = select(gold, native, preds)
    errors = (z.argmax(1) != y).float()
    risk = train(h, errors, torch.zeros(len(h), 1), 60, 0.05)
    trials = list(challenge(source, dev, heads["plain"], fold))
    bias = train(x[:, -1:], y, z)
    weights = dict(
        **heads, bias=bias, risk=risk, **{f"change{i}": v for i, (_, v, _) in enumerate(trials)}
    )
    torch.save(weights, private / f"fold-{fold}.pt")
    info = dict(
        fold=fold,
        native=native,
        dev=preds,
        selected=selected,
        prior=errors.mean().item(),
        trials=[t[0] for t in trials],
        hashes={k: tensor_id(v) for k, v in weights.items()},
    )
    return info, (heads, bias, risk, trials)


def evaluate(models, final, z):
    heads, bias, _, trials = models
    scores = {k: z + final @ w for k, w in heads.items()}
    altered = domains.evaluate((heads["plain"], bias, None, trials), final, z)
    return [
        dict(row, conservative=scores["conservative"][i].tolist()) for i, row in enumerate(altered)
    ]


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("key", choices=KEYS)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    domains.run(
        args.key,
        args.output / args.key,
        args.output / ("private-" + args.key),
        study=(roster, fit, evaluate),
    )
