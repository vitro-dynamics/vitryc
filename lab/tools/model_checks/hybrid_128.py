"""Offline research batch for the predeclared secondary route. Not an approval API."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Literal, Sequence

from neural_lab.protocol import digest
from . import ledger_122 as model
from .measure_126 import outcomes, save
from .prose_126 import require
from .prose_128 import NORMALIZE, interpret


@dataclass(frozen=True)
class Question:
    domain: str
    evidence: str
    template: str
    proposed: str


@dataclass(frozen=True)
class Finding:
    via: Literal["interpreter", "model", "review"]
    supported: bool | None


def route(questions: Sequence[Question], directory: Path, *, infer: bool = False) -> list[Finding]:
    """Check a small batch of trusted synthetic examples. Model fallback is opt-in.

    Requires a new private directory for prompts' hashes and potentially sensitive completions.
    The 'model' path considers the specific claim and does not reconstruct a missing field.
    """
    require(0 < len(questions) <= 96)
    queue = []
    findings = []
    for i, q in enumerate(questions):
        require(
            q.domain in NORMALIZE and 0 < len(q.evidence) <= 1000 and 0 < len(q.template) <= 250
        )
        require(q.template.count("{}") == 1 and q.template.count("{") == q.template.count("}") == 1)
        require(0 < len(q.proposed) <= 100 and q.proposed == q.proposed.strip())
        reading = interpret(q.domain, q.evidence, q.template)
        if reading:
            findings.append(
                Finding("interpreter", reading.value.casefold() == q.proposed.casefold())
            )
        else:
            findings.append(Finding("review", None))
            prompt = model.reason_prompt(
                dict(domain=q.domain, facts=q.evidence), q.template.format(q.proposed)
            )
            queue.append(dict(id=str(i), arm="reason", prompt=prompt))
    queue.sort(key=lambda j: (-len(j["prompt"]), j["id"]))
    directory.mkdir(mode=0o700)
    log = directory / "reason.jsonl"
    save(
        directory / "plan.json",
        dict(
            inputs=digest([asdict(q) for q in questions]),
            queue=digest(queue),
            calls=len(queue) if infer else 0,
            model="Qwen3-4B@1cfa9a7208912126459214e8b04321603b3df60c",
            seconds=900,
            cap=model.CAP["reason"],
        ),
    )
    if infer and queue:
        model.infer(queue, log, ("reason",), 900)
        letters, stats = outcomes(log, queue, in_job_order=True)
        for job, letter in zip(queue, letters, strict=True):
            require(letter in ("A", "B"))
            findings[int(job["id"])] = Finding("model", letter == "A")
        save(directory / "accounting.json", stats)
    save(directory / "findings.json", {"findings": [asdict(f) for f in findings]})
    return findings


def check_routing(directory: Path, *, execute: bool = False) -> None:
    """Check the actual sparse batch against the frozen full-batch simulation, not a new panel."""
    from .final_128 import cases
    from .measure_126 import REPORTS, schedule

    batch = [Question(d, f, t, v) for d, f, t, a, b in cases() for v in (a, b)]
    if execute:
        route(batch, directory, infer=True)
    full, _ = outcomes(REPORTS / "prose-128/reason.jsonl", schedule(cases()))
    saved = json.loads((directory / "findings.json").read_bytes())["findings"]
    require(len(saved) == len(batch))
    sparse = []
    for i, (q, row) in enumerate(zip(batch, saved, strict=True)):
        reading = interpret(q.domain, q.evidence, q.template)
        if reading:
            require(
                row
                == asdict(Finding("interpreter", reading.value.casefold() == q.proposed.casefold()))
            )
        else:
            sparse.append(
                dict(
                    id=str(i),
                    arm="reason",
                    prompt=model.reason_prompt(
                        dict(domain=q.domain, facts=q.evidence), q.template.format(q.proposed)
                    ),
                )
            )
    sparse.sort(key=lambda j: (-len(j["prompt"]), j["id"]))
    plan = json.loads((directory / "plan.json").read_bytes())
    require(
        plan["inputs"] == digest([asdict(q) for q in batch])
        and plan["queue"] == digest(sparse)
        and plan["calls"] == len(sparse)
    )
    letters, stats = outcomes(directory / "reason.jsonl", sparse, in_job_order=True)
    require(stats == json.loads((directory / "accounting.json").read_bytes()))
    drift = 0
    for job, letter in zip(sparse, letters, strict=True):
        n = int(job["id"])
        require(saved[n] == asdict(Finding("model", letter == "A")))
        drift += int(letter != full[n])
    print(
        "Actual fallback calls:",
        len(sparse),
        "changed from full batch:",
        drift,
        "correct:",
        sum(r["supported"] == (i % 2 == 0) for i, r in enumerate(saved)),
    )


if __name__ == "__main__":
    from argparse import ArgumentParser
    from .measure_126 import REPORTS

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "audit"])
    check_routing(REPORTS / "prose-128/sparse", execute=parser.parse_args().mode == "run")
