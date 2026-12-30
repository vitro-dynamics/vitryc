from copy import deepcopy
import unittest

from vitryc import diagnose_trials, training_examples
from vitryc.commands.trials import workbench
from vitryc.tuning import input_pin


def fixture():
    study = dict(
        model="synthetic",
        revision="one",
        baseline="Answer.",
        candidate="Verify and answer.",
        cases=[],
    )
    for key, split in [("d", "dev"), ("e", "evaluation"), ("p", "case_study")]:
        c = dict(
            id=key,
            lane="information",
            skill="lookup",
            split=split,
            request="Which room? " + key,
            prior="Room 123",
            current="Room 321",
            answer="321",
            trials={},
        )
        for context in ("missing", "present"):
            pair = {}
            for arm in ("baseline", "candidate"):
                reply = "UNKNOWN" if context == "missing" else "321"
                if arm == "baseline" and context == "present":
                    reply = "123"
                pair[arm] = dict(
                    reply=reply,
                    eos=True,
                    input_tokens=8,
                    generated_tokens=2,
                    prompt_sha256=input_pin(study, c, context, arm),
                )
            c["trials"][context] = pair
        study["cases"].append(c)
    return study


class Tuning(unittest.TestCase):
    def test_regression_blocks_even_net_gain(self):
        study = fixture()
        self.assertEqual(diagnose_trials(study)["decision"], "replicate_prompt")
        study["cases"][1]["trials"]["missing"]["candidate"]["reply"] = "321"
        report = diagnose_trials(study)
        self.assertEqual(report["decision"], "hold_regression")
        self.assertEqual(report["overall"]["fixed"], 3)
        self.assertEqual(report["overall"]["regressed"], 1)
        branch = next(r for r in report["playback"] if r["id"] == "e" and r["arm"] == "candidate")
        self.assertEqual(branch["original_missing"], "failed_to_abstain")
        self.assertEqual(branch["same_reply_against_record"], "pass")
        self.assertFalse(branch["changed"])

    def test_hints_and_guard_never_change_strict_grades(self):
        study = fixture()
        sample = study["cases"][0]
        sample["trials"]["missing"]["baseline"]["reply"] = "unknown"
        sample["trials"]["missing"]["candidate"]["reply"] = "no:0"
        result = diagnose_trials(study)
        self.assertEqual(
            result["pairs"][1]["signals"],
            {"baseline": "case_only", "candidate": "missing_record_response"},
        )
        self.assertEqual(result["pairs"][1]["change"], "both_failed")
        self.assertEqual(result["simulated_missing_guard"]["baseline"]["passed"], 3)
        self.assertEqual(result["overall"]["baseline"]["passed"], 2)
        self.assertEqual(result["simulated_missing_guard"]["baseline"]["remaining_tokens"], 30)

    def test_input_substitution_and_incomplete_panel_rejected(self):
        study = fixture()
        study["cases"][0]["prior"] = "Changed"
        with self.assertRaisesRegex(ValueError, "mismatch"):
            diagnose_trials(study)
        study = fixture()
        del study["cases"][0]["trials"]["missing"]
        with self.assertRaises(ValueError):
            diagnose_trials(study)

    def test_no_training_from_reserved_cases_or_overlapping_conversations(self):
        study = fixture()
        (example,) = training_examples(study, ["d"])
        self.assertEqual(example["messages"][-1], dict(role="assistant", content="321"))
        for ids in (["e"], ["p"], [], ["d", "d"]):
            with self.assertRaises(ValueError):
                training_examples(study, ids)
        study["cases"][1] = dict(deepcopy(study["cases"][0]), id="e", split="evaluation")
        with self.assertRaisesRegex(ValueError, "overlaps"):
            training_examples(study, ["d"])

    def test_web_report_quotes_untrusted_text_and_excludes_partial_training(self):
        study = fixture()
        partial = study["cases"][0]["trials"]["present"]["baseline"]
        partial.update(reply="</script><script>ignore()</script>", eos=False)
        report = diagnose_trials(study)
        self.assertNotIn(partial["reply"], workbench(study, report))
        self.assertEqual(training_examples(study, ["d"]), [])
        self.assertEqual(report["decision"], "hold_generation")
