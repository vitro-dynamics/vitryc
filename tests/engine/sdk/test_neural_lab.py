"""Safety rails for attribution: falsified inputs and scoring artifacts must not pass."""

from copy import deepcopy
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from lab.neural import canvas as neural_canvas
from lab.neural.calibration import calibrate
from lab.neural.protocol import DEFAULT, digest, predict, read, validate
from lab.neural.replay import _batch, _validate_run
from lab.neural.snapshots import verify
from lab.neural.localization import localize
from lab.neural.snapshots import catalog


class NeuralLab(unittest.TestCase):
    def test_neural_lab_modules_import_cleanly(self) -> None:
        import lab.neural.calibration
        import lab.neural.protocol
        import lab.neural.replay
        import lab.neural.server

        self.assertTrue(callable(lab.neural.server.serve))
        self.assertTrue(callable(lab.neural.protocol.validate))
        self.assertTrue(callable(lab.neural.replay.replay))
        self.assertTrue(callable(lab.neural.calibration.calibrate))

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
