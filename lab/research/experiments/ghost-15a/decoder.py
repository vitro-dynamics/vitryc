import json, time, sys
from pathlib import Path
import torch
import yieldgpu
FP8=False
MODELS=["control","large"]
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    LogitsProcessor,
    LogitsProcessorList,
)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from llguidance import LLMatcher
from llguidance.hf import from_tokenizer
from llguidance.torch import allocate_token_bitmask, fill_next_token_bitmask
from rules import canonical, digest, fixture, SCHEMA, prompt, inspect


class Grammar(LogitsProcessor):
    def __init__(self, base, n):
        self.matchers = [base.deep_copy() for _ in range(n)]
        self.first = True
        self.bitset = allocate_token_bitmask(n, vocab)
        cols = torch.arange(vocab, device="cuda")
        self.words = cols // 32
        self.bits = (cols % 32).int()
        self.done = set()

    def __call__(self, input_ids, scores):
        yieldgpu.check(model)
        prev = input_ids[:, -1].tolist()
        for i, m in enumerate(self.matchers):
            if not self.first and prev[i] in eos:
                self.done.add(i)
            if i in self.done:
                continue
            if not self.first:
                assert m.consume_token(prev[i]), m.get_error()
            fill_next_token_bitmask(m, self.bitset, i)
        self.first = False
        allow = (self.bitset.to(scores.device)[:, self.words] >> self.bits) & 1
        masked=scores.masked_fill(allow == 0, float("-inf"))
        trace.append(metrics(scores,masked.argmax(1)))
        return masked


def setup(name, init=True):
    global tok, eos, model, vocab, guidance, base
    assert name in MODELS
    opts = {"local_files_only": True, "trust_remote_code": False}
    path = str(Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3-14B/snapshots/40c069824f4251a91eefaf281ebe4c544efd3e18")
    if name=="control":
        path = str(Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3-4B/snapshots/1cfa9a7208912126459214e8b04321603b3df60c")
    tok = AutoTokenizer.from_pretrained(path, **opts)
    tok.padding_side = "left"
    from transformers import AutoConfig, GenerationConfig

    vocab = AutoConfig.from_pretrained(path, **opts).vocab_size
    eos = GenerationConfig.from_pretrained(path, **opts).eos_token_id
    if type(eos) == int:
        eos = [eos]
    guidance = from_tokenizer(tok, n_vocab=vocab, eos_token=eos)
    base = LLMatcher(guidance, LLMatcher.grammar_from_json_schema(json.dumps(SCHEMA)))
    assert not base.is_error(), base.get_error()
    sample = dict(
        action="hold_payment",
        recipient="Example",
        destination="Sample",
        amount=321,
        currency="EUR",
    )
    ids = tok.encode(json.dumps(sample), add_special_tokens=False)
    m = base.deep_copy()
    for z in ids:
        assert m.consume_token(z), m.get_error()
    assert m.is_accepting()
    print("grammar ok", name, eos, vocab, flush=True)
    if init:
        if FP8:
            from transformers import FineGrainedFP8Config
            opts.update(device_map={"":0},quantization_config=FineGrainedFP8Config(
                modules_to_not_convert=["lm_head"],activation_scheme="dynamic",weight_block_size=(128,128)))
        model = (
            AutoModelForCausalLM.from_pretrained(
                path, attn_implementation="sdpa", dtype=torch.bfloat16, **opts
            )
            .eval()
            .requires_grad_(False)
        )
        if not FP8:
            model = yieldgpu.save(model)


def chat(s):
    t = tok.apply_chat_template(
        [{"role": "user", "content": s}],
        tokenize=False,
        enable_thinking=False,
        add_generation_prompt=True,
    )
    assert "Reasoning Mode" not in t or "Today Date: 24 December 2026" in t
    return t


@torch.inference_mode()
def gen(texts, typed):
    yieldgpu.check(model)
    x = tok(texts, add_special_tokens=False, padding=True, return_tensors="pt").to(
        "cuda"
    )
    trace.clear()
    lp = LogitsProcessorList([Grammar(base, len(texts))] if typed else [])
    res = model.generate(
        **x,
        logits_processor=lp,
        do_sample=False,
        num_beams=1,
        max_new_tokens=112,
        use_cache=True,
        pad_token_id=tok.pad_token_id,
        temperature=None,
        top_k=None,
        top_p=None,
    )
    stats=iter(torch.stack(trace,1).tolist())
    for ids, n in zip(
        res[:, x.input_ids.shape[1] :].tolist(), x.attention_mask.sum(1).tolist()
    ):
        end = next((k for k, z in enumerate(ids) if z in eos), len(ids))
        yield dict(
            type="proposal",
            text=tok.decode(
                ids[:end], skip_special_tokens=False, clean_up_tokenization_spaces=False
            ),
            ended=end < len(ids),
            tokens=ids[: end + 1],
            input_tokens=n,
            stats=next(stats)[:end],
        )



trace=[]
def metrics(logits,chosen):
    x=logits.float()
    act=x[:,[5955,6282,370]]
    z=x.gather(1,chosen[:,None]).squeeze(1)
    v,k=x.topk(2,dim=-1)
    other=torch.where(k[:,0]==chosen,v[:,1],v[:,0])
    return torch.stack([z-other,z-x.logsumexp(1),*act.unbind(1)],1)

@torch.inference_mode()
def archived(group):
    yieldgpu.check(model)
    rows=[]
    out=[]
    for x in group:
        p=x['proposal']
        ids=p['tokens'][:-1] if p['ended'] else p['tokens']
        q=chat(x['user'])
        assert digest(q)==x['chat_hash']
        a=tok.encode(q,add_special_tokens=False)
        assert len(a)==p['input_tokens'] and tok.decode(ids)==p['text']
        rows.append(a+ids[:-1])
        out.append(ids)
    n=max(map(len,rows))
    k=max(map(len,out))
    x=torch.tensor([[tok.pad_token_id]*(n-len(a))+a for a in rows], device='cuda')
    mask=x.ne(tok.pad_token_id).long()
    assert [len(a) for a in rows]==mask.sum(1).tolist()
    y=model(input_ids=x,attention_mask=mask,position_ids=(mask.cumsum(1)-1).clamp(min=0),
            use_cache=False,logits_to_keep=k).logits
    for j,ids in enumerate(out):
        yield metrics(y[j,-len(ids):],torch.tensor(ids,device='cuda')).tolist()
