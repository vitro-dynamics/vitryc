"""A complete offline onboarding path, including independent clients and stale writers."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from vitryc import EventExport, Vitryc, GitHubRun, VersionConflict


class ProjectTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name) / "lab"
        self.gx = Vitryc.init(self.folder)
        self.trace = json.loads((self.folder / "trace.json").read_text())
        self.contract = "publish-v1"

    def test_local_authoring_and_replay(self):
        with self.assertRaises(FileExistsError):
            Vitryc.init(self.folder)
        self.assertIn(self.contract, [c["id"] for c in self.gx.contracts()])
        with self.assertRaises(ValueError):
            Vitryc().normalize(self.trace, contract=self.contract)
        expected = ["unknown", "clear", "violation"]
        cuts = [21, 25, 30]
        self.assertEqual(
            [
                self.gx.verify(self.trace, contract=self.contract, at=20, known=k)["status"]
                for k in cuts
            ],
            expected,
        )
        self.assertEqual(self.gx.runs(), [])
        self.assertFalse((self.folder / "history.sqlite3").exists())
        self.assertTrue(
            self.gx.ingest(self.trace, contract=self.contract, expected_version=0)["created"]
        )
        client = Vitryc(self.folder)
        self.assertFalse(
            client.ingest(self.trace, contract=self.contract, expected_version=1)["created"]
        )
        run = self.trace["run"]
        self.assertEqual(
            [client.replay(run, version=1, at=20, known=k)["status"] for k in cuts], expected
        )
        self.assertEqual(
            client.compare(run, version=1, at=20, before=25, after=30)["revised"], ["publish"]
        )

    def test_no_cross_project_state_and_no_reinterpretation(self):
        self.gx.ingest(self.trace, contract=self.contract, expected_version=0)
        other = self.folder.parent / "independent"
        Vitryc.init(other)
        for directory in [other, self.folder]:
            path = directory / "contracts.json"
            path.write_text(path.read_text().replace("build-42", "build-99"))
        second = Vitryc(other)
        self.assertEqual(second.runs(), [])

        def check(i):
            return [self.gx, second][i % 2].verify(
                self.trace, contract=self.contract, at=20, known=25
            )["status"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(check, range(10))), ["clear", "violation"] * 5)
        with self.assertRaisesRegex(ValueError, "cannot replace"):
            Vitryc(self.folder).replay(self.trace["run"], version=1, at=20, known=25)

    def test_concurrent_append_has_one_winner(self):
        self.gx.ingest(
            {**self.trace, "events": self.trace["events"][:2]},
            contract=self.contract,
            expected_version=0,
        )

        def append(value):
            update = deepcopy(self.trace)
            update["events"][-1]["facts"]["artifact"] = value
            try:
                return Vitryc(self.folder).ingest(
                    update, contract=self.contract, expected_version=1
                )["version"]
            except VersionConflict:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(append, ["build-99", "build-100"]), [2, "conflict"])
        self.assertEqual(
            self.gx.replay(self.trace["run"], version=1, at=20, known=30)["status"], "clear"
        )
        with self.assertRaisesRegex(ValueError, "append only"):
            self.gx.ingest({**self.trace, "events": []}, contract=self.contract, expected_version=2)

    def test_malformed_or_overriding_contracts(self):
        file = self.folder / "contracts.json"
        spec = json.loads(file.read_text())[self.contract]
        for item in [
            {"dispatch-v1": spec},
            {"x": {}},
            {"x": {**spec, "target": "missing"}},
            {"x": {**spec, "policies": {}}},
        ]:
            file.write_text(json.dumps(item))
            with self.assertRaises(ValueError):
                Vitryc(self.folder)
        orphan = deepcopy(spec)
        orphan["requirements"]["publish"]["requires"] = []
        file.write_text(json.dumps({"orphan-v1": orphan}))
        with self.assertRaisesRegex(ValueError, "reachable"):
            Vitryc(self.folder)
        spec["requirements"]["review"]["requires"] = ["publish"]
        file.write_text(json.dumps({"cycle-v1": spec}))
        with self.assertRaises(ValueError):
            Vitryc(self.folder)

    def test_actions_export_requires_the_exact_attempt(self):
        source = json.loads(Path("examples/evidence/actions-run.json").read_text())
        known = 1767225700
        adapter = GitHubRun("fictional/shop", "a" * 40, 15, 7342, 2, known)

        def verify(known=known, **changes):
            return self.gx.verify(
                {**source, **changes}, adapter=adapter, contract="ci-v1", at=known, known=known
            )

        self.assertEqual(verify()["status"], "clear")
        self.assertEqual(verify(conclusion="failure")["status"], "violation")
        self.assertEqual(verify(known=known - 1)["status"], "unknown")
        for change in [
            {"id": 7343},
            {"head_sha": "b" * 40},
            {"run_attempt": 1},
            {"workflow_id": 17},
            {"repository": {"full_name": "other/shop"}},
        ]:
            with self.subTest(change=change):
                self.assertEqual(verify(**change)["missing"], ["workflow"])
        for change in [{"status": "in_progress"}, {"conclusion": "skipped"}, {"conclusion": None}]:
            self.assertEqual(verify(**change)["pending"], ["workflow"])
        with self.assertRaises(ValueError):
            verify(created_at="2027-01-01T00:00:00Z")

    def test_map_external_export_without_filling_missing_edges(self):
        adapter = EventExport(
            {
                "tested": {"id": "review", "policy": "artifact-v1"},
                "uploaded": {"id": "publish", "policy": "artifact-v1"},
            }
        )
        export = {
            "operation": "job-7",
            "model": "export-v1",
            "records": [
                {
                    "name": "tested",
                    "source": "CI",
                    "occurred": 10,
                    "observed": 11,
                    "inputs": [],
                    "values": {"artifact": "build-42"},
                },
                {
                    "name": "uploaded",
                    "source": "Registry",
                    "occurred": 20,
                    "observed": 21,
                    "inputs": [],
                    "values": {"artifact": "build-42"},
                },
            ],
        }
        kwargs = dict(adapter=adapter, contract=self.contract, at=20, known=21)
        self.assertEqual(
            self.gx.verify(export, **kwargs)["missing_links"], ["publish requires review"]
        )
        export["records"][1]["inputs"] = ["tested"]
        self.assertEqual(self.gx.verify(export, **kwargs)["status"], "clear")
        export["records"][0]["values"] = {}
        bound = self.gx.normalize(export, contract=self.contract, adapter=adapter)
        offer = dict(
            event="review",
            field="artifact",
            choices=["build-42", "build-99"],
            cost=1,
            exposure=0,
            permitted=True,
        )
        self.assertEqual(
            self.gx.suggest(bound, contract=self.contract, at=20, known=21, offers=[offer])["next"],
            {"event": "review", "field": "artifact"},
        )
        export["records"][1]["inputs"] = ["unmapped"]
        with self.assertRaisesRegex(ValueError, "Unmapped event"):
            self.gx.verify(export, **kwargs)
