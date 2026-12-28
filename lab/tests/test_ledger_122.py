import json
import unittest

from tools.model_checks.ledger_122 import TASKS, answer, judge, plan


def subject(domain, facts, template="It is {}."):
    return dict(domain=domain, facts=facts, template=template)


class Ledger122(unittest.TestCase):
    def test_worked_examples_execute(self):
        expected = dict(
            entity="R1",
            conflict="oak",
            retrieval="Z7",
            conversation="white",
            editing="8",
            missing="not recorded",
            extraction="Moss",
            math="18",
            software="accepted",
            time="valid",
            planning="bake",
            tools="moss",
        )
        for domain, (_, facts, question, form) in TASKS.items():
            s = subject(domain, facts, question.replace("____", "{}"))
            self.assertEqual(answer(s, form), expected[domain], domain)

    def test_unusable_ledgers_go_to_review(self):
        s = subject("math", "Tea 5 cents, cake 7 cents.")
        good = dict(charges=[dict(cents=5, applies=True), dict(cents=7, applies=True)], credits=[])
        self.assertEqual(judge(s, json.dumps(good), "12"), "A")
        self.assertEqual(judge(s, json.dumps(good), "7"), "B")
        good["charges"][0]["cents"] = 6
        for text in (json.dumps(good), "", "{", "[]", '{"charges": 3}'):
            self.assertEqual(judge(s, text, "12"), "review")

    def test_malformed_flags_and_enums_go_to_review(self):
        rows = dict(
            entity=("swaps", ("happened", "by_asked_time")),
            conflict=("rules", ("status",)),
            conversation=("instructions_in_order", ("accepted_by_client",)),
            editing=("values_in_order", ("applied_and_kept",)),
            math=("credits", ("applies",)),
            tools=("tools", ("kind",)),
        )
        for domain, (part, keys) in rows.items():
            _, facts, question, form = TASKS[domain]
            s = subject(domain, facts, question.replace("____", "{}"))
            form = form[: form.rindex("}") + 1]
            for key in keys:
                for i in range(len(json.loads(form)[part])):
                    for bad in (None, 0, "null", facts.split()[0]):
                        x = json.loads(form)
                        x[part][i][key] = bad
                        with self.subTest(domain=domain, key=key, row=i, bad=bad):
                            self.assertIsNone(answer(s, json.dumps(x)))

    def test_an_accepted_edit_without_a_topic_goes_to_review(self):
        _, facts, question, form = TASKS["conversation"]
        s = subject("conversation", facts, question.replace("____", "{}"))
        x = json.loads(form)
        for bad in (None, "null"):
            x["instructions_in_order"][-1]["topic"] = bad
            self.assertIsNone(answer(s, json.dumps(x)))

    def test_units_stated_by_the_template_are_not_a_mismatch(self):
        def verdicts(facts, template, value, *claims):
            text = json.dumps(dict(asked_record_fields=dict(field=value), asked_field="field"))
            s = subject("extraction", facts, template)
            return [judge(s, text, c) for c in claims]

        facts = "Field: 384 cents, 413 grams, Birch Ltd."
        for template in ("The field in cents is {}.", "Field, in cents: {}.", "It is {} cents."):
            self.assertEqual(verdicts(facts, template, "384 cents", "384", "395"), ["A", "B"])
            self.assertEqual(verdicts(facts, template, "384 cents", "not recorded"), ["B"])
            self.assertEqual(verdicts(facts, template, "413 grams", "413", "384"), ["review"] * 2)
        self.assertEqual(
            verdicts("Field: 14 seats per row.", "It is {} seats per row.", "14 seats", "14"), ["A"]
        )
        for value in ("Birch", "Birch Ltd", "Birch Ltd."):
            self.assertEqual(
                verdicts(facts, "The company is {} Ltd.", value, "Birch", "Elm"), ["A", "B"]
            )
        self.assertEqual(verdicts(facts, "The field is {}.", "384 cents", "384"), ["review"])

    def test_impossible_windows_go_to_review(self):
        facts = "Opens day 3, ends day 6, lasts 4 days, extended 2 days. Also 0, 1 and -2."
        s = subject("time", facts, "On day 7 it is {} (valid or expired).")
        good = dict(first_day=3, duration_days=4, last_day=6, extension_days=2, asked_day=7)
        for change in ({}, dict(duration_days=None), dict(last_day=None)):
            self.assertEqual(answer(s, json.dumps(good | change)), "valid")
        for change in (
            dict(duration_days=None, last_day=1),
            dict(duration_days=0),
            dict(duration_days=0, last_day=None),
            dict(duration_days=-2, last_day=None),
            dict(duration_days=None, last_day=None),
            dict(duration_days=4, last_day=7),
            dict(extension_days=-2),
            dict(extension_days=None),
            dict(extension_days=False),
            dict(first_day=True),
            dict(asked_day=True),
            dict(asked_day="7"),
        ):
            with self.subTest(change):
                self.assertIsNone(answer(s, json.dumps(good | change)))

    def test_blank_or_null_answers_go_to_review(self):
        s = subject("conversation", "Make the door white. Thanks.")
        for value in ("", " ", "_", None, "null", True):
            row = dict(topic="door", value=value, accepted_by_client=True)
            text = json.dumps(dict(instructions_in_order=[row], asked_topic="door"))
            self.assertEqual(judge(s, text, "white"), "review")

    def test_hyphens_and_underscores_match_spaces(self):
        s = subject(
            "extraction",
            "Ship to: Birch Ltd. Former ship-to: Elm Ltd.",
            "The ship-to company is {} Ltd.",
        )
        for key in ("Ship to", "ship-to", "ship_to"):
            fields = {key: "Birch", "Former ship-to": "Elm"}
            text = json.dumps(dict(asked_record_fields=fields, asked_field="ship-to"))
            self.assertEqual([judge(s, text, v) for v in ("Birch", "Elm")], ["A", "B"])

    def test_ledger_prompts_never_contain_the_proposals(self):
        subs, jobs, _ = plan("final")
        ledgers = {j["id"][: -len("/ledger")]: j["prompt"] for j in jobs if j["arm"] == "ledger"}
        self.assertEqual((len(subs), len(jobs)), (48, 240))
        for s in subs:
            for v in s["values"]:
                self.assertNotIn(s["template"].format(v), ledgers[s["subject"]])


if __name__ == "__main__":
    unittest.main()
