"""Optional CPU-only checks for the Vitryc neural probe."""

import json
import math
import unittest
from hashlib import sha256
from importlib.util import find_spec
from unittest.mock import patch

from vitryc.observation.neural_probe import probe


class OptionalDependencies(unittest.TestCase):
    def test_missing_torch(self):
        with patch.dict("sys.modules", torch=None), self.assertRaisesRegex(ImportError, "PyTorch"):
            with probe(None, layers=["fc1"]):
                self.fail("Expected missing dependency")


@unittest.skipUnless(find_spec("torch") and find_spec("numpy"), "Optional PyTorch and NumPy")
class NeuralProbe(unittest.TestCase):
    def setUp(self):
        import torch

        self.torch = torch
        self.model = torch.nn.Sequential(
            torch.nn.Linear(2, 2), torch.nn.Sequential(torch.nn.Linear(2, 1, bias=False))
        ).eval()
        with torch.no_grad():
            self.model[0].weight.copy_(torch.tensor([[1.0, 2.0], [3.0, 4.0]]))
            self.model[0].bias.copy_(torch.tensor([1.0, -1.0]))
            self.model[1][0].weight.fill_(2.0)
        self.x = torch.tensor([[[5.0, 4.0], [1.0, 2.0]]])

    def test_unchanged_inference_and_metrics(self):
        torch = self.torch
        original = self.x.clone()
        with torch.inference_mode():
            expected = self.model(self.x)
        with probe(self.model, layers=["0", "1.0"]) as observer:
            self.assertTrue(torch.is_inference_mode_enabled())
            actual = self.model(self.x)
            with self.assertRaises(RuntimeError):
                observer.report()
        self.assertFalse(torch.is_inference_mode_enabled())
        self.assertTrue(torch.equal(self.x, original))
        self.assertTrue(torch.equal(actual, expected))
        report = json.loads(json.dumps(observer.report(), allow_nan=False))
        self.assertEqual(report["kind"], "neural_diagnostics")
        first, second = (report["layers"][name] for name in ("0", "1.0"))
        self.assertEqual(first["weight"]["shape"], [2, 2])
        self.assertEqual(first["weight"]["count"], 4)
        digest = sha256(self.model[0].weight.detach().numpy().tobytes()).hexdigest()
        self.assertEqual(first["weight"]["sha256"], digest)
        self.assertAlmostEqual(first["weight"]["l2"], math.sqrt(30))
        self.assertAlmostEqual(first["bias"]["l2"], math.sqrt(2))
        self.assertEqual(first["output_shape"], [1, 2, 2])
        self.assertAlmostEqual(first["last_vector"]["output_rms"], math.sqrt(68))
        self.assertEqual(first["last_vector"]["max_abs_residual"], 0)
        self.assertIsNone(second["bias"])
        self.assertEqual(second["last_vector"], {"output_rms": 32, "max_abs_residual": 0})
        self.assertFalse(self.model[0]._forward_hooks)

    def test_first_only_retains_prefill_not_subsequent_decoding(self):
        torch = self.torch
        x = torch.ones(2, 2)
        with probe(self.model, layers=["0"]) as baseline:
            self.model(x)
        with probe(self.model, layers=["0"], first_only=True) as prompt:
            self.model(x)
            self.model(torch.zeros(1, 2))
        self.assertEqual(prompt.report()["layers"], baseline.report()["layers"])
        self.assertIn("first invocation", prompt.report()["sampling"])

    def test_changed_weight_and_nonzero_residual(self):
        def measure():
            with probe(self.model, layers=["0"]) as observer:
                self.model[0](input=self.x[0, -1])
            return observer.report()["layers"]["0"]

        first = measure()
        with self.torch.no_grad():
            self.model[0].weight[0, 0] += 1
        with self.model[0].register_forward_hook(lambda layer, args, output: output + 3):
            second = measure()
        self.assertNotEqual(first["weight"]["sha256"], second["weight"]["sha256"])
        self.assertEqual(first["bias"], second["bias"])
        self.assertEqual(second["last_vector"]["max_abs_residual"], 3)

    def test_exception_cleanup_and_no_partial_report(self):
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with probe(self.model, layers=["0", "1.0"]) as observer:
                self.model(self.x)
                raise RuntimeError("interrupted")
        self.assertFalse(self.torch.is_inference_mode_enabled())
        self.assertFalse(self.model[0]._forward_hooks)
        self.assertFalse(self.model[1][0]._forward_hooks)
        with self.assertRaises(RuntimeError):
            observer.report()

    def test_rejects_invalid_selections_and_training(self):
        for names in ([], "0", ["0", "missing"], ["1"], ["0", "0"], ["0"] * 9):
            with self.subTest(names=names), self.assertRaises(ValueError):
                with probe(self.model, layers=names):
                    self.fail("Expected invalid selection")
        wide = self.torch.nn.Sequential(self.torch.nn.Linear(16_385, 1)).eval()
        with self.assertRaisesRegex(ValueError, "size limits"):
            with probe(wide, layers=["0"]):
                self.fail("Expected oversized layer rejection")
        with self.assertRaisesRegex(ValueError, "eval"):
            with probe(self.model.train(), layers=["0"]):
                self.fail("Expected training mode rejection")
        self.assertFalse(self.model[0]._forward_hooks)

    def test_skipped_repeated_and_nonfinite_calls(self):
        for calls in (0, 2):
            with self.subTest(calls=calls), self.assertRaises(RuntimeError):
                with probe(self.model, layers=["0"]):
                    for _ in range(calls):
                        self.model(self.x)
        with self.assertRaisesRegex(ValueError, "Non-finite"):
            with probe(self.model, layers=["0"]):
                self.model(self.x * float("nan"))
        self.assertFalse(self.model[0]._forward_hooks)
