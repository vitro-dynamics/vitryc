"""Train residual classification adapters and an earlier warning probe on source domains only."""

from hashlib import sha256
from random import Random
import torch
from torch.nn.functional import binary_cross_entropy_with_logits, cross_entropy, normalize
from .domain_cases import LABELS, unavailable


def tensor_id(t):
    return sha256(t.detach().contiguous().numpy().tobytes()).hexdigest()


def features(hidden):
    return torch.cat([normalize(hidden.float(), dim=1), torch.ones(len(hidden), 1)], 1)


def train(x, target, base, steps=100, lr=0.2, *, conservative=False):
    weights = torch.zeros(x.shape[1], base.shape[1], requires_grad=True)
    opt = torch.optim.AdamW([weights], lr=lr)
    for _ in range(steps):
        out = base + x @ weights
        if out.shape[1] == 1:
            loss = binary_cross_entropy_with_logits(out[:, 0], target.float())
        elif conservative:
            preserve = 1 + 3 * (base.argmax(1) == target)
            reject = (target == 1) * torch.nn.functional.softplus(out[:, 0] - out[:, 1])
            loss = (preserve * cross_entropy(out, target, reduction="none") + 3 * reject).mean()
        else:
            loss = cross_entropy(out, target)
        opt.zero_grad()
        loss.backward()
        opt.step()
    return weights.detach()


def parts(t):
    return torch.tensor_split(t, 4, dim=0)


def restore(clean, changed, i):
    copy = changed.clone()
    parts(copy)[i].copy_(parts(clean)[i])
    return copy


def letters(z):
    return "".join(LABELS[i] for i in z.argmax(1).tolist())


def diagnose(gold, damaged, options):
    # No site labels, parameters, clean outputs or held-out inputs.
    candidates = []
    for name, values in options.items():
        wins = sum(a != y == b for a, b, y in zip(damaged, values, gold, strict=True))
        losses = sum(a == y != b for a, b, y in zip(damaged, values, gold, strict=True))
        if not losses and wins:
            candidates.append((wins, name))
    candidates.sort(reverse=True)
    if not candidates or len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
        return None
    return candidates[0][1]


def inject(x, y, base, clean, i):
    changed = clean.clone()
    if i is not None:
        subset = parts(x.T)[i].T
        delta = train(subset, (y + 1) % 3, base + x @ clean, 60)
        parts(changed)[i].add_(delta)
    return changed


def anchor(reference, damaged, options):
    if reference == damaged:
        return None
    matches = [k for k, v in options.items() if v == reference]
    return matches[0] if len(matches) == 1 else None


def challenge(train_set, dev_set, clean, fold, anchored=False):
    x, y, z, _, _ = train_set
    vx, vy, vz, _, _ = dev_set
    rng = Random(10700 + fold)
    order = [0, 1, 2, 3, None]
    rng.shuffle(order)
    for index, i in enumerate(order):
        changed = inject(x, y, z, clean, i)
        aliases = list(range(4))
        rng.shuffle(aliases)
        choices = {str(j): restore(clean, changed, site) for j, site in enumerate(aliases)}
        options = {k: letters(vz + vx @ w) for k, w in choices.items()}
        damaged = letters(vz + vx @ changed)
        gold = "".join(LABELS[v] for v in vy.tolist())
        selected = diagnose(gold, damaged, options)
        extra = {}
        applied = selected
        if anchored:
            candidate = anchor(letters(vz + vx @ clean), damaged, options)
            verified = candidate is not None and torch.equal(choices[candidate], clean)
            applied = candidate if verified else None
            extra = dict(candidate=candidate, verified=verified)
        yield (
            dict(
                **extra,
                index=index,
                aliases=aliases,
                injected=i,
                selected=selected,
                damaged=damaged,
                options=options,
                changed_sha256=tensor_id(changed),
            ),
            changed,
            choices.get(applied, changed),
        )


def subset(data, split, fold):
    rows = [v for r, v in data if r["split"] == split and r["fold"] != fold]
    return tuple(torch.stack(values) for values in zip(*rows, strict=True))


def fit(data, fold, folder, anchored=False):
    source = subset(data, "train", fold)
    dev = subset(data, "dev", fold)
    x, y, z, h, miss = source
    clean = train(x, y, z)
    bias = train(x[:, -1:], y, z)
    errors = (z.argmax(1) != y).float()
    risk = train(h, errors, torch.zeros(len(h), 1), 60, 0.05)
    priors = [errors[miss == int(b)].mean().item() for b in (False, True)]
    trials = list(challenge(source, dev, clean, fold, anchored))
    weights = dict(
        clean=clean, bias=bias, risk=risk, **{f"fault{j}": c for j, (_, c, _) in enumerate(trials)}
    )
    path = folder / f"fold-{fold}.pt"
    torch.save(weights, path)
    again = torch.load(path, weights_only=True)
    if any(not torch.equal(again[k], v) for k, v in weights.items()):
        raise ValueError("Reload failed")
    vx, vy, vz, _, _ = dev
    info = dict(
        fold=fold,
        train=len(y),
        dev=len(vy),
        error_prior=errors.mean().item(),
        missing_priors=priors,
        weights={k: tensor_id(v) for k, v in weights.items()},
        dev_native=letters(vz),
        dev_clean=letters(vz + vx @ clean),
        trials=[v[0] for v in trials],
    )
    return info, (again["clean"], again["bias"], again["risk"], trials)


def capture_row(r, final, mid, logits):
    return r, (
        final,
        torch.tensor(LABELS.index(r["gold"])),
        logits,
        mid,
        torch.tensor(int(unavailable(r["text"]))),
    )
