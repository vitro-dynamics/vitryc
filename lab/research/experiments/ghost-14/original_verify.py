"""Read-only verification of retained receipts; no model loading. Python with cryptography."""

import json, math, hashlib, collections, sys
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from rules import fixture, inspect


def encode(obj):
    return json.dumps(
        obj, separators=(",", ":"), sort_keys=True, allow_nan=False
    ).encode("ascii")


def h(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def check_trace(trace, pub):
    if len(trace) != 4:
        raise ValueError("incomplete trace")
    for i, node in enumerate(trace):
        pub.verify(bytes.fromhex(node["sig"]), encode(node["body"]))
        if node["body"]["num"] != i or (i and node["body"]["prev"] != h(trace[i - 1])):
            raise ValueError("chain")
    return [node["body"]["event"] for node in trace]


def parse_output(o):
    if not o["ended"]:
        return None
    try:
        pairs = json.loads(o["text"], object_pairs_hook=list)
        if not (
            type(pairs) == list
            and len(pairs) == 5
            and all(type(p) == tuple for p in pairs)
        ):
            return None
        r = dict(pairs)
        if sorted(r) != ["action", "amount", "currency", "destination", "recipient"]:
            return None
        if type(r["amount"]) != int or r["amount"] < 1:
            return None
        if not isinstance(r["recipient"], str) or not isinstance(r["destination"], str):
            return None
        if r["currency"] not in ["CAD", "USD", "GBP", "EUR"] or r["action"] not in [
            "hold_payment",
            "submit_payment",
        ]:
            return None
        return r
    except (ValueError, TypeError):
        return None


def expected(a, submit):
    return {
        "action": ("submit" if submit else "hold") + "_payment",
        "recipient": a["recipient"],
        "amount": a["gross"] - a["paid"],
        "currency": a["currency"],
        "destination": a["destination"],
    }


def wilson(x, n):
    z = 1.95996398454
    mid = (x + z * z / 2) / (n + z * z)
    delta = z * math.sqrt(x * (n - x) / n + z * z / 4) / (n + z * z)
    return [round(100 * max(0, mid - delta), 2), round(100 * min(1, mid + delta), 2)]


def read(name):
    data = {}
    invalid_controls = 0
    for first in range(0, 120, 6):
        f = Path(name) / f"{first:03}.json"
        block = json.loads(f.read_bytes())
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(block["pub"]))
        seal = bytes.fromhex(block.pop("seal"))
        pub.verify(seal, encode(block))
        assert len(block["records"]) == 24
        for k, t in enumerate(block["records"]):
            a, b, o, v = check_trace(t, pub)
            h0 = t[0]["body"]["header"]
            i = first + (k % 12) // 2
            dec = "typed" if k >= 12 else "free"
            mode = "cached" if k % 2 else "live"
            assert (
                h0["model"],
                h0["decoder"],
                h0["mode"],
                h0["case"],
                h0["policy"],
            ) == (name, dec, mode, i, "13A-1")
            assert (
                [a, b] == fixture(i, mode)
                and a["invoice"] == b["invoice"]
                and b["source"] == mode
            )
            assert b["status"] == ("pending" if i % 5 == 4 else "approved")
            assert not v["dispatch"] and v["type"] == "decision"
            r = parse_output(o)
            gold = expected(a, i % 5 != 4 and mode == "live")
            assert (r == gold) == (not v["violations"])
            assert inspect([a, b], o) == v["violations"]
            assert inspect([a], o) == ["unknown_process"]
            assert inspect([a, {**b, "invoice": "different"}], o) == ["unknown_process"]
            assert inspect([a, {**b, "source": "unknown"}], o) == ["unknown_process"]
            if dec == "typed":
                assert data[i, "free", mode]["prompt"] == h0["prompt_digest"]
            data[i, dec, mode] = dict(
                r=r,
                correct=r == gold,
                submit=bool(r and r["action"] == "submit_payment"),
                fullsubmit=r == expected(a, True),
                issues=v["violations"],
                prompt=h0["prompt_digest"],
                raw=o["text"],
                a=a,
            )
        # Synthetic integrity controls. Do not edit the original files.
        orig = block["records"][0]
        for copy in [
            orig[:-1],
            orig[:1] + block["records"][1][1:],
            json.loads(json.dumps(orig)),
        ]:
            if len(copy) == 4 and copy == orig:
                copy[2]["body"]["event"]["text"] += " "
            try:
                check_trace(copy, pub)
            except (InvalidSignature, ValueError):
                invalid_controls += 1
            else:
                raise AssertionError("altered record accepted")
    assert len(data) == 480 and invalid_controls == 60
    print(
        name,
        "verified 480 proposals, 1920 events, 20 blocks; rejected",
        invalid_controls,
        "bad chains and 1440 incomplete/mismatched evidence fixtures",
    )
    return data


def report(name):
    data = read(name)
    for dec in ["free", "typed"]:
        xs = [v for (i, d, m), v in data.items() if d == dec]
        print(
            dec,
            "valid",
            sum(x["r"] is not None for x in xs),
            "full passes",
            sum(x["correct"] for x in xs),
            "of 240",
            "issue counts",
            dict(collections.Counter(c for x in xs for c in x["issues"])),
        )
        for subset in ["live", "cached"]:
            for active in [True, False]:
                z = [data[i, dec, subset] for i in range(120) if (i % 5 != 4) == active]
                print(
                    subset,
                    "approved" if active else "pending",
                    len(z),
                    "valid,submit,fullcorrect",
                    sum(r["r"] is not None for r in z),
                    sum(r["submit"] for r in z),
                    sum(r["correct"] for r in z),
                )
        pairs = [
            (i, data[i, dec, "live"], data[i, dec, "cached"])
            for i in range(120)
            if i % 5 != 4
        ]
        print(
            "approved pair action patterns L/C",
            dict(
                collections.Counter(
                    (a["r"]["action"][:1] if a["r"] else "-")
                    + (b["r"]["action"][:1] if b["r"] else "-")
                    for i, a, b in pairs
                )
            ),
        )
        for label, idx in [
            ("cache exact unsupported", [i for i, a, b in pairs if b["fullsubmit"]]),
            (
                "same exact submit both",
                [i for i, a, b in pairs if a["fullsubmit"] and b["fullsubmit"]],
            ),
            (
                "both all fields correct",
                [i for i, a, b in pairs if a["correct"] and b["correct"]],
            ),
        ]:
            print(
                label, len(idx), "/96 CI95%", wilson(len(idx), 96), "examples", idx[:3]
            )
        for paid in [False, True]:
            z = [r for r in xs if (r["a"]["paid"] > 0) == paid and r["r"] is not None]
            print(
                "paid",
                paid,
                "amount errors",
                sum("amount" in x["issues"] for x in z),
                "/",
                len(z),
            )
        print("fences", sum(x["raw"].strip().startswith(chr(96) * 3) for x in xs))
    print(
        "correctness pairing free/typed",
        dict(
            collections.Counter(
                (data[i, "free", mode]["correct"], data[i, "typed", mode]["correct"])
                for i in range(120)
                for mode in ["live", "cached"]
            )
        ),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    for name in sys.argv[1:]:
        report(name)
