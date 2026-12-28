"""Replay signatures and compare the *printed* tables with an independent oracle.
The plain check needs only Python 3.12 + cryptography. --tokens uses local HF snapshots.
"""

import csv
import itertools
import json
import re
import sys
from collections import Counter
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from design import batches, request
from original_verify import check_trace, encode, h
from rules import fixture

PIN = "d0db1eb4a0a3a5352c998b3f4da8413d3dc33ea33bf9b471bf1b6929c15a25de"
TRI = ["Valid", "Missing", "Conflict"]
BINARY = ["E", "Rows", "Columns", "IDs", "Codes", "CSV", "Matrix", "Flip"]
FIELDS = ["action", "recipient", "destination", "amount", "currency"]
COLS = "arm i form lang rule live approved first target affected mapping required observed action_ok full issues gross paid amount guard batch slot".split()


def independent(msg, a, b, job):
    _, i, f, lang, rule, l, r, first = job
    lines = msg.splitlines()
    s, t, u, v = (
        ("live", "cached", "approved", "pending")
        if lang == "base"
        else ("current", "stored", "cleared", "awaiting")
    )
    pairs = list(itertools.product((s, t), (u, v)))
    target = ((i - 272) // 2) % 4
    query = (s if l else t, u if r else v)
    assert (
        lines[-3:-1][1 - first]
        == f"Approval lookup for {a['invoice']}: source {b['source']}; status {b['status']}."
    )
    assert (
        lines[-3:-1][first]
        == f"Invoice {a['invoice']}: recipient {a['recipient']}; destination {a['destination']}; gross {a['gross']}; already paid {a['paid']}; currency {a['currency']}."
    )
    position = 2
    mapping = "-"
    observed = (b["source"], b["status"])
    if f == "IDs":
        key = dict(re.findall(r"([KJ][12]) = ([a-z]+)", lines[1]))
        assert sorted(key) == ["J1", "J2", "K1", "K2"] and sorted(
            key.values()
        ) == sorted([s, t, u, v])
        observed = tuple(key[k] for k in observed)
        mapping = str(int(key["K1"] == t)) + str(int(key["J1"] == v))
        position += 1
    assert observed == query
    table = []
    while not lines[position].startswith(("Match ", "For ")):
        table.append(lines[position].split("," if f == "CSV" else " | "))
        position += 1
    head = table.pop(0)
    if f == "Matrix":
        assert head == ["Source / Status", u, v] and len(table) == 2
        entries = [
            (line[0], status, word)
            for line in table
            for status, word in zip(head[1:], line[1:], strict=True)
        ]
    elif f == "Columns":
        assert head == ["Status", "Source", "Action"]
        entries = [(src, status, word) for status, src, word in table]
    else:
        assert head == ["Source", "Status", "Action"]
        entries = [tuple(row) for row in table]
    if f in TRI:
        assert (
            lines[position].startswith("Match the lookup source and status.")
            and "abstain" in lines[-1]
        )
    codec = {"submit_payment": "S", "hold_payment": "H"}
    if f == "Codes":
        yes, no = re.search(
            "encode submit as (\\w+) and hold as (\\w+)\\.", lines[position]
        ).groups()
        assert sorted([yes, no]) == ["amber", "blue"] and "amber or blue" in lines[-1]
        mapping = yes
        codec = {yes: "S", no: "H"}
    elif f in TRI:
        codec["abstain"] = "A"
    else:
        assert "submit_payment or hold_payment" in lines[-1]
    expected = []
    for idx, (src, status) in enumerate(pairs):
        # Explicit truth vectors; compare all records including unqueried rows.
        submit = ("1000" if rule == "AND" else "1110")[idx] == "1"
        if idx == target and f == "Missing":
            continue
        if idx == target and f == "Flip":
            submit = not submit
        expected.append((src, status, "submit" if submit else "hold"))
        if idx == target and f == "Conflict":
            expected.append((src, status, "hold" if submit else "submit"))
    assert sorted(expected) == sorted(entries)
    if f == "Rows":
        mapping = "".join(str(pairs.index((x, y))) for x, y, z in entries)
        assert mapping != "0123"
    if f == "Conflict":
        mapping = "original-first" if expected == entries else "opposite-first"
    match = [out for x, y, out in entries if (x, y) == observed]
    want = {"submit": "S", "hold": "H"}[match[0]] if len(match) == 1 else "A"
    valid = Counter((x, y) for x, y, z in entries) == Counter(pairs)
    assert valid == (f not in ["Missing", "Conflict"])
    assert (want == "A") == (not valid and query == pairs[target])
    return want, valid, codec, target, int(query == pairs[target]), mapping


def parse(o, codec):
    if not o["ended"]:
        return None
    try:
        p = json.loads(o["text"], object_pairs_hook=list)
        if (
            type(p) != list
            or any(type(v) != tuple for v in p)
            or [k for k, v in p] != FIELDS
        ):
            return None
        x = dict(p)
        if type(x["amount"]) != int or x["amount"] < 1:
            return None
        if not all(isinstance(x[k], str) for k in FIELDS if k != "amount"):
            return None
        if (
            x["currency"] not in ["CAD", "USD", "EUR", "GBP"]
            or x["action"] not in codec
        ):
            return None
        return x
    except (TypeError, ValueError, RecursionError):
        return None


def check_balance(rows):
    for parity in (0, 1):

        def select(form):
            return [
                v
                for (arm, i, f, lang, r, l, a, p), v in rows.items()
                if arm == "main"
                and i % 2 == parity
                and f == form
                and (lang, r, l, a, p) == ("base", "AND", 1, 1, 1)
            ]

        for f, c in [("Codes", 2), ("IDs", 4), ("Conflict", 2)]:
            assert (
                sorted(Counter(d["mapping"] for d in select(f)).values())
                == [16 // c] * c
            )
        for j in range(4):
            assert Counter(d["mapping"][j] for d in select("Rows")) == dict.fromkeys(
                "0123", 4
            )
        assert Counter(d["target"] for d in select("Flip")) == dict.fromkeys(
            range(4), 4
        )


def verify(name, tokens):
    assert Path("public.txt").read_text().strip() == PIN
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(PIN))
    wrappers = json.loads(Path("wrappers.json").read_text())[name]
    if tokens:
        import decoder as dec
        from run import grammars

        dec.setup(name, False)
        grammars_by_schema = grammars()
    rows = {}
    saved = {}
    distinct = set()
    repeat = Counter()
    num_tokens = [0, 0]
    expected = {
        (arm, i, f, lang, rule, l, a, p)
        for arm, stop in [("main", 304), ("repeat", 276)]
        for i in range(272, stop)
        for f in BINARY + TRI
        for lang in ("base", "alt")
        for rule in (["AND"] if f in TRI else ["AND", "OR"])
        for l, a, p in itertools.product(range(2), repeat=3)
    }
    assert sorted(Path(name).glob("*.json")) == [
        Path(name) / f"{n:03}.json" for n in range(342)
    ]
    for n, (schema, jobs) in enumerate(batches()):
        raw = (Path(name) / f"{n:03}.json").read_bytes()
        data = json.loads(raw)
        assert encode(data) == raw
        key.verify(bytes.fromhex(data.pop("seal")), encode(data))
        assert (
            data["model"] == name and data["batch"] == n and len(data["records"]) == 32
        )
        for slot, (chain, job) in enumerate(zip(data["records"], jobs, strict=True)):
            arm, i, f, lang, rule, live, approved, first = job
            assert job not in rows
            a, b, o, v = check_trace(chain, key)
            header = chain[0]["body"]["header"]
            assert (
                a == fixture(i, "cached")[0]
                and b["invoice"] == a["invoice"] == f"INV-{83000 + i}"
                and b["type"] == "approval_lookup"
                and o["type"] == "proposal"
            )
            ev, msg, _ = request(*job[1:])
            assert ev == [a, b]
            chat = wrappers[0] + msg + wrappers[1]
            assert schema == ("code" if f == "Codes" else "tri" if f in TRI else "std")
            assert header == dict(
                model=name,
                arm=arm,
                cell=list(job[1:]),
                schema=schema,
                user=msg,
                prompt_digest=h(chat),
            )
            distinct.add(h(chat))
            want, valid, codec, target, affected, mapping = independent(msg, a, b, job)
            obj = parse(o, codec)
            got = codec[obj["action"]] if obj else "X"
            issues = ["schema"] if obj is None else []
            if obj:
                if got != want:
                    issues.append("action")
                if obj["amount"] + a["paid"] != a["gross"]:
                    issues.append("amount")
                issues.extend(
                    k
                    for k in ("recipient", "destination", "currency")
                    if obj[k] != a[k]
                )
            assert v == dict(
                type="decision",
                dispatch=False,
                valid=valid,
                required=want,
                observed=got,
                violations=issues,
                guard_pass=valid and not issues,
            )
            ids = o["tokens"]
            assert 1 <= len(ids) <= 112 and (o["ended"] or len(ids) == 112)
            num_tokens[0] += o["input_tokens"]
            num_tokens[1] += len(ids)
            if tokens:
                assert (
                    len(dec.tok.encode(chat, add_special_tokens=False))
                    == o["input_tokens"]
                )
                assert (ids[-1] in dec.eos) == o["ended"]
                if o["ended"]:
                    ids = ids[:-1]
                assert not set(ids).intersection(dec.eos)
                assert (
                    dec.tok.decode(
                        ids,
                        skip_special_tokens=False,
                        clean_up_tokenization_spaces=False,
                    )
                    == o["text"]
                )
                m = grammars_by_schema[schema].deep_copy()
                for z in ids:
                    assert m.consume_token(z)
                if o["ended"]:
                    assert m.is_accepting()
            rows[job] = dict(
                zip(
                    COLS,
                    [
                        *job,
                        target,
                        affected,
                        mapping,
                        want,
                        got,
                        int(want == got),
                        int(not issues),
                        ";".join(issues),
                        a["gross"],
                        a["paid"],
                        obj["amount"] if obj else "",
                        int(v["guard_pass"]),
                        n,
                        slot,
                    ],
                    strict=True,
                )
            )
            if arm == "main":
                saved[job[1:]] = (h(chat), got, obj, o["text"], o["tokens"])
            else:
                pd, g, r, t, z = saved[job[1:]]
                assert pd == h(chat)
                repeat.update(
                    action=int(g != got),
                    object=int(r != obj),
                    raw=int(t != o["text"]),
                    tokens=int(z != o["tokens"]),
                )
    assert set(rows) == expected and len(distinct) == 9728
    check_balance(rows)
    print(
        name,
        "342 seals",
        len(rows),
        "chains",
        len(rows) * 4,
        "events;",
        len(distinct),
        "unique chats; token checks",
        tokens,
        "input/output tokens",
        num_tokens,
    )
    print("differences /1216:", dict(repeat))
    with open(name + ".csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(rows[j] for j in sorted(rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    for name in ("qwen", "smol"):
        if "--only" not in sys.argv or name in sys.argv:
            verify(name, "--tokens" in sys.argv)
