"""The installable preview must stand on its own without experiment files."""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from vitryc import Vitryc, check_trials, trial_pin
from vitryc.tuning import input_pin


def sample():
    case = dict(
        id="edit",
        split="evaluation",
        skill="revision",
        lane="writing",
        prior="17:00",
        current="17:30",
        request="What time?",
        answer="17:30",
        trials={},
    )
    study = dict(
        model="fixture", revision="one", baseline="Answer", candidate="Use new time", cases=[case]
    )
    for context in ("present", "missing"):
        case["trials"][context] = {
            arm: dict(
                reply="17:30" if context == "present" else "UNKNOWN",
                eos=True,
                prompt_sha256=input_pin(study, case, context, arm),
                input_tokens=10,
                generated_tokens=2,
            )
            for arm in ("baseline", "candidate")
        }
    return study


class ReleasePanel(unittest.TestCase):
    def test_pin_excludes_only_candidate_measurements(self):
        study = sample()
        pin = trial_pin(study)
        self.assertEqual(check_trials(study, pin=pin)["status"], "pass")
        case = study["cases"][0]
        case["trials"]["present"]["candidate"]["reply"] = "17:00"
        self.assertEqual(check_trials(study, pin=pin)["status"], "regression")
        for key, value in [("answer", "17:00"), ("split", "dev"), ("lane", "other")]:
            with self.assertRaisesRegex(ValueError, "pin mismatch"):
                check_trials(dict(study, cases=[dict(case, **{key: value})]), pin=pin)
        case["trials"]["present"]["baseline"]["reply"] = "17:00"
        with self.assertRaisesRegex(ValueError, "pin mismatch"):
            check_trials(study, pin=pin)
        self.assertEqual(check_trials(study, pin=trial_pin(study))["status"], "candidate_failed")
        study["cases"].append(dict(deepcopy(case), id="copy"))
        with self.assertRaisesRegex(ValueError, "Repeated"):
            check_trials(study, pin=trial_pin(study))

    def test_ci_codes_and_private_publication(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "study.json"
            study = sample()

            def invoke(code, *args):
                path.write_text(json.dumps(study))
                result = subprocess.run(
                    [sys.executable, "-B", "run.py", "diagnose", path, *args],
                    capture_output=True,
                    timeout=15,
                )
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertNotIn(b"17:30", result.stdout)

            pin = trial_pin(study)
            invoke(0, "--ci", pin)
            invoke(2, "--ci", "wrong")
            out = path.with_suffix(".html")
            invoke(0, "--html", out)
            prior = out.read_bytes()
            invoke(2, "--html", out)
            self.assertEqual(out.read_bytes(), prior)
            if os.name == "posix":
                self.assertEqual(out.stat().st_mode & 0o077, 0)
            pair = study["cases"][0]["trials"]["present"]
            pair["candidate"]["reply"] = "17:00"
            invoke(1, "--ci", pin)
            pair["baseline"]["eos"] = False
            invoke(3, "--ci", trial_pin(study))

    def test_dispute_replays_the_original_knowledge_cut(self):
        with TemporaryDirectory() as folder:
            project = Path(folder) / "refund"
            client = Vitryc.init(project, use_case="refund-dispute")
            trace = json.loads((project / "trace.json").read_text())
            client.ingest(trace, contract="refund-dispute-v1", expected_version=0)
            received = [
                client.replay("dispute-S17", version=1, at=10, known=t)["status"]
                for t in (10, 12, 15, 12)
            ]
            self.assertEqual(received, ["unknown", "clear", "violation", "clear"])
