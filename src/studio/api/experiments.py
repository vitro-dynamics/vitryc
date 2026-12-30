"""Project-bound experiment operations. Only the operator supplies code and records."""

from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
from threading import Lock

from vitryc.adapters import _fields, _id, document
from vitryc.sdk import Vitryc, receipt
from vitryc.sdk.differential import Question, compare
from vitryc.sdk.experiments import model_matrix
from vitryc.sdk.localization import screen

from .errors import Conflict, NotFound
from .record_review import ReviewDirectory


# The largest series Studio can run: a model matrix of 5 rounds of a control and 8 models.
# Every series must fit in one comparison and one receipt (which allows 63 branches).
MAX_BRANCHES = 5 * (1 + 8)


class Experiments:
    def __init__(self, project, *, agent, starter, positive, negative, at, known, models):
        self.project = project
        self.reviews = ReviewDirectory.configured()
        self.agent = _id(agent)
        self.client, contract, self.records = Vitryc.starter(starter)
        self.question = Question(self.records["run"], contract, at, known, positive, negative)
        if not isinstance(models, list) or len(set(models)) != len(models):
            raise ValueError("Expected an operator model allowlist")
        self.models = tuple(_id(m) for m in models)
        self.lock = Lock()

    @classmethod
    def configured(cls, project):
        config = os.getenv("VITRYC_EXPERIMENT_FILE")
        if config:
            path = Path(config).resolve()
            data = document(path.read_text(encoding="utf-8"))
            _fields(data, "agent", "starter", "positive", "negative", "at", "known", "models")
            starter = _id(data["starter"])
            if starter.endswith(".json"):
                candidate = Path(starter)
                resolved = (path.parent / candidate).resolve()
                if candidate.is_absolute() or not resolved.is_relative_to(path.parent):
                    raise ValueError("Starter path must stay inside the experiment directory")
                data["starter"] = resolved
            return cls(project, **data)
        return cls(
            project,
            agent="release-check",
            starter="publish",
            positive="promote",
            negative="hold",
            at=20,
            known=30,
            models=["fixture/hold", "fixture/review"],
        )

    def fields(self, project, store, runners):
        if project != self.project or store is None:
            return {}

        def cut(at=None, known=None):
            q = self.question
            return replace(
                q, at=q.at if at is None else at, known=q.known if known is None else known
            )

        def load(key):
            run = store.get_run(key)
            if run is None:
                raise NotFound
            return run

        def matches(root):
            return (
                root.mode == "recorded"
                and not root.parent_run_id
                and root.name == self.agent
                and root.metadata.get("question") == self.question.binding()
            )

        def inputs(runId, branches=(), **times):
            if len(branches) > MAX_BRANCHES:
                raise ValueError(f"At most {MAX_BRANCHES} trial runs")
            root = load(runId)
            if not matches(root):
                raise ValueError("No operator binding for this run")
            return self.client, cut(**times), self.records, root, *(load(key) for key in branches)

        def differential(info, runId, **kwargs):
            if not matches(load(runId)):
                return None
            args = inputs(runId, **kwargs)
            report = compare(*args)
            question = args[1]

            def sources(info):
                finding = self.client.verify(
                    self.records, contract=question.contract, at=question.at, known=question.known
                )
                return [
                    {"name": event["agent"], "at": str(event["at"]), "seen": str(event["seen"])}
                    for event in finding["events"] if event["required"]
                ]

            return {
                "sources": sources,
                **report,
                "models": self.models,
                "runnable": runners.get(self.agent) is not None,
            }

        def execute(method, runId, at, known, **kwargs):
            agent = runners.get(self.agent)
            if agent is None or not matches(load(runId)):
                raise ValueError("This recording has no matching registered runner")
            if not self.lock.acquire(blocking=False):
                raise Conflict("An experiment is running")
            try:
                return method(
                    store,
                    runId,
                    agent=agent,
                    client=self.client,
                    question=cut(at, known),
                    evidence=self.records,
                    **kwargs,
                )
            finally:
                self.lock.release()

        def matrix(info, runId, spanId, models, repeats, at, known):
            if any(model not in self.models for model in models):
                raise ValueError("Model not enabled by the operator")
            return execute(
                model_matrix, runId, at, known, span_id=spanId, models=models, repeats=repeats
            )

        def localize(info, runId, candidates, at, known):
            if not 1 <= len(candidates) <= 4:
                raise ValueError("Choose 1–4 candidate edits")
            edits = {row["spanId"]: document(row["outputJson"]) for row in candidates}
            if len(edits) != len(candidates):
                raise ValueError("Duplicate candidate")
            return execute(screen, runId, at, known, candidates=edits)

        def issue(info, **kwargs):
            data, pin = receipt.issue(*inputs(**kwargs))
            return {"canonical": data.decode("ascii"), "pin": pin}

        def verify(info, canonical, pin, at, known):
            # Deliberately no lookup of traces or invocation of the agent.
            return receipt.verify(
                canonical.encode("utf-8"),
                pin=pin,
                client=self.client,
                question=cut(at, known),
                evidence=self.records,
            )

        return {
            "differential": differential,
            "modelMatrix": matrix,
            "localize": localize,
            "issueReceipt": issue,
            "verifyReceipt": verify,
        }
