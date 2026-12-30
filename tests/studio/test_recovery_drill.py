"""Run the disposable drill without a listener or a configured Studio home."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.verification import studio_recovery


class RecoveryDrillTests(unittest.TestCase):
    def test_offline_round_trip_and_public_report(self):
        with TemporaryDirectory() as tmp:
            unused = Path(tmp) / "configured.sqlite3"
            with (
                patch.dict(os.environ, VITRYC_TRACES_DB=str(unused), VITRYC_STUDIO_DSN="unused"),
                redirect_stdout(StringIO()) as output,
            ):
                self.assertEqual(studio_recovery.main(), 0)
            self.assertFalse(unused.exists())
        self.assertEqual(
            json.loads(output.getvalue()),
            {
                "restore": "ok",
                "cases": 1,
                "runs": 1,
                "spans": 1,
                "viewer_write": "denied",
                "changed_backup": "rejected",
            },
        )

    def test_missing_trace_cannot_pass_on_studio_counts_alone(self):
        with patch.object(studio_recovery.ExecutionStore, "get_run", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "Trace mismatch"):
                studio_recovery.run_drill()
