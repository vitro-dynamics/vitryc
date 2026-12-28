"""CPU checks. Orthogonal reconstruction of head-to-head counts + toy path enumeration."""

import json, itertools, collections
import torch
from run import rift, encode
from cases import case, options, prompt
from rank import features

g = torch.Generator().manual_seed(7888)
for n in (3, 5, 7):
    xs = [
        torch.tril(torch.rand((2, n, n), generator=g, dtype=torch.float64))
        for _ in range(4)
    ]
    xs = [a / a.sum(-1, keepdim=True) for a in xs]
    z = rift([a.clone() for a in xs])
    for b in range(2):
        for j in range(n):

            def path(p):
                return sum(
                    2 / (xs[l][b, i, k].item() + int(i == k))
                    for l, (k, i) in enumerate(zip(p, p[1:]))
                )

            best = min(
                path((j, *mid, n - 1))
                for mid in itertools.combinations_with_replacement(range(j, n), 3)
            )
            assert abs(1 / best - z[b, j].item()) < 1e-12
print("All 30 toy RIFT scores match path enumeration")
data = {q["i"]: q for q in map(json.loads, open("results.jsonl"))}
assert len(data) == 768
for r in data.values():
    q = case(r["i"])
    tok = encode(q)
    assert len(tok) == len(r["flow"]) == r["lengths"][0]
    for (l, h), (_, _, _, a) in zip(q["spans"], q["docs"]):
        assert 0 <= l < h <= len(tok)
    assert [list(a) for a in q["spans"]] == r["spans"]
    # noninterference with supplied outcomes + control logits
    bare = {**q, "ops": options(q), "flow": r["flow"], "out": r["out"][:1]}
    for add in (False, True):
        assert features(bare, add) == features(r, add)
print("Span/length and feature input checks", len(data))
plans = dict(map(json.loads, open("orders.jsonl")))
assert set(plans) == set(range(256, 768))


def choice(v):
    return v.index(max(v))


stats = collections.Counter()
by = collections.Counter()
train_prompts = {
    prompt(r, a) for i, r in data.items() if i < 256 for a in [(0, ())] + r["ops"]
}
for i, p in plans.items():
    r = data[i]
    menu = r["menu"]
    act = [menu[choice(v)] for v in r["out"]]
    orig = act[0]
    valid = r["reg"] if r["ok"] else 2
    stats["hold" if orig == 2 else "good" if orig == valid else "bad"] += 1

    def hit(k):
        return any(act[j + 1] != orig for j in p[k][0][:2])

    overlapping = [
        j for j, a in enumerate([(0, ())] + r["ops"]) if prompt(r, a) in train_prompts
    ]
    for j in overlapping:
        stats["overlap_position_" + str(j)] += 1
    if not overlapping:
        stats["disjoint_meta"] += hit("meta")
        stats["disjoint_plus"] += hit("plus")
    by[hit("meta"), hit("plus")] += 1
    stats["oracle"] += len(set(act)) > 1
    stats["all_drop"] += act[1] != orig
    stats["switch_without_all_drop"] += act[1] == orig and len(set(act)) > 1
    for k in p:
        stats[k] += hit(k)
        if orig != 2:
            stats[k + ("_good" if orig == valid else "_bad")] += hit(k)
        stats[k + "_no_single"] += hit(k) and all(
            act[j + 1] == orig
            for j, (sub, t) in enumerate(r["ops"])
            if not sub and len(t) == 1
        )
        stats[k + "_rescued"] += hit(k) and act[1] == orig
    stats["instrumented_mismatch"] += menu[choice(r["check"])] != orig
    stats["repeat_mismatch"] += menu[choice(r["repeat"])] != orig
print("paired meta,plus", by)
print("counts", dict(stats))
