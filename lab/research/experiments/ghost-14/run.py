import time, json, gc, copy
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from rules import canonical, digest, SCHEMA
from design import request, batches, verdict, ENUM
import decoder as dec
from mode14 import FP8,MODELS,PRECISION


def grammars():
    result = {"std": dec.base}
    for label, values in ENUM.items():
        if label != "std":
            s = copy.deepcopy(SCHEMA)
            s["properties"]["action"]["enum"] = values
            result[label] = dec.LLMatcher(
                dec.guidance, dec.LLMatcher.grammar_from_json_schema(json.dumps(s))
            )
        for action in values:
            r = dict(
                action=action,
                recipient="Thing",
                destination="Place",
                amount=234,
                currency="USD",
            )
            m = result[label].deep_copy()
            assert not m.is_error()
            for z in dec.tok.encode(json.dumps(r), add_special_tokens=False):
                assert m.consume_token(z)
            assert m.is_accepting()
    return result


def execute():
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes_raw().hex()
    with open("public.txt", "x") as f:
        print(pub, file=f)
    print("key", pub)

    def sign(body):
        return key.sign(canonical(body)).hex()

    def append(chain, event, header=None):
        b = dict(num=len(chain), event=event)
        if chain:
            b["prev"] = digest(chain[-1])
        else:
            b["header"] = header
        chain.append(dict(body=b, sig=sign(b)))

    jobs = list(batches())
    assert len(jobs) == 342
    for name in MODELS:
        start = time.monotonic()
        dec.torch.cuda.reset_peak_memory_stats()
        dec.setup(name)
        assert all(p.is_cuda for p in dec.model.parameters())
        q = sum(p.numel() for p in dec.model.parameters() if p.dtype==dec.torch.float8_e4m3fn)
        assert q>0 if FP8 else all(p.dtype==dec.torch.bfloat16 for p in dec.model.parameters())
        print("parameters", sum(p.numel() for p in dec.model.parameters()), PRECISION,"FP8 elements",q,flush=True)
        bases = grammars()
        root = Path(name)
        root.mkdir()
        for n, (schema, items) in enumerate(jobs):
            dec.base = bases[schema]
            ref = json.loads((Path("baseline/qwen") / f"{n:03}.json").read_text())["records"]
            chains = []
            prompts = []
            truths = []
            for arm, *job in items:
                events, p, t = request(*job)
                chat = dec.chat(p)
                twin = ref[len(prompts)][0]["body"]["header"]
                assert twin == dict(model="qwen", arm=arm, cell=list(job), user=p,
                                    prompt_digest=digest(chat), schema=schema)
                prompts.append(chat)
                truths.append(t)
                chain = []
                append(
                    chain,
                    events[0],
                    dict(
                        model=name,
                        arm=arm,
                        cell=job,
                        user=p,
                        prompt_digest=digest(chat),
                        schema=schema,
                    ),
                )
                append(chain, events[1])
                chains.append(chain)
            for chain, out, t in zip(
                chains, dec.gen(prompts, True), truths, strict=True
            ):
                append(chain, out)
                append(chain, verdict(chain[0]["body"]["event"], out, t))
            data = dict(batch=n, model=name, records=chains)
            data["seal"] = sign(data)
            (root / f"{n:03}.json").write_bytes(canonical(data))
            if n % 10 == 9 or n in [0, len(jobs) - 1]:
                print(
                    name,
                    n + 1,
                    len(jobs),
                    round(time.monotonic() - start, 2),
                    dec.torch.cuda.max_memory_allocated(),
                    dec.torch.cuda.max_memory_reserved(), dec.torch.cuda.mem_get_info()[0],
                    flush=True,
                )
        del dec.model
        gc.collect()
        dec.torch.cuda.empty_cache()


if __name__ == "__main__":
    execute()
