"""Read-only adapter interface for evidence from an application-controlled export."""

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Protocol
from vitryc.types import Document

from vitryc.adapters import _fields, _id, _int


class EvidenceAdapter(Protocol):
    """Return one run/model/events trace. Never derive an observed link from a policy."""

    def normalize(self, payload: dict) -> dict: ...


class EventExport:
    """Map application event names to (event id, policy) independently of the raw export.

    A one-event-per-role workflow may revise its facts. The upstream export must
    include actor names and explicit input references; coverage is never inferred.
    """

    def __init__(self, mapping: dict[str, dict[str, str]]) -> None:
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError("Supply a non-empty mapping of event names")
        self.mapping = {}
        for name, rule in mapping.items():
            _fields(rule, "id", "policy")
            self.mapping[_id(name)] = (_id(rule["id"]), _id(rule["policy"]))
        if len({key for key, _ in self.mapping.values()}) != len(self.mapping):
            raise ValueError("Each upstream event name needs a distinct ID")

    def _lookup(self, name):
        if _id(name) not in self.mapping:
            raise ValueError(f"Unmapped event name: {name}")
        return self.mapping[name]

    def normalize(self, payload: Document) -> Document:
        _fields(payload, "operation", "model", "records")
        if not isinstance(payload["records"], list):
            raise ValueError("Expected an array of records")
        events = []
        for record in payload["records"]:
            _fields(record, "name", "source", "occurred", "observed", "inputs", "values")
            key, policy = self._lookup(record["name"])
            if not isinstance(record["inputs"], list):
                raise ValueError("Expected an array of input references")
            events.append(
                dict(
                    id=key,
                    policy=policy,
                    agent=_id(record["source"]),
                    at=_int(record["occurred"]),
                    seen=_int(record["observed"]),
                    requires=[self._lookup(ref)[0] for ref in record["inputs"]],
                    links=[],
                    facts=record["values"],
                )
            )
        return dict(run=_id(payload["operation"]), model=_id(payload["model"]), events=events)


@dataclass(frozen=True)
class GitHubRun:
    """Match one exported Actions run to a reviewer-selected repository and attempt.

    Input: the REST workflow-run object, not a webhook or CLI summary. Only a
    completed success/failure answers this narrow question. No implicit lookup.
    """

    repository: str
    head: str
    workflow: int
    run_id: int
    attempt: int
    known: int

    def validate_selection(self) -> None:
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", _id(self.repository))
            or self.repository.split("/")[1] in (".", "..")
            or not re.fullmatch("[0-9a-f]{40}", _id(self.head))
        ):
            raise ValueError("Expected owner/repo and a full lowercase GitHub head SHA")
        if not all(_int(v) > 0 for v in (self.workflow, self.run_id, self.attempt)):
            raise ValueError("Expected positive workflow, run and attempt IDs")

    def normalize(self, payload: dict) -> dict:
        self.validate_selection()
        seen = _int(self.known)
        if not isinstance(payload, dict) or not isinstance(payload.get("repository"), dict):
            raise ValueError("Expected a GitHub Actions workflow-run export")
        actual = (
            _id(payload["repository"].get("full_name")),
            _id(payload.get("head_sha")),
            _int(payload.get("workflow_id")),
            _int(payload.get("id")),
            _int(payload.get("run_attempt")),
        )
        expected = (self.repository, self.head, self.workflow, self.run_id, self.attempt)
        trace: Document = dict(
            run="github:" + ":".join(map(str, expected)), model="not asserted by GitHub", events=[]
        )
        if actual != expected:
            return trace
        created = datetime.strptime(_id(payload.get("created_at")), "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
        at = _int(int(created.timestamp()))
        if at > seen:
            raise ValueError("Run creation cannot follow observation")
        status = _id(payload.get("status"))
        conclusion = payload.get("conclusion")
        facts = {}
        if status == "completed" and conclusion in ("success", "failure"):
            facts["result"] = conclusion
        trace["events"].append(
            dict(
                id="workflow",
                agent="GitHub Actions",
                policy="result-v1",
                at=at,
                seen=seen,
                requires=[],
                links=[],
                facts=facts,
            )
        )
        return trace
