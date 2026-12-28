"""Exercise the entire private HTTP boundary against real local services, never a user's data."""

from __future__ import annotations

from contextlib import redirect_stderr
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx

from vitryc.capture import observe, submit
from src.studio.api.app import assets, initialize, main, Profile, snapshot, recover
from src.studio.api.cluster import database
from src.studio.api.server import Server
from src.studio.api.store import Forbidden, Store, Unauthorized


class Integration(unittest.TestCase):
    def test_existing_home_never_initializes_an_empty_database(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory()))
        Profile(str(uuid4()), "x" * 43).save(root)
        postgres = root / "postgres"
        postgres.mkdir(mode=0o700)
        with patch.dict(os.environ), patch("os.umask"), redirect_stderr(StringIO()):
            os.environ.pop("VITRYC_STUDIO_DSN", None)
            for command in ("start", "doctor"):
                with (
                    self.subTest(command=command),
                    patch("sys.argv", ["studio", "--home", str(root), command]),
                ):
                    self.assertEqual(main(), 2)
                    self.assertFalse(any(postgres.iterdir()))

    def test_restore_checks_staged_database_before_publication(self) -> None:
        path = Path(self.enterContext(TemporaryDirectory()))
        root, backup, target = path / "data", path / "backup", path / "new"
        root.mkdir(mode=0o700)
        with database(root / "postgres", create=True) as dsn:
            store = Store(dsn)
            profile = initialize(root, store, demo=False)
            viewer = store.issue(profile.project, "viewer", "viewer")
        snapshot(root, backup)
        for replacement, error in (
            (Profile(profile.project, "x" * 43), Unauthorized),
            (Profile(str(uuid4()), profile.token), Forbidden),
            (Profile(profile.project, viewer), Forbidden),
        ):
            (backup / "local.json").unlink()
            replacement.save(backup)
            with self.assertRaises(error):
                recover(target, backup)
            self.assertFalse(target.exists())
        (backup / "local.json").unlink()
        profile.save(backup)
        recover(target, backup)
        self.assertEqual(Profile.load(target), profile)

    def test_local(self) -> None:
        path = Path(self.enterContext(TemporaryDirectory()))
        root = path / "data"
        root.mkdir(mode=0o700)
        with database(root / "postgres") as dsn:
            store = Store(dsn)
            account = initialize(root, store, demo=True)
            project = account.project
            token = account.token
            with Server(store, assets()) as server:
                thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
                thread.start()
                try:
                    with httpx.Client(
                        base_url=server.url,
                        trust_env=False,
                        headers={"Authorization": "Bearer " + token},
                    ) as api:
                        self.exercise(store, api, account, server.url)
                finally:
                    server.shutdown()
                    thread.join()
        with database(root / "postgres") as dsn:
            result = Store(dsn).overview(token, project)
            self.assertEqual(result["revision"], 10)
        snapshot(root, path / "backup")
        recovered = path / "new"
        recover(recovered, path / "backup")
        self.assertEqual(Profile.load(recovered), account)
        with database(recovered / "postgres") as dsn:
            restored = Store(dsn)
            self.assertEqual(restored.overview(token, project), result)
            self.assertEqual(
                restored.detail(token, project, result["items"][0]["id"])["reviews"][0]["actor"],
                "ben",
            )

    def exercise(self, store: Store, api: httpx.Client, account: Profile, url: str) -> None:
        project = account.project
        base = f"/api/projects/{project}"
        self.assertEqual(api.get("/api/me").json()["actor"], "local-owner")
        for path in assets():
            self.assertEqual(api.get(path).status_code, 200, path)
        self.assertEqual(
            api.get("/api/me", headers={"Origin": "https://not-studio.invalid"}).status_code, 403
        )
        self.assertEqual(
            api.get("/api/me", headers={"Authorization": "Bearer expired"}).status_code, 401
        )
        self.assertEqual(len(api.get(base + "/overview").json()["items"]), 6)
        self.assertEqual(api.get(base + "/revision").json(), {"revision": 6})
        writer = store.issue(project, "demo-sdk", "writer")
        self.assertEqual(
            api.get(base + "/overview", headers={"Authorization": "Bearer " + writer}).status_code,
            403,
        )
        with observe("129-run", source="example") as run:
            with run.span("lookup", kind="tool"):
                sum(range(100))
            with run.span("chat", kind="model") as span:
                span.openai({"usage": {"prompt_tokens": 12, "completion_tokens": 7}})
        receipt = submit(run.export(), base_url=url, project=project, token=writer)
        self.assertEqual(submit(run.export(), base_url=url, project=project, token=writer), receipt)
        case = base + "/cases/" + receipt["id"]
        self.assertEqual(api.get(case).json()["payload"], run.export())
        self.assertEqual(
            api.post(
                base + "/captures", json={**run.export(), "content": "not accepted"}
            ).status_code,
            400,
        )
        note = dict(
            pin=receipt["pin"],
            submission=str(uuid4()),
            expected_version=0,
            note="Check evidence",
            disposition="open",
            before=None,
            after=None,
        )
        self.assertEqual(api.post(case + "/reviews", json=note).json(), {"version": 1})
        self.assertEqual(api.post(case + "/reviews", json=note).json(), {"version": 1})
        self.assertEqual(
            api.post(case + "/reviews", json={**note, "submission": str(uuid4())}).status_code, 409
        )
        example = api.get(base + "/template").json()
        imported = api.post(base + "/playbacks", json=example)
        self.assertEqual(imported.status_code, 200, imported.text)
        case = base + "/cases/" + imported.json()["id"]
        self.assertEqual(api.get(case).json()["item"]["status"], "violation")
        membership = base + "/members"
        added = api.post(membership, json={"actor": "ben", "role": "reviewer"})
        reviewer = {"Authorization": "Bearer " + added.json()["token"]}
        self.assertEqual(api.get(membership, headers=reviewer).status_code, 403)
        self.assertEqual(
            api.post(membership, json={"actor": "owner2", "role": "owner"}).status_code, 400
        )
        people = api.get(membership).json()["members"]
        ben = next(member for member in people if member["actor"] == "ben")
        owner = next(member for member in people if member["role"] == "owner")
        self.assertEqual(api.post(membership, json={"remove": owner["id"]}).status_code, 409)
        note.update(
            pin=imported.json()["pin"],
            submission=str(uuid4()),
            before=12,
            after=15,
            disposition="escalate",
        )
        self.assertEqual(
            api.post(case + "/reviews", headers=reviewer, json=note).json(), {"version": 1}
        )
        self.assertEqual(
            api.post(membership, json={"remove": ben["id"]}).json(), {"removed": "ben"}
        )
        self.assertEqual(api.get(case, headers=reviewer).status_code, 401)
        summary = api.get(base + "/report")
        self.assertEqual(summary.json()["total"], 8)
        self.assertNotIn("Check evidence", summary.text)
        self.assertEqual(api.get(base + "/activity").json()["events"][0]["actor"], "ben")
