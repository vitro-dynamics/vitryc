"""Source scores on the full prompt only. No control outcomes or follow-ups as inputs."""

import time, json, torch
from transformers.models.qwen3.modeling_qwen3 import apply_rotary_pos_emb, repeat_kv
import run as p


def inputs(rs):
    seqs = [r["ids"] for r in rs]
    ids, mask, pos = p.batch(seqs)
    tags = torch.zeros((len(rs), ids.size(1), 4), device="cuda")
    for b, r in enumerate(rs):
        offset = ids.size(1) - len(seqs[b])
        for d, (l, h) in enumerate(r["span"]):
            tags[b, offset + l : offset + h, d] = 1.0
    return ids, mask, pos, tags


@torch.no_grad()
def paths(rs):
    ids, mask, pos, tags = inputs(rs)
    n = ids.shape[1]
    ident = torch.eye(n, device="cuda")
    allowed = torch.ones_like(ident, dtype=torch.bool).tril()
    valid = allowed[None, None, :, :] & mask[:, None, None, :].bool()
    last = []
    rollout = best = tags

    def hook(layer, args, kw):
        nonlocal rollout, best
        x = kw["hidden_states"]
        shape = (*x.shape[:2], -1, layer.head_dim)
        q = layer.q_norm(layer.q_proj(x).view(shape)).transpose(1, 2)
        k = layer.k_norm(layer.k_proj(x).view(shape)).transpose(1, 2)
        q, k = apply_rotary_pos_emb(q, k, *kw["position_embeddings"])
        k = repeat_kv(k, layer.num_key_value_groups)
        z = (q @ k.transpose(-1, -2)).float() * layer.scaling
        a = z.masked_fill(~valid, -torch.inf).softmax(-1).nan_to_num().mean(1)
        last.append((a[:, -1:, :] @ tags).squeeze(1))
        t = (a + ident) * 0.5
        rollout = t @ rollout
        best = (t[:, :, :, None] * best[:, None, :, :]).amax(2)

    handles = [
        b.self_attn.register_forward_pre_hook(hook, with_kwargs=True)
        for b in p.m.model.layers
    ]
    try:
        z = (
            p.m.model(ids, attention_mask=mask, position_ids=pos, use_cache=False)
            .last_hidden_state[:, -1]
            .float()
            @ p.head[:3].T
        )
    finally:
        for h in handles:
            h.remove()
    assert len(last) == len(p.m.model.layers)
    return dict(
        path=best[:, -1],
        rollout=rollout[:, -1],
        attention=torch.stack(last[-4:]).mean(0),
        recalc=z,
    )


def grads(rs):
    ids, mask, pos, tags = inputs(rs)
    x = p.m.model.embed_tokens(ids).detach().requires_grad_()
    z = (
        p.m.model(
            inputs_embeds=x, attention_mask=mask, position_ids=pos, use_cache=False
        )
        .last_hidden_state[:, -1]
        .float()
        @ p.head[:3].T
    )
    a = torch.tensor([r["pick"] for r in rs], device="cuda")
    other = torch.arange(3, device="cuda")[None, :] != a[:, None]
    odds = z.gather(1, a[:, None]).flatten() - z.masked_fill(
        ~other, -torch.inf
    ).logsumexp(-1)
    odds.sum().backward()
    g = x.grad.float()
    dot = (x.detach().float() * g).sum(2)
    return dict(
        norm=(g.square().sum(2)[:, None] @ tags).squeeze(1).sqrt(),
        signed=(dot[:, None] @ tags).squeeze(1),
        tokenabs=(dot.abs()[:, None] @ tags).squeeze(1),
        gradz=z.detach(),
    )


def run():
    rs = []
    for r in map(json.loads, open("tables.jsonl")):
        z = r["table"]["15"]
        rs.append(
            dict(
                i=r["i"],
                flip=r["flip"],
                ids=r["ids"],
                span=r["span"],
                pick=z.index(max(z)),
            )
        )
    rs.sort(key=lambda r: len(r["ids"]))
    p.load()
    assert not p.m.config.attention_dropout and not p.m.model.has_sliding_layers
    p.m.gradient_checkpointing_enable(
        gradient_checkpointing_kwargs={"use_reentrant": True}
    )
    times = [0.0, 0.0]
    with open("meters.jsonl", "x") as out:
        for b in range(0, len(rs), 8):
            group = rs[b : b + 8]
            scores = {}
            for u, fn in enumerate((paths, grads)):
                p.m.train(bool(u))
                torch.cuda.synchronize()
                t = time.monotonic()
                values = fn(group)
                scores.update({k: a.tolist() for k, a in values.items()})
                times[u] += time.monotonic() - t
            for j, r in enumerate(group):
                v = dict(i=r["i"], flip=r["flip"])
                v.update({k: a[j] for k, a in scores.items()})
                print(json.dumps(v, allow_nan=False), file=out)
            out.flush()
            if b % 80 == 0:
                print(b, times, torch.cuda.max_memory_allocated() / 1e9, flush=True)
    print("done", times, flush=True)


if __name__ == "__main__":
    run()
