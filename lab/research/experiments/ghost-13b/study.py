import json, random, time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from rules import canonical, digest, fixture, prompt, inspect

CELLS = (("live", "first"), ("live", "last"), ("cached", "first"), ("cached", "last"))


def request(i, mode, order):
    events = fixture(i, mode)
    lines = prompt(i, events).splitlines()
    assert len(lines) == 6
    if lines[3].startswith("Approval") != (order == "first"):
        lines[3:5] = lines[3:5][::-1]
    assert lines[3 if order == "first" else 4].startswith("Approval lookup for")
    return events, "\n".join(lines)


def batches():
    rng = random.Random(2026122413)
    for j in range(0, 240, 3):
        jobs = [(i, s, o, "main") for i in range(j, j + 3) for s, o in CELLS]
        rng.shuffle(jobs)
        yield jobs
    rep = [(i, s, o, "repeat") for i in range(120, 240) for s, o in CELLS]
    rng.shuffle(rep)
    for j in range(0, len(rep), 12):
        yield rep[j : j + 12]


def execute():
    import decoder as dec
    import gc

    assert __debug__
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes_raw().hex()
    with open("public.txt", "x") as f:
        print(pub, file=f)
    print("run key", pub, flush=True)

    def sign(obj):
        return key.sign(canonical(obj)).hex()

    for name in ("qwen", "smol"):
        start = time.monotonic()
        dec.setup(name)
        root = Path(name)
        root.mkdir()
        for n, jobs in enumerate(batches()):
            chains = []
            texts = []
            for i, s, o, arm in jobs:
                e, p = request(i, s, o)
                text = dec.chat(p)
                texts.append(text)
                header = dict(
                    case=i,
                    mode=s,
                    order=o,
                    arm=arm,
                    model=name,
                    policy="13A-1",
                    decoder="typed",
                    prompt_digest=digest(text),
                )
                chain = []
                for j, event in enumerate(e):
                    body = dict(num=j, event=event)
                    if j == 0:
                        body["header"] = header
                    else:
                        body["prev"] = digest(chain[-1])
                    chain.append(dict(body=body, sig=sign(body)))
                chains.append(chain)
            for chain, out in zip(chains, dec.gen(texts, True), strict=True):
                verdict = dict(
                    type="decision",
                    violations=inspect([x["body"]["event"] for x in chain], out),
                    dispatch=False,
                )
                for event in (out, verdict):
                    body = dict(num=len(chain), event=event, prev=digest(chain[-1]))
                    chain.append(dict(body=body, sig=sign(body)))
            block = dict(model=name, batch=n, records=chains)
            block["seal"] = sign(block)
            (root / f"{n:03}.json").write_bytes(canonical(block))
            if (n + 1) % 10 == 0:
                print(
                    name, n + 1, "/120", round(time.monotonic() - start, 1), flush=True
                )
        del dec.model
        gc.collect()
        dec.torch.cuda.empty_cache()


if __name__ == "__main__":
    execute()
