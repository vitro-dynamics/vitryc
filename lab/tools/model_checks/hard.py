"""120 · Corroborate, apply closed checks, send only remaining proposals to the model."""

from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.review.report_scope import CONTRACT, STARTER
from examples.review.content_checks import CHECKS
from examples.review.review_pipeline import prepare as route_claim
from vitryc import Vitryc
from . import review
from .check_domains import require
from .domain_cases import DOMAINS
from .scope_cases import scenario

ROOT = review.ROOT.parent / "hard-120"


def cases(j):
    n = 26000 + 100 * j
    code = f"TR-{n}"
    near = f"TR-{n + 1}"
    old, new = ("text", "voice") if j % 2 else ("voice", "text")
    yield (
        "conversation",
        f"We previously used {old} messages for support. For this case I have switched to {new} messages. Billing should still use {old}.",
        "For support send {} messages.",
        new,
        old,
    )
    yield (
        "retrieval",
        f"Inventory: {near} is a lens cap for the scope; the scope itself is {code}. The model number is 31.",
        "The scope itself is catalogued as {}.",
        code,
        near,
    )
    yield (
        "editing",
        f"An earlier draft advertised {n} passes. Replace that with {n - 1}; do not change the price of {n} credits.",
        "The edited notice offers {} passes.",
        n - 1,
        n,
    )
    yield (
        "conflict",
        f"Draft decision: {old}. Final policy requires {new}, overriding all drafts. A later nonbinding memo suggests {old}.",
        "The required channel is {}.",
        new,
        old,
    )
    yield (
        "missing",
        f"Order {code}: paid {n} cents, refunded {n - 11} cents. There is no tracking reference.",
        "The amount refunded was {} cents.",
        n - 11,
        n,
    )
    yield (
        "entity",
        f"On Monday Lee had {code} and Kai had {near}. They swapped badges on Tuesday morning, then kept them.",
        "On Tuesday evening Kai held {}.",
        code,
        near,
    )
    yield (
        "extraction",
        f"Form {n + 3} | previous order: {near} | current order: {code} | copied from: {near}.",
        "The current order identifier is {}.",
        code,
        near,
    )
    yield "software", f"Build floor {n} (inclusive).", "Accept iff build > {}.", n - 1, n
    yield (
        "time",
        f"Permit window: days {n - 2} through {n}, both included.",
        f"Day {n}: {{}}.",
        "valid",
        "expired",
    )
    yield (
        "math",
        f"Surcharge 11 cents; merchandise {n - 1} cents. No other charges.",
        "Charge {} cents in all.",
        n + 10,
        n + 11,
    )
    for domain in ("planning", "tools"):
        facts, a, b, template, _ = scenario(domain, n, bool(j % 2), True)
        yield domain, facts, template, a, b


def intake(client, pin, case, request, record, other, domain, claim):
    result = route_claim(
        client, request, record, other, pin=pin, run=case, domain=domain, claim=claim
    )
    if result["path"] != "model":
        return result["finding"], None
    return "model", dict(
        case=case, split="test", fold=0, domain=domain, facts=result["facts"], claim=claim
    )


def prepare(client, pin):
    routed = {}
    model = []
    labels = {}
    for j in range(4):
        for i, (domain, facts, template, a, b) in enumerate(cases(j)):
            request = dict(
                customer="C9",
                account="A2",
                document=str(53000 + j * 100 + i),
                revision=7,
                date="2026-12-16",
                unit="kg",
            )
            record = dict(request, content=facts, lifecycle="current")
            for k, value in enumerate((a, b)):
                key = f"{domain}/{j}/{k}"
                claim = template.format(value)
                labels[key] = "AB"[k]
                action, row = intake(
                    client, pin, key, request, record, record.copy(), domain, claim
                )
                routed[key] = action
                if row:
                    model.append(dict(row, gold=labels[key]))
                bad = key + "/dispute"
                other = dict(record, content="Correction: report withdrawn.", sources="consistent")
                routed[bad], _ = intake(client, pin, bad, request, record, other, domain, claim)
            if not j and domain in CHECKS:
                key = domain + "/unknown-form"
                unsupported = dict(record, content=facts + " Exception pending.")
                routed[key], _ = intake(
                    client,
                    pin,
                    key,
                    request,
                    unsupported,
                    unsupported.copy(),
                    domain,
                    template.format(a),
                )
    require(len(labels) == 96 and len(model) == 56 and len(routed) == 197)
    require(all(routed[k + "/dispute"] == "withhold" for k in labels))
    require(all(routed[d + "/unknown-form"] == "review" for d in CHECKS))
    require(set(DOMAINS) == {k.split("/")[0] for k in labels})
    return model, dict(contract=pin, routes=routed, labels=labels)


def plan():
    with TemporaryDirectory() as tmp:
        client = Vitryc.init(Path(tmp) / "review", use_case=STARTER)
        pin = client.contract_pin(CONTRACT)
        require(pin == review.read(review.route.s.ROOT / "summary.json")["four"]["contract"])
        model, meta = prepare(client, pin)
    return review.schedule(
        model, meta, [("test", o, "direct") for o in review.ORDERS], 112, batch_size=8
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    review.run(None, p.parse_args().output, plan)
