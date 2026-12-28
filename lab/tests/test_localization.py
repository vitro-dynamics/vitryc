"""Known fault: exactly one channel forwards a nuisance bit into the binary decision."""

from unittest import TestCase

from lab.studies.localization import localize


def fixture():
    def row(split, target):
        def decide(swapped):
            # An irrelevant channel and a causal channel. Only the target reads the latter.
            return [
                "wrong" if target and (side ^ ("signal" in swapped)) == 0 else "right"
                for side in range(2)
            ]

        role = "target" if target else "control"
        return dict(
            id=split + "-" + role,
            role=role,
            expected="right",
            pattern=["wrong", "right"] if target else ["right", "right"],
            decisions={
                "native": decide([]),
                "identity": decide([]),
                "full": decide(["noise", "signal"]),
                "signal": decide(["signal"]),
                "noise": decide(["noise"]),
                "except-signal": decide(["noise"]),
                "except-noise": decide(["signal"]),
            },
        )

    return dict(
        format="vitryc-exchange-v1",
        model="toy",
        revision="1",
        contrast="nuisance",
        sites=["signal", "noise"],
        discovery=[row("seed", t) for t in (True, False)],
        replication=[row("new", t) for t in (True, False)],
    )


class Localization(TestCase):
    def test_planted_path_and_alternative(self):
        study = fixture()
        findings = localize(study)["sites"]
        self.assertEqual(findings["signal"]["status"], "replicated_exchange")
        self.assertEqual(findings["noise"]["status"], "unresolved")
        study["replication"][0]["decisions"]["except-signal"] = ["right", "wrong"]
        self.assertEqual(localize(study)["sites"]["signal"]["status"], "multiple_paths_possible")

    def test_one_direction_regression_or_missing_pattern_blocks_replication(self):
        for i, field, value in [
            (0, "signal", ["right", "right"]),
            (1, "signal", ["wrong", "right"]),
            (0, "pattern", ["right", "wrong"]),
        ]:
            study = fixture()
            row = study["replication"][i]
            (row if field == "pattern" else row["decisions"])[field] = value
            self.assertEqual(localize(study)["sites"]["signal"]["status"], "unresolved")

    def test_private_report_escapes_supplied_identifiers(self):
        from lab.studies.localization_report import html

        study = fixture()
        study["replication"][0]["id"] = "<example>"
        page = html(study, localize(study))
        self.assertIn("&lt;example&gt;", page)
        self.assertNotIn("<example>", page)
        self.assertIn("replicated exchange", page)

    def test_invalid_endpoints_and_overlap(self):
        for arm in ("identity", "full", "native"):
            study = fixture()
            study["replication"][0]["decisions"][arm] = ["right", "right"]
            with self.assertRaisesRegex(ValueError, "mismatch"):
                localize(study)
        study = fixture()
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            localize(dict(study, replication=study["discovery"]))
