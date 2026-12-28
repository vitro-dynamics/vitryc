"""Fresh, grouped continuous inputs. No external data."""

import itertools, time, sys, math
from pathlib import Path
import numpy as np
import torch
from torch import nn

torch.set_num_threads(1)
torch.set_num_interop_threads(1)

S = [s for k in range(7) for s in itertools.combinations(range(6), k)]
D = torch.tensor([[float(j in s) for j in range(6)] for s in S], dtype=torch.float64)
TASKS = ("sum", "pair", "priority")


def data(n, g):
    latent = torch.rand(n, 6, 1, generator=g) * 2 - 1
    return latent + torch.randn(n, 6, 2, generator=g) * 0.2


def target(x, d, task):
    x = x.mean(-1)
    v = x * (1 - d)
    if task == "sum":
        return 0.12 + v.sum(-1) / math.sqrt(3.0)
    if task == "pair":
        return 0.12 + 0.25 * (v.sum(-1).square() - v.square().sum(-1))
    if task == "priority":
        prior = torch.cat(
            [torch.ones_like(d[..., :1]), d[..., :-1].cumprod(-1)], dim=-1
        )
        return 0.12 + (prior * v).sum(-1)
    raise ValueError(task)


class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.norm = nn.LayerNorm(16)
        self.qkv = nn.Linear(16, 48)
        self.project = nn.Linear(16, 16)
        self.ff = nn.Sequential(
            nn.LayerNorm(16), nn.Linear(16, 32), nn.GELU(), nn.Linear(32, 16)
        )

    def forward(self, x):
        b, n, c = x.shape
        q, k, v = (
            self.qkv(self.norm(x)).view(b, n, 3, 2, 8).permute(2, 0, 3, 1, 4).unbind(0)
        )
        a = ((q @ k.transpose(-1, -2)) / math.sqrt(8)).softmax(-1)
        y = x + self.project((a @ v).transpose(1, 2).reshape(b, n, c))
        return y + self.ff(y)


class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.embed = nn.Linear(2, 16)
        self.origin = nn.Parameter(torch.randn(6, 16) * 0.25)
        self.query = nn.Parameter(torch.randn(1, 1, 16) * 0.25)
        self.encoder = nn.Sequential(Block(), Block())
        self.head = nn.Linear(16, 1)

    def forward(self, x, d):
        b = x.shape[0]
        w = (1 - d).unsqueeze(-1)
        signals = torch.stack([x * w, w.expand_as(x)], dim=-1)
        h = self.embed(signals) + self.origin[None, :, None, :]
        z = torch.cat([self.query.expand(b, 1, -1), h.flatten(1, 2)], dim=1)
        return self.head(self.encoder(z)[:, 0])[:, 0]


def fit(seed, task):
    torch.manual_seed(seed)
    g = torch.Generator().manual_seed(seed + 52000)
    model = Net()
    opt = torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=0.01)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, 1300, eta_min=0.0002)
    for step in range(1300):
        x = data(96, g)
        count = torch.randint(0, 7, (96, 1), generator=g)
        d = (torch.rand(96, 6, generator=g).argsort(-1) >= count).float()
        y = target(x, d, task)
        loss = (model(x, d) - y).square().mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
    return model


def evalcube(m, x):
    m = m.eval().double().requires_grad_(False)
    with torch.no_grad():
        y = torch.stack([m(x, d.expand(len(x), -1)) for d in D], dim=1)
    d = torch.zeros(len(x), 6, dtype=torch.float64, requires_grad=True)
    f = m(x, d)
    grad = torch.autograd.grad(f.sum(), d, create_graph=True)[0]
    hess = torch.stack(
        [
            torch.autograd.grad(grad[:, i].sum(), d, retain_graph=True)[0]
            for i in range(6)
        ],
        dim=1,
    )
    assert (hess - hess.transpose(-1, -2)).abs().max() < 1e-8
    lin = grad.detach() @ D.T
    q = 0.5 * torch.einsum("bi,nij,bj->nb", D, hess, D)
    # Independent check of all 64 directions at a small step.
    with torch.no_grad():
        t = 1e-4
        z = x.repeat_interleave(64, dim=0)
        u = D.repeat(len(x), 1) * t
        fplus = m(z, u).view(len(x), 64)
        fminus = m(z, -u).view(len(x), 64)
        err1 = ((fplus - fminus) / (2 * t) - lin).abs().max()
        err2 = ((fplus + fminus - 2 * y[:, :1]) / (2 * t * t) - q).abs().max()
    return dict(
        y=y.numpy(),
        grad=grad.detach().numpy(),
        hess=hess.numpy(),
        err=np.array([err1, err2]),
    )


def save(model, name, x):
    with open(name + ".npz", "xb") as out:
        np.savez_compressed(out, **evalcube(model, x))
    torch.save(model.state_dict(), name + ".pt")


if __name__ == "__main__":
    task = sys.argv[1]
    assert task in TASKS
    x = data(64, torch.Generator().manual_seed(916171)).double()
    for seed in range(4070, 4075):
        start = time.monotonic()
        if task == "sum":
            torch.manual_seed(seed)
            save(Net(), f"init{seed}", x)
        m = fit(seed, task)
        save(m, task + str(seed), x)
        print(task, seed, round(time.monotonic() - start, 1), "seconds", flush=True)
