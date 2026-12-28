"""Post-run checks independent of QR/Walsh interpolation. Exploratory prefix comparison."""

from run import S, D, TASKS, data, Net
import torch, numpy as np

x = data(64, torch.Generator().manual_seed(916171)).double()
ix = {s: i for i, s in enumerate(S)}


def first(t):
    return next((i for i in range(6) if i not in t), 6)


prefix = [ix[tuple(range(j))] for j in range(7)]
idx = np.array([prefix[first(t)] for t in S])
assert len(set(idx)) == 7
b = np.array([first(t) >= 2 for t in S])
assert sum(b[22:]) == 15
n = 0
with torch.no_grad():
    for task in ("init", *TASKS):
        preds = []
        truths = []
        taylor = []
        for seed in range(4070, 4075):
            f = task + str(seed)
            m = Net().double().eval()
            m.load_state_dict(
                torch.load(f + ".pt", weights_only=True, map_location="cpu")
            )
            z = np.load(f + ".npz")
            y = z["y"]
            # Re-evaluate with batches over masks rather than examples
            again = torch.stack([m(ex.expand(64, 6, 2), D) for ex in x]).numpy()
            assert np.allclose(again, y, rtol=0, atol=1e-11)
            assert np.all((again > 0) == (y > 0))
            n += y.size
            # Expand directly by differences, no access to 3+ edits
            c = y[:, 0]
            l = y[:, 1:7] - c[:, None]
            q = {(i, j): y[:, ix[(i, j)]] - c - l[:, i] - l[:, j] for i, j in S[7:22]}
            p = np.stack(
                [
                    c
                    + sum(l[:, i] for i in t)
                    + sum(val for (i, j), val in q.items() if i in t and j in t)
                    for t in S
                ],
                axis=1,
            )
            assert np.allclose(p[:, :22], y[:, :22])
            t2 = np.stack(
                [
                    c
                    + z["grad"][:, t].sum(1)
                    + 0.5 * sum(z["hess"][:, i, j] for i in t for j in t)
                    for t in S
                ],
                axis=1,
            )
            preds.append(p)
            truths.append(y)
            taylor.append(t2)
        y = np.stack(truths)
        p = np.stack(preds)
        t2 = np.stack(taylor)
        wrong = (p > 0) != (y > 0)
        print(
            task,
            "anchored, Taylor2 sign errors",
            wrong[:, :, 22:].sum(),
            ((t2[:, :, 22:] > 0) != (y[:, :, 22:] > 0)).sum(),
        )
        if task == "priority":
            z = (y[:, :, idx] > 0) != (y > 0)
            for key, mask in [
                ("leading two both absent", b),
                ("at least one remains", ~b),
                ("common unseen", ~np.isin(np.arange(64), prefix)),
            ]:
                mask = mask & (np.arange(64) >= 22)
                print(
                    key,
                    "cases",
                    wrong[:, :, mask].size,
                    "errors M2 prefix7",
                    wrong[:, :, mask].sum(),
                    z[:, :, mask].sum(),
                )
            for j in range(7):
                mask = np.array([first(t) == j for t in S]) & (np.arange(64) >= 22)
                print(
                    "fallback depth",
                    j,
                    wrong[:, :, mask].size,
                    wrong[:, :, mask].sum(),
                    z[:, :, mask].sum(),
                )
            # Minimal concrete failure: remove highest three, M2 uses only 1,2
            j = ix[(0, 1, 2)]
            fail = wrong[0, :, j] & ~z[0, :, j]
            a = int(np.flatnonzero(fail)[0])
            print(
                "example priority4070",
                a,
                "means",
                x[a].mean(1).numpy(),
                "full pred actual",
                y[0, a, 0],
                p[0, a, j],
                y[0, a, j],
            )
print("direct signs and margins verified", n)
