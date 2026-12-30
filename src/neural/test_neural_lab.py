"""Safety rails for attribution: falsified inputs and scoring artifacts must not pass."""

from copy import deepcopy
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from src.neural import canvas as neural_canvas
from src.neural.calibration import calibrate
from src.neural.protocol import DEFAULT, digest, predict, read, validate
from src.neural.replay import _batch, _validate_run, replay
from src.neural.snapshots import verify
from src.neural.localization import localize
from src.neural.snapshots import catalog


class NeuralLab(unittest.TestCase):
    def test_neural_lab_modules_import_cleanly(self) -> None:
        import src.neural.calibration
        import src.neural.protocol
        import src.neural.replay
        import src.neural.server

        self.assertTrue(callable(src.neural.server.serve))
        self.assertTrue(callable(src.neural.protocol.validate))
        self.assertTrue(callable(src.neural.replay.replay))
        self.assertTrue(callable(src.neural.calibration.calibrate))

    def test_known_wiring_and_checkpoint_inventory(self):
        self.assertTrue(calibrate()["passed"])
        study = read(DEFAULT.with_name("example.json"))
        sites = localize(study)["sites"]
        self.assertEqual(
            [k for k, v in sites.items() if v["status"] == "replicated_exchange"], ["signal"]
        )
        self.assertIn("model.safetensors", catalog()["mini"]["files"])
        study["replication"][0]["decisions"]["identity"].reverse()
        with self.assertRaisesRegex(ValueError, "Identity"):
            localize(study)

    def test_recorded_open_weight_reference_and_failed_transfer(self):
        # Same model and block window. All target exchanges alone cannot pass the gate.
        for name, filename, expected, failed in (
            ("reference", "reference-95.json", "replicated_exchange", []),
            ("transfer", "payments.json", "baseline_controls_failed", ["1637-amount", "2958-amount"]),
        ):
            with self.subTest(name=name):
                folder = DEFAULT.parent / "records" / name
                panel = validate(read(DEFAULT.with_name(filename)))
                self.assertEqual(read(folder / "run.json")["pin"]["key"], "fourteen")
                study, report = replay(folder, panel)
                self.assertEqual(digest(study), digest(read(folder / "study.json")))
                self.assertEqual(digest(report), digest(read(folder / "summary.json")))
                self.assertEqual(report["outcome"], expected)
                site = report["localization"]["sites"]["blocks-16-23"]
                self.assertEqual(site["discovery"]["exchanged_directions"], 8)
                self.assertEqual(site["replication"]["exchanged_directions"], 16)
                self.assertEqual(site["replication"]["failed_controls"], failed)
                self.assertEqual(sum(x["finished"] for x in report["accounting"].values()), 300)

    def test_reject_ambiguous_results(self):
        spec = {"id": "demo", "repetition": 1}
        start = dict(spec, kind="start", time="2026-01-02T00:00:00+00:00")
        finish = dict(
            id="demo",
            kind="finish",
            time="2026-01-02T00:00:01+00:00",
            logits=[1, 2, 3],
            batch_seconds=0.5,
            input_tokens=4,
        )
        self.assertEqual(_batch(iter([start, finish]), [spec])[0], [[1, 2, 3]])
        for change in [
            dict(input_tokens=-1),
            dict(batch_seconds=True),
            dict(logits=[True, 0, 1]),
            dict(time="2025-01-02T00:00:00+00:00"),
            dict(kind="error"),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                _batch(iter([start, dict(finish, **change)]), [spec])
        with self.assertRaises(ValueError):
            _batch(iter([dict(start, repetition=True), finish]), [spec])
        with self.assertRaises(ValueError):
            predict([2, 2, 0])

    def test_invalid_capture_constraints(self):
        meta = dict(
            format="vitryc-open-weights-v1",
            model="fixture",
            revision="1",
            depth=28,
            execution="full",
            architecture="qwen3",
            device="cpu",
            dtype="bfloat16",
            torch="2.8.0",
            transformers="4.57.3",
            contrast="fixture",
            panel_sha256="a" * 64,
            positions={"discovery": 1, "replication": 1},
        )
        _validate_run(meta)
        for change in [
            dict(depth=True),
            dict(execution="unknown"),
            dict(positions={"replication": 1}),
            dict(dtype="unknown"),
        ]:
            with self.assertRaises(ValueError):
                _validate_run(dict(meta, **change))
        original = read(DEFAULT)
        altered = deepcopy(original)
        altered["replication"][0]["left"] = original["discovery"][0]["left"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate(altered)
        self.assertNotEqual(digest(original), digest(altered))
        with TemporaryDirectory() as temp, self.assertRaisesRegex(ValueError, "file list"):
            verify(Path(temp), "small")

    def test_checkpoint_timeout_raises_value_error(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            cfg = {"window": None, "fullPass": False}
            with (
                patch.object(
                    subprocess,
                    "run",
                    side_effect=subprocess.TimeoutExpired(["python"], neural_canvas.CHECKPOINT_TIMEOUT),
                ) as mocked,
                self.assertRaisesRegex(ValueError, "timed out"),
            ):
                neural_canvas._checkpoint("mini", folder / "ckpt", folder, cfg, {})
            self.assertEqual(mocked.call_args.kwargs["timeout"], neural_canvas.CHECKPOINT_TIMEOUT)
