"""Audit studies 111–113 offline. Corrections, prediction and restoration are distinct tests."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from math import exp
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory

from examples.review.report_scope import CONTRACT, STARTER, intake
from neural_lab.protocol import digest, read
from vitryc import Vitryc
from vitryc.adapters import document
from . import scope as s
from .check_domains import consume, decision, delta, forecast, require
from .domains import BATCH, spec
from .scope_cases import DOMAINS, FIELDS, AXES, roster


def apply_contract(rows):
    request = dict(
        customer="C17", account="A21", document="D42", revision=7, date="2026-12-16", unit="kg"
    )
    with TemporaryDirectory() as tmp:
        client = Vitryc.init(Path(tmp) / "scope", use_case=STARTER)
        pin = client.contract_pin(CONTRACT)
        for r in rows:
            axis = r["axis"]
            cast = int if axis == "revision" else str
            target = request.copy()
            if axis in FIELDS:
                target[axis] = cast(r["wanted"])
            evidence = dict(target, lifecycle="current", sources="consistent", coverage="complete")
            evidence[axis] = cast(r["actual"])
            trace = intake(target, evidence, r["id"])
            receipt = client.gate(trace, contract=CONTRACT, pin=pin, run=r["id"], at=10, known=12)
            r["status"] = receipt["status"]
            if "chosen" in r:
                r["guarded"] = r["chosen"] if receipt["passed"] else "C"
    return pin


def validate_fit(fit, fold, source):
    require(fit["kind"] == "fit" and fit["fold"] == fold)
    train = [r for r in source if r["fold"] != fold and r["split"] == "train"]
    dev = [r for r in source if r["fold"] != fold and r["split"] == "dev"]
    require(len(train) == 216 and len(dev) == 108)
    require(abs(mean(r["gold"] != r["native"] for r in train) - fit["prior"]) < 1e-6)
    y = "".join(r["gold"] for r in dev)
    native = "".join(r["native"] for r in dev)
    require(native == fit["native"] and s.select(y, native, fit["dev"]) == fit["selected"])
    require(fit["hashes"]["change6"] == fit["hashes"]["plain"])
    require(all(fit["hashes"][f"change{i}"] != fit["hashes"]["plain"] for i in range(len(s.PAIRS))))
    rng = Random(113 + fold)
    for t, sites in zip(fit["trials"], s.PAIRS + [()], strict=True):
        order = rng.sample(s.OPTIONS, len(s.OPTIONS))
        require(tuple(t["sites"]) == sites and list(map(tuple, t["order"])) == order)
        reference = fit["dev"]["plain"]
        require(set(t["choices"]) == set(map(str, range(len(order)))))
        require(
            all(
                len(v) == len(y) and set(v) <= set("ABC")
                for v in [t["damaged"], *t["choices"].values()]
            )
        )
        matches = [k for k, v in t["choices"].items() if v == reference]
        pick = matches[0] if len(matches) == 1 and t["damaged"] != reference else None
        require(
            t["selected"] == pick
            and t["verified"] is (pick is not None and order[int(pick)] == sites)
        )
        for k, v in t["choices"].items():
            restore = set(order[int(k)])
            if restore.issuperset(sites):
                require(v == reference)
            if not restore.intersection(sites):
                require(v == t["damaged"])


def replay(key):
    folder = s.ROOT / key
    rows = roster()
    require(
        read(folder / "plan.json")
        == dict(ids=[r["id"] for r in rows], spec_sha256=digest([spec(key, r) for r in rows]))
    )
    with (folder / "run.jsonl").open("rb") as stream:
        raw = stream.read(8 * 1024**2 + 1)
    require(len(raw) <= 8 * 1024**2)
    events = map(document, raw.splitlines())
    fits = []
    costs = []
    for j in range(0, len(rows), BATCH):
        batch = rows[j : j + BATCH]
        test = batch[0]["split"] == "test"
        if test and not fits:
            for fold in range(4):
                fit = next(events)
                validate_fit(fit, fold, rows[:j])
                fits.append(fit)
        costs.append(consume(events, key, batch, test, changes=7, extra_heads=("conservative",)))
    require(not any(True for _ in events))
    tests = [r for r in rows if r["split"] == "test"]
    for r in tests:
        r["plain"] = r["trained"]
        r["conservative"] = decision(r["conservative"])
        r["chosen"] = r[fits[r["fold"]]["selected"]]
        a, b, _ = r["logits"]
        require(a != b)
        r["ab"] = "A" if a > b else "B"
    accounting = {k: round(sum(c[k] for c in costs), 4) for k in costs[0]}
    return tests, fits, dict(accounting, sha256=sha256(raw).hexdigest())


def performance(rows):
    y = [r["gold"] for r in rows]
    native = [r["native"] for r in rows]
    result = {}
    for mode in ("native", "ab", "bias", "plain", "conservative", "chosen", "guarded"):
        answers = [r[mode] for r in rows]
        result[mode] = dict(
            correct=sum(a == b for a, b in zip(answers, y)), **delta(y, native, answers)
        )
    return result


def scope(rows):
    left = [r for r in rows if r["gold"] != "C"]
    right = [r for r in rows if r["gold"] == "C"]
    matched = {r["pair"]: r["native"] == r["gold"] for r in left}
    require(len(matched) == len(left) == len(right))
    n = sum(r["native"] == "C" and matched[r["pair"]] for r in right)
    return dict(paired_native=n, valid=performance(left), invalid=performance(right))


def early(rows, fits):
    errs = [r["gold"] != r["native"] for r in rows]
    risk = forecast([r["risk"] for r in rows], errs)
    prior = forecast([fits[r["fold"]]["prior"] for r in rows], errs)
    late = forecast(
        [1 - 1 / sum(exp(z - max(r["logits"])) for z in r["logits"]) for r in rows], errs
    )
    passed = (
        risk["auc"] is not None
        and risk["auc"] >= 0.8
        and risk["auc"] > late["auc"]
        and risk["brier"] < prior["brier"]
        and risk["top_quarter_recall"] * 4 >= 1.5
    )
    return dict(errors=sum(errs), risk=risk, late=late, prior=prior, passed=passed)


def recovery(rows, fits):
    trials = []
    for fit in fits:
        test = [r for r in rows if r["fold"] == fit["fold"]]
        for j, t in enumerate(fit["trials"]):
            damaged = [r["faults"][j] for r in test]
            after = [r["restores"][j] for r in test]
            reference = [r["plain"] for r in test]
            require(after == (reference if t["verified"] else damaged))
            if t["verified"] or not t["sites"]:
                require(after == reference and all(r["parity"][j] for r in test))
            options = t["choices"].values()
            trials.append(
                dict(
                    sham=not t["sites"],
                    call=t["selected"] is not None,
                    verified=t["verified"],
                    only_change=sum(v != t["damaged"] for v in options) == 1,
                    ambiguous=sum(v == fit["dev"]["plain"] for v in options) > 1,
                    **delta([r["gold"] for r in test], damaged, after),
                )
            )
    faults = [t for t in trials if not t["sham"]]
    return dict(
        faults=len(faults),
        shams_rejected=sum(t["sham"] and not t["call"] for t in trials),
        **{
            k: sum(t[k] for t in faults)
            for k in ("call", "verified", "only_change", "ambiguous", "gains", "losses")
        },
    )


def audit(key):
    rows, fits, accounting = replay(key)
    pin = apply_contract(rows)
    axes = {a: scope([r for r in rows if r["axis"] == a]) for a in AXES}
    domains = {d: scope([r for r in rows if r["domain"] == d]) for d in DOMAINS}
    visible = [r for r in rows if r["gold"] != "C"]
    total = scope(rows)
    v = total["valid"]
    chosen = v["chosen"]
    training = (
        chosen["correct"] > max(v["native"]["correct"], v["ab"]["correct"])
        and chosen["losses"] == 0
        and chosen["false_support"] <= v["native"]["false_support"]
    )
    binding = (
        all(a["invalid"]["native"]["correct"] >= 0.90 * 24 for a in axes.values())
        and total["invalid"]["native"]["false_support"] == 0
        and v["native"]["correct"] >= 0.90 * 216
    )
    return dict(
        accounting=accounting,
        contract=pin,
        scope_pass=binding,
        training_pass=training,
        overall=total,
        axes=axes,
        domains=domains,
        eligible=sum(r["status"] == "clear" for r in rows),
        scope_errors=sum((r["status"] == "clear") != (r["gold"] != "C") for r in rows),
        selected=[f["selected"] for f in fits],
        prediction=early(visible, fits),
        rollback=recovery(rows, fits),
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    dest = s.ROOT / "summary.json"
    result = {key: audit(key) for key in s.KEYS}
    if args.write:
        with dest.open("x") as f:
            print(json.dumps(result, sort_keys=True, indent=2), file=f)
    require(read(dest) == result)
    print("Scope, predictions, training gates and competing restores verified")
