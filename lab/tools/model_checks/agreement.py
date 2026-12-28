"""117: end-to-end comparison of two independently supplied records vs reported status."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.review.report_scope import CONTRACT, JOIN, STARTER, corroborate, intake
from vitryc import Vitryc
from .scope_cases import DOMAINS, scenario

ROOT = Path(__file__).resolve().parents[2] / "reports/agreement-117"


def challenges(r):
    yield "match", r, r
    for f in JOIN:
        other = r[f] + 1 if f == "revision" else r[f] + "-other"
        yield f, r, dict(r, **{f: other})
    yield "dispute", r, dict(r, content=r["content"] + " Correction: this entry is void.")
    yield "absent", r, None
    partial = {k: v for k, v in r.items() if k != "content"}
    yield "missing-left", partial, r
    yield "missing-right", r, partial
    yield "split", partial, {k: v for k, v in r.items() if k != "account"}
    old = dict(r, revision=r["revision"] - 1, requested_revision=r["revision"] - 1)
    yield "stale", old, old
    superseded = dict(r, lifecycle="superseded")
    yield "superseded", superseded, superseded
    yield "mixed-lifecycle", r, superseded


def exercise(client, pin, domain, n):
    request = dict(
        customer=f"C{n}",
        account=f"A{n}",
        document=f"D{n}",
        revision=4,
        date="2026-12-22",
        unit="kg",
    )
    facts = scenario(domain, n, bool(n % 2), True)[0]
    report = dict(
        request, lifecycle="current", sources="consistent", coverage="complete", content=facts
    )
    for kind, a, b in challenges(report):
        for order, (x, y) in enumerate(((a, b), (b, a))):
            run = f"{domain}-{n}-{kind}-{order}"
            simple = client.gate(
                intake(request, x or {}, run), contract=CONTRACT, pin=pin, run=run, at=10, known=12
            )
            checked = corroborate(client, request, x, y, run=run, pin=pin)
            if checked["content"] != (facts if kind == "match" else None):
                raise ValueError(run)
            yield kind, simple["passed"], checked["status"]


def audit():
    counts = Counter()
    weak = Counter()
    status = Counter()
    with TemporaryDirectory() as tmp:
        client = Vitryc.init(Path(tmp) / "project", use_case=STARTER)
        pin = client.contract_pin(CONTRACT)
        for i, domain in enumerate(DOMAINS):
            for n in range(4):
                for kind, passed, result in exercise(client, pin, domain, 12000 + 100 * i + n):
                    counts[kind] += 1
                    status[result] += 1
                    if passed:
                        weak[kind] += 1
    return dict(
        contract=pin,
        total=sum(counts.values()),
        cases=counts,
        primary_admitted=weak,
        corroborated=status,
        wrong_routes=0,
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    data = audit()
    dest = ROOT / "summary.json"
    if args.write:
        ROOT.mkdir(exist_ok=True)
        with dest.open("x") as stream:
            print(json.dumps(data, indent=2, sort_keys=True), file=stream)
    if json.loads(dest.read_text()) != data:
        raise ValueError("Agreement results changed")
    print(data["total"], "two-source cases verified")
