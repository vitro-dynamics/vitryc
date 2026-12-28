"""Exercise the Store against real, disposable PostgreSQL; no host database required."""

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg.conninfo import make_conninfo

from src.studio.api.cluster import database
from src.studio.api.samples import example_packet
from src.studio.api.store import Conflict, Forbidden, NotFound, Store, Unauthorized
from vitryc.playback import Packet


def capture(run: str = "order-42") -> dict[str, Any]:
    return {
        "format": "vitryc-capture-1",
        "run": run,
        "source": "example",
        "status": "error",
        "duration_ms": 150,
        "spans": [
            {
                "name": "lookup",
                "kind": "tool",
                "status": "error",
                "duration_ms": 100,
                "input_tokens": None,
                "output_tokens": None,
            }
        ],
    }


def review(pin: str, version: int = 0) -> dict[str, Any]:
    return {
        "submission": str(uuid4()),
        "expected_version": version,
        "pin": pin,
        "before": None,
        "after": None,
        "disposition": "escalate",
        "note": "Needs review — 再確認",
    }


class StoreChecks(unittest.TestCase):
    store: Store
    packet: Packet

    @classmethod
    def setUpClass(cls) -> None:
        directory = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.store = Store(cls.enterClassContext(database(directory)))
        cls.store.install()
        cls.packet = example_packet("refund-dispute", 10, 15)

    def setUp(self) -> None:
        self.name = str(uuid4())
        self.project = self.store.create("Studio", self.name)
        self.owner = self.store.issue(self.project, "Ada", "owner")
        self.reviewer = self.store.issue(self.project, "Ben", "reviewer")
        self.viewer = self.store.issue(self.project, "Cy", "viewer")
        self.writer = self.store.issue(self.project, "Demo", "writer")

    def upload(self, run: str = "order-42") -> dict[str, Any]:
        return self.store.ingest(
            self.writer, self.project, title="Order", source="example", payload=capture(run)
        )

    def playback(self, token: str) -> dict[str, Any]:
        return self.store.ingest(
            token,
            self.project,
            title="Refund",
            source="refund-dispute",
            payload=json.loads(self.packet.data),
        )

    def test_project_and_owner_commit_together(self) -> None:
        name = str(uuid4())
        with patch("src.studio.api.store._grant", side_effect=Conflict):
            with self.assertRaises(Conflict):
                self.store.create_owned("Studio", name)
            with self.assertRaises(Conflict):
                self.store.create_owned("Studio", name, owner_token=self.owner)
        # Retrying the same unique name would conflict if the failed grant left a project.
        project, token = self.store.create_owned("Studio", name, owner_token=self.owner)
        self.assertEqual(token, self.owner)
        self.assertEqual(self.store.revision(token, project), {"revision": 0})
        self.assertEqual(self.store.members(token, project)["members"][0]["actor"], "Ada")

    def test_credentials_and_membership_lifecycle(self) -> None:
        s, p = self.store, self.project
        self.assertEqual(
            s.me(self.viewer),
            {
                "actor": "Cy",
                "projects": [
                    {"id": p, "organization": "Studio", "name": self.name, "role": "viewer"}
                ],
            },
        )
        self.assertNotIn(s.dsn, repr(s))
        with psycopg.connect(s.dsn) as db:
            row = db.execute(
                """SELECT token_hash FROM studio_private.principals p
                   JOIN studio_private.memberships m ON p.id=m.principal_id
                   WHERE m.project_id=%s AND m.actor='Cy'""",
                (p,),
            ).fetchone()
            self.assertEqual(row, (sha256(self.viewer.encode()).digest(),))
        for token in ("", "x" * 43, "☃"):
            with self.assertRaises(Unauthorized):
                s.me(token)
        with self.assertRaises(Conflict):
            s.issue(p, "Cy", "owner")
        with self.assertRaises(ValueError):
            s.grant(self.viewer, p, "admin")
        other = s.create("Elsewhere", self.name)
        s.grant(self.viewer, other, "owner")
        s.grant(self.viewer, p, "reviewer")
        self.assertEqual(
            {i["id"]: i["role"] for i in s.me(self.viewer)["projects"]},
            {other: "owner", p: "reviewer"},
        )
        s.revoke(p, "Cy")
        with self.assertRaises(Forbidden):
            s.revision(self.viewer, p)
        self.assertEqual(s.revision(self.viewer, other), {"revision": 0})
        s.revoke(other, "Cy")
        with self.assertRaises(Unauthorized):
            s.me(self.viewer)
        with self.assertRaises(Unauthorized):
            s.grant(self.viewer, p, "owner")
        with self.assertRaises(NotFound):
            s.issue(str(uuid4()), "missing", "viewer")

    def test_roles_and_project_isolation(self) -> None:
        s, p = self.store, self.project
        case = self.upload()
        self.assertEqual(s.me(self.writer)["projects"][0]["role"], "writer")
        for operation in (s.overview, s.revision, s.activity):
            with self.assertRaises(Forbidden):
                operation(self.writer, p)
        with self.assertRaises(Forbidden):
            s.detail(self.writer, p, case["id"])
        for token in (self.writer, self.viewer):
            with self.assertRaises(Forbidden):
                s.append(token, p, case["id"], review(case["pin"]))
        for token in (self.viewer, self.reviewer):
            with self.assertRaises(Forbidden):
                s.ingest(token, p, title="Order", source="example", payload=capture())
        for token in (self.viewer, self.reviewer, self.writer):
            with self.assertRaises(Forbidden):
                self.playback(token)
        other = s.create("Other", self.name)
        with self.assertRaises(Forbidden):
            s.detail(self.owner, other, case["id"])
        s.grant(self.owner, other, "owner")
        second = s.ingest(self.owner, other, title="Order", source="example", payload=capture())
        self.assertNotEqual(case["id"], second["id"])
        self.assertEqual(case["pin"], second["pin"])
        with self.assertRaises(NotFound):
            s.detail(self.owner, other, case["id"])
        with self.assertRaises(NotFound):
            s.append(self.owner, other, case["id"], review(case["pin"]))
        self.assertEqual(s.activity(self.owner, other)["events"][0]["case_id"], second["id"])

    def test_playback_history_and_activity_survive_reinstall(self) -> None:
        s, p = self.store, self.project
        case = self.playback(self.owner)
        self.assertEqual(case["pin"], self.packet.pin)
        self.assertEqual(self.playback(self.owner), case)
        other = self.upload()
        self.assertEqual(s.overview(self.viewer, p)["items"][0]["id"], other["id"])
        body = dict(review(case["pin"]), before=12, after=15)
        self.assertEqual(s.append(self.reviewer, p, case["id"], body), {"version": 1})
        s.revoke(p, "Ben")
        s = Store(s.dsn)
        s.install()
        overview = s.overview(self.viewer, p)
        self.assertEqual(overview["revision"], 3)
        self.assertEqual([i["status"] for i in overview["items"]], ["violation", "error"])
        detail = s.detail(self.viewer, p, case["id"])
        self.assertEqual(detail["item"], overview["items"][0])
        self.assertEqual(detail["payload"], json.loads(self.packet.data))
        self.assertEqual(
            detail["reviews"],
            [
                {
                    "version": 1,
                    "actor": "Ben",
                    "created": detail["item"]["updated"],
                    "before": 12,
                    "after": 15,
                    "disposition": "escalate",
                    "note": body["note"],
                }
            ],
        )
        events = s.activity(self.viewer, p)["events"]
        self.assertEqual(
            [(e["revision"], e["actor"], e["action"]) for e in events],
            [(3, "Ben", "review"), (2, "Demo", "ingest"), (1, "Ada", "ingest")],
        )
        self.assertEqual(datetime.fromisoformat(events[0]["created"]).tzinfo, UTC)
        self.assertNotIn(body["note"], json.dumps([overview, events], ensure_ascii=False))
        self.assertNotIn("frames", json.dumps([overview, events]))
        self.assertNotIn("submission", json.dumps(detail))

    def test_validation_and_pin_binding(self) -> None:
        s, p = self.store, self.project
        case = self.playback(self.owner)
        body = dict(review(case["pin"]), before=12, after=15)
        invalid: list[dict[str, Any]] = [
            {"before": 13},
            {"before": 15, "after": 12},
            {"after": None},
            {"before": 12.0},
            {"expected_version": False},
            {"expected_version": -1},
            {"actor": "Ada"},
            {"disposition": "clear"},
            {"note": " "},
            {"note": "x" * 2001},
            {"note": "a\0b"},
            {"note": "\ud800"},
            {"pin": None},
            {"submission": "bad"},
            {"submission": "00000000-0000-0000-0000-000000000000"},
        ]
        for delta in invalid:
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                s.append(self.owner, p, case["id"], {**body, **delta})
        with self.assertRaises(Conflict):
            s.append(self.owner, p, case["id"], dict(body, pin="0" * 64))
        second = self.upload()
        with self.assertRaises(ValueError):
            s.append(self.owner, p, second["id"], dict(body, pin=second["pin"]))
        self.assertEqual(s.revision(self.owner, p), {"revision": 2})
        s.append(self.owner, p, case["id"], dict(body, before=15, note="🚲" * 2000))

    def test_retry_requires_same_request_case_and_principal(self) -> None:
        s, p = self.store, self.project
        case = self.upload()
        self.assertEqual(case, self.upload())
        with self.assertRaises(Conflict):
            s.ingest(
                self.owner,
                p,
                title="Order",
                source="example",
                payload=dict(capture(), duration_ms=151),
            )
        body = review(case["pin"])
        s.append(self.reviewer, p, case["id"], body)
        s.append(self.owner, p, case["id"], dict(review(case["pin"], 1), disposition="resolved"))
        self.assertEqual(s.append(self.reviewer, p, case["id"], body), {"version": 1})
        for changed in (
            dict(body, note="edited"),
            dict(body, expected_version=2),
            review(case["pin"]),
        ):
            with self.assertRaises(Conflict):
                s.append(self.reviewer, p, case["id"], changed)
        with self.assertRaises(Conflict):
            s.append(self.owner, p, case["id"], body)
        other = self.upload("other")
        with self.assertRaises(Conflict):
            s.append(self.reviewer, p, other["id"], dict(body, pin=other["pin"]))
        s.revoke(p, "Ben")
        new = s.issue(p, "Ben", "reviewer")
        with self.assertRaises(Conflict):
            s.append(new, p, case["id"], body)
        self.assertEqual(s.revision(self.owner, p), {"revision": 4})
        detail = s.detail(self.viewer, p, case["id"])
        self.assertEqual(detail["item"]["disposition"], "resolved")
        self.assertEqual([n["version"] for n in detail["reviews"]], [1, 2])

    def test_concurrent_retries_and_stale_write(self) -> None:
        s, p = self.store, self.project
        gate = Barrier(2, timeout=10)

        def upload(_: int) -> dict[str, Any]:
            gate.wait()
            return self.upload()

        def submit(body: dict[str, Any]) -> int:
            gate.wait()
            try:
                result = s.append(self.reviewer, p, case["id"], body)
            except Conflict:
                return -1
            return int(result["version"])

        with ThreadPoolExecutor(2) as pool:
            case, retry = pool.map(upload, range(2))
            self.assertEqual(case, retry)
            body = review(case["pin"])
            self.assertEqual(list(pool.map(submit, [body, body])), [1, 1])
            self.assertEqual(
                sorted(pool.map(submit, [review(case["pin"], 1), review(case["pin"], 1)])), [-1, 2]
            )
        self.assertEqual(s.revision(self.owner, p), {"revision": 3})

    def test_projection_and_database_constraints(self) -> None:
        s, p = self.store, self.project
        case = self.upload()
        s.append(self.owner, p, case["id"], review(case["pin"]))
        with psycopg.connect(s.dsn) as db:
            db.execute("""CREATE ROLE sync_reader LOGIN;
                          GRANT USAGE ON SCHEMA studio_sync TO sync_reader;
                          GRANT SELECT ON studio_sync.revisions TO sync_reader""")
            with self.assertRaises(psycopg.errors.CheckViolation), db.transaction():
                db.execute(
                    "UPDATE studio_private.cases SET document='{}' WHERE project_id=%s", (p,)
                )
            with self.assertRaises(psycopg.errors.ForeignKeyViolation), db.transaction():
                db.execute("UPDATE studio_private.events SET pin='bad' WHERE project_id=%s", (p,))
        with psycopg.connect(make_conninfo(s.dsn, user="sync_reader")) as db:
            rows = db.execute("SELECT * FROM studio_sync.revisions WHERE project_id=%s", (p,))
            self.assertEqual([c.name for c in rows.description or ()], ["project_id", "revision"])
            self.assertEqual(rows.fetchall()[0][1], 2)
            with self.assertRaises(psycopg.errors.InsufficientPrivilege), db.transaction():
                db.execute("SELECT * FROM studio_private.events")
            with self.assertRaises(psycopg.errors.InsufficientPrivilege), db.transaction():
                db.execute("DELETE FROM studio_sync.revisions")

    def test_failed_projection_rolls_back_case_and_event(self) -> None:
        s, p = self.store, self.project
        with psycopg.connect(s.dsn, autocommit=True) as db:
            db.execute("""ALTER TABLE studio_sync.revisions
                          ADD CONSTRAINT fail_update CHECK (revision=0) NOT VALID""")
            try:
                with self.assertRaises(psycopg.errors.CheckViolation):
                    self.upload()
            finally:
                db.execute("ALTER TABLE studio_sync.revisions DROP CONSTRAINT fail_update")
        self.assertEqual(s.overview(self.owner, p), {"revision": 0, "items": []})
        self.assertEqual(s.activity(self.owner, p), {"events": []})
        self.upload()
        self.assertEqual(s.revision(self.owner, p), {"revision": 1})

    def test_project_limits_allow_exact_retries(self) -> None:
        s, p = self.store, self.project
        case = self.upload()
        for i in range(249):
            self.upload(str(i))
        self.assertEqual(case, self.upload())
        with self.assertRaises(Conflict):
            self.upload("overflow")
        for i in range(250):
            body = review(case["pin"], i)
            s.append(self.reviewer, p, case["id"], body)
        self.assertEqual(s.append(self.reviewer, p, case["id"], body), {"version": 250})
        with self.assertRaises(Conflict):
            s.append(self.reviewer, p, case["id"], review(case["pin"], 250))
        self.assertEqual(len(s.overview(self.viewer, p)["items"]), 250)
        self.assertEqual(len(s.activity(self.viewer, p)["events"]), 250)
        self.assertEqual(s.revision(self.viewer, p), {"revision": 500})


if __name__ == "__main__":
    unittest.main()
