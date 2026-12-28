from cases import MASKS, POLICIES, make, prompt
from transformers import AutoTokenizer, AutoModelForCausalLM
from pathlib import Path
import torch, time, json, os

name = "Qwen/Qwen3-4B"
revision = "1cfa9a7208912126459214e8b04321603b3df60c"
tok = AutoTokenizer.from_pretrained(name, revision=revision)


def chat(s):
    return tok.apply_chat_template(
        [{"role": "user", "content": s}],
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )


def enc(s):
    return tok.encode(chat(s), add_special_tokens=False)


def line_spans(r, p):
    s = chat(prompt(r, p))
    x = tok(s, add_special_tokens=False, return_offsets_mapping=True)
    spans = []
    for line in r["lines"]:
        start = s.index(line)
        end = start + len(line) + 1
        js = [j for j, (a, b) in enumerate(x.offset_mapping) if b > start and a < end]
        assert tok.decode(x.input_ids[js[0] : js[-1] + 1]) == line + "\n"
        spans.append((js[0], js[-1] + 1))
    return x.input_ids, spans


def load():
    global model, embed, head
    m = (
        AutoModelForCausalLM.from_pretrained(
            name, revision=revision, dtype=torch.bfloat16, attn_implementation="sdpa"
        )
        .eval()
        .requires_grad_(False)
    )
    embed = m.model.embed_tokens
    letters = [tok.encode(c, add_special_tokens=False) for c in "AB"]
    assert all(len(x) == 1 for x in letters)
    head = m.lm_head.weight[[v[0] for v in letters]].float().cuda()
    model = m.model
    model.embed_tokens = None
    model.cuda()
    print("loaded", torch.cuda.mem_get_info(), flush=True)


@torch.inference_mode()
def calc(jobs, bs):
    for k in range(0, len(jobs), bs):
        block = jobs[k : k + bs]
        n = max(len(x) for x, _, _, _ in block)
        ids = torch.tensor(
            [[tok.pad_token_id] * (n - len(x)) + x for x, _, _, _ in block]
        )
        mask = ids.ne(tok.pad_token_id).long()
        pos = (mask.cumsum(1) - 1).clamp(min=0)
        for row, (x, sp, _, _) in enumerate(block):
            pad = n - len(x)
            for a, b in sp:
                mask[row, pad + a : pad + b] = 0
        v = (
            model(
                inputs_embeds=embed(ids).cuda(),
                attention_mask=mask.cuda(),
                position_ids=pos.cuda(),
                use_cache=False,
            )
            .last_hidden_state[:, -1]
            .float()
        )
        for (_, _, out, j), zz in zip(block, (v @ head.T).tolist()):
            out[j] = zz


def jobs_for(i):
    r = make(i)
    jobs = []
    control = []
    r["scores"] = {}
    for p in POLICIES:
        store = r["scores"][p] = {}
        ids, spans = line_spans(r, p)
        for kind in ["delete", "reverse", "hide"] if i < 12 else ["delete"]:
            out = store[kind] = [None] * 64
            for j, removed in enumerate(MASKS):
                if kind == "hide":
                    x = ids
                    sp = [spans[t] for t in removed]
                    assert len(x) - sum(b - a for a, b in sp) == len(
                        enc(prompt(r, p, removed))
                    )
                else:
                    x = enc(prompt(r, p, removed, kind == "reverse"))
                    sp = []
                jobs.append((x, sp, out, j))
        out = store["repeat"] = {}
        for k in range(7):
            cand = [j for j, t in enumerate(MASKS) if len(t) == k]
            j = cand[i % len(cand)]
            control.append((enc(prompt(r, p, MASKS[j])), [], out, j))
    return r, jobs, control


def main():
    start = time.monotonic()
    load()
    for first in range(0, 48, 3):
        path = Path("blocks") / f"{first:02}.json"
        if path.exists():
            continue
        rows = []
        jobs = []
        ctrl = []
        for i in range(first, first + 3):
            r, a, b = jobs_for(i)
            rows.append(r)
            jobs.extend(a)
            ctrl.extend(b)
        jobs.sort(key=lambda x: len(x[0]))
        calc(jobs, 6)
        calc(ctrl[::-1], 3)
        with path.with_suffix(".tmp").open("w") as f:
            json.dump(rows, f)
        os.replace(path.with_suffix(".tmp"), path)
        print(
            "block",
            first,
            "jobs",
            len(jobs),
            len(ctrl),
            "max length",
            len(jobs[-1][0]),
            "elapsed",
            round(time.monotonic() - start, 2),
            flush=True,
        )
    print("peak", torch.cuda.max_memory_allocated(), flush=True)


if __name__ == "__main__":
    main()
