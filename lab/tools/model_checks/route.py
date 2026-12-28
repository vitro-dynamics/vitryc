"""114 · Apply report-scope-v1 before inference; compare fixed adapters in two formats."""

from argparse import ArgumentParser
import json
from pathlib import Path
from . import domains as d, scope as s
from .check_scope import apply_contract, replay, require
from .check_domains import consume, delta
from vitryc.adapters import document
from .scope_cases import AXES, DOMAINS, metadata, render, scenario
from neural_lab.protocol import digest, read

ROOT = d.ROOT.parent / "route-114"


def baseline(fmt, axis, wanted, actual, facts, claim):
    text = render(axis, wanted, actual, facts, claim, True)
    if fmt == "claim":
        text = f"Claim: {claim}\nUse only reports with {axis}={wanted}.\n[{axis}={actual}] {facts}\nVerdict? A supported; B contradicted; C fails report requirement. One letter."
    return text


def roster(start=4100, count=3, *, include_fields=False):
    rows = []
    for i, domain in enumerate(DOMAINS):
        for fmt in ("report", "claim"):
            for j in range(count):
                n = start + 100 * i + 5 * j
                axis = AXES[(i * 3 + j) % len(AXES)]
                wanted, other = metadata(axis, n + 3000, bool((i + j) % 2))
                facts, a, b, template, truth = scenario(domain, n, bool((i + j // 2) % 2), True)
                facts = f"File {n + 10000}. {facts}"
                for value in (a, b):
                    claim = template.format(value)
                    label = "A" if value == truth else "B"
                    for k, actual in enumerate((wanted, other)):
                        text = baseline(fmt, axis, wanted, actual, facts, claim)
                        rows.append(
                            dict(
                                id=f"{domain}/{fmt}/{j}/{label}/{k}",
                                domain=domain,
                                **(dict(facts=facts, claim=claim) if include_fields else {}),
                                fmt=fmt,
                                split="test",
                                fold=i // 3,
                                axis=axis,
                                wanted=wanted,
                                actual=actual,
                                text=text,
                                gold="C" if k else label,
                            )
                        )
    return rows


def route():
    rows = roster()
    pin = apply_contract(rows)
    require(pin == read(s.ROOT / "summary.json")["four"]["contract"])
    allowed = [r for r in rows if r["status"] == "clear"]
    require(
        len(allowed) == 144 and all((r["status"] == "clear") == (r["gold"] != "C") for r in rows)
    )
    return allowed, dict(
        contract=pin, routes={r["id"]: r["status"] for r in rows}, panel_sha256=digest(rows)
    )


def load_heads(folder):
    import torch
    from .domain_fit import tensor_id

    models = []
    for k, fit in enumerate(replay("four")[1]):
        saved = torch.load(
            folder / "private-four" / f"fold-{k}.pt", map_location="cpu", weights_only=True
        )
        require({name: tensor_id(t) for name, t in saved.items()} == fit["hashes"])
        models.append((saved["plain"], saved["bias"], saved["risk"], []))
    return models


def run(folder):
    rows, decisions = route()
    models = load_heads(folder)
    with (folder / "routes.json").open("x") as f:
        json.dump(decisions, f, indent=2)
    d.run("four", folder / "routed", None, reuse=(rows, models))


def score(rows):
    gold = [r["gold"] for r in rows]
    native = [r["native"] for r in rows]
    correct = {k: sum(r[k] == r["gold"] for r in rows) for k in ("native", "ab", "bias", "trained")}
    change = delta(gold, native, [r["trained"] for r in rows])
    original = delta(gold, native, native)["false_support"]
    passed = (
        correct["trained"] > max(correct["native"], correct["ab"], correct["bias"])
        and not change["losses"]
        and change["false_support"] <= original
    )
    return dict(**change, original_false_support=original, correct=correct, passed=passed)


def audit():
    rows, routes = route()
    require(read(ROOT / "routes.json") == routes)
    plan = read(ROOT / "plan.json")
    require(
        plan
        == dict(ids=[r["id"] for r in rows], spec_sha256=digest([d.spec("four", r) for r in rows]))
    )
    with (ROOT / "run.jsonl").open("rb") as stream:
        events = map(document, stream)
        costs = [
            consume(events, "four", rows[i : i + d.BATCH], True, changes=0)
            for i in range(0, len(rows), d.BATCH)
        ]
        require(not any(True for _ in events))
    for r in rows:
        a, b, _ = r["logits"]
        require(a != b)
        r["ab"] = "A" if a > b else "B"
    formats = {k: score([r for r in rows if r["fmt"] == k]) for k in ("report", "claim")}
    return dict(
        formats=formats,
        passed=all(v["passed"] for v in formats.values()),
        withheld=len(routes["routes"]) - len(rows),
        accounting={k: round(sum(c[k] for c in costs), 4) for k in costs[0]},
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", type=Path)
    action.add_argument("--write", action="store_true")
    action.add_argument("--audit", action="store_true")
    args = p.parse_args()
    if args.run:
        run(args.run)
    else:
        data = audit()
        dest = ROOT / "summary.json"
        if args.write:
            with dest.open("x") as f:
                print(json.dumps(data, indent=2, sort_keys=True), file=f)
        require(read(dest) == data)
        print("Rule-first routing and frozen content checks verified")
