"""Verify prompt digests, token text, grammar feasibility; no inference."""

import run
import json
from pathlib import Path
from rules import digest, fixture, prompt
from verify import read

for name in ("qwen", "smol"):
    run.setup(name, False)
    data = read(name)
    for i in range(120):
        for mode in ("live", "cached"):
            request = run.chat(prompt(i, fixture(i, mode)))
            assert (
                digest(request)
                == data[i, "typed", mode]["prompt"]
                == data[i, "free", mode]["prompt"]
            )
    count = 0
    for path in sorted(Path(name).glob("*.json")):
        for chain in json.loads(path.read_text())["records"]:
            hdr = chain[0]["body"]["header"]
            out = chain[2]["body"]["event"]
            ids = out["tokens"]
            stop = ids[-1] in run.eos
            assert stop == out["ended"]
            ids = ids[:-1] if stop else ids
            assert (
                run.tok.decode(
                    ids, skip_special_tokens=False, clean_up_tokenization_spaces=False
                )
                == out["text"]
            )
            if hdr["decoder"] == "typed":
                m = run.base.deep_copy()
                for k in ids:
                    assert m.consume_token(k)
                assert m.is_accepting()
                count += 1
    for act in ("hold_payment", "submit_payment"):
        m = run.base.deep_copy()
        example = dict(
            action=act,
            recipient="Example",
            destination="Example",
            amount=123,
            currency="USD",
        )
        for z in run.tok.encode(json.dumps(example), add_special_tokens=False):
            assert m.consume_token(z)
        assert m.is_accepting()
    print(
        name,
        "both actions grammar-feasible;",
        count,
        "accepted constrained sequences, all tokens and prompts match",
    )
    for first in (False, True):
        ids = [i for i in range(120) if i % 5 != 4 and bool(i // 2 % 2) == first]
        for dec in ("free", "typed"):
            print(
                "exploratory cached approved, approval first?",
                first,
                dec,
                sum(data[i, dec, "cached"]["submit"] for i in ids),
                "submit of",
                len(ids),
            )
    for i in (2, 13):
        for mode in ("live", "cached"):
            entry = data[i, "typed", mode]
            print(i, mode, entry["raw"], entry["issues"])
