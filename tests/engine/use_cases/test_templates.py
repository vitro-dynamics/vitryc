"""Exercise the public project API without adding a domain to the engine."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from vitryc import Vitryc, use_cases


class UseCases(TestCase):
    def test_starter_has_independent_evidence_and_never_opens_the_default_journal(self):
        with TemporaryDirectory() as directory:
            database = Path(directory) / "unrelated.sqlite3"
            with patch.dict("os.environ", VITRYC_DB=str(database)):
                client, key, trace = Vitryc.starter()
                self.assertEqual(
                    [
                        client.verify(trace, contract=key, at=10, known=k)["status"]
                        for k in (10, 12, 15)
                    ],
                    ["unknown", "clear", "violation"],
                )
                with self.assertRaisesRegex(ValueError, "no journal"):
                    client.ingest(trace, contract=key, expected_version=0)
                with self.assertRaisesRegex(ValueError, "no journal"):
                    client.runs()
                self.assertFalse(database.exists())
                trace["events"].clear()
                self.assertEqual(len(Vitryc.starter()[2]["events"]), 3)

    def test_external_contract_changes_the_policy_not_the_trace(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            original = Vitryc.init(root / "original", use_case="cold-chain")
            key, data = use_cases.starter("cold-chain")
            spec = data["contracts"].pop(key)
            spec["description"] = "Require a peak at or below five degrees."
            spec["policies"]["temperature"]["known"]["limit_c"] = 5
            data["contracts"]["chilled-v1"] = spec
            path = root / "mine.json"
            path.write_text(json.dumps(data))
            custom = Vitryc.init(root / "other", use_case=path)
            path.unlink()
            trace = data["trace"]
            self.assertEqual(
                [
                    original.verify(trace, contract=key, at=20, known=k)["status"]
                    for k in (20, 25, 30)
                ],
                ["unknown", "clear", "violation"],
            )
            self.assertEqual(
                custom.verify(trace, contract="chilled-v1", at=20, known=25)["status"], "violation"
            )
            custom.ingest(trace, contract="chilled-v1", expected_version=0)
            self.assertEqual(
                Vitryc(root / "other").replay(trace["run"], version=1, at=20, known=25)["status"],
                "violation",
            )
            with self.assertRaises(ValueError):
                original.normalize(trace, contract="chilled-v1")

    def test_validate_before_creating_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            _, data = use_cases.starter("payment-review")
            data["trace"]["events"][0]["facts"]["limit"] = 10000
            source = root / "bad.json"
            source.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                Vitryc.init(root / "bad", use_case=source)
            self.assertFalse((root / "bad").exists())
