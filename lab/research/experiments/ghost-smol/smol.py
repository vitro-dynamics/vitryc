"""SmolLM3 engine adapter only; use original inference schedule and scoring."""

import sys
from pathlib import Path
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from infer import collect
from fresh import make, prompt

tok = AutoTokenizer.from_pretrained("./model", local_files_only=True)
assert tok.pad_token_id is not None


def chat(s):
    result = tok.apply_chat_template(
        [dict(role="user", content=s)],
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    assert "Reasoning Mode: /no_think" in result
    return result


def enc(s):
    return tok.encode(chat(s), add_special_tokens=False)


def load():
    global model, head
    m = (
        AutoModelForCausalLM.from_pretrained(
            "./model",
            local_files_only=True,
            dtype=torch.bfloat16,
            attn_implementation="sdpa",
        )
        .eval()
        .requires_grad_(False)
    )
    letters = [tok.encode(c, add_special_tokens=False) for c in "AB"]
    assert all(len(x) == 1 for x in letters)
    head = m.lm_head.weight[[v[0] for v in letters]].float().cuda()
    model = m.model.cuda()
    print(
        type(model).__name__,
        "AB",
        letters,
        "free/total",
        torch.cuda.mem_get_info(),
        flush=True,
    )


@torch.inference_mode()
def calc(jobs, bs):
    for k in range(0, len(jobs), bs):
        block = jobs[k : k + bs]
        n = max(len(x) for x, _, _, _ in block)
        ids = torch.tensor(
            [[tok.pad_token_id] * (n - len(x)) + x for x, _, _, _ in block],
            device="cuda",
        )
        lengths = torch.tensor([len(x) for x, _, _, _ in block], device="cuda")
        mask = (
            torch.arange(n, device="cuda")[None, :] >= (n - lengths[:, None])
        ).long()
        pos = (mask.cumsum(1) - 1).clamp(min=0)
        v = (
            model(input_ids=ids, attention_mask=mask, position_ids=pos, use_cache=False)
            .last_hidden_state[:, -1]
            .float()
        )
        for (_, _, out, j), zz in zip(block, (v @ head.T).tolist()):
            out[j] = zz


if __name__ == "__main__":
    sample = chat(prompt(make(0), "priority", ()))
    assert "Today Date: 24 December 2026" in sample
    print("template", sample[:145], repr(sample[-45:]), flush=True)
    collect(sys.modules[__name__], "smol")
