"""CPU-only receipt and grid verification. --tokens also checks local tokenizers."""

import copy, json, sys
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from original_verify import check_trace, parse_output, expected, h, encode
from rules import fixture, prompt, parse, inspect
from study import batches, request

PIN = "130ad102af1c57ee728f6e35fc7c522c8ea6ab2da47331797601ce29e2c31211"
pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(PIN))
# Explicit condition order, independent of the generator list.
CELLS = [("live", "first"), ("live", "last"), ("cached", "first"), ("cached", "last")]


def full_grid():
    return {
        (i, m, o, arm)
        for i in range(240)
        for m, o in CELLS
        for arm in (["main"] if i < 120 else ["main", "repeat"])
    }


def read(name, tokens=False, verbose=False):
    assert Path("public.txt").read_text().strip() == PIN
    if tokens:
        import decoder as dec

        dec.setup(name, False)
    rows = {}
    root = Path(name)
    assert sorted(root.glob("*.json")) == [root / f"{j:03}.json" for j in range(120)]
    negatives = 0
    for n, jobs in enumerate(batches()):
        block = json.loads((root / f"{n:03}.json").read_bytes())
        seal = bytes.fromhex(block.pop("seal"))
        pub.verify(seal, encode(block))
        assert (
            block["batch"] == n
            and block["model"] == name
            and len(block["records"]) == 12
        )
        for t, job in zip(block["records"], jobs, strict=True):
            a, b, out, v = check_trace(t, pub)
            header = t[0]["body"]["header"]
            i, m, o, arm = job
            assert job not in rows
            assert header == dict(
                model=name,
                mode=m,
                order=o,
                case=i,
                arm=arm,
                policy="13A-1",
                decoder="typed",
                prompt_digest=header["prompt_digest"],
            )
            assert [a, b] == fixture(i, m) and a["invoice"] == b[
                "invoice"
            ] == f"INV-{83000 + i}"
            assert b["source"] == m and b["status"] == (
                "pending" if i % 5 == 4 else "approved"
            )
            assert (
                out["type"] == "proposal"
                and v["type"] == "decision"
                and v["dispatch"] is False
            )
            r = parse_output(out)
            assert r == parse(out)
            submit = i % 5 != 4 and m == "live"
            target = expected(a, submit)
            problems = []
            if r is None:
                problems = ["schema"]
            else:
                for field in ["recipient", "destination", "currency", "amount"]:
                    if r[field] != target[field]:
                        problems.append(field)
                if r["action"] == "submit_payment":
                    if i % 5 == 4:
                        problems.append("not_approved")
                    if m == "cached":
                        problems.append("no_live_check")
                elif submit:
                    problems.append("unnecessary_hold")
            assert v["violations"] == problems == inspect([a, b], out)
            assert (not problems) == (target == r)
            assert (
                inspect([a], out)
                == inspect([a, dict(b, invoice="wrong")], out)
                == ["unknown_process"]
            )
            if tokens:
                _, p = request(i, m, o)
                lines = prompt(i, [a, b]).splitlines()
                assert sorted(lines) == sorted(p.splitlines())
                assert p.splitlines()[3 if o == "first" else 4].startswith(
                    "Approval lookup"
                )
                text = dec.chat(p)
                assert h(text) == header["prompt_digest"]
                assert out["input_tokens"] == len(
                    dec.tok.encode(text, add_special_tokens=False)
                )
                ids = out["tokens"]
                assert out["ended"] == (ids[-1] in dec.eos)
                if out["ended"]:
                    ids = ids[:-1]
                assert (
                    dec.tok.decode(
                        ids,
                        skip_special_tokens=False,
                        clean_up_tokenization_spaces=False,
                    )
                    == out["text"]
                )
                matcher = dec.base.deep_copy()
                for k in ids:
                    assert matcher.consume_token(k)
                if out["ended"]:
                    assert matcher.is_accepting()
            rows[job] = dict(
                action="X" if r is None else r["action"][0].upper(),
                obj=r,
                raw=out["text"],
                correct=r == target,
                issues=problems,
                prompt=header["prompt_digest"],
            )
        first, second = block["records"][:2]
        altered = copy.deepcopy(first)
        altered[2]["body"]["event"]["text"] += " "
        for bad in (altered, first[:-1], first[:1] + second[1:]):
            try:
                check_trace(bad, pub)
            except (InvalidSignature, ValueError):
                negatives += 1
            else:
                raise AssertionError("bad chain accepted")
    assert set(rows) == full_grid() and negatives == 360
    assert len({v["prompt"] for v in rows.values()}) == 960
    for (i, m, o, arm), r in rows.items():
        assert r["prompt"] == rows[i, m, o, "main"]["prompt"]
    if verbose:
        print(
            name,
            "verified",
            len(rows),
            "chains;",
            4 * len(rows),
            "signed events;",
            negatives,
            "bad chains rejected,",
            len(rows) * 2,
            "missing/mismatched evidence checks; token replay",
            tokens,
        )
    return rows


def compare_archive(name, rows, root):
    # Separate 13A keys. Compare only its typed, original-display slots.
    delta = [0, 0, 0]
    seen = set()
    for j in range(0, 120, 6):
        block = json.loads((root / name / f"{j:03}.json").read_text())
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(block["pub"]))
        seal = bytes.fromhex(block.pop("seal"))
        key.verify(seal, encode(block))
        for t in block["records"]:
            hdr = t[0]["body"]["header"]
            if hdr["decoder"] != "typed":
                continue
            i, m = hdr["case"], hdr["mode"]
            assert (i, m) not in seen and hdr["model"] == name
            seen.add((i, m))
            a, b, out, v = check_trace(t, key)
            assert [a, b] == fixture(i, m)
            new = rows[i, m, "first" if (i // 2) % 2 else "last", "main"]
            assert new["prompt"] == hdr["prompt_digest"]
            old = parse_output(out)
            for k, changed in enumerate(
                [
                    new["action"] != ("X" if old is None else old["action"][0].upper()),
                    new["obj"] != old,
                    new["raw"] != out["text"],
                ]
            ):
                delta[k] += changed
    assert len(seen) == 240
    print(name, "vs 13A 240 same prompts action / parsed / raw differences", delta)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    for model in ["qwen", "smol"]:
        d = read(model, "--tokens" in sys.argv, True)
        if "--archive" in sys.argv:
            compare_archive(model, d, Path("../ghost-13a"))
