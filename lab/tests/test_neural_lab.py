"""Safety rails for attribution: falsified inputs and scoring artifacts must not pass."""

from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from neural_lab.calibration import calibrate
from neural_lab.protocol import DEFAULT, digest, predict, read, validate
from neural_lab.replay import _batch, _validate_run
from neural_lab.snapshots import verify
from neural_lab.sensitivity import diagnostics, score

ROOT = Path(__file__).resolve().parents[1] / "reports"


class NeuralLab(unittest.TestCase):
    def test_wiring_and_degenerate_readouts(self):
        self.assertTrue(calibrate()["passed"])
        tiny, q25 = (
            diagnostics(score(ROOT / "robustness-98" / (k + ".jsonl"), k)) for k in ("tiny", "q25")
        )
        self.assertEqual((tiny["constant_letter"], tiny["constant_meaning"]), ("B", None))
        self.assertEqual((q25["constant_letter"], q25["constant_meaning"]), (None, "A"))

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
        meta = read(ROOT / "transfer-97/small/run.json")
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
