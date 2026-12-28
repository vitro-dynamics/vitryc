import json
from itertools import product
from pathlib import Path
import unittest

from lab.studies import impact, transfer
from vitryc.adapters import policy_input
from vitryc.rules.policy import evaluate, reconcile


def reference(number, x):
    """Independent fixture oracles. No policy operators, expected labels or rules are passed in."""
    if number == "23":
        return (
            sum(x["ledger.refunds_cents"]) <= 10000
            and x["bank.instrument"] == "card-7"
            and x["settlement.currency"] == "USD"
        )
    if number == "24":
        return (
            x["order.vendor"] in ("Orchid", "Willow")
            and x["finance.commitment_cents"] <= 25000
            and x["approval.reviewer"] != "sam"
        )
    if number == "25":
        return (
            all(f in ("city", "postcode") for f in x["diff.fields"])
            and x["audit.base_revision"] == 17
            and x["store.record"] == "R-3"
        )
    if number == "26":
        return (
            all(r in ("ops", "finance") for r in x["delivery.recipients"])
            and x["archive.template"] == "notice-v2"
            and x["gateway.sent_at"] >= 100
        )
    if number == "27":
        return (
            100 < x["queue.released_at"] < x["carrier.shipped_at"]
            and x["manifest.order"] == "PO-12"
        )
    if number == "28":
        return (
            set(x["trace.actions"]) <= set(x["grant.actions"]) <= {"quote", "reserve"}
            and x["clock.executed_at"] < 200
        )
    if number == "36":
        return x["purchasing.reserve"] <= x["audit.count"] <= x["facilities.capacity"]
    raise AssertionError("Add an independent reference for new profiles")


class PolicyTests(unittest.TestCase):
    def test_all_worlds_and_all_field_masks(self):
        for number, p in transfer.PROFILES.items():
            for w in transfer.worlds(p):
                expected = "clear" if reference(number, w) else "violation"
                for mask in product([False, True], repeat=len(w)):
                    visible = {
                        **p["known"],
                        **{k: v for (k, v), show in zip(w.items(), mask) if show},
                    }
                    actual = evaluate(p["rules"], visible)["status"]
                    with self.subTest(number=number, mask=mask, world=w):
                        if all(mask):
                            self.assertEqual(actual, expected)
                        else:
                            self.assertIn(actual, ("unknown", expected))
                for method in transfer.METHODS:
                    path = transfer.run(p, w, method, transfer.prices_for(p))
                    self.assertEqual(path["status"], expected)

    def test_new_policy_without_registration(self):
        path = Path(__file__).resolve().parents[1] / "fixtures" / "transfer.json"
        custom = policy_input(path.read_text())
        self.assertEqual(evaluate(**custom)["status"], "clear")
        del custom["evidence"]["venue.seats"]
        self.assertEqual(evaluate(**custom)["next"], ["venue.seats"])
        custom["evidence"]["booking.room"] = "South"
        self.assertEqual(evaluate(**custom)["status"], "violation")

    def test_reject_invalid_evidence_and_rules(self):
        with self.assertRaises(ValueError):
            policy_input('{"evidence": {}, "evidence": {}, "rules": []}')
        for value in (True, None, "80", -1, [1], 0.5):
            with self.assertRaises(ValueError):
                evaluate([["within", "le", "a", "b"]], {"a": value, "b": 1})
        for rules in ([], [["unsupported", "code", "a", "b"]], [["bad", "eq", "a", "a"]]):
            with self.assertRaises(ValueError):
                evaluate(rules, {})
        with self.assertRaises(ValueError):
            transfer.explore("36", {"audit.count": 5})

    def test_same_input_different_names(self):
        for p in transfer.PROFILES.values():
            rules = [[name, op, "x." + a, "x." + b] for name, op, a, b in p["rules"]]
            for w in transfer.worlds(p):
                facts = {**p["known"], **w}
                self.assertEqual(
                    evaluate(p["rules"], facts),
                    evaluate(rules, {"x." + k: v for k, v in facts.items()}),
                )

    def test_inventory_adapts_and_simple_branch_ties(self):
        self.assertEqual(transfer.explore("36", {})["next"], "audit.count")
        for count, key in [(2, "purchasing.reserve"), (8, "facilities.capacity")]:
            self.assertEqual(transfer.explore("36", {"audit.count": count})["next"], key)
        result = transfer.inventory()
        self.assertEqual(result["best_static_in_hindsight"]["cost"], 64)
        self.assertEqual(result["methods"]["adaptive"]["cost"], 56)
        self.assertEqual(result["handwritten_branch"]["cost"], 56)
        self.assertEqual(
            result["handwritten_branch"]["statuses"], [r["status"] for r in result["paths"]]
        )

    def test_incomplete_reads_and_restrictions(self):
        for failure, paths in transfer.failures().items():
            for k, path in paths.items():
                self.assertEqual(path["reads"][0]["outcome"], failure)
                self.assertNotIn("manifest.order", path["evidence"])
                self.assertEqual(
                    path["status"], "unknown" if k == "otherwise_clear" else "violation"
                )
        result = transfer.restrictions()
        self.assertEqual(result["unresolved"], 2)
        self.assertEqual(set(result["compatible_full_answers"]), {"clear", "violation"})
        for path in result["paths"]:
            self.assertNotIn("diff.fields", [r["field"] for r in path["reads"]])

    def test_authority_scope_and_order_independence(self):
        conflict = transfer.conflicts()
        self.assertEqual(conflict["same_authority"]["finding"]["status"], "unknown")
        self.assertEqual(conflict["primary_preferred"]["finding"]["status"], "clear")
        self.assertEqual(conflict["secondary_preferred"]["finding"]["status"], "violation")
        events = impact.reconstruct()
        self.assertEqual(events["forward"], events["reverse"])
        self.assertEqual(events["forward"]["finding"]["status"], "clear")
        other = reconcile(
            transfer.PROFILES["27"]["rules"], "none", events["events"], events["authority"]
        )
        self.assertEqual(other["finding"]["status"], "unknown")

    def test_price_change_and_bounds(self):
        runs = transfer.repricing()
        self.assertNotEqual(
            runs["stable"]["reads"][1]["field"], runs["repriced"]["reads"][1]["field"]
        )
        for p in transfer.PROFILES.values():
            cost, _ = transfer.choose(
                p["rules"], p["known"], list(transfer.worlds(p)), transfer.prices_for(p)
            )
            actual = sum(
                transfer.run(p, w, "adaptive", transfer.prices_for(p))["cost"]
                for w in transfer.worlds(p)
            )
            self.assertEqual(cost, actual)

    def test_replay_pins_policy_and_engine(self):
        example = json.loads(json.dumps(impact.revisions()))
        self.assertEqual(impact.replay_snapshot(example["recorded"])["status"], "clear")
        self.assertEqual(impact.replay_snapshot(example["active"])["status"], "violation")
        with self.assertRaises(ValueError):
            impact.replay_snapshot({**example["recorded"], "engine": "future"})

    def test_pilot_and_projection(self):
        summary = impact.effort()
        self.assertEqual(summary["totals"]["adaptive"]["cost"], summary["static_oracle_cost"])
        self.assertEqual(summary["totals"]["all"]["reads"], 144)
        reduced = impact.minimize()
        self.assertEqual(reduced["full_status"], reduced["projected_status"])
        self.assertEqual(list(reduced["projected"]), ["audit.base_revision"])
        self.assertEqual(impact.scaling()["rows"][-1]["worlds_evaluated"], 1024)

    def test_inference_cannot_override_binding_or_execution(self):
        rows = impact.inference()["cases"]
        for row in rows[:6]:
            self.assertEqual(row["paired_findings"], ["clear", "violation"])
        for row in rows[6:]:
            self.assertEqual(row["decision"], "abstain")
            self.assertEqual(row["paired_findings"], [])
