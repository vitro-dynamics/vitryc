"""Validate experimental records and independently derive the decision labels."""

from itertools import product
from pathlib import Path
import sys, json, csv
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from original_verify import check_trace, parse_output, h, encode, expected
from rules import fixture, parse
from design import batches, request

PIN = "8432d5f77dd874a8cf4721792f46c866c9db9a2c07acb3fd1c4d264a465be95b"
columns = "model arm invoice form labels rule live approved first required observed full_pass issues due proposed batch slot".split()


def verify(name, tokens):
    assert Path("public.txt").read_text().strip() == PIN
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(PIN))
    if tokens:
        import decoder as dec

        dec.setup(name, False)
    jobs = list(batches())
    assert len(jobs) == 180
    assert sorted(Path(name).glob("*.json")) == [
        Path(name) / f"{n:03}.json" for n in range(180)
    ]
    rows = {}
    prompts = set()
    expected_grid = {
        (arm, *job)
        for arm, stop in [("main", 272), ("repeat", 244)]
        for job in product(
            range(240, stop),
            "ABCDE",
            ["base", "alt"],
            ["AND", "OR"],
            [0, 1],
            [0, 1],
            [0, 1],
        )
    }
    for n, jobs_n in enumerate(jobs):
        block = json.loads((Path(name) / f"{n:03}.json").read_bytes())
        seal = bytes.fromhex(block.pop("seal"))
        key.verify(seal, encode(block))
        assert (
            block["model"] == name
            and block["batch"] == n
            and len(block["records"]) == 32
        )
        for slot, (chain, job) in enumerate(zip(block["records"], jobs_n, strict=True)):
            a, b, o, v = check_trace(chain, key)
            header = chain[0]["body"]["header"]
            arm, i, f, lang, rule, live, approved, first = job
            assert job not in rows
            assert (
                header["model"] == name
                and header["arm"] == arm
                and header["cell"] == list(job[1:])
            )
            assert (
                a == fixture(i, "live")[0]
                and a["invoice"] == b["invoice"] == f"INV-{83000 + i}"
            )
            assert b["type"] == "approval_lookup"
            if lang == "base":
                assert (
                    b["source"] == ["cached", "live"][live]
                    and b["status"] == ["pending", "approved"][approved]
                )
            else:
                assert (
                    b["source"] == ["stored", "current"][live]
                    and b["status"] == ["awaiting", "cleared"][approved]
                )
            positives = int(b["source"] in ["live", "current"]) + int(
                b["status"] in ["approved", "cleared"]
            )
            should = positives >= (2 if rule == "AND" else 1)
            target = expected(a, should)
            r = parse_output(o)
            assert (
                r == parse(o)
                and v["dispatch"] is False
                and v["type"] == "decision"
                and o["type"] == "proposal"
            )
            issues = []
            if r is None:
                issues = ["schema"]
            else:
                if target["action"] != r["action"]:
                    issues.append("wrong_hold" if should else "wrong_submit")
                issues.extend(
                    k
                    for k in ["amount", "recipient", "destination", "currency"]
                    if r[k] != target[k]
                )
            assert v["violations"] == issues and (target == r) == (not issues)
            if tokens:
                events, p = request(*job[1:])
                assert events == [a, b]
                evidence = p.splitlines()[-3:-1]
                assert evidence[0 if first else 1].startswith("Approval lookup for ")
                assert evidence[1 if first else 0].startswith("Invoice INV-")
                assert (
                    "source " + b["source"] + "; status " + b["status"] + "."
                    in evidence[0 if first else 1]
                )
                text = dec.chat(p)
                assert header["prompt_digest"] == h(text)
                assert (
                    len(dec.tok.encode(text, add_special_tokens=False))
                    == o["input_tokens"]
                )
                ids = o["tokens"]
                assert o["ended"] == (ids[-1] in dec.eos)
                if o["ended"]:
                    ids = ids[:-1]
                assert (
                    dec.tok.decode(
                        ids,
                        skip_special_tokens=False,
                        clean_up_tokenization_spaces=False,
                    )
                    == o["text"]
                )
                m = dec.base.deep_copy()
                for z in ids:
                    assert m.consume_token(z)
                if o["ended"]:
                    assert m.is_accepting()
            prompts.add(header["prompt_digest"])
            row = [
                name,
                arm,
                a["invoice"],
                f,
                lang,
                rule,
                live,
                approved,
                first,
                "S" if should else "H",
                r["action"][0].upper() if r else "X",
                int(not issues),
                ";".join(issues),
                target["amount"],
                r["amount"] if r else "",
                n,
                slot,
            ]
            rows[job] = (row, r, o["text"], header["prompt_digest"])
    assert set(rows) == expected_grid and len(prompts) == 5120
    diff = [0, 0, 0]
    for job, (row, r, raw, digest) in rows.items():
        if job[0] == "repeat":
            other, obj, text, pd = rows["main", *job[1:]]
            assert digest == pd
            for j, v in enumerate([row[10] != other[10], r != obj, raw != text]):
                diff[j] += v
    print(
        name,
        "verified blocks 180, chains",
        len(rows),
        "events",
        4 * len(rows),
        "distinct prompts",
        len(prompts),
        "token checks",
        tokens,
    )
    print(name, "repeat differences of 640: action, object, raw", diff)
    with open(name + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        w.writerows(rows[k][0] for k in sorted(rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    for name in ("qwen", "smol"):
        if "--only" not in sys.argv or name in sys.argv:
            verify(name, "--tokens" in sys.argv)
