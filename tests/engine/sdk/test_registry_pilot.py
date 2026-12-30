"""A changed prediction alone must not pass a selective residual exchange."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from lab.neural.registry import panel, plan
from lab.neural.registry_audit import _contrast


def experiment():
    # Swap binary signal, preserve controls; single-component BF16 fingerprints.
    rows, measurements = [], []
    for pair in range(4):
        for variant in ("native", "identity", "site", "complement", "full", "withheld"):
            for side in range(1 if variant == "withheld" else 2):
                donor = 1 - side if variant in ("site", "full") else side
                key = f"test/{pair}/{variant}/{side}"
                rows.append(
                    dict(
                        id=key,
                        variant=variant,
                        record="withheld" if variant == "withheld" else "a",
                        claim="ab"[side],
                        mapping="ABC",
                    )
                )
                state = ["AAA=", "gD8="]
                scores = [0.0, 0.0, 0.0]
                scores[2 if variant == "withheld" else donor] = 1.0
                measurements.append(
                    dict(
                        id=key,
                        tokens=[1, side, 2],
                        mask=[1, 1, 1],
                        position=1,
                        before=state[side],
                        after=state[donor],
                        final=state[donor],
                        logits=scores,
                    )
                )
    return rows, measurements


class RegistryPilot(TestCase):
    def test_signal_requires_the_complement_and_native_contrasts(self):
        rows, obs = experiment()
        result = _contrast(rows, obs, 1)
        self.assertEqual((result["selective_pairs"], result["correct_withheld"]), (4, 4))
        for changed, reverse in ((4, 7), (5, 6)):
            with self.subTest(changed=changed):
                broken = deepcopy(obs)
                broken[changed]["logits"] = broken[reverse]["logits"] = [1.0, 1.0, 0.0]
                self.assertEqual(_contrast(rows, broken, 1)["selective_pairs"], 3)

    def test_capture_errors_are_not_negative_model_results(self):
        rows, obs = experiment()
        for index, key, value in [
            (2, "logits", [0.0, 1.0, 0.0]),
            (10, "final", "wH8="),  # NaN on an otherwise unpaired withheld row.
            (10, "before", "gH8="),  # Infinity.
            (8, "final", "AAA="),
            (7, "final", "AAA="),
            (4, "after", "AAA="),
            (1, "tokens", [5, 1, 2]),
        ]:
            with self.subTest(key=key, index=index), self.assertRaises(ValueError):
                broken = deepcopy(obs)
                broken[index][key] = value
                _contrast(rows, broken, 1)

    def test_custom_plan_preserves_codes_and_requires_distinct_holdout(self):
        with TemporaryDirectory() as folder:
            csv = Path(folder) / "pairs.csv"
            rows = ["registry,subject,code"] + [
                f"{group},subject-{i},00{i}" for group in ("first", "second") for i in range(4)
            ]
            csv.write_text("\n".join(rows))
            frozen = plan(Path(folder), custom=True)
            self.assertEqual(frozen["batches"]["holdout"][1]["claim"], "001")
            self.assertEqual(len(frozen["batches"]["discovery"]), 44)
            csv.write_text("\n".join(rows).replace("second", "first"))
            with self.assertRaisesRegex(ValueError, "holdout"):
                plan(Path(folder), custom=True)

    def test_source_pin_precedes_parsing(self):
        with TemporaryDirectory() as folder:
            (Path(folder) / "http.csv").write_text("stale")
            with self.assertRaisesRegex(ValueError, "Wrong registry snapshot"):
                panel(Path(folder))
