"""Compare decisions, independent support and observed call paths at one evidence cut."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from vitryc.adapters import _id, _int
from vitryc.execution import RunRecord
from vitryc.sdk import Vitryc


@dataclass(frozen=True)
class Question:
    """The operator, not the agent, defines what the two verdicts mean."""

    subject: str
    contract: str
    at: int
    known: int
    positive: str
    negative: str

    def __post_init__(self):
        for value in (self.subject, self.contract, self.positive, self.negative):
            _id(value)
        _int(self.at)
        _int(self.known)
        if self.positive == self.negative:
            raise ValueError("The two decisions must be distinct")

    def binding(self) -> dict:
        return {"subject": self.subject, "contract": self.contract}


def reference(client: Vitryc, evidence: dict, question: Question) -> dict:
    """Resolve only the selected claim. Never use agent-supplied evidence labels."""
    if evidence.get("run") != question.subject:
        raise ValueError("Evidence belongs to another subject")
    finding = client.verify(
        evidence, contract=question.contract, at=question.at, known=question.known
    )
    return {
        "contract_pin": client.contract_pin(question.contract),
        "target": finding["target"],
        "status": finding["status"],
        "failed": finding["failed"],
        "missing": finding["missing"],
        "pending": finding["pending"],
    }


def support(decision: Any, status: str, question: Question) -> str:
    """An unknown finding is not evidence for the negative decision."""
    if type(decision) is not str or decision not in (question.positive, question.negative):
        return "unknown"
    expected = {"clear": question.positive, "violation": question.negative}.get(status)
    if expected is None:
        return "unknown"
    return "supported" if decision == expected else "contradicted"


def path(run: RunRecord) -> list[dict]:
    """Normalize generated parent IDs and cache hits, not missing or blocked calls."""
    by_id: dict[str, int] = {}
    result = []
    for step in sorted(run.spans, key=lambda s: s.seq):
        if (
            step.run_id != run.id
            or step.id in by_id
            or (result and step.seq <= result[-1]["seq"])
            or (step.parent_id is not None and step.parent_id not in by_id)
        ):
            raise ValueError("Inconsistent span identity, parent or sequence")
        by_id[step.id] = step.seq
        result.append(
            {
                "seq": step.seq,
                "parent": by_id.get(step.parent_id),
                "name": step.name,
                "kind": step.kind,
                "effect": step.effect,
                "model": step.model,
                "status": ("error" if step.error else "ok")
                if step.status == "replayed"
                else step.status,
            }
        )
    return result


def measured(run: RunRecord) -> bool:
    return (
        run.mode in ("recorded", "reexecution")
        and run.status == "ok"
        and run.finished_at is not None
        and bool(run.spans)
        and all(s.status in ("ok", "replayed") and s.error is None for s in run.spans)
    )


def compare(
    client: Vitryc, question: Question, evidence: dict, original: RunRecord, *branches: RunRecord
) -> dict:
    """Compare direct reruns only. Report unknowns as unknowns, never as unchanged."""
    if original.mode != "recorded" or original.parent_run_id is not None:
        raise ValueError("Start with a recorded root run")
    ref = reference(client, evidence, question)
    rows: list[dict] = []
    seen = set()
    for run in (original, *branches):
        if run.id in seen or run.metadata.get("question") != question.binding():
            raise ValueError("Duplicate run or wrong question binding")
        seen.add(run.id)
        if run is not original and (
            run.parent_run_id != original.id
            or run.name != original.name
            or run.forked_from_span_id not in {s.id for s in original.spans}
            or run.mode not in ("simulation", "reexecution")
        ):
            raise ValueError("Expected a direct experiment on the original")
        route = path(run)
        complete = measured(run)
        decision = run.decision if complete and type(run.decision) is str else None
        verdict = support(decision, ref["status"], question)
        row = {
            "run": run.id,
            "mode": run.mode,
            "status": run.status,
            "measured": complete,
            "decision": decision,
            "support": verdict,
            "path": route,
            "replayed": sum(s.status == "replayed" for s in run.spans),
            "fork_at": run.forked_from_span_id,
        }
        if rows:
            base = rows[0]
            row["changed"] = {
                "decision": decision != base["decision"]
                if decision is not None and base["decision"] is not None
                else None,
                "support": verdict != base["support"]
                if "unknown" not in (verdict, base["support"])
                else None,
                "path": route != base["path"] if complete and base["measured"] else None,
            }
        rows.append(row)
    return {"question": vars(question).copy(), "reference": ref, "runs": rows}
