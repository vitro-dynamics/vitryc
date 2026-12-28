"""Named-project verification state. One assertion, pinned contract and occurrence cut per task."""

from __future__ import annotations

from contextlib import contextmanager
from time import time
from typing import Optional

from vitryc import types as t, workspace
from vitryc.adapters import _int
from vitryc.journal import archive
from vitryc.journal.task_events import (
    SCHEMA,
    _decode,
    _encode,
    _exists,
    _key,
    _rows,
    _trace,
    _validate,
)
from vitryc.rules import contracts


def _select(rows, known):
    spec = rows[0]["data"]
    visible = [r["data"] for r in rows[1:] if r["data"]["known"] <= known]
    latest = {d["event"]["id"]: d for d in visible if d["kind"] == "observe"}
    expired = sorted(
        k for k, d in latest.items() if d["expires"] is not None and d["expires"] <= known
    )
    # Never fall back to a superseded observation after its correction expires.
    trace = _trace(spec, [d["event"] for k, d in latest.items() if k not in expired])
    return spec, visible, expired, trace


def _view(rows, known):
    spec, visible, expired, trace = _select(rows, known)
    result = contracts.claim(trace, spec["contract"], spec["at"], known)
    claim = visible[0] if visible else None
    terminal = bool(visible and visible[-1]["kind"] == "escalate")
    status = result["status"] if claim else "unknown"
    verdict = (
        "unknown"
        if status == "unknown"
        else ("established" if status == claim["assertion"] else "refuted")
    )
    state = (
        "awaiting_claim" if not claim else "awaiting_evidence" if verdict == "unknown" else verdict
    )
    if terminal:
        state = "escalated"
    needs = result["next"] if state == "awaiting_evidence" else []
    return dict(
        task=spec["id"],
        contract=spec["contract"],
        pin=spec["pin"],
        model=spec["model"],
        at=spec["at"],
        known=known,
        version=1 + len(visible),
        state=state,
        verdict=verdict,
        contract_status=status,
        actor=claim and claim["actor"],
        assertion=claim and claim["assertion"],
        next=needs,
        expired=expired,
        failed=result["failed"],
        conflicts=result["conflicts"],
        missing_links=result["missing_links"],
        agents=sorted({e["agent"] for e in trace["events"]}),
        cost=sum(d.get("cost", 0) for d in visible),
        exposure=sum(d.get("exposure", 0) for d in visible),
    )


class Tasks:
    def __init__(self, scope: workspace.Workspace) -> None:
        if scope.database is None:
            raise ValueError("Tasks require a named project")
        self.scope = scope

    def create(
        self, id: str, *, contract: str, pin: str, at: int, model: str, request: str = "create"
    ) -> Task:
        task = self.get(id)
        task._append(
            dict(kind="create", id=id, contract=contract, pin=pin, at=at, model=model), request, 0
        )
        return task

    def get(self, id: str) -> Task:
        return Task(self.scope, _key(id))

    def reference_template(self, *, known: int) -> t.Roster:
        """Return an unlabeled, version-pinned roster for separate adjudication."""
        from vitryc.sdk.scorecard import task_scorecard

        return task_scorecard(self.scope, known, None, template=True)

    def scorecard(self, *, known: int, references: Optional[t.Roster] = None) -> t.ProjectScorecard:
        """Project-wide task diagnostics. Accuracy requires separately adjudicated references."""
        from vitryc.sdk.scorecard import task_scorecard

        return task_scorecard(self.scope, known, references)

    def pending(self, *, known: int, after: str = "", limit: int = 50) -> t.Pending:
        """Page the durable queue as of the given cut, not a background worker."""
        _int(known)
        if not 1 <= _int(limit) <= 100 or not isinstance(after, str):
            raise ValueError("Invalid task page")
        items = []
        with workspace.using(self.scope), archive._connection() as db:
            archive.require_current()
            if not _exists(db):
                return dict(items=[], cursor=None)
            db.execute("BEGIN")
            keys = db.execute(
                "SELECT DISTINCT task FROM task_events WHERE task>? ORDER BY task LIMIT ?",
                (after, limit + 1),
            ).fetchall()
            for (key,) in keys[:limit]:
                rows = _rows(db, key)
                _validate(key, rows)
                view = _view(rows, known)
                if view["state"] in ("awaiting_claim", "awaiting_evidence"):
                    items.append(view)
        return dict(items=items, cursor=keys[limit - 1][0] if len(keys) > limit else None)


class Task:
    def __init__(self, scope: workspace.Workspace, id: str) -> None:
        self.scope, self.id = scope, id

    @contextmanager
    def _read(self, version=None):
        with workspace.using(self.scope), archive._connection() as db:
            archive.require_current()
            rows = _rows(db, self.id)
            _validate(self.id, rows)
            if version is not None and not 1 <= _int(version) <= len(rows):
                raise ValueError("Unknown task version")
            yield rows[:version]

    def _append(self, data, request, expected_version):
        raw = _encode(data)
        _key(request)
        _int(expected_version)
        with workspace.using(self.scope), archive._connection(write=True) as db:
            db.execute("BEGIN IMMEDIATE")
            archive.require_current()
            db.execute(SCHEMA)
            rows = _rows(db, self.id)
            prior = next((r for r in rows if r["request"] == request), None)
            if prior:
                if _encode(prior["data"]) != raw:
                    raise archive.VersionConflict("Request ID already used for different data")
                _validate(self.id, rows)
                return dict(task=self.id, version=prior["version"], created=False)
            if _int(expected_version) != len(rows):
                raise archive.VersionConflict("Task version changed; reload before appending")
            version = len(rows) + 1
            recorded = int(time())
            rows.append(_decode((version, request, recorded, raw)))
            _validate(self.id, rows)
            view = _view(rows, data.get("known", 0))
            db.execute(
                "INSERT INTO task_events(task,version,request,recorded,body) VALUES(?,?,?,?,?)",
                (self.id, version, request, recorded, raw),
            )
        return dict(task=self.id, version=version, created=True, view=view)

    def claim(
        self, assertion: t.Assertion, *, actor: str, known: int, request: str, expected_version: int
    ) -> t.TaskWrite:
        return self._append(
            dict(kind="claim", assertion=assertion, actor=actor, known=known),
            request,
            expected_version,
        )

    def observe(
        self,
        event: t.Document,
        *,
        request: str,
        expected_version: int,
        expires: Optional[int] = None,
        cost: int = 0,
        exposure: int = 0,
    ) -> t.TaskWrite:
        if not isinstance(event, dict):
            raise ValueError("Supply a normalized event")
        return self._append(
            dict(
                kind="observe",
                event=event,
                known=event.get("seen"),
                expires=expires,
                cost=cost,
                exposure=exposure,
            ),
            request,
            expected_version,
        )

    def escalate(
        self, reason: str, *, known: int, request: str, expected_version: int
    ) -> t.TaskWrite:
        return self._append(
            dict(kind="escalate", reason=reason, known=known), request, expected_version
        )

    def status(self, *, known: int, version: Optional[int] = None) -> t.TaskView:
        with self._read(version) as rows:
            return _view(rows, _int(known))

    def records(self, *, known: int, version: Optional[int] = None) -> list[t.Document]:
        """Explicit raw export: may contain sensitive observations, unlike the timeline."""
        _int(known)
        with self._read(version) as rows:
            return [rows[0], *(r for r in rows[1:] if r["data"]["known"] <= known)]

    def playback(self, *, known: int, version: Optional[int] = None) -> t.Playback:
        from .diagnostics import timeline

        with self._read(version) as rows:
            return timeline(rows, _int(known))

    def plan(
        self,
        *,
        known: int,
        offers: Optional[list[t.Document]] = None,
        objective: t.Objective = "cost",
        budget: Optional[int] = None,
    ) -> t.Plan:
        from .diagnostics import plan

        with self._read() as rows:
            return plan(rows, _int(known), offers or [], objective, budget)
