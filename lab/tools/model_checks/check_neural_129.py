"""Replay study 129, including paired owner bootstrap, without weights or ML packages."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from math import exp
from pathlib import Path
from random import Random
from typing import Iterable

from neural_lab.protocol import digest
from neural_lab.replay import _batch, _event, _number
from neural_lab.review import verdict
from vitryc.adapters import document
from .check_domains import forecast
from .neural_129 import BATCH, DEPTHS, LIMIT, ROOT, Case, Record, file_hash, panel, verify

BOOT = 4000
CHEAP = ("constant", "characters", "possible_indirect")
EARLY = tuple(map(str, DEPTHS))


def warning(margins: list[float]) -> float:
    current = margins[-1]
    z = exp(-abs(current))
    flips = sum(verdict(m) != verdict(current) for m in margins)
    return flips / len(margins) + z / (1 + z)


@dataclass(frozen=True)
class Observation:
    case: Case
    answer: str
    scores: dict[str, float]

    @property
    def error(self) -> bool:
        return self.answer != self.case.gold

    @property
    def owner(self) -> str:
        return self.case.repo.split("/")[0]


def observe(case: Case, margins: list[float], final: float) -> Observation:
    scores = {k: warning(margins[:i]) for i, k in enumerate(EARLY, 1)}
    scores.update(
        final=warning([final]),
        constant=0.0,
        characters=len(case.text),
        possible_indirect=int(case.possible_indirect),
    )
    return Observation(case, verdict(final), scores)


def replay(path: Path) -> tuple[list[Observation], Record]:
    cases = panel()
    verify(cases)
    raw = path.read_bytes()
    events = map(document, raw.decode("utf-8").splitlines())
    header, start = _event(events, None)
    expected = dict(
        kind="run",
        time=header["time"],
        plan_sha256=file_hash(ROOT / "plan.json"),
        threads=4,
        device="cpu",
        dtype="torch.bfloat16",
        torch=header.get("torch"),
        transformers=header.get("transformers"),
    )
    if digest(header) != digest(expected) or not all(
        isinstance(header[k], str) and header[k] for k in ("torch", "transformers")
    ):
        raise ValueError("Wrong execution metadata")
    stamp = start
    rows: list[Observation] = []
    costs: Counter[str] = Counter()
    for offset in range(0, len(cases), BATCH):
        batch = cases[offset : offset + BATCH]
        records: list[Record] = []
        margins: list[list[float]] = [[] for _ in batch]
        for _ in batch:
            event, stamp = _event(events, stamp)
            records.append(event)
        for depth in DEPTHS:
            for case, values in zip(batch, margins, strict=True):
                event, stamp = _event(events, stamp)
                m = event.get("margin")
                if not _number(m) or event != dict(
                    kind="early", time=event["time"], id=case.id, completed=depth, margin=m
                ):
                    raise ValueError("Missing or invalid intermediate margin")
                values.append(m)
        for _ in batch:
            event, stamp = _event(events, stamp)
            records.append(event)
        logits, cost = _batch(iter(records), [case.spec() for case in batch])
        costs.update(cost)
        for case, values, z in zip(batch, margins, logits, strict=True):
            rows.append(observe(case, values, z[0] - z[1]))
    elapsed = (stamp - start).total_seconds()
    if next(events, None) is not None or elapsed > LIMIT or costs["seconds"] > elapsed + 0.01:
        raise ValueError("Unexpected trailing event or time budget mismatch")
    return rows, dict(
        run=header,
        sha256=sha256(raw).hexdigest(),
        accounting=dict(costs, seconds=round(costs["seconds"], 4), elapsed=elapsed),
    )


def percentile(values: list[float], p: float) -> float:
    return sorted(values)[int((len(values) - 1) * p)]


def bootstrap(rows: list[Observation]) -> Record:
    """Cache twice Mann–Whitney wins by (error owner, success owner) for exact ties."""
    owners = sorted({r.owner for r in rows})
    errors = [[r for r in rows if r.owner == owner and r.error] for owner in owners]
    correct = [[r for r in rows if r.owner == owner and not r.error] for owner in owners]
    pairs = [
        (i, j) for i in range(len(owners)) for j in range(len(owners)) if errors[i] and correct[j]
    ]
    counts = [2 * len(errors[i]) * len(correct[j]) for i, j in pairs]
    wins = {
        k: [
            sum(
                2 * (x.scores[k] > y.scores[k]) + (x.scores[k] == y.scores[k])
                for x in errors[i]
                for y in correct[j]
            )
            for i, j in pairs
        ]
        for k in rows[0].scores
    }
    rng = Random(129)
    draws: list[dict[str, float]] = []
    for _ in range(BOOT):
        times = Counter(rng.choices(range(len(owners)), k=len(owners)))
        weights = [times[i] * times[j] for i, j in pairs]
        denominator = sum(w * c for w, c in zip(weights, counts, strict=True))
        if denominator:
            draws.append(
                {
                    k: sum(w * x for w, x in zip(weights, v, strict=True)) / denominator
                    for k, v in wins.items()
                }
            )
    result: Record = dict(owners=owners, draws=BOOT, invalid=BOOT - len(draws))
    if draws:
        result["auc_95"] = {
            k: [percentile([d[k] for d in draws], p) for p in (0.025, 0.975)] for k in wins
        }
        result["lower_gains"] = {
            k: {
                "cheap": percentile([d[k] - max(d[c] for c in CHEAP) for d in draws], 0.05 / 3),
                "final": percentile([d[k] - d["final"] for d in draws], 0.05 / 3),
            }
            for k in EARLY
        }
    return result


def counts(rows: list[Observation]) -> Record:
    return dict(
        n=len(rows),
        errors=sum(r.error for r in rows),
        false_support=sum(r.error and r.answer == "A" for r in rows),
        false_reject=sum(r.error and r.answer == "B" for r in rows),
        ties=sum(r.answer == "review" for r in rows),
    )


def group_counts(rows: list[Observation], keys: Iterable[str]) -> Record:
    groups: dict[str, list[Observation]] = {}
    for key, row in zip(keys, rows, strict=True):
        groups.setdefault(key, []).append(row)
    return {k: counts(v) for k, v in groups.items()}


def rank(rows: list[Observation], key: str) -> Record:
    data = forecast([r.scores[key] for r in rows], [r.error for r in rows])
    recall = data["top_quarter_recall"]
    return dict(
        auc=data["auc"],
        recall=recall,
        lift=None if recall is None else recall * len(rows) / (len(rows) // 4),
    )


def assess(rows: list[Observation]) -> Record:
    uncertainty = bootstrap(rows)
    metrics = {key: rank(rows, key) for key in rows[0].scores}
    within = {}
    for label in ("A", "B"):
        subset = [r for r in rows if r.case.gold == label]
        within[label] = {k: rank(subset, k)["auc"] for k in metrics}
    overall = counts(rows)
    eligible = 20 <= overall["errors"] <= len(rows) - 20 and uncertainty["invalid"] <= BOOT // 100
    useful = [
        k
        for k in EARLY
        if eligible
        and metrics[k]["auc"] >= 0.8
        and metrics[k]["lift"] >= 1.5
        and uncertainty["lower_gains"][k]["cheap"] > 0
    ]
    superior = [k for k in useful if uncertainty["lower_gains"][k]["final"] > 0]
    return dict(
        overall=overall,
        by_repo=group_counts(rows, (r.case.repo for r in rows)),
        by_relation=group_counts(rows, (r.case.relation for r in rows)),
        answer_controls_correct=dict(
            direct_only=sum(r.case.relation != "indirect" for r in rows),
            exact=len(rows),
            constant_yes=sum(r.case.gold == "A" for r in rows),
        ),
        metrics=metrics,
        within_gold_auc=within,
        bootstrap=uncertainty,
        eligible=eligible,
        earliest_useful=next(iter(useful), None),
        earliest_superior=next(iter(superior), None),
    )


def summary(folder: Path = ROOT) -> Record:
    rows, meta = replay(folder / "run.jsonl")
    return dict(meta, **assess(rows))


def audit(folder: Path = ROOT) -> None:
    if digest(summary(folder)) != digest(document((folder / "summary.json").read_text())):
        raise ValueError("Summary mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summarize", type=Path, metavar="RUN_DIRECTORY")
    args = parser.parse_args()
    if args.summarize:
        print(json.dumps(summary(args.summarize), sort_keys=True, indent=2))
    else:
        audit()
        print("Study 129: verified frozen panel, ordered log and summary")
