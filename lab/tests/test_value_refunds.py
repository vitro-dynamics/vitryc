import json
import unittest

from lab.payments import core
from lab.studies import value_refunds as refunds


class RefundValueTests(unittest.TestCase):
    def test_masking_does_not_leak_fixture_bounds(self):
        labels = dict(refunds._cases())
        order = refunds.ORDER
        last = core.Receipt("0", order, 199)
        late = core.Receipt("0", order, 200)
        self.assertEqual(labels[core.Evidence(order, refunds.GRANT, "partial", (last,))], "unknown")
        self.assertEqual(labels[core.Evidence(order, None, "complete", (late,))], "unknown")
        self.assertEqual(
            labels[core.Evidence(order, refunds.GRANT, "partial", (late,))], "violation"
        )

    def test_replay_and_comparators(self):
        report = refunds.run()
        self.assertEqual(json.loads(json.dumps(report)), refunds.run())
        self.assertEqual(report["synthetic_projections"], 560)
        self.assertEqual(report["distinct_inputs"], 135)
        self.assertEqual(report["reference"], dict(clear=20, violation=170, unknown=370))
        methods = report["methods"]
        self.assertEqual(methods["argus"], methods["rules"])
        self.assertEqual(methods["argus"]["unknown"], 370)
        for metric in ("wrong_clears", "wrong_violations", "avoidable_unknown"):
            self.assertEqual(methods["argus"][metric], 0)
        self.assertEqual(methods["count_rows"]["wrong_violations"], 59)
        self.assertEqual(methods["assume_complete"]["wrong_clears"], 266)
        self.assertEqual(methods["status_only"]["wrong_clears"], 20)

    def test_source_failures_are_not_grid_wins(self):
        probes = refunds.run()["off_grid_probes"]
        for name in ("id_collision", "false_completeness"):
            self.assertEqual(probes[name], dict(argus="clear", rules="clear"))
        self.assertEqual(probes["conflicting_copies"], dict(argus="unknown", rules="unknown"))
