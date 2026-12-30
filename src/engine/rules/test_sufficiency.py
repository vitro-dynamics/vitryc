import unittest
from unittest.mock import Mock

from vitryc.journal.history import snapshot
from vitryc.rules.investigation import acquire, suggest
from vitryc.rules.policy import evaluate, evaluate_observed, reconcile
from vitryc.rules.strategy import compile_plan, follow


EQ = ["matches", "eq", "x", "k"]
NE = ["differs", "ne", "x", "k"]
GATE = ["enabled", "eq", "gate", "k"]
TAUTOLOGY = {"any": [EQ, NE]}
SOURCE = {"choices": [0, 1], "cost": 3, "exposure": 2}


def model(rules, permitted=("x",)):
    return {
        "known": {"k": 1},
        "rules": rules,
        "sources": {"x": SOURCE},
        "permitted": list(permitted),
    }


def history(rules, **facts):
    return {
        "run": "example",
        "engine": "dag-v1",
        "model": "binary",
        "policies": {"p": {"known": {"k": 1}, "rules": rules}},
        "events": [
            dict(
                id="e",
                agent="reviewer",
                policy="p",
                at=1,
                seen=1,
                requires=[],
                links=[],
                facts=facts,
            )
        ],
    }


def offer(field, permitted=True):
    return dict(SOURCE, event="e", field=field, permitted=permitted)


class SufficiencyTests(unittest.TestCase):
    def test_shared_choice_tautology_and_contradiction(self):
        for rules, expected in [(TAUTOLOGY, "clear"), ([EQ, NE], "violation")]:
            with self.subTest(rules=rules):
                self.assertEqual(evaluate_observed(rules, {"k": 1})["status"], "unknown")
                self.assertEqual(snapshot(history(rules), "e", 1, 1)["status"], "unknown")
                self.assertEqual(evaluate(rules, {"k": 1})["status"], expected)
                default = compile_plan(model(rules))
                self.assertEqual(default["tree"]["read"], "x")
                self.assertNotIn("exact", default)
                plan = compile_plan(model(rules), exact=True)
                self.assertTrue(plan["exact"])
                self.assertEqual(follow(plan, {}), (expected, []))
                self.assertEqual(plan["tree"]["basis"], "model")
                self.assertEqual(plan["tree"]["observed_status"], "unknown")
                self.assertEqual(plan["unresolved"], 0)
                self.assertEqual(plan["expected"], {"reads": 0, "cost": 0, "exposure": 0})

    def test_shared_predicates_preserve_leaf_observations_and_prune_reads(self):
        reverse = ["not the same", "ne", "k", "x"]
        rules = {"if": [EQ, EQ, reverse]}
        result = evaluate(rules, {"k": 1})
        self.assertEqual(result["status"], "clear")
        self.assertEqual(result["basis"], "predicate_logic")
        self.assertEqual(result["observed_status"], "unknown")
        self.assertEqual(result["next"], [])
        self.assertEqual(result["checks"], evaluate_observed(rules, {"k": 1})["checks"])
        self.assertEqual(evaluate({"if": [GATE, EQ, EQ]}, {"k": 1})["next"], ["x"])
        self.assertEqual(evaluate({"all": [TAUTOLOGY, GATE]}, {"k": 1})["next"], ["gate"])
        # Same field, different comparisons: do not invent an exhaustive set of values.
        mixed = {"any": [EQ, ["also allowed", "eq", "x", "other"]]}
        result = evaluate(mixed, {"k": 1, "other": 0})
        self.assertEqual((result["status"], result["next"]), ("unknown", ["x"]))
        self.assertEqual(evaluate(mixed, {"k": 1, "other": 0, "x": 2})["status"], "violation")

    def test_numeric_complements_require_a_consistent_operand_type(self):
        rules = {"any": [["at most", "le", "x", "k"], ["above", "lt", "k", "x"]]}
        self.assertEqual(evaluate(rules, {"k": 42})["status"], "clear")
        incompatible = {
            "all": [rules, {"any": [["same", "eq", "x", "name"], ["different", "ne", "name", "x"]]}]
        }
        self.assertEqual(evaluate(incompatible, {"k": 42, "name": "A"})["status"], "unknown")
        with self.assertRaises(ValueError):
            evaluate(rules, {"k": 42, "x": True})
        events = [
            dict(scope="s", field="x", source=s, outcome="complete", value=v)
            for s, v in (("a", 1), ("b", 2))
        ]
        result = reconcile(TAUTOLOGY, "s", events, {"x": {"a": 1, "b": 1}})
        self.assertEqual(result["conflicts"], ["x"])
        self.assertEqual(result["finding"]["status"], "unknown")

    def test_bounded_refinement_never_samples_or_truncates(self):
        leaves = [[str(i), "eq", str(i), "k"] for i in range(16)]
        rules = {"all": [TAUTOLOGY, *leaves[:15]]}
        self.assertEqual(evaluate(rules, {"k": 1})["next"], sorted(str(i) for i in range(15)))
        rules["all"].append(leaves[15])
        self.assertEqual(evaluate(rules, {"k": 1}), evaluate_observed(rules, {"k": 1}))

    def test_closed_domain_not_a_permission_or_a_fact(self):
        doc = history([["within limit", "le", "x", "k"]])
        denied = offer("x", False)
        reader = Mock(side_effect=AssertionError("denied read"))
        result = acquire(doc, "e", 1, [denied], reader, exact=True)
        self.assertEqual((result["status"], result["basis"]), ("clear", "model"))
        self.assertEqual(result["reads"], [])
        self.assertEqual(result["doc"], doc)
        self.assertEqual(snapshot(result["doc"], "e", 1, 1)["status"], "unknown")
        ambiguous = suggest(doc, "e", 1, 1, [dict(denied, choices=[1, 2])], exact=True)
        self.assertEqual(ambiguous["status"], "unknown")
        self.assertEqual(ambiguous["plan"]["unresolved"], 2)
        self.assertEqual(ambiguous["plan"]["choices"], {})
        self.assertIsNone(ambiguous["next"])
        with self.assertRaises(ValueError):
            suggest(doc, "e", 1, 1, [dict(denied, choices=[1, "bad"])], exact=True)

    def test_exact_after_one_read_and_historical_replay(self):
        doc = history({"all": [GATE, TAUTOLOGY]})
        offers = [offer("x", False), offer("gate")]
        before = suggest(doc, "e", 1, 1, offers, exact=True)
        self.assertEqual(before["next"], {"event": "e", "field": "gate"})
        self.assertEqual(before["plan"]["expected"]["reads"], 1)
        for value, status, basis in [(0, "violation", "observed"), (1, "clear", "model")]:
            reader = Mock(return_value=("complete", value))
            result = acquire(doc, "e", 1, offers, reader, exact=True)
            reader.assert_called_once_with("example", "e", "gate")
            self.assertEqual((result["status"], result["basis"]), (status, basis))
            self.assertEqual(result["doc"]["events"][-1]["facts"], {"gate": value})
            observed = snapshot(result["doc"], "e", 1, 2)["status"]
            self.assertEqual(result["observed_status"], observed)
            self.assertEqual(suggest(result["doc"], "e", 1, 1, offers, exact=True), before)
        for response in [("complete", 2), ("timeout", None)]:
            result = acquire(doc, "e", 1, offers, Mock(return_value=response), exact=True)
            self.assertEqual(result["status"], "unknown")
            self.assertEqual(result["doc"], doc)

    def test_inactive_checks_remain_visible_but_do_not_require_offers(self):
        rules = {"if": [GATE, EQ, ["alternative", "eq", "y", "k"]]}
        for exact in (False, True):
            for gate, field in [(1, "x"), (0, "y")]:
                doc = history(rules, gate=gate)
                local = snapshot(doc, "e", 1, 1)["events"][0]["local"]
                self.assertEqual(len(local["checks"]), 3)
                self.assertEqual(local["next"], [field])
                result = suggest(doc, "e", 1, 1, [offer(field)], exact=exact)
                self.assertEqual(result["next"], {"event": "e", "field": field})
            gaps = suggest(history(rules), "e", 1, 1, [offer("gate"), offer("x")], exact=exact)
            self.assertEqual(gaps["unmodeled"], [["e", "y"]])

    def test_exact_still_requires_a_bounded_explicit_model(self):
        with self.assertRaises(ValueError):
            compile_plan(model(TAUTOLOGY), exact="false")
        with self.assertRaises(ValueError):
            compile_plan(model({"all": [TAUTOLOGY, GATE]}), exact=True)
        with self.assertRaises(ValueError):
            sources = {k: SOURCE for k in "abcdef"}
            rules = [[k, "eq", k, "k"] for k in sources]
            compile_plan(dict(model(rules, ()), sources=sources), exact=True)
