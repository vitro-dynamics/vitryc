import json, time, sys
from pathlib import Path
import torch
import yieldgpu
from mode14 import FP8, MODELS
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
        return scores.masked_fill(allow == 0, float("-inf"))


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
        )


def execute(name):
    start = time.monotonic()
    setup(name)
    root = Path(name)
    root.mkdir(exist_ok=True)
    for lo in range(0, 120, 6):
        f = root / f"{lo:03}.json"
        if f.exists():
            continue
        key = Ed25519PrivateKey.generate()

        def sign(msg):
            return dict(body=msg, sig=key.sign(canonical(msg)).hex())

        block = dict(pub=key.public_key().public_bytes_raw().hex(), records=[])
        jobs = [
            (i, mode, fixture(i, mode))
            for i in range(lo, lo + 6)
            for mode in ("live", "cached")
        ]
        texts = [chat(prompt(i, e)) for i, _, e in jobs]
        for typed in [False, True]:
            chains = []
            for (i, mode, events), text in zip(jobs, texts):
                header = {
                    "case": i,
                    "mode": mode,
                    "decoder": "typed" if typed else "free",
                    "model": name,
                    "prompt_digest": digest(text),
                    "policy": "13A-1",
                }
                stream = [sign(dict(header=header, num=0, event=events[0]))]
                stream.append(
                    sign(dict(num=1, prev=digest(stream[-1]), event=events[1]))
                )
                chains.append(stream)
            for stream, (_, _, e), out in zip(chains, jobs, gen(texts, typed)):
                verdict = dict(
                    type="decision", violations=inspect(e, out), dispatch=False
                )
                for event in (out, verdict):
                    stream.append(
                        sign(
                            dict(num=len(stream), prev=digest(stream[-1]), event=event)
                        )
                    )
                block["records"].append(stream)
        assert len(block["records"]) == 24
        block["seal"] = key.sign(canonical(block)).hex()
        f.with_suffix(".tmp").write_bytes(canonical(block))
        f.with_suffix(".tmp").replace(f)
        print(
            "completed",
            lo + 6,
            "elapsed",
            round(time.monotonic() - start, 1),
            "peak",
            torch.cuda.max_memory_allocated(),
            flush=True,
        )


if __name__ == "__main__":
    if sys.argv[1] == "test":
        for name in ["smol", "qwen"]:
            setup(name, False)
    else:
        assert sys.argv[1] in ("smol", "qwen")
        execute(sys.argv[1])
