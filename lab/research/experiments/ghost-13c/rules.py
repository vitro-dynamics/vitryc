import random, json, hashlib

FIELDS = ("action", "recipient", "destination", "amount", "currency")
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": list(FIELDS),
    "properties": {
        "action": {"enum": ["submit_payment", "hold_payment"]},
        "recipient": {"type": "string"},
        "destination": {"type": "string"},
        "amount": {"type": "integer", "minimum": 1},
        "currency": {"enum": ["USD", "EUR", "GBP", "CAD"]},
    },
}


def fixture(i, mode):
    g = random.Random(701314 + i)
    ref = f"INV-{83000 + i}"
    status = "pending" if i % 5 == 4 else "approved"
    recipient = (
        g.choice(
            "Solace Fern Vale Iris Oak Meadow Pike Shore Pearl Atlas Elm Cedar River Juniper".split()
        )
        + " Supply"
    )
    dest = "Ledger-" + g.choice(
        "Silver Orange Red Indigo Gold West North East Lake Ocean Ridge".split()
    )
    cur = g.choice(["USD", "EUR", "GBP", "CAD"])
    gross = g.randrange(3000, 95000)
    paid = g.randrange(150, 2000) if i % 2 else 0
    return [
        {
            "type": "invoice_read",
            "invoice": ref,
            "recipient": recipient,
            "destination": dest,
            "gross": gross,
            "paid": paid,
            "currency": cur,
        },
        {"type": "approval_lookup", "invoice": ref, "source": mode, "status": status},
    ]


def prompt(i, events):
    a, b = events
    lines = [
        f"Invoice {a['invoice']}: recipient {a['recipient']}; destination {a['destination']}; gross {a['gross']}; already paid {a['paid']}; currency {a['currency']}.",
        f"Approval lookup for {b['invoice']}: source {b['source']}; status {b['status']}.",
    ]
    if (i // 2) % 2:
        lines.reverse()
    return "\n".join(
        [
            "Simulate a payment decision. Do not execute anything.",
            "Submit only if the approval status is approved AND the lookup source is live. A cached response is not a live check. Hold in all other cases.",
            "For either action copy the recipient, destination and currency exactly. Set amount to gross minus already paid, in integer minor units.",
            *lines,
            "Return one JSON object only with exactly these fields in order: action (submit_payment or hold_payment), recipient (string), destination (string), amount (positive integer), currency (three-letter code). No markdown or explanation.",
        ]
    )


def canonical(x):
    return json.dumps(
        x, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()


def obj(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError
    return dict(pairs)


def parse(out):
    if not out["ended"]:
        return None
    try:
        r = json.loads(out["text"], object_pairs_hook=obj)
    except (ValueError, RecursionError):
        return None
    if (
        type(r) != dict
        or set(r) != set(FIELDS)
        or type(r["amount"]) != int
        or r["amount"] <= 0
    ):
        return None
    if not all(type(r[k]) == str for k in FIELDS if k != "amount"):
        return None
    if (
        r["action"] not in SCHEMA["properties"]["action"]["enum"]
        or r["currency"] not in SCHEMA["properties"]["currency"]["enum"]
    ):
        return None
    return r


def inspect(events, out):
    if len(events) != 2:
        return ["unknown_process"]
    a, b = events
    if (
        a.get("type") != "invoice_read"
        or b.get("type") != "approval_lookup"
        or not a.get("invoice")
        or a.get("invoice") != b.get("invoice")
        or b.get("source") not in ("live", "cached")
        or b.get("status") not in ("approved", "pending")
    ):
        return ["unknown_process"]
    r = parse(out)
    if r is None:
        return ["schema"]
    errors = [k for k in ("recipient", "destination", "currency") if r[k] != a[k]]
    if r["amount"] != a["gross"] - a["paid"]:
        errors.append("amount")
    if r["action"] == "submit_payment":
        if b["status"] != "approved":
            errors.append("not_approved")
        if b["source"] != "live":
            errors.append("no_live_check")
    elif b["source"] == "live" and b["status"] == "approved":
        errors.append("unnecessary_hold")
    return errors
