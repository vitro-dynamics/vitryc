"""Runtime traces use the same local archive and backups as contract graphs."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from vitryc import Vitryc, sdk, workspace
from vitryc.journal import archive, history, operations
from vitryc.observation import runtime, runtime_journal


class RuntimeJournal(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "project"
        sdk.initialize(self.project)
        scope = workspace.using(sdk.open_project(self.project))
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)

    def test_prefixes_share_project_history_and_survive_restore(self):
        contract = json.loads((self.project / "trace.json").read_text())
        sdk.ingest_trace(contract, "publish-v1", 0)
        ob = runtime.Observer("job")
        prefixes = [ob.export()]
        ob.call("a", "search", {"q": "private"})
        prefixes.append(ob.export())
        ob.call("b", "search", {})
        ob.result("b", "search", "private")
        ob.neural({"label": "private"})
        prefixes.append(ob.export())
        ob.result("a", "search", None, ok=False)
        ob.call("response", "retry", {})
        ob.neural({"n": 2})
        ob.finish(b"private")
        prefixes.append(ob.export())

        for version, trace in enumerate(prefixes, 1):
            saved = runtime_journal.save(trace, expected_version=version - 1)
            self.assertEqual(saved, dict(run="job", version=version, created=True))
            self.assertEqual(archive.load("job", version), runtime_journal.project(trace))
        doc = archive.load("job", 4)
        self.assertNotIn("private", json.dumps(doc))
        for key, seen, status in [
            ("call:a", 4, "unknown"),
            ("call:a", 5, "violation"),
            ("call:b", 2, "unknown"),
            ("call:b", 3, "clear"),
            ("call:response", 8, "unknown"),
        ]:
            self.assertEqual(history.snapshot(doc, key, 8, seen)["status"], status)
        for step, key in [(4, "neural:4"), (7, "neural:7"), (8, "response")]:
            row = doc["events"][step]
            self.assertEqual(row["id"], key)
            self.assertEqual(row["facts"]["digest"], ob.export()["events"][step - 1]["digest"])

        backup, restored = self.root / "backup", self.root / "restored"
        self.assertEqual(operations.backup(backup)["versions"], 5)
        self.assertEqual(operations.restore(backup, restored)["runs"], 2)
        with workspace.using(sdk.open_project(restored)):
            for version, trace in enumerate(prefixes, 1):
                loaded = runtime_journal.load("job", version, checkpoint=trace["checkpoint"])
                self.assertEqual(loaded, trace)
                loaded["events"].clear()
                self.assertEqual(runtime_journal.load("job", version), trace)
            with self.assertRaises(ValueError):
                runtime_journal.load(contract["run"], 1)

    def test_retries_stale_writes_branches_and_bad_pins(self):
        ob = runtime.Observer("job")
        ob.call("a", "search", {})
        prefix = ob.export()
        runtime_journal.save(prefix, expected_version=0)
        retry = runtime_journal.save(prefix, expected_version=1)
        self.assertEqual(retry, dict(run="job", version=1, created=False))
        ob.result("a", "search", 1)
        with self.assertRaises(archive.VersionConflict):
            runtime_journal.save(ob.export(), expected_version=0)
        with self.assertRaises(ValueError):
            runtime_journal.save(ob.export(), expected_version=None)
        with self.assertRaises(ValueError):
            runtime_journal.load("job", 1, checkpoint=ob.state()["checkpoint"])
        with self.assertRaises(ValueError):
            runtime_journal.save(dict(prefix, checkpoint="0" * 64), expected_version=1)
        runtime_journal.save(ob.export(), expected_version=1)
        branch = runtime.Observer.resume(prefix, checkpoint=prefix["checkpoint"])
        branch.result("a", "search", 2)
        branch.finish(b"done")
        for rejected in (branch.export(), prefix):
            with self.assertRaises(ValueError):
                runtime_journal.save(rejected, expected_version=2)
        self.assertEqual(archive.latest("job"), (2, runtime_journal.project(ob.export())))

    def test_history_valid_but_inconsistent_projections_are_refused(self):
        for run in ("policy", "prefix", "digest", "missing"):
            with self.subTest(run=run):
                ob = runtime.Observer(run)
                ob.call("a", "tool", {})
                ob.result("a", "tool", None, ok=False)
                doc = runtime_journal.project(ob.export())
                if run == "policy":
                    doc["policies"]["tool"]["known"]["success"] = "error"
                elif run == "prefix":
                    doc["events"][1]["facts"]["checkpoint"] = "0" * 64
                elif run == "digest":
                    doc["events"][2]["facts"]["result_sha256"] = "0" * 64
                else:
                    del doc["events"][2]["facts"]["checkpoint"]
                with self.assertRaises(ValueError):
                    archive.save(doc, expected_version=0)
                # Simulate a damaged journal, bypassing the normal writer.
                with archive._connection(write=True) as db:
                    db.execute(
                        "INSERT INTO history(run,version,document) VALUES (?,1,?)",
                        (run, json.dumps(doc)),
                    )
                with self.assertRaises(ValueError):
                    runtime_journal.load(run, 1)
                with self.assertRaises(ValueError):
                    operations.check_journal(deep=True)

    def test_client_keeps_runs_bound_to_the_selected_project(self):
        client = Vitryc.init(self.root / "second")
        observer = runtime.Observer("r")
        pin = observer.call("read-1", "lookup", {})["checkpoint"]
        result = client.save_runtime(observer.export(), expected_version=0)
        self.assertEqual(archive.catalog(), [])
        self.assertEqual(
            client.load_runtime("r", version=result["version"], checkpoint=pin), observer.export()
        )

    def test_oversize_is_not_truncated_or_saved(self):
        ob = runtime.Observer("large")
        for i in range(200):
            ob.call(str(i), "t" * 128, {})
        with self.assertRaisesRegex(ValueError, "64 KiB"):
            runtime_journal.save(ob.export(), expected_version=0)
        self.assertEqual(archive.catalog(), [])
