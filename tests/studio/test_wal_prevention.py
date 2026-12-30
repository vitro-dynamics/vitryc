"""Exercise the real local snapshot and recovery paths on disposable Studio data."""

from contextlib import closing, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.verification.wal_prevention import main, plan, sql_baseline, trials
from src.studio.api.record_review import ReviewDirectory
from vitryc.execution import ExecutionStore
from vitryc.sdk.prevention import assess_prevention
from vitryc.sdk.claims import review_claim


class WalPreventionTests(unittest.TestCase):
    def test_invalid_plan_is_not_an_incomplete_experiment(self):
        self.assertEqual(assess_prevention(plan(), [])["status"], "inconclusive")
        for invalid in (
            dict(op="bad"),
            dict(known=-1),
            dict(claim=False),
            dict(negative="unknown"),
        ):
            spec = plan()
            spec["cases"]["clean"]["question"].update(invalid)
            with self.assertRaises(ValueError):
                assess_prevention(spec, [])
        with patch.dict("os.environ", VITRYC_REVIEW_DIR=".", VITRYC_REVIEW_PANEL="", clear=True):
            with self.assertRaisesRegex(ValueError, "non-empty review panel"):
                ReviewDirectory.configured()

    def test_studio_rechecks_exported_trials_instead_of_reading_the_summary(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            root = Path(tmp) / "new"
            self.assertEqual(main(["--output", str(root)]), 0)
            (root / "assessment.json").unlink()
            reviews = ReviewDirectory(root / "reviews", panel=root)
            with closing(ExecutionStore(root / "runs.sqlite3")) as store:
                self.assertEqual(len(store.list_runs()), 12)
                for row in store.list_runs():
                    run = store.get_run(row["id"])
                    result = reviews.lookup(run)["prevention"]
                    self.assertEqual(result["status"], "prevented_on_panel")
                    self.assertEqual(result["arm"], run.metadata["arm"])
            data = root / "trials.json"
            rows = json.loads(data.read_bytes())
            rows[0]["receipt"]["reason"] = "supported"
            data.write_text(json.dumps(rows))
            with self.assertRaisesRegex(ValueError, "differs"):
                ReviewDirectory(root / "reviews", panel=root)

    def test_committed_viewer_survives_current_backup_but_not_main_only_with_live_wal(self):
        rows = trials()
        spec = plan()
        assessment = assess_prevention(spec, rows)
        self.assertEqual(assessment["status"], "prevented_on_panel")
        self.assertEqual(sql_baseline(rows), {r["run_id"]: r["receipt"]["reason"] for r in rows})
        self.assertEqual(assess_prevention(spec, rows[:-1])["status"], "inconclusive")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            assess_prevention(spec, [*rows[:-1], rows[0]])
        with self.assertRaisesRegex(ValueError, "treatment"):
            assess_prevention(spec, [dict(rows[0], change_pin=rows[2]["change_pin"]), *rows[1:]])
        with self.assertRaisesRegex(ValueError, "differs"):
            assess_prevention(spec, [dict(rows[0], receipt=rows[2]["receipt"]), *rows[1:]])
        # A clean-case regression must defeat the prevention finding.
        clean = rows[-2]
        bad = dict(clean["snapshot"], fields={"role": "absent"})
        failed = dict(clean, snapshot=bad, receipt=review_claim(clean["request"], bad))
        regressed = assess_prevention(spec, [*rows[:-2], failed, rows[-1]])
        self.assertEqual(regressed["status"], "not_reproduced")
        self.assertEqual(regressed["mismatched"], [["clean", "change"]])
        arms = ["baseline", "sham", "change", "revert"]
        self.assertEqual([r["arm"] for r in rows], arms + arms[::-1] + arms)
        self.assertEqual([r["case"] for r in rows], ["wal-1"] * 4 + ["wal-2"] * 4 + ["clean"] * 4)
        self.assertEqual(len({r["run_id"] for r in rows}), 12)
        self.assertEqual(len({r["input_pin"] for r in rows}), 3)
        old, new = rows[0]["change_pin"], rows[2]["change_pin"]
        self.assertNotEqual(old, new)
        for i, row in enumerate(rows):
            with self.subTest(case=row["case"], arm=row["arm"]):
                changed = row["arm"] == "change"
                self.assertEqual(row["change_pin"], new if changed else old)
                self.assertEqual(row["input_pin"], rows[i - i % 4]["input_pin"])
                request, snapshot = row["request"], row["snapshot"]
                self.assertEqual(request["expected"]["subject"], row["run_id"])
                self.assertEqual(request["claim"], "viewer")
                survives = changed or row["case"] == "clean"
                self.assertEqual(snapshot["fields"]["role"], "viewer" if survives else "absent")
                receipt = review_claim(request, snapshot)
                self.assertEqual(receipt, row["receipt"])
                self.assertEqual(receipt["proposal"], "restored")
                self.assertEqual(receipt["reference"], "restored" if survives else "lost")
                self.assertEqual(receipt["reason"], "supported" if survives else "contradicted")
