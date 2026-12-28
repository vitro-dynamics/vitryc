"""Corrected Study 123 regression panel (not a new blind test)."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, cast
from neural_lab.protocol import digest
from neural_lab.review import render, verdict
from examples.review.content_checks import CHECKS, check
from vitryc.review import Domain
from . import ledger_122 as old
from .repair_123 import EXAMPLES, prompt, evaluate, require

# Never pair the amended questions with the original, proposal-contaminated log.
ROOT = old.ROOT.parent / "transfer-123" / "corrected"
LOG = ROOT / "final.jsonl"
PLAN = ROOT / "plan.json"
SUMMARY = ROOT / "summary.json"
METHODS = ("direct", "rules120", "reason", "ledger", "repair")
ARMS = ("direct", "ledger", "reason")


@dataclass(frozen=True)
class Subject:
    key: str
    domain: str
    facts: str
    template: str
    gold: str
    foil: str


def plan() -> tuple[list[Subject], list[dict[str, str]], dict[str, Any]]:
    from .holdout_123 import cases

    subs = [Subject(str(i), *row) for i, row in enumerate(cases())]
    require(Counter(s.domain for s in subs) == {d: 4 for d in old.TASKS})
    require(len(set(s.facts for s in subs)) == 48)
    jobs = []
    for s in subs:
        require(s.template.count("{}") == 1 and s.gold.casefold() != s.foil.casefold())
        sample = dict(domain=s.domain, facts=s.facts, template=s.template)
        ledger = old.ledger_prompt(sample)
        if s.domain == "math":
            require(s.gold not in ledger and s.foil not in ledger)
        jobs.append(dict(id=s.key + "/old", arm="ledger", prompt=ledger))
        if s.domain in EXAMPLES:
            jobs.append(
                dict(id=s.key + "/new", arm="ledger", prompt=prompt(s.domain, s.facts, s.template))
            )
        for k, value in enumerate((s.gold, s.foil)):
            claim = s.template.format(value)
            key = f"{s.key}/{k}/"
            jobs.append(dict(id=key + "direct", arm="direct", prompt=render(s.facts, claim)))
            jobs.append(
                dict(id=key + "reason", arm="reason", prompt=old.reason_prompt(sample, claim))
            )
    jobs.sort(key=lambda j: (ARMS.index(j["arm"]), -len(j["prompt"]), j["id"]))
    require(len(jobs) == 256)
    return (
        subs,
        jobs,
        dict(
            subjects=digest([asdict(s) for s in subs]),
            jobs=digest(jobs),
            count=len(jobs),
            deadline=900,
            batch=old.BATCH,
            caps=old.CAP,
        ),
    )


def checked(jobs: list[dict[str, str]]) -> tuple[dict[str, Any], dict[str, float]]:
    events = list(map(json.loads, LOG.read_bytes().splitlines()))
    complete = {}
    seconds = Counter[str]()
    for arm in ARMS:
        group = [j for j in jobs if j["arm"] == arm]
        for i in range(0, len(group), old.BATCH):
            batch = group[i : i + old.BATCH]
            for j in batch:
                e = events.pop(0)
                require(
                    e["kind"] == "start"
                    and e["id"] == j["id"]
                    and e["prompt_sha256"] == sha256(j["prompt"].encode()).hexdigest()
                )
            duration = events[0]["batch_seconds"]
            seconds[arm] += duration
            for j in batch:
                e = events.pop(0)
                require(
                    e["kind"] == "finish" and e["id"] == j["id"] and e["batch_seconds"] == duration
                )
                complete[j["id"]] = e
    require(not events and len(complete) == 256)
    return complete, dict(seconds)


def decisions(s: Subject, done: dict[str, Any]) -> list[dict[str, str]]:
    ledger = done[s.key + "/old"]["text"]
    fresh = done.get(s.key + "/new")
    value = (
        evaluate(s.domain, s.facts, s.template, fresh["text"])
        if fresh and not fresh["capped"]
        else None
    )
    rows = []
    for k, v in enumerate((s.gold, s.foil)):
        key = f"{s.key}/{k}/"
        direct = verdict(done[key + "direct"]["margin"])
        r = done[key + "reason"]
        reason = old.final_letter(r["text"]) or verdict(r["forced"])
        previous = old.judge(asdict(s), ledger, v)
        repaired = (
            previous
            if not fresh
            else "review"
            if value is None
            else "A"
            if value.casefold() == v.casefold()
            else "B"
        )
        route = (
            check(cast(Domain, s.domain), s.facts, s.template.format(v))
            if s.domain in CHECKS
            else direct
        )
        rows.append(
            dict(
                subject=s.key,
                domain=s.domain,
                gold="AB"[k],
                direct=direct,
                reason=reason,
                ledger=previous,
                repair=repaired,
                rules120=route if route is not None else "review",
            )
        )
    return rows


def tally(rows: list[dict[str, str]], method: str) -> dict[str, int]:
    return dict(
        correct=sum(r[method] == r["gold"] for r in rows),
        false_support=sum(r[method] == "A" and r["gold"] == "B" for r in rows),
        false_reject=sum(r[method] == "B" and r["gold"] == "A" for r in rows),
        review=sum(r[method] == "review" for r in rows),
        gains=sum(r[method] != r["gold"] == r["repair"] for r in rows),
        losses=sum(r[method] == r["gold"] != r["repair"] for r in rows),
    )


def score(subs: list[Subject], jobs: list[dict[str, str]]) -> dict[str, Any]:
    done, seconds = checked(jobs)
    rows = [r for s in subs for r in decisions(s, done)]
    overall = {m: tally(rows, m) for m in METHODS}
    domains = {
        d: {m: tally([r for r in rows if r["domain"] == d], m) for m in METHODS} for d in old.TASKS
    }
    new = overall["repair"]
    return dict(
        log=sha256(LOG.read_bytes()).hexdigest(),
        finished=len(done),
        seconds=seconds,
        forced=sum("forced" in e for e in done.values()),
        overall=overall,
        domains=domains,
        rows=rows,
        all_green=new["correct"] == 96,
        improved=new["correct"] > max(overall[m]["correct"] for m in METHODS[:-1])
        and not new["false_support"]
        and not overall["ledger"]["losses"],
    )


def save(path: Path, data: dict[str, Any]) -> None:
    with path.open("x") as f:
        print(json.dumps(data, indent=2, sort_keys=True), file=f)


def main() -> None:
    p = ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["freeze", "run", "write", "audit"])
    action = p.parse_args().action
    subs, jobs, meta = plan()
    if action == "freeze":
        ROOT.mkdir(exist_ok=True)
        save(PLAN, meta)
        return
    require(json.loads(PLAN.read_text()) == meta)
    if action == "run":
        old.infer(jobs, LOG, ARMS, meta["deadline"])
        return
    data = score(subs, jobs)
    if action == "write":
        save(SUMMARY, data)
    require(json.loads(SUMMARY.read_text()) == data)
    print(
        "Corrected Transfer 123 regression verified:",
        data["overall"],
        "all green:",
        data["all_green"],
        "improved:",
        data["improved"],
    )


if __name__ == "__main__":
    main()
