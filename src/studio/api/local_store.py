"""Zero-dependency local SQLite implementation of Studio's transactional store.

Allows ``vitryc studio`` to run out of the box on Python 3.10+ with no Docker
or PostgreSQL installation, while sharing the exact same HTTP/RBAC/idempotency
contract as the Postgres + Electric store (``src/studio/api/store.py``).
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import sqlite3
from typing import Any, Iterator
from uuid import UUID, uuid4

from vitryc.playback import MAX_BYTES, MAX_CLOCK
from vitryc.settings import Settings

from .errors import Conflict, Forbidden, NotFound, Unauthorized

Row = dict[str, Any]
_READ = ("owner", "reviewer", "viewer")
_REVIEW = ("owner", "reviewer")
_FIELDS = {"submission", "expected_version", "pin", "disposition", "before", "after", "note"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    organization TEXT NOT NULL,
    name TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    UNIQUE (organization, name)
);

CREATE TABLE IF NOT EXISTS principals (
    id TEXT PRIMARY KEY,
    actor TEXT NOT NULL,
    token_hash TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS memberships (
    project_id TEXT NOT NULL REFERENCES projects(id),
    principal_id TEXT NOT NULL REFERENCES principals(id),
    actor TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner', 'reviewer', 'viewer', 'writer')),
    PRIMARY KEY (project_id, actor),
    UNIQUE (principal_id, project_id)
);

CREATE TABLE IF NOT EXISTS cases (
    project_id TEXT NOT NULL REFERENCES projects(id),
    id TEXT NOT NULL,
    title TEXT NOT NULL,
    source TEXT NOT NULL,
    run TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    document TEXT NOT NULL,
    pin TEXT NOT NULL,
    PRIMARY KEY (project_id, id),
    UNIQUE (project_id, run)
);

CREATE TABLE IF NOT EXISTS events (
    project_id TEXT NOT NULL REFERENCES projects(id),
    revision INTEGER NOT NULL,
    principal_id TEXT NOT NULL REFERENCES principals(id),
    case_id TEXT NOT NULL,
    pin TEXT NOT NULL,
    kind TEXT NOT NULL,
    version INTEGER NOT NULL,
    created TEXT NOT NULL,
    submission TEXT,
    disposition TEXT NOT NULL,
    note TEXT,
    before_cut INTEGER,
    after_cut INTEGER,
    PRIMARY KEY (project_id, revision),
    UNIQUE (project_id, case_id, version),
    UNIQUE (project_id, submission)
);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _digest(token: str) -> str:
    if not isinstance(token, str) or not 1 <= len(token) <= 512:
        raise Unauthorized
    return sha256(token.encode("utf-8")).hexdigest()


def _text(value: object, limit: int = 128) -> str:
    if not isinstance(value, str) or len(value) > limit or not value.strip() or "\0" in value:
        raise ValueError("Expected non-empty text")
    return value


def _uuid(value: object) -> str:
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Expected canonical UUID")
    return value


def _metadata(payload: Row, source: str, capture: bool) -> tuple[str, str]:
    if capture:
        if payload.get("source") != source or payload.get("status") not in ("ok", "error"):
            raise ValueError("Invalid capture metadata")
        return "capture", payload["status"]
    if payload.get("format") != "vitryc-playback-1" or not isinstance(payload.get("frames"), list):
        raise ValueError("Invalid playback payload")
    frames = payload["frames"]
    if not frames or frames[-1].get("status") not in ("clear", "unknown", "violation"):
        raise ValueError("Invalid playback status")
    return "playback", frames[-1]["status"]


class LocalStore:
    """SQLite-backed drop-in equivalent of Postgres ``Store`` for zero-Docker local usage."""

    def __init__(self, path: str | Path, settings: Settings | None = None) -> None:
        self.path = str(path)
        self.settings = settings or Settings()
        self._memory_conn: sqlite3.Connection | None = None
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        if self.path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._memory_conn.row_factory = sqlite3.Row
                self._memory_conn.execute("PRAGMA foreign_keys = ON")
            return self._memory_conn
        conn = sqlite3.connect(self.path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def _tx(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            if write:
                conn.commit()
        except Exception:
            if write:
                conn.rollback()
            raise
        finally:
            if self.path != ":memory:":
                conn.close()

    def install(self) -> None:
        with self._tx(write=True) as db:
            db.executescript(_SCHEMA)

    def _principal(self, db: sqlite3.Connection, token: str) -> sqlite3.Row:
        row = db.execute(
            "SELECT id, actor FROM principals WHERE token_hash = ?", (_digest(token),)
        ).fetchone()
        if row is None:
            raise Unauthorized
        return row

    @contextmanager
    def _scope(
        self, token: str, project: str, roles: tuple[str, ...] = _READ, *, write: bool = False
    ) -> Iterator[tuple[sqlite3.Connection, str, int]]:
        with self._tx(write=write) as db:
            principal = self._principal(db, token)
            pid = _uuid(project)
            member = db.execute(
                "SELECT role FROM memberships WHERE project_id = ? AND principal_id = ?",
                (pid, principal["id"]),
            ).fetchone()
            if member is None or member["role"] not in roles:
                raise Forbidden
            proj = db.execute("SELECT revision FROM projects WHERE id = ?", (pid,)).fetchone()
            if proj is None:
                raise NotFound
            yield db, principal["id"], int(proj["revision"])

    def create_owned(
        self, organization: str, name: str, *, owner_token: str | None = None
    ) -> tuple[str, str]:
        with self._tx(write=True) as db:
            project_id = str(uuid4())
            try:
                db.execute(
                    "INSERT INTO projects (id, organization, name, revision) VALUES (?, ?, ?, 0)",
                    (project_id, _text(organization), _text(name)),
                )
            except sqlite3.IntegrityError as exc:
                raise Conflict("Project already exists") from exc
            if owner_token is None:
                owner_token = self._issue_in_tx(db, project_id, "local-owner", "owner")
            else:
                principal = self._principal(db, owner_token)
                db.execute(
                    "INSERT INTO memberships (project_id, principal_id, actor, role) VALUES (?, ?, ?, 'owner')",
                    (project_id, principal["id"], principal["actor"]),
                )
            return project_id, owner_token

    def _issue_in_tx(self, db: sqlite3.Connection, project: str, actor: str, role: str) -> str:
        actor = _text(actor)
        principal_id = str(uuid4())
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO principals (id, actor, token_hash) VALUES (?, ?, ?)",
            (principal_id, actor, _digest(token)),
        )
        try:
            db.execute(
                "INSERT INTO memberships (project_id, principal_id, actor, role) VALUES (?, ?, ?, ?)",
                (project, principal_id, actor, role),
            )
        except sqlite3.IntegrityError as exc:
            raise Conflict("Membership already exists") from exc
        return token

    def issue(self, project: str, actor: str, role: str) -> str:
        with self._tx(write=True) as db:
            return self._issue_in_tx(db, _uuid(project), actor, role)

    def revoke(self, project: str, actor: str) -> None:
        with self._tx(write=True) as db:
            pid = _uuid(project)
            row = db.execute(
                "SELECT principal_id FROM memberships WHERE project_id = ? AND actor = ?",
                (pid, _text(actor)),
            ).fetchone()
            if row is None:
                raise NotFound
            db.execute(
                "DELETE FROM memberships WHERE project_id = ? AND principal_id = ?",
                (pid, row["principal_id"]),
            )
            db.execute(
                "UPDATE principals SET token_hash = NULL WHERE id = ? "
                "AND NOT EXISTS (SELECT 1 FROM memberships WHERE principal_id = ?)",
                (row["principal_id"], row["principal_id"]),
            )

    def me(self, token: str) -> Row:
        with self._tx() as db:
            principal = self._principal(db, token)
            rows = db.execute(
                """
                SELECT p.id, p.organization, p.name, m.role
                FROM memberships m
                JOIN projects p ON p.id = m.project_id
                WHERE m.principal_id = ?
                ORDER BY p.organization, p.name
                """,
                (principal["id"],),
            ).fetchall()
            return {"actor": principal["actor"], "projects": [dict(r) for r in rows]}

    def members(self, token: str, project: str) -> Row:
        with self._scope(token, project, ("owner",)) as (db, _, _):
            rows = db.execute(
                "SELECT principal_id AS id, actor, role FROM memberships WHERE project_id = ? ORDER BY actor",
                (project,),
            ).fetchall()
            return {"members": [dict(r) for r in rows]}

    def manage(self, token: str, project: str, body: Row) -> Row:
        with self._scope(token, project, ("owner",), write=True) as (db, _, _):
            if set(body) == {"actor", "role"}:
                actor = _text(body["actor"], 64)
                if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", actor) or body[
                    "role"
                ] not in ("writer", "reviewer", "viewer"):
                    raise ValueError("Use a short alias and a non-owner role")
                cnt = db.execute(
                    "SELECT COUNT(*) AS n FROM memberships WHERE project_id = ?", (project,)
                ).fetchone()
                if cnt and cnt["n"] >= 64:
                    raise Conflict("Member limit")
                return {"token": self._issue_in_tx(db, project, actor, body["role"])}
            if set(body) != {"remove"}:
                raise ValueError
            target = _uuid(body["remove"])
            row = db.execute(
                "SELECT actor FROM memberships WHERE project_id = ? AND principal_id = ? AND role != 'owner'",
                (project, target),
            ).fetchone()
            if row is None:
                raise NotFound
            db.execute(
                "DELETE FROM memberships WHERE project_id = ? AND principal_id = ? AND role != 'owner'",
                (project, target),
            )
            db.execute(
                "UPDATE principals SET token_hash = NULL WHERE id = ? "
                "AND NOT EXISTS (SELECT 1 FROM memberships WHERE principal_id = ?)",
                (target, target),
            )
            return {"removed": row["actor"]}

    def revision(self, token: str, project: str) -> Row:
        with self._scope(token, project) as (_, _, rev):
            return {"revision": rev}

    def _item_rows(self, db: sqlite3.Connection, project: str, case_id: str | None = None) -> list[Row]:
        sql = """
            SELECT c.id, c.title, c.run, c.kind, c.status, c.source,
                   latest.disposition, latest.version,
                   initial.created AS created, latest.created AS updated,
                   latest.revision AS sort_rev
            FROM cases c
            JOIN events initial
              ON initial.project_id = c.project_id AND initial.case_id = c.id AND initial.version = 0
            JOIN events latest
              ON latest.project_id = c.project_id AND latest.case_id = c.id
             AND latest.version = (
                 SELECT MAX(version) FROM events e2
                 WHERE e2.project_id = c.project_id AND e2.case_id = c.id
             )
            WHERE c.project_id = ?
        """
        params: list[Any] = [project]
        if case_id is not None:
            sql += " AND c.id = ?"
            params.append(case_id)
        sql += " ORDER BY sort_rev DESC"
        rows = db.execute(sql, params).fetchall()
        out: list[Row] = []
        for r in rows:
            d = dict(r)
            d.pop("sort_rev", None)
            out.append(d)
        return out

    def overview(self, token: str, project: str) -> Row:
        with self._scope(token, project) as (db, _, rev):
            return {"revision": rev, "items": self._item_rows(db, project)}

    def activity(self, token: str, project: str) -> Row:
        with self._scope(token, project) as (db, _, _):
            rows = db.execute(
                """
                SELECT e.revision, e.created, p.actor, e.case_id, c.title,
                       CASE WHEN e.version = 0 THEN 'ingest' ELSE 'review' END AS action
                FROM events e
                JOIN principals p ON p.id = e.principal_id
                JOIN cases c ON c.project_id = e.project_id AND c.id = e.case_id
                WHERE e.project_id = ?
                ORDER BY e.revision DESC
                LIMIT ?
                """,
                (project, self.settings.studio.recent_activity),
            ).fetchall()
            return {"events": [dict(r) for r in rows]}

    def detail(self, token: str, project: str, case_id: str) -> Row:
        with self._scope(token, project) as (db, _, _):
            cid = _uuid(case_id)
            rec = db.execute(
                "SELECT pin, kind, document FROM cases WHERE project_id = ? AND id = ?",
                (project, cid),
            ).fetchone()
            if rec is None:
                raise NotFound
            items = self._item_rows(db, project, cid)
            if not items:
                raise NotFound
            revs = db.execute(
                """
                SELECT e.version, p.actor, e.created, e.disposition, e.note,
                       e.before_cut AS before, e.after_cut AS after
                FROM events e
                JOIN principals p ON p.id = e.principal_id
                WHERE e.project_id = ? AND e.case_id = ? AND e.version > 0
                ORDER BY e.version ASC
                """,
                (project, cid),
            ).fetchall()
            return {
                "item": items[0],
                "pin": rec["pin"],
                "payload": json.loads(rec["document"]),
                "reviews": [dict(r) for r in revs],
            }

    def ingest(self, token: str, project: str, *, title: str, source: str, payload: Row) -> Row:
        capture = isinstance(payload, dict) and payload.get("format") == "vitryc-capture-1"
        roles = ("owner", "writer") if capture else ("owner",)
        with self._scope(token, project, roles, write=True) as (db, principal_id, rev):
            if not isinstance(payload, dict) or "run" not in payload:
                raise ValueError("Expected a payload with a run")
            run = _text(payload["run"], 512)
            _text(title, 512)
            _text(source)
            kind, status = _metadata(payload, source, capture)
            document = json.dumps(
                payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            data = document.encode("utf-8")
            if len(data) > MAX_BYTES:
                raise ValueError("Payload too large")
            pin = sha256(data).hexdigest()
            existing = db.execute(
                "SELECT id, pin, title, source FROM cases WHERE project_id = ? AND run = ?",
                (project, run),
            ).fetchone()
            if existing is not None:
                if (existing["pin"], existing["title"], existing["source"]) != (pin, title, source):
                    raise Conflict("Run already exists with different data")
                return {"id": existing["id"], "pin": pin}
            cnt = db.execute(
                "SELECT COUNT(*) AS n FROM cases WHERE project_id = ?", (project,)
            ).fetchone()
            if cnt and cnt["n"] >= self.settings.studio.cases_per_project:
                raise Conflict("Project case limit reached")
            case_id = str(uuid4())
            next_rev = rev + 1
            db.execute(
                "INSERT INTO cases (project_id, id, title, source, run, kind, status, document, pin) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (project, case_id, title, source, run, kind, status, document, pin),
            )
            db.execute(
                "INSERT INTO events (project_id, revision, principal_id, case_id, pin, kind, version, "
                "created, submission, disposition, note, before_cut, after_cut) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, ?, NULL, 'open', NULL, NULL, NULL)",
                (project, next_rev, principal_id, case_id, pin, kind, _utc_now()),
            )
            db.execute("UPDATE projects SET revision = ? WHERE id = ?", (next_rev, project))
            return {"id": case_id, "pin": pin}

    def append(self, token: str, project: str, case_id: str, body: Row) -> Row:
        with self._scope(token, project, _REVIEW, write=True) as (db, principal_id, rev):
            cid = _uuid(case_id)
            rec = db.execute(
                "SELECT pin, kind FROM cases WHERE project_id = ? AND id = ?", (project, cid)
            ).fetchone()
            if rec is None:
                raise NotFound
            if set(body) != _FIELDS:
                raise ValueError("Invalid review payload")
            submission = _uuid(body["submission"])
            if body["pin"] != rec["pin"] or body["disposition"] not in ("open", "escalate", "resolved"):
                raise ValueError("Invalid pin or disposition")
            note = _text(body["note"], 2000)
            exp = body["expected_version"]
            if type(exp) is not int or exp < 0:
                raise ValueError("Invalid expected_version")
            before, after = body["before"], body["after"]
            if rec["kind"] == "capture":
                if before is not None or after is not None:
                    raise ValueError("Captures have no clock cutoffs")
            else:
                if (
                    type(before) is not int
                    or type(after) is not int
                    or not (0 <= before <= after <= MAX_CLOCK)
                ):
                    raise ValueError("Invalid clock cutoffs")

            version = exp + 1
            prior = db.execute(
                "SELECT principal_id, case_id, version, pin, disposition, note, before_cut, after_cut "
                "FROM events WHERE project_id = ? AND submission = ?",
                (project, submission),
            ).fetchone()
            expected_tuple = (principal_id, cid, version, body["pin"], body["disposition"], note, before, after)
            if prior is not None:
                actual_tuple = (
                    prior["principal_id"],
                    prior["case_id"],
                    prior["version"],
                    prior["pin"],
                    prior["disposition"],
                    prior["note"],
                    prior["before_cut"],
                    prior["after_cut"],
                )
                if actual_tuple != expected_tuple:
                    raise Conflict("Submission already used")
                return {"version": version}

            latest = db.execute(
                "SELECT MAX(version) AS v FROM events WHERE project_id = ? AND case_id = ?",
                (project, cid),
            ).fetchone()
            if latest is None or latest["v"] != exp:
                raise Conflict("Stale case version")
            if version > self.settings.studio.notes_per_case:
                raise Conflict("Case review limit reached")

            next_rev = rev + 1
            db.execute(
                "INSERT INTO events (project_id, revision, principal_id, case_id, pin, kind, version, "
                "created, submission, disposition, note, before_cut, after_cut) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    project,
                    next_rev,
                    principal_id,
                    cid,
                    rec["pin"],
                    rec["kind"],
                    version,
                    _utc_now(),
                    submission,
                    body["disposition"],
                    note,
                    before,
                    after,
                ),
            )
            db.execute("UPDATE projects SET revision = ? WHERE id = ?", (next_rev, project))
            return {"version": version}
