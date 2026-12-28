"""Pin, run and audit the short reasoning comparator and paired prose readings."""

from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from collections.abc import Callable
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Optional

from neural_lab.protocol import digest
from neural_lab.review import verdict
from . import ledger_122 as model
from .holdout_123 import cases as development
from .prose_126 import READERS, Reading, interpret, require

Case = tuple[str, str, str, str, str]
Reader = Callable[[str, str, str], Optional[Reading]]
REPORTS = model.ROOT.parent


def schedule(cases: list[Case]) -> list[dict[str, str]]:
    require(Counter(s[0] for s in cases) == {d: 6 for d in READERS})
    require(len({s[1] for s in cases}) == len(cases))
    jobs = []
    for i, (d, f, t, a, b) in enumerate(cases):
        require(t.count("{}") == 1 and a.casefold() != b.casefold())
        for k, v in enumerate((a, b)):
            prompt = model.reason_prompt(dict(domain=d, facts=f), t.format(v))
            jobs.append(dict(id=f"{i}/{k}/reason", arm="reason", prompt=prompt))
    return sorted(jobs, key=lambda j: (-len(j["prompt"]), j["id"]))


def compare(
    cases: list[Case],
    baseline: list[str],
    reader: Reader,
    prior: list[str] | None = None,
    *,
    fallback: bool = False,
) -> dict[str, Any]:
    require(len(baseline) == 2 * len(cases))
    rows = []
    for i, (domain, facts, question, gold, foil) in enumerate(cases):
        reading = reader(domain, facts, question) if domain in READERS else None
        for k, claim in enumerate((gold, foil)):
            n = 2 * i + k
            if domain not in READERS:
                require(prior is not None)
                assert prior is not None
                predicted = prior[n]
            elif reading is None:
                predicted = baseline[n] if fallback else "review"
            else:
                predicted = "A" if reading.value.casefold() == claim.casefold() else "B"
            rows.append(
                dict(subject=i, domain=domain, gold="AB"[k], reason=baseline[n], route=predicted)
            )
    return {
        d: {
            method: counts([r for r in rows if r["domain"] == d or d == "all"], method)
            for method in ("route", "reason")
        }
        for d in sorted({c[0] for c in cases} | {"all"})
    }


def counts(rows: list[dict[str, Any]], method: str) -> dict[str, int]:
    return dict(
        total=len(rows),
        correct=sum(r[method] == r["gold"] for r in rows),
        false_support=sum(r[method] == "A" and r["gold"] == "B" for r in rows),
        false_reject=sum(r[method] == "B" and r["gold"] == "A" for r in rows),
        review=sum(r[method] == "review" for r in rows),
    )


def regression(reader: Reader) -> dict[str, Any]:
    prior = json.loads((REPORTS / "transfer-123/corrected/summary.json").read_bytes())["rows"]
    return compare(
        development(), [r["reason"] for r in prior], reader, [r["ledger"] for r in prior]
    )


def save(path: Path, data: object) -> None:
    with path.open("x") as out:
        print(json.dumps(data, indent=2, sort_keys=True), file=out)


def outcomes(
    log: Path, jobs: list[dict[str, str]], *, in_job_order: bool = False
) -> tuple[list[str], dict[str, Any]]:
    events = iter(map(json.loads, log.read_bytes().splitlines()))
    answers: dict[str, str] = {}
    seconds = 0.0
    tokens = 0
    forced = 0
    for pos in range(0, len(jobs), model.BATCH):
        batch = jobs[pos : pos + model.BATCH]
        for job in batch:
            e = next(events)
            require(
                e["kind"] == "start"
                and e["id"] == job["id"]
                and e["prompt_sha256"] == sha256(job["prompt"].encode()).hexdigest()
            )
        for i, job in enumerate(batch):
            e = next(events)
            require(e["kind"] == "finish" and e["id"] == job["id"])
            tokens += e["input_tokens"] + e["output_tokens"]
            forced += int("forced" in e)
            if not i:
                seconds += e["batch_seconds"]
            answers[e["id"]] = model.final_letter(e["text"]) or verdict(e["forced"])
    require(next(events, None) is None and len(answers) == len(jobs))
    ids = (
        [j["id"] for j in jobs]
        if in_job_order
        else [f"{i // 2}/{i % 2}/reason" for i in range(len(jobs))]
    )
    return [answers[k] for k in ids], dict(
        planned=len(jobs),
        started=len(jobs),
        finished=len(answers),
        failed=0,
        retried=0,
        missing=0,
        forced=forced,
        tokens=tokens,
        seconds=round(seconds, 3),
        hosted_cost=0,
        log=sha256(log.read_bytes()).hexdigest(),
    )


def _history(cases: list[Case], reader: Reader, panels: tuple[list[Case], ...]) -> dict[str, Any]:
    seen = {r[1] for r in development()}
    scores = {}
    for number, past in enumerate(panels, 126):
        seen.update(s[1] for s in past)
        old, _ = outcomes(REPORTS / f"prose-{number}/reason.jsonl", schedule(past))
        scores["prior_panel" if number == 126 else f"prior_{number}"] = compare(past, old, reader)
    require(not seen.intersection(s[1] for s in cases))
    return scores


def run(panel: str, cases: list[Case], reader: Reader, *panels: list[Case]) -> None:
    p = ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["freeze", "run", "record", "audit"])
    action = p.parse_args().action
    root = REPORTS / panel
    plan, log, summary = (root / name for name in ("plan.json", "reason.jsonl", "summary.json"))
    jobs = schedule(cases)
    metadata = dict(
        model="Qwen3-4B@1cfa9a7208912126459214e8b04321603b3df60c",
        device="cpu BF16",
        threads=4,
        cases=digest(cases),
        prompts=digest(jobs),
        calls=len(jobs),
        repetitions=1,
        cap=model.CAP["reason"],
        batch=model.BATCH,
        seconds=900,
    )
    if action == "freeze":
        root.mkdir(exist_ok=True)
        save(plan, metadata)
        return
    require(json.loads(plan.read_bytes()) == metadata)
    if action == "run":
        model.infer(jobs, log, ("reason",), 900)
        return
    baseline, cost = outcomes(log, jobs)
    dev = regression(reader)
    fresh = compare(cases, baseline, reader)
    history = _history(cases, reader, panels)
    required = [dev, fresh, *history.values()]
    passed = [
        d
        for d in sorted(READERS)
        if all(s[d]["route"]["correct"] == s[d]["route"]["total"] for s in required)
    ]
    data: dict[str, Any] = dict(development=dev, independent=fresh, passed=passed, accounting=cost)
    data.update(history)
    if len(panels) == 2:
        data["fallback"] = compare(cases, baseline, reader, fallback=True)["all"]["route"]
        data["readings"] = [r.value if (r := reader(d, f, t)) else None for d, f, t, _, _ in cases]
        data["exact_subjects"] = sum(
            value == s[3] for value, s in zip(data["readings"], cases, strict=True)
        )
    if action == "record":
        save(summary, data)
    require(json.loads(summary.read_bytes()) == data)
    print(panel, dev["all"]["route"], fresh["all"], passed)


if __name__ == "__main__":
    from .challenge_126 import cases

    run("prose-126", cases(), interpret)
