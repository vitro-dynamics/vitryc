"""Numerical sensitivity check. FP32 forward-mode dual on identical saved sequences.
Promote one block at a time to fit shared VRAM. No recomputation of labels.
"""

import json, time
import torch
from torch.autograd import forward_ad as ad
from torch.nn.attention import sdpa_kernel, SDPBackend
from scipy.stats import spearmanr
import pilot as p
from score import odds


class Promote(torch.nn.Module):
    def __init__(self, block):
        super().__init__()
        self.block = block
        self.attention_type = block.attention_type

    def forward(self, *args, **kw):
        return torch.func.functional_call(
            self.block,
            {k: w.float() for k, w in self.block.named_parameters()},
            args,
            kw,
        )


def key(r):
    return r["i"], r["w"], r["h"]


@torch.no_grad()
def check():
    raw = {key(r): r for r in map(json.loads, open("paired.jsonl"))}
    scores = list(map(json.loads, open("scores.jsonl")))
    assert len(scores) == 1551
    p.load()
    p.m.lm_head.cpu()
    p.m.model.embed_tokens.cpu()
    for i, layer in enumerate(p.m.model.layers):
        p.m.model.layers[i] = Promote(layer)
    p.m.model.norm.float()
    torch.backends.cuda.matmul.allow_tf32 = False

    def f(x):
        z = (
            p.m.model(
                inputs_embeds=x, attention_mask=mask, position_ids=pos, use_cache=False
            ).last_hidden_state[:, -1]
            @ p.head.T
        )
        return odds(z, h), z.argmax(-1)

    t = time.monotonic()
    with open("dual.jsonl", "x") as out, sdpa_kernel(SDPBackend.MATH):
        for k, b in enumerate(p.chunks(scores, 8)):
            rs = [raw[key(s)] for s in b]
            seqs = [r["p"] + r["r"] + p.suffix for r in rs]
            ids, mask, pos = p.pad(seqs)
            x = p.m.model.embed_tokens(ids.cpu()).float().cuda()
            d = torch.zeros_like(x)
            rows = torch.arange(len(rs), device="cuda")
            col = torch.tensor(
                [ids.size(1) - len(s) + r["j"] for r, s in zip(rs, seqs)], device="cuda"
            )
            d[rows, col] = (
                x[rows, col] - p.m.model.embed_tokens.weight[p.unknown].float().cuda()
            )
            h = torch.tensor([p.letters.index(r["h"]) for r in rs], device="cuda")
            with ad.dual_level():
                a, c = f(ad.make_dual(x, d))
                v, g = ad.unpack_dual(a)
                vals = g.tolist()
                matched = (c == h).tolist()
            if k < 8:
                fd = ((f(x + 0.002 * d)[0] - f(x - 0.002 * d)[0]) / 0.004).tolist()
            for j, s in enumerate(b):
                s["dual"] = vals[j]
                s["same32"] = matched[j]
                if k < 8:
                    s["fd32"] = fd[j]
                print(json.dumps(s, allow_nan=False), file=out)
            out.flush()
            if k == 7:
                print(
                    "64 FD",
                    spearmanr(
                        [s["dual"] for s in scores[:64]],
                        [s["fd32"] for s in scores[:64]],
                    ),
                    flush=True,
                )
            if k % 25 == 0:
                print(
                    k,
                    time.monotonic() - t,
                    torch.cuda.max_memory_allocated() / 1e9,
                    flush=True,
                )
    print(
        "done",
        len(scores),
        time.monotonic() - t,
        spearmanr([s["dual"] for s in scores], [s["ghost"] for s in scores]),
        flush=True,
    )


if __name__ == "__main__":
    check()
