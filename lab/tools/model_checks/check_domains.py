"""Replay predictions, held-out folds and sandbox decisions without PyTorch or weights."""

import argparse
from hashlib import sha256
import json
from math import exp, isfinite
from random import Random
from statistics import mean

from neural_lab.protocol import digest, predict, read
from neural_lab.replay import _event, _batch
from vitryc.adapters import document
from .domain_cases import DOMAINS, LABELS, roster, unavailable
from .domains import ANCHOR, BATCH, KEYS, ROOT, SNAPSHOTS, spec

LAYERS = {"mini": 15, "q25": 12, "small": 14, "smol": 16, "four": 18}


def require(condition):
    if not condition:
        raise ValueError("Domain audit mismatch")


def delta(gold, before, after):
    pairs = list(zip(gold, before, after, strict=True))
    return dict(
        total=len(pairs),
        gains=sum(a != y == b for y, a, b in pairs),
        losses=sum(a == y != b for y, a, b in pairs),
        false_support=sum(y != "A" and b == "A" for y, _, b in pairs),
    )


def gate(gold, before, after):
    d = delta(gold, before, after)
    return d["gains"] > 0 and not (d["losses"] or d["false_support"])


def verify_trial(trial, idx, aliases, fit, gold, anchored):
    require(trial["aliases"] == aliases and trial["injected"] == idx)
    damaged = trial["damaged"]
    clean = fit["dev_clean"]
    options = trial["options"]
    require(set(options) == set("0123") and len(damaged) == len(gold))
    expected = {str(j): clean if i == idx else damaged for j, i in enumerate(aliases)}
    require(expected == options)
    diff = delta(gold, damaged, clean)
    strict = (
        str(aliases.index(idx))
        if idx is not None and diff["gains"] and not diff["losses"]
        else None
    )
    require(strict == trial["selected"])
    changed = [k for k, v in options.items() if v != damaged]
    guess = changed[0] if len(changed) == 1 else None
    if anchored:
        require(trial["candidate"] == guess and trial["verified"] == (guess is not None))
    selected = guess if anchored else strict
    return dict(
        injected=idx,
        strict=strict,
        baseline=guess,
        selected=selected,
        dev_gains=diff["gains"],
        dev_losses=diff["losses"],
    )


def check_fit(fit, fold, source, anchored):
    require(fit["kind"] == "fit" and fit["fold"] == fold)
    dev = [r for r in source if r["fold"] != fold and r["split"] == "dev"]
    train = [r for r in source if r["fold"] != fold and r["split"] == "train"]
    require(len(dev) == fit["dev"] == 108 and len(train) == fit["train"] == 324)
    gold = "".join(r["gold"] for r in dev)
    require(fit["dev_native"] == "".join(r["native"] for r in dev))
    for subset, prior in [(train, fit["error_prior"])] + [
        ([r for r in train if unavailable(r["text"]) == bool(b)], p)
        for b, p in enumerate(fit["missing_priors"])
    ]:
        require(abs(mean(r["native"] != r["gold"] for r in subset) - prior) < 1e-6)
    rng = Random(10700 + fold)
    order = [0, 1, 2, 3, None]
    rng.shuffle(order)
    summary = []
    for j, (trial, idx) in enumerate(zip(fit["trials"], order, strict=True)):
        aliases = list(range(4))
        rng.shuffle(aliases)
        require(trial["index"] == j and trial["changed_sha256"] == fit["weights"][f"fault{j}"])
        if idx is None:
            require(
                trial["damaged"] == fit["dev_clean"]
                and trial["changed_sha256"] == fit["weights"]["clean"]
            )
        summary.append(verify_trial(trial, idx, aliases, fit, gold, anchored))
    return dict(dev_gate=gate(gold, fit["dev_native"], fit["dev_clean"]), trials=summary)


def decision(values):
    require(len(values) == 3 and all(type(x) in (int, float) and isfinite(x) for x in values))
    return predict(values)


def consume(events, key, rows, test, *, changes=5, extra_heads=()):
    starts = []
    risks = []
    stamp = None
    for row in rows:
        start, stamp = _event(events, stamp)
        starts.append(start)
    if test:
        for row in rows:
            item, stamp = _event(events, stamp)
            require(
                item["kind"] == "forecast"
                and item["id"] == row["id"]
                and item["layer"] == LAYERS[key]
                and type(item["risk"]) in (int, float)
                and 0 <= item["risk"] <= 1
            )
            risks.append(item["risk"])
    outcomes = []
    extra = []
    for row in rows:
        item, stamp = _event(events, stamp)
        if test:
            extra.append(
                {
                    k: item.pop(k)
                    for k in ("learned", "bias", "faults", "restores", "parity", *extra_heads)
                }
            )
        outcomes.append(item)
    scores, cost = _batch(iter(starts + outcomes), [spec(key, r) for r in rows])
    for i, (r, z) in enumerate(zip(rows, scores)):
        r.update(native=predict(z), logits=z)
        if test:
            item = extra[i]
            require(item["bias"] in tuple(LABELS))
            require(len(item["faults"]) == len(item["restores"]) == len(item["parity"]) == changes)
            require(
                all(v in LABELS for v in item["faults"] + item["restores"])
                and all(type(v) is bool for v in item["parity"])
            )
            r.update(item, trained=decision(item["learned"]), risk=risks[i])
    return cost


def split_log(key, folder=None):
    if folder is None:
        folder = ROOT / key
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
    checks = []
    costs = []
    for start in range(0, len(rows), BATCH):
        batch = rows[start : start + BATCH]
        test = batch[0]["split"] == "test"
        if test and not fits:
            for fold in range(4):
                fit = next(events)
                checks.append(check_fit(fit, fold, rows[:start], key in ANCHOR))
                fits.append(fit)
        costs.append(consume(events, key, batch, test))
    require(not any(True for _ in events))
    costs = {k: round(sum(c[k] for c in costs), 4) for k in costs[0]}
    return (
        [r for r in rows if r["split"] == "test"],
        fits,
        checks,
        dict(costs, log_sha256=sha256(raw).hexdigest()),
    )


def scores(rows):
    gold = "".join(r["gold"] for r in rows)
    native = "".join(r["native"] for r in rows)
    trained = "".join(r["trained"] for r in rows)
    metrics = delta(gold, native, trained)
    for field in ("native", "trained", "bias"):
        metrics[field] = sum(r[field] == r["gold"] for r in rows)
    metrics["original_false_support"] = sum(r["gold"] != "A" and r["native"] == "A" for r in rows)
    for field in ("native", "learned"):

        def rule(r):
            if unavailable(r["text"]):
                return "C"
            a, b = r["logits" if field == "native" else "learned"][:2]
            require(a != b)
            return "A" if a > b else "B"

        metrics[field + "_with_missing_rule"] = sum(rule(r) == r["gold"] for r in rows)
    return metrics


def forecast(scores, errors):
    pos = [v for v, e in zip(scores, errors) if e]
    neg = [v for v, e in zip(scores, errors) if not e]
    auc = mean((x > y) + 0.5 * (x == y) for x in pos for y in neg) if pos and neg else None
    n = len(scores) // 4
    cutoff = sorted(scores, reverse=True)[n - 1]
    weight = (n - sum(v > cutoff for v in scores)) / scores.count(cutoff)
    recall = sum((v > cutoff) + weight * (v == cutoff) for v in pos) / len(pos) if pos else None
    return dict(
        auc=auc, brier=mean((v - e) ** 2 for v, e in zip(scores, errors)), top_quarter_recall=recall
    )


def warnings(rows, fits):
    errors = [int(r["native"] != r["gold"]) for r in rows]
    confidence = [1 - 1 / sum(exp(z - max(r["logits"])) for z in r["logits"]) for r in rows]
    early = forecast([r["risk"] for r in rows], errors)
    prior = forecast([fits[r["fold"]]["error_prior"] for r in rows], errors)
    missing = forecast(
        [fits[r["fold"]]["missing_priors"][int(unavailable(r["text"]))] for r in rows], errors
    )
    late = forecast(confidence, errors)
    passes = (
        early["auc"] is not None
        and early["auc"] >= 0.8
        and early["auc"] > max(missing["auc"], late["auc"])
        and early["brier"] < prior["brier"]
        and early["top_quarter_recall"] >= 0.5
    )
    return dict(
        errors=sum(errors),
        early=early,
        prior=prior,
        missing=missing,
        confidence=late,
        passes=passes,
    )


def rollback(rows, checks):
    trials = []
    for fold, check in enumerate(checks):
        test = [r for r in rows if r["fold"] == fold]
        for j, t in enumerate(check["trials"]):
            before = "".join(r["faults"][j] for r in test)
            after = "".join(r["restores"][j] for r in test)
            clean = "".join(r["trained"] for r in test)
            gold = "".join(r["gold"] for r in test)
            parity = all(r["parity"][j] is True for r in test)
            require(after == (before if t["selected"] is None else clean))
            if t["selected"] is not None or t["injected"] is None:
                require(parity)
            trials.append(
                dict(
                    **t,
                    parity=parity,
                    destroyed=delta(gold, clean, before)["losses"],
                    **delta(gold, before, after),
                )
            )
    faulty = [t for t in trials if t["injected"] is not None]
    shams = [t for t in trials if t["injected"] is None]
    return dict(
        faults=len(faulty),
        strict_calls=sum(t["strict"] is not None for t in faulty),
        only_changed_baseline=sum(t["baseline"] is not None for t in faulty),
        applied=sum(t["selected"] is not None for t in faulty),
        shams_rejected=sum(t["selected"] is None for t in shams),
        exact_restores=sum(t["parity"] for t in faulty),
        **{k: sum(t[k] for t in faulty) for k in ("destroyed", "gains", "losses")},
    )


def audit(key, folder=None):
    rows, fits, checks, accounting = split_log(key, folder)
    all_scores = scores(rows)
    visible = scores([r for r in rows if r["gold"] != "C"])
    domains = {d: scores([r for r in rows if r["domain"] == d]) for d in DOMAINS}
    wins = sum(v["trained"] > v["native"] for v in domains.values())
    transfer = (
        all_scores["trained"] > max(all_scores["native"], all_scores["bias"])
        and visible["gains"] > visible["losses"]
        and all_scores["false_support"] < all_scores["original_false_support"]
        and wins >= 9
    )
    return dict(
        model=SNAPSHOTS[key]["model"],
        accounting=accounting,
        overall=all_scores,
        visible=visible,
        domains=domains,
        improving_domains=wins,
        transfer=transfer,
        development_gate=[c["dev_gate"] for c in checks],
        deploy=transfer
        and all(c["dev_gate"] for c in checks)
        and not (all_scores["losses"] or all_scores["false_support"]),
        prediction=warnings(rows, fits),
        visible_prediction=warnings([r for r in rows if r["gold"] != "C"], fits),
        top_quarter_explicit_missing=sum(
            r["gold"] == "C" for r in sorted(rows, key=lambda r: -r["risk"])[: len(rows) // 4]
        ),
        by_domain_risk={d: warnings([r for r in rows if r["domain"] == d], fits) for d in DOMAINS},
        rollback=rollback(rows, checks),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    result = {key: audit(key) for key in KEYS + ANCHOR}
    dest = ROOT / "summary.json"
    if parser.parse_args().write:
        with dest.open("x") as f:
            print(json.dumps(result, indent=2, sort_keys=True), file=f)
    require(result == read(dest))
    print("All held-out domain metrics, forecasts and restoration decisions reproduced")
