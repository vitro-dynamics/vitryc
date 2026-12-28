import json
from copy import deepcopy
from itertools import product
from pathlib import Path
import unittest

from vitryc.authorization.chains import alternatives, trace
from lab.studies.phase4 import booking_challenge, chain_cases, privacy, shipment_chain, shipping, strategy_comparison
from vitryc.rules.policy import evaluate
from vitryc.rules.strategy import challenge, compile_plan, follow


class ChainTests(unittest.TestCase):
    def test_missing_link_then_recover_without_rewriting_record(self):
        full = shipment_chain()
        for row in full["records"]:
            records = [other for other in full["records"] if other != row]
            doc = {**full, "records": records}
            saved = deepcopy(doc)
            result = trace(doc)
            self.assertEqual(result["status"], "unknown")
            self.assertEqual(result["missing"], row["id"])
            self.assertEqual(trace({**doc, "records": [row, *records]})["status"], "clear")
            self.assertEqual(doc, saved)

    def test_scope_order_and_untrusted_record_cannot_replace_link(self):
        doc = shipment_chain()
        result = trace(doc)
        self.assertEqual(result["status"], "clear")
        doc["records"].reverse()
        self.assertEqual(trace(doc), result)
        for key, bad in [("scope", "unrelated"), ("source", "other")]:
            doc = shipment_chain()
            doc["records"][2][key] = bad
            self.assertEqual(trace(doc)["missing"], "D2")
        extra = trace(chain_cases()["Unrelated records and redelivery"])
        self.assertEqual(extra["ignored"], 2)
        self.assertEqual(extra["path"], result["path"])

    def test_broken_links_and_early_violation(self):
        cases = chain_cases()
        for label in (
            "Expanded authority",
            "Different executor",
            "Execution at expiry",
            "Late parent",
            "Cycle",
            "Wrong destination target",
        ):
            with self.subTest(case=label):
                self.assertEqual(trace(cases[label])["status"], "violation")
        broken = cases["Wrong destination target"]
        broken["records"].pop(0)
        result = trace(broken)
        self.assertEqual(result["status"], "violation")
        self.assertEqual(result["missing"], "G1")
        for index, field, value in [
            (0, "issuer", "unapproved"),
            (2, "until", 181),
            (4, "parent", "G1"),
            (3, "action", "destroy"),
        ]:
            doc = shipment_chain()
            doc["records"][index][field] = value
            self.assertEqual(trace(doc)["status"], "violation")

    def test_simpler_and_longer_paths(self):
        doc = shipment_chain()
        del doc["records"][1:3]
        doc["records"][1].update(parent="G1", actor="planner")
        self.assertEqual(trace(doc)["status"], "clear")
        doc = shipment_chain()
        doc["records"].append(
            dict(doc["records"][2], id="D3", parent="D2", issuer="warehouse", subject="truck")
        )
        doc["records"][3].update(parent="D3", actor="truck")
        self.assertEqual(trace(doc)["status"], "clear")
        doc["records"][-1]["until"] = 171
        self.assertEqual(trace(doc)["status"], "violation")

    def test_disagreement_and_identical_replica(self):
        conflict = chain_cases()["Conflicting effects"]
        for _ in range(2):
            conflict["records"].reverse()
            result = alternatives(conflict)
            self.assertEqual(result["original"]["status"], "unknown")
            self.assertEqual(result["possible_statuses"], ["clear", "violation"])
        conflict["records"][-1]["target"] = "parcel-13"
        self.assertEqual(trace(conflict)["status"], "clear")
        conflict["records"][1]["actions"] = "ship"
        with self.assertRaises(ValueError):
            trace(conflict)


class StrategyTests(unittest.TestCase):
    def test_shipping_policy_all_partial_assignments(self):
        model = shipping()
        sources = model["sources"]
        for values in product(*([None] + s["choices"] for s in sources.values())):
            evidence = {k: v for k, v in zip(sources, values) if v is not None}
            status = evaluate(model["rules"], {**model["known"], **evidence})["status"]
            possible = set()
            for mode, manager, duty, weight in product(
                *([evidence[k]] if k in evidence else s["choices"] for k, s in sources.items())
            ):
                good = "yes" in (manager, duty) if mode == "rush" else weight <= 50
                possible.add("clear" if good else "violation")
            self.assertEqual(status, next(iter(possible)) if len(possible) == 1 else "unknown")

    def test_compiled_plan_replay_and_budget(self):
        model = shipping()
        runs = privacy()
        restricted = runs["no_manager_access"]
        self.assertEqual(restricted["unresolved"], 4)
        self.assertNotIn("manager", restricted["choices"])
        self.assertEqual(
            follow(restricted, {"mode": "rush", "duty": "no"}), ("unknown", ["mode", "duty"])
        )
        self.assertLess(
            runs["exposure_first"]["expected"]["exposure"],
            runs["cost_first"]["expected"]["exposure"],
        )
        for plan in runs.values():
            total_cost = total_exposure = total_reads = unknown = 0
            for values in product(*(s["choices"] for s in model["sources"].values())):
                answers = dict(zip(model["sources"], values))
                status, reads = follow(plan, answers)
                self.assertEqual(len(reads), len(set(reads)))
                facts = {**model["known"], **{k: answers[k] for k in reads}}
                self.assertEqual(evaluate(model["rules"], facts)["status"], status)
                total_reads += len(reads)
                total_cost += sum(model["sources"][k]["cost"] for k in reads)
                total_exposure += sum(model["sources"][k]["exposure"] for k in reads)
                unknown += status == "unknown"
            self.assertEqual(plan["unresolved"], unknown)
            self.assertEqual(
                plan["expected"],
                {
                    "reads": total_reads / 16,
                    "cost": total_cost / 16,
                    "exposure": total_exposure / 16,
                },
            )

    def test_no_permitted_fields_and_out_of_model_response(self):
        plan = compile_plan({**shipping(), "permitted": []})
        self.assertEqual(plan["unresolved"], 16)
        self.assertEqual(plan["expected"]["cost"], 0)
        with self.assertRaises(ValueError):
            follow(compile_plan(shipping()), {"mode": "other"})
        for group in ({"any": []}, {"if": [["x", "eq", "a", "b"]]}, {"other": []}):
            with self.assertRaises(ValueError):
                evaluate(group, {})

    def test_labels_do_not_change_reads(self):
        doc = booking_challenge()
        before = challenge(doc)
        doc["trials"][0]["expected"] = "violation"
        after = challenge(doc)
        self.assertEqual(before["wrong_clear"], 0)
        self.assertEqual(after["wrong_clear"], 1)
        self.assertEqual(before["trials"][0]["reads"], after["trials"][0]["reads"])

    def test_stronger_baseline(self):
        result = strategy_comparison()
        self.assertEqual(result["compiled"], result["handwritten"])
        self.assertEqual(result["compiled"], result["declaration_order_skipping_irrelevant"])
        self.assertEqual(result["compiled"]["wrong"] + result["compiled"]["unknown"], 0)
        self.assertEqual(result["orders_tested"], 24)
        self.assertEqual(result["best_fixed_by_cost"]["cost"], 68)

    def test_frozen_blind_transfer(self):
        from lab.studies.phase4 import blind_case, transfer_check

        document = blind_case()
        answers = [tuple(sorted(t["answers"].items())) for t in document["trials"]]
        self.assertEqual(len(set(answers)), 16)
        self.assertEqual(len(answers), 16)
        summary = transfer_check()
        self.assertEqual(sum(t["status"] == "clear" for t in summary["blind"]["trials"]), 7)
        self.assertEqual(summary["calls_per_field"]["temperament_grade"], 2)
        self.assertEqual(summary["compiled_cost"], 84)
        self.assertEqual(summary["best_hindsight_priority_with_skips"]["cost"], 84)
        for metric in ("unknown", "wrong_clear", "wrong_violation"):
            self.assertEqual(summary["blind"][metric], 0)
        for objective in ("cost", "exposure"):
            plan = compile_plan(document["model"], objective)
            for t in document["trials"]:
                self.assertEqual(follow(plan, t["answers"])[0], t["expected"])

    def test_source_fixtures(self):
        root = Path(__file__).resolve().parents[1] / "fixtures"
        for name, model in [
            ("shipping", shipping),
            ("challenge", booking_challenge),
            ("chain", shipment_chain),
        ]:
            self.assertEqual(json.loads((root / f"{name}.json").read_text()), model())
