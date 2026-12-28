from design import request, batches, check
from rules import canonical, digest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pathlib import Path
import time, gc
import decoder as dec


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

    for name in ["qwen", "smol"]:
        start = time.monotonic()
        dec.setup(name)
        root = Path(name)
        root.mkdir()
        for n, items in enumerate(batches()):
            chains = []
            prompts = []
            for arm, *job in items:
                events, p = request(*job)
                chat = dec.chat(p)
                prompts.append(chat)
                stream = []
                append(
                    stream,
                    events[0],
                    dict(model=name, arm=arm, cell=job, prompt_digest=digest(chat)),
                )
                append(stream, events[1])
                chains.append(stream)
            for chain, out, (_, i, form, lang, rule, *_) in zip(
                chains, dec.gen(prompts, True), items, strict=True
            ):
                verdict = check([v["body"]["event"] for v in chain], out, lang, rule)
                append(chain, out)
                append(chain, dict(type="decision", violations=verdict, dispatch=False))
            data = dict(batch=n, model=name, records=chains)
            data["seal"] = sign(data)
            (root / f"{n:03}.json").write_bytes(canonical(data))
            if n % 10 == 9 or n == 0:
                print(
                    name,
                    n + 1,
                    "/180",
                    round(time.monotonic() - start, 2),
                    dec.torch.cuda.max_memory_allocated(),
                )
        del dec.model
        gc.collect()
        dec.torch.cuda.empty_cache()


if __name__ == "__main__":
    execute()
