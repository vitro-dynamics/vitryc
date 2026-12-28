import time, json, torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from transformers.models.qwen3.modeling_qwen3 import apply_rotary_pos_emb, repeat_kv
from cases import case, options, prompt
from collections import defaultdict
from statistics import median

name = "Qwen/Qwen3-4B"
rev = "1cfa9a7208912126459214e8b04321603b3df60c"
tok = AutoTokenizer.from_pretrained(name, revision=rev)


def encode(r, op=None):
    s = prompt(r, op) if op else prompt(r)
    chat = tok.apply_chat_template(
        [dict(role="user", content=s)],
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    x = tok(chat, return_offsets_mapping=op is None, add_special_tokens=False)
    if op is None:
        spans = []
        for j, d in enumerate(r["docs"]):
            l = chat.index(f"#{j} ")
            h = chat.index("\n", l)
            ii = [p for p, (a, b) in enumerate(x.offset_mapping) if a < h and b > l]
            k = ii[-1]
            assert tok.decode([x.input_ids[k]]).strip() == r["routes"][d[3]]
            spans.append((ii[0], k + 1))
        r["spans"] = spans
    return x.input_ids


def rift(graph):
    # Rows are query positions, columns are source positions.
    b, n, _ = graph[0].shape
    d = graph[0].new_full((b, n), torch.inf)
    d[:, -1] = 0
    for a in reversed(graph):
        a.diagonal(dim1=-2, dim2=-1).add_(1)
        d = (2 / a + d[:, :, None]).amin(dim=1)
    return d.reciprocal()


@torch.inference_mode()
def score(xs, probe):
    n = max(map(len, xs))
    ids = torch.tensor(
        [[tok.pad_token_id] * (n - len(x)) + x for x in xs], device="cuda"
    )
    mask = ids.ne(tok.pad_token_id).long()
    pos = (mask.cumsum(1) - 1).clamp(min=0)
    graph = []
    handles = []
    if probe:
        valid = (
            torch.ones((n, n), device="cuda", dtype=torch.bool).tril()[None, None]
            & mask[:, None, None, :].bool()
        )

        def hook(layer, args, kw):
            x = kw["hidden_states"]
            shape = (*x.shape[:2], -1, layer.head_dim)
            q = layer.q_norm(layer.q_proj(x).view(shape)).transpose(1, 2)
            k = layer.k_norm(layer.k_proj(x).view(shape)).transpose(1, 2)
            q, k = apply_rotary_pos_emb(q, k, *kw["position_embeddings"])
            k = repeat_kv(k, layer.num_key_value_groups)
            z = (q @ k.transpose(-1, -2)).float().mul_(layer.scaling)
            a = z.masked_fill_(~valid, -torch.inf).softmax(-1).nan_to_num_().mean(1)
            graph.append(a)

        handles = [
            b.self_attn.register_forward_pre_hook(hook, with_kwargs=True)
            for b in m.model.layers
        ]
    try:
        z = (
            m.model(ids, attention_mask=mask, position_ids=pos, use_cache=False)
            .last_hidden_state[:, -1]
            .float()
            @ head.T
        )
    finally:
        for h in handles:
            h.remove()
    if probe:
        assert len(graph) == len(m.model.layers)
        a = rift(graph).tolist()
        return z.tolist(), [v[-len(x) :] for v, x in zip(a, xs)]
    return z.tolist(), None


def run():
    global m, head
    start = time.monotonic()
    rows = [case(i) for i in range(768)]
    pool = defaultdict(list)
    for r in rows:
        r["ops"] = options(r)
        r["xs"] = [encode(r)] + [encode(r, op) for op in r["ops"]]
        r["lengths"] = list(map(len, r["xs"]))
        r["out"] = [None] * len(r["xs"])
        pool[r["n"]].append(r)
    print(
        "encoded",
        time.monotonic() - start,
        [
            (n, sum(len(r["xs"]) for r in rs), max(r["lengths"][0] for r in rs))
            for n, rs in pool.items()
        ],
        flush=True,
    )
    m = (
        AutoModelForCausalLM.from_pretrained(
            name,
            revision=rev,
            dtype=torch.bfloat16,
            device_map={"": "cuda"},
            attn_implementation="sdpa",
        )
        .eval()
        .requires_grad_(False)
    )
    keys = [tok.encode(c, add_special_tokens=False) for c in "ABC"]
    assert all(len(x) == 1 for x in keys)
    head = m.lm_head.weight[[x[0] for x in keys]].float()
    print("loaded", torch.cuda.mem_get_info(), flush=True)
    bs = 6
    timings = open("times.jsonl", "x")
    save = open("results.jsonl", "x")
    for n, rs in pool.items():
        fs = sorted([(r, 0) for r in rs], key=lambda p: p[0]["lengths"][0])
        for probe in (False, True):
            score([r["xs"][0] for r, k in fs[-bs:]], probe)
        for mode in ("full", "rift", "repeat", "ops"):
            if mode == "ops":
                jobs = sorted(
                    [(r, j) for r in rs for j in range(1, len(r["xs"]))],
                    key=lambda x: x[0]["lengths"][x[1]],
                )
            else:
                jobs = fs if mode != "repeat" else list(reversed(fs[1:] + fs[:1]))
            tt = []
            for p in range(0, len(jobs), bs):
                block = jobs[p : p + bs]
                xs = [r["xs"][j] for r, j in block]
                t = time.monotonic()
                zz, aa = score(xs, mode == "rift")
                elapsed = (time.monotonic() - t) * 1000 / len(block)
                tt.append(elapsed)
                print(
                    json.dumps([n, mode, max(map(len, xs)), len(block), elapsed]),
                    file=timings,
                )
                for k, ((r, j), z) in enumerate(zip(block, zz)):
                    if mode == "repeat":
                        r["repeat"] = z
                    elif mode == "rift":
                        r["check"] = z
                        r["flow"] = aa[k]
                    else:
                        r["out"][j] = z
            timings.flush()
            print(
                n,
                mode,
                len(jobs),
                "median ms",
                round(median(tt), 3),
                "total elapsed",
                round(time.monotonic() - start, 1),
                flush=True,
            )
        for r in rs:
            del r["xs"]
            assert all(r["out"]) and all(x > 0 for x in r["flow"])
            print(json.dumps(r), file=save)
        save.flush()
    print("peak GB", torch.cuda.max_memory_allocated() / 1e9)


if __name__ == "__main__":
    run()
