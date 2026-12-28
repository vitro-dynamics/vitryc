"""Transactional Studio storage. Only the trusted host may open the database."""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Final
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row

from vitryc.playback import MAX_BYTES, MAX_CLOCK
from vitryc.settings import Settings


class Unauthorized(Exception):
    """No active credential."""


class Forbidden(Exception):
    """Credential lacks the requested access."""


class NotFound(Exception):
    """No such resource in this scope."""


class Conflict(Exception):
    """The request conflicts with existing state."""


Row = dict[str, Any]
DB = psycopg.Connection[Row]
_READ = ("owner", "reviewer", "viewer")
_REVIEW = ("owner", "reviewer")
_FIELDS = {"submission", "expected_version", "pin", "disposition", "before", "after", "note"}
_ITEMS: Final = """
    SELECT c.id::text, c.title, c.run, c.kind, c.status, c.source,
           latest.disposition, latest.version, initial.created, latest.created AS updated
    FROM studio_private.cases c
    JOIN studio_private.events initial ON initial.project_id=c.project_id
        AND initial.case_id=c.id AND initial.version=0
    JOIN LATERAL (
        SELECT disposition,version,created,revision FROM studio_private.events
        WHERE project_id=c.project_id AND case_id=c.id ORDER BY version DESC LIMIT 1
    ) latest ON true
    WHERE c.project_id=%s
"""


def _text(value: object, limit: int = 128) -> str:
    if not isinstance(value, str) or len(value) > limit or not value.strip() or "\0" in value:
        raise ValueError("Invalid or missing text")
    value.encode("utf-8")
    return value


def _uuid(value: str) -> UUID:
    if not isinstance(value, str) or str(parsed := UUID(value)) != value:
        raise ValueError("Expected canonical UUID")
    return parsed


def _utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _item(row: Row) -> Row:
    return dict(row, created=_utc(row["created"]), updated=_utc(row["updated"]))


def _digest(token: str) -> bytes:
    if not isinstance(token, str) or not re.fullmatch("[A-Za-z0-9_-]{43}", token):
        raise Unauthorized
    return sha256(token.encode("ascii")).digest()


def _principal(db: DB, token: str, *, change: bool = False) -> Row:
    # Hold the credential lock through commit. Role changes and revocation take it exclusively.
    row = db.execute(
        "SELECT id,actor FROM studio_private.principals WHERE token_hash=%s "
        + ("FOR UPDATE" if change else "FOR SHARE"),
        (_digest(token),),
    ).fetchone()
    if row is None:
        raise Unauthorized
    return row


def _grant(db: DB, principal: Row, project: str, role: str) -> None:
    _uuid(project)
    if role not in (*_READ, "writer"):
        raise ValueError("Unknown role")
    try:
        db.execute(
            """INSERT INTO studio_private.memberships (principal_id,actor,project_id,role)
               VALUES (%s,%s,%s,%s) ON CONFLICT (principal_id,project_id)
               DO UPDATE SET role=excluded.role""",
            (principal["id"], principal["actor"], project, role),
        )
    except psycopg.errors.UniqueViolation as exc:
        raise Conflict("Actor already belongs to this project") from exc
    except psycopg.errors.ForeignKeyViolation as exc:
        raise NotFound from exc


def _create(db: DB, organization: str, name: str) -> str:
    project = uuid4()
    try:
        db.execute(
            "INSERT INTO studio_private.projects (id,organization,name) VALUES (%s,%s,%s)",
            (project, _text(organization), _text(name)),
        )
    except psycopg.errors.UniqueViolation as exc:
        raise Conflict("Project already exists") from exc
    db.execute("INSERT INTO studio_sync.revisions (project_id) VALUES (%s)", (project,))
    return str(project)


def _issue(db: DB, project: str, actor: str, role: str) -> str:
    token = secrets.token_urlsafe(32)
    principal = {"id": uuid4(), "actor": _text(actor)}
    db.execute(
        "INSERT INTO studio_private.principals (id,actor,token_hash) VALUES (%s,%s,%s)",
        (principal["id"], actor, _digest(token)),
    )
    _grant(db, principal, project, role)
    return token


def _record(db: DB, project: str, case_id: str) -> Row:
    _uuid(case_id)
    row = db.execute(
        """SELECT pin,kind,document FROM studio_private.cases WHERE project_id=%s AND id=%s""",
        (project, case_id),
    ).fetchone()
    if row is None:
        raise NotFound
    document = row.pop("document")
    if sha256(document.encode()).hexdigest() != row["pin"]:
        raise Conflict("Stored payload does not match its pin")
    row["payload"] = json.loads(document)
    return row


def _validate(body: Row, record: Row) -> None:
    if not isinstance(body, dict) or body.keys() != _FIELDS:
        raise ValueError("Expected review fields")
    if _uuid(body["submission"]).version != 4:
        raise ValueError("Expected v4 submission UUID")
    expected = body["expected_version"]
    if type(expected) is not int or not 0 <= expected <= MAX_CLOCK:
        raise ValueError("Invalid version")
    if body["disposition"] not in ("open", "escalate", "resolved"):
        raise ValueError("Invalid disposition")
    _text(body["note"], 2000)
    if not re.fullmatch("[a-f0-9]{64}", _text(body["pin"])):
        raise ValueError("Invalid pin")
    if body["pin"] != record["pin"]:
        raise Conflict("Wrong case pin")
    before, after = body["before"], body["after"]
    if record["kind"] == "capture":
        if before is not None or after is not None:
            raise ValueError("Captures have no playback cutoffs")
    else:
        cuts = {frame["known"] for frame in record["payload"]["frames"]}
        if (
            type(before) is not int
            or type(after) is not int
            or before > after
            or before not in cuts
            or after not in cuts
        ):
            raise ValueError("Invalid playback interval")


def _metadata(payload: Row, source: str, capture: bool) -> tuple[str, str]:
    if capture:
        kind, status = "capture", payload.get("status")
        if status not in ("ok", "error") or payload.get("source") != source:
            raise ValueError("Invalid capture metadata")
    elif payload.get("format") == "vitryc-playback-1":
        frames = payload.get("frames")
        if not isinstance(frames, list) or not frames or not isinstance(frames[-1], dict):
            raise ValueError("Expected playback frames")
        kind, status = "playback", frames[-1].get("status")
        if status not in ("clear", "unknown", "violation"):
            raise ValueError("Invalid playback finding")
    else:
        raise ValueError("Unknown payload format")
    return kind, status


def _post(db: DB, project: str, revision: int, event: Row) -> None:
    """Publish the event and its metadata-only cursor in the same transaction."""
    db.execute(
        """INSERT INTO studio_private.events
               (project_id,revision,principal_id,case_id,pin,kind,version,submission,
                disposition,note,before,after)
           VALUES (%(project)s,%(revision)s,%(principal_id)s,%(case_id)s,%(pin)s,%(kind)s,
                   %(version)s,%(submission)s,%(disposition)s,%(note)s,%(before)s,%(after)s)""",
        dict(event, project=project, revision=revision + 1),
    )
    db.execute(
        "UPDATE studio_sync.revisions SET revision=%s WHERE project_id=%s", (revision + 1, project)
    )


@dataclass(frozen=True)
class Store:
    dsn: str = field(repr=False)
    settings: Settings = field(default_factory=Settings)

    @contextmanager
    def _transaction(self) -> Iterator[DB]:
        with psycopg.connect(self.dsn, row_factory=dict_row) as db:
            db.execute(
                "SET TRANSACTION ISOLATION LEVEL READ COMMITTED; SET LOCAL synchronous_commit=on"
            )
            yield db

    def install(self) -> None:
        with self._transaction() as db:
            db.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    def create(self, organization: str, name: str) -> str:
        with self._transaction() as db:
            return _create(db, organization, name)

    def create_owned(
        self, organization: str, name: str, *, owner_token: str | None = None
    ) -> tuple[str, str]:
        """Create a project and grant its owner atomically, issuing the initial token if needed."""
        with self._transaction() as db:
            project = _create(db, organization, name)
            if owner_token is None:
                owner_token = _issue(db, project, "local-owner", "owner")
            else:
                _grant(db, _principal(db, owner_token, change=True), project, "owner")
            return project, owner_token

    def issue(self, project: str, actor: str, role: str) -> str:
        with self._transaction() as db:
            return _issue(db, project, actor, role)

    def grant(self, token: str, project: str, role: str) -> None:
        with self._transaction() as db:
            _grant(db, _principal(db, token, change=True), project, role)

    def revoke(self, project: str, actor: str) -> None:
        with self._transaction() as db:
            row = db.execute(
                """SELECT p.id FROM studio_private.principals p
                   JOIN studio_private.memberships m ON m.principal_id=p.id
                   WHERE m.project_id=%s AND m.actor=%s FOR UPDATE OF p""",
                (_uuid(project), _text(actor)),
            ).fetchone()
            if row is None:
                raise NotFound
            db.execute(
                "DELETE FROM studio_private.memberships WHERE project_id=%s AND principal_id=%s",
                (project, row["id"]),
            )
            db.execute(
                """UPDATE studio_private.principals SET token_hash=NULL WHERE id=%s
                   AND NOT EXISTS (SELECT FROM studio_private.memberships WHERE principal_id=%s)""",
                (row["id"], row["id"]),
            )

    def me(self, token: str) -> Row:
        with self._transaction() as db:
            principal = _principal(db, token)
            projects = db.execute(
                """SELECT p.id::text,p.organization,p.name,m.role FROM studio_private.memberships m
                   JOIN studio_private.projects p ON m.project_id=p.id
                   WHERE m.principal_id=%s ORDER BY p.organization,p.name""",
                (principal["id"],),
            ).fetchall()
            return {"actor": principal["actor"], "projects": projects}

    @contextmanager
    def _scope(
        self, token: str, project: str, roles: tuple[str, ...] = _READ, *, write: bool = False
    ) -> Iterator[tuple[DB, UUID, int]]:
        with self._transaction() as db:
            principal = _principal(db, token)
            member = db.execute(
                "SELECT role FROM studio_private.memberships WHERE project_id=%s AND principal_id=%s",
                (_uuid(project), principal["id"]),
            ).fetchone()
            if member is None or member["role"] not in roles:
                raise Forbidden
            # One lock per project protects snapshot consistency, quotas and retry checks.
            # Waiters see the latest committed events before testing expected_version.
            row = db.execute(
                "SELECT revision FROM studio_sync.revisions WHERE project_id=%s "
                + ("FOR UPDATE" if write else "FOR SHARE"),
                (project,),
            ).fetchone()
            if row is None:
                raise NotFound
            yield db, principal["id"], row["revision"]

    def members(self, token: str, project: str) -> Row:
        with self._scope(token, project, ("owner",)) as (db, _, _):
            rows = db.execute(
                "SELECT principal_id::text AS id, actor,role FROM studio_private.memberships WHERE project_id=%s ORDER BY actor",
                (project,),
            )
            return {"members": list(rows)}

    def manage(self, token: str, project: str, body: Row) -> Row:
        """An owner can delegate non-owner access. Issued credentials are shown exactly once."""
        with self._scope(token, project, ("owner",), write=True) as (db, _, _):
            if set(body) == {"actor", "role"}:
                actor = _text(body["actor"], 64)
                if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", actor) or body[
                    "role"
                ] not in ("writer", "reviewer", "viewer"):
                    raise ValueError("Use a short alias and a non-owner role")
                count = db.execute(
                    "SELECT count(*) FROM studio_private.memberships WHERE project_id=%s",
                    (project,),
                ).fetchone()
                if not count or count["count"] >= 64:
                    raise Conflict("Member limit")
                principal = {"id": uuid4(), "actor": actor}
                new_token = secrets.token_urlsafe(32)
                db.execute(
                    "INSERT INTO studio_private.principals (id,actor,token_hash) VALUES (%s,%s,%s)",
                    (principal["id"], actor, _digest(new_token)),
                )
                _grant(db, principal, project, body["role"])
                return {"token": new_token}
            if set(body) != {"remove"}:
                raise ValueError
            target = _uuid(body["remove"])
            # Don't wait for another request which might in turn be waiting on our project lock.
            member = db.execute(
                "SELECT p.id FROM studio_private.principals p JOIN studio_private.memberships m ON m.principal_id=p.id WHERE m.project_id=%s AND p.id=%s AND m.role!='owner' FOR UPDATE OF p SKIP LOCKED",
                (project, target),
            ).fetchone()
            if not member:
                raise Conflict("Membership changed or busy")
            # Only remove the membership the operator actually saw, never an alias replacement.
            row = db.execute(
                "DELETE FROM studio_private.memberships WHERE project_id=%s AND principal_id=%s AND role!='owner' RETURNING actor",
                (project, target),
            ).fetchone()
            if not row:
                raise NotFound
            db.execute(
                "UPDATE studio_private.principals SET token_hash=NULL WHERE id=%s AND NOT EXISTS (SELECT FROM studio_private.memberships WHERE principal_id=%s)",
                (target, target),
            )
            return {"removed": row["actor"]}

    def revision(self, token: str, project: str) -> Row:
        with self._scope(token, project) as (_, _, revision):
            return {"revision": revision}

    def overview(self, token: str, project: str) -> Row:
        with self._scope(token, project) as (db, _, revision):
            rows = db.execute(_ITEMS + " ORDER BY latest.revision DESC", (project,))
            return {"revision": revision, "items": [_item(row) for row in rows]}

    def activity(self, token: str, project: str) -> Row:
        with self._scope(token, project) as (db, _, _):
            rows = db.execute(
                """SELECT e.revision,e.created,p.actor,e.case_id::text,c.title,
                          CASE WHEN e.version=0 THEN 'ingest' ELSE 'review' END AS action
                   FROM studio_private.events e JOIN studio_private.principals p ON p.id=e.principal_id
                   JOIN studio_private.cases c ON c.project_id=e.project_id AND c.id=e.case_id
                   WHERE e.project_id=%s ORDER BY e.revision DESC LIMIT %s""",
                (project, self.settings.studio.recent_activity),
            )
            return {"events": [dict(row, created=_utc(row["created"])) for row in rows]}

    def detail(self, token: str, project: str, case_id: str) -> Row:
        with self._scope(token, project) as (db, _, _):
            record = _record(db, project, case_id)
            item = db.execute(_ITEMS + " AND c.id=%s", (project, case_id)).fetchone()
            if item is None:
                raise NotFound
            rows = db.execute(
                """SELECT e.version,p.actor,e.created,e.disposition,e.note,e.before,e.after
                   FROM studio_private.events e JOIN studio_private.principals p ON p.id=e.principal_id
                   WHERE e.project_id=%s AND e.case_id=%s AND e.version>0 ORDER BY e.version""",
                (project, case_id),
            )
            return {
                "item": _item(item),
                "pin": record["pin"],
                "payload": record["payload"],
                "reviews": [dict(row, created=_utc(row["created"])) for row in rows],
            }

    def ingest(self, token: str, project: str, *, title: str, source: str, payload: Row) -> Row:
        """Host supplies a validated Capture or a trusted server-generated Playback."""
        capture = isinstance(payload, dict) and payload.get("format") == "vitryc-capture-1"
        roles = ("owner", "writer") if capture else ("owner",)
        with self._scope(token, project, roles, write=True) as (db, principal, revision):
            if not isinstance(payload, dict) or "run" not in payload:
                raise ValueError("Expected a payload with a run")
            run = _text(payload["run"], 512)
            _text(title, 512)
            _text(source)
            kind, status = _metadata(payload, source, capture)
            document = json.dumps(
                payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            data = document.encode()
            if len(data) > MAX_BYTES:
                raise ValueError("Payload too large")
            pin = sha256(data).hexdigest()
            existing = db.execute(
                """SELECT id::text,pin,title,source FROM studio_private.cases
                   WHERE project_id=%s AND run=%s""",
                (project, run),
            ).fetchone()
            if existing:
                if (existing["pin"], existing["title"], existing["source"]) != (pin, title, source):
                    raise Conflict("Run already exists with different data")
                return {"id": existing["id"], "pin": pin}
            count = db.execute(
                "SELECT count(*) AS n FROM studio_private.cases WHERE project_id=%s", (project,)
            ).fetchone()
            if count and count["n"] >= self.settings.studio.cases_per_project:
                raise Conflict("Project case limit reached")
            case_id = uuid4()
            db.execute(
                """INSERT INTO studio_private.cases
                       (project_id,id,title,source,run,kind,status,document,pin)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (project, case_id, title, source, run, kind, status, document, pin),
            )
            _post(
                db,
                project,
                revision,
                {
                    "principal_id": principal,
                    "case_id": case_id,
                    "pin": pin,
                    "kind": kind,
                    "version": 0,
                    "disposition": "open",
                    "submission": None,
                    "note": None,
                    "before": None,
                    "after": None,
                },
            )
            return {"id": str(case_id), "pin": pin}

    def append(self, token: str, project: str, case_id: str, body: Row) -> Row:
        with self._scope(token, project, _REVIEW, write=True) as (db, principal, revision):
            record = _record(db, project, case_id)
            _validate(body, record)
            version = body["expected_version"] + 1
            prior = db.execute(
                """SELECT principal_id,case_id::text,version,pin,disposition,note,before,after
                   FROM studio_private.events WHERE project_id=%s AND submission=%s""",
                (project, body["submission"]),
            ).fetchone()
            event = {k: body[k] for k in ("pin", "disposition", "note", "before", "after")}
            event.update(principal_id=principal, case_id=case_id, version=version)
            if prior is not None:
                if prior != event:
                    raise Conflict("Submission already used")
                return {"version": version}
            latest = db.execute(
                """SELECT version FROM studio_private.events WHERE project_id=%s AND case_id=%s
                   ORDER BY version DESC LIMIT 1""",
                (project, case_id),
            ).fetchone()
            if not latest or latest["version"] != body["expected_version"]:
                raise Conflict("Stale case version")
            if version > self.settings.studio.notes_per_case:
                raise Conflict("Case review limit reached")
            event.update(kind=record["kind"], submission=body["submission"])
            _post(db, project, revision, event)
            return {"version": version}
