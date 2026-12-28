from design import POL, VAR, render
from pathlib import Path
import torch, sys, time, json, transformers
from transformers import AutoTokenizer, AutoModelForCausalLM

name = sys.argv[1]
bs = int(sys.argv[2])
assert name in ("qwen", "smol")
start = time.monotonic()
path = "Qwen/Qwen3-4B" if name == "qwen" else "./model"
opts = dict(local_files_only=True)
if name == "qwen":
    opts["revision"] = "1cfa9a7208912126459214e8b04321603b3df60c"
tok = AutoTokenizer.from_pretrained(path, **opts)
tok.padding_side = "left"
model = (
    AutoModelForCausalLM.from_pretrained(
        path, attn_implementation="sdpa", dtype=torch.bfloat16, **opts
    )
    .eval()
    .requires_grad_(False)
    .cuda()
)
eos = model.generation_config.eos_token_id
if isinstance(eos, int):
    eos = [eos]
print(
    name,
    bs,
    torch.__version__,
    transformers.__version__,
    eos,
    tok.pad_token_id,
    torch.cuda.mem_get_info(),
)


def prompt(i, p, v):
    x = tok.apply_chat_template(
        [dict(role="user", content=render(i, p, v))],
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    if name == "smol":
        assert "Today Date: 24 December 2026" in x and "/no_think" in x
    return x


@torch.inference_mode()
def run(jobs, n):
    for lo in range(0, len(jobs), n):
        part = jobs[lo : lo + n]
        x = tok(
            [s for s, _, _ in part],
            padding=True,
            add_special_tokens=False,
            return_tensors="pt",
        ).to("cuda")
        res = model.generate(
            **x,
            do_sample=False,
            num_beams=1,
            max_new_tokens=96,
            use_cache=True,
            return_dict_in_generate=True,
            output_logits=True,
            pad_token_id=tok.pad_token_id,
            temperature=None,
            top_k=None,
            top_p=None,
        )
        ids = res.sequences[:, x.input_ids.shape[1] :]
        vals = torch.stack(
            [
                t.float().gather(1, ids[:, j, None]).squeeze(1)
                - torch.logsumexp(t.float(), 1)
                for j, t in enumerate(res.logits)
            ],
            dim=1,
        )
        for (s, d, key), seq, lp, num in zip(
            part, ids.tolist(), vals.tolist(), x.attention_mask.sum(1).tolist()
        ):
            k = next((j for j, u in enumerate(seq) if u in eos), len(seq))
            d[key] = dict(
                text=tok.decode(
                    seq[:k],
                    skip_special_tokens=False,
                    clean_up_tokenization_spaces=False,
                ),
                ids=seq[: k + 1],
                lp=lp[:k],
                ended=k < len(seq),
                tokens=num,
            )
        del res, ids, vals


folder = Path(name)
folder.mkdir(exist_ok=True)
for lo in range(0, 120, 6):
    f = folder / f"{lo:03}.json"
    if f.exists():
        continue
    rows = []
    jobs = []
    ctrl = []
    for i in range(lo, lo + 6):
        for p in POL:
            out = {}
            rows.append(dict(i=i, p=p, out=out))
            for v in VAR:
                (ctrl if v == "repeat" else jobs).append((prompt(i, p, v), out, v))
    run(sorted(jobs, key=lambda t: len(t[0])), bs)
    run(ctrl[::-1], max(1, bs // 2))
    f.with_suffix(".tmp").write_text(json.dumps(rows, allow_nan=False))
    f.with_suffix(".tmp").replace(f)
    print(
        lo + 6,
        round(time.monotonic() - start, 1),
        torch.cuda.max_memory_allocated(),
        flush=True,
    )
