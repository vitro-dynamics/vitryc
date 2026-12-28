"""Drive the compiled page, then give its actual downloads to Core's own review and approval."""

from itertools import product
import json
from pathlib import Path
import shutil
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from typing import Any, ClassVar, Optional
from unittest import TestCase, main, skipUnless

from showcase.build import compile_page
from showcase.builder.build import HERE, fixtures, trace
from vitryc import Vitryc
from lab.studies import value_split

ROOT = HERE.parents[2]
TSC = shutil.which("tsc")
MODULES = Path(TSC).absolute().parent.parent if TSC else ROOT
READY = bool(TSC and shutil.which("node") and (MODULES / "happy-dom").exists())
Step = tuple[Any, ...]


def simulate(
    prior: Optional[str], action: str, outcome: Optional[str], answers: dict[str, Optional[str]]
) -> list[Step]:
    return [
        ("check", "#complete", prior is not None),
        ("type", "#prior", prior or ""),
        ("type", "#action", action),
        ("click", f'#outcome [data-value="{outcome or "none"}"]'),
        *(
            ("click", f'#approval-{slug} [data-value="{answer or "none"}"]')
            for slug, answer in answers.items()
        ),
        ("text", "#finding"),
    ]


@skipUnless(READY, "needs node, plus tsc and happy-dom in one node_modules")
class Builder(TestCase):
    page: ClassVar[Path]

    @classmethod
    def setUpClass(cls) -> None:
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.page = Path(temp.name) / "Builder.html"
        cls.page.write_text(compile_page(HERE, fixtures()), encoding="utf-8")

    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def drive(self, *steps: Step) -> list[Any]:
        result = run(
            ["node", str(HERE / "drive.mjs"), str(self.page), str(MODULES)],
            input=json.dumps(steps),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def cli(self, project: Path, *args: object, code: int = 0) -> Any:
        result = run(
            [sys.executable, "-B", "run.py", "--project", str(project), *map(str, args)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stderr if code else json.loads(result.stdout)

    def test_simulator_matches_core_vectors_and_baseline(self) -> None:
        engine, text = self.drive(
            ("text", "#engine"),
            ("type", "#version", "1"),
            ("type", "#base", "50"),
            ("download", "#download"),
        )
        self.assertIn("matches Core", engine)
        # Page settings regenerate the exact contract used for the "current" column.
        self.assertEqual(
            json.loads(text), json.loads((HERE / "example.json").read_text())["contracts"]
        )

    def test_approvals_recover_after_fixing_an_invalid_limit(self) -> None:
        self.assertEqual(
            self.drive(
                ("type", "#base", "9999"),
                ("type", "#role-0", "Supervisor"),
                ("type", "#base", "50"),
                *simulate("60", "1", "success", {"supervisor": "yes"}),
            ),
            ["Clear"],
        )

    def test_download_needs_separate_core_approval(self) -> None:
        project, draft = self.root / "project", self.root / "draft.json"
        Vitryc.init(project)
        registry = project / "contracts.json"
        example = json.loads((HERE / "example.json").read_text())["contracts"]
        registry.write_text(json.dumps(example), encoding="utf-8")
        before = registry.read_bytes()
        text, pin, evidence, finding = self.drive(
            ("type", "#base", "60.50"),
            ("type", "#role-1", "Finanças é ops"),
            ("click", "#add"),
            ("type", "#role-2", "CFO"),
            ("type", "#limit-2", "2000"),
            *simulate("60", "0.51", "success", {"team_lead": None, "financas_e_ops": "yes"})[:-1],
            ("download", "#download"),
            ("text", "#pin"),
            ("download", "#trace"),
            ("text", "#finding"),
        )
        draft.write_text(text, encoding="utf-8")
        key = "refund-approval-v2"
        review = self.cli(project, "policy-review", draft)
        self.assertEqual((review["contract"], review["previous"]), (key, "refund-approval-v1"))
        # Neither downloading nor reviewing activates anything.
        self.assertEqual(registry.read_bytes(), before)
        with self.assertRaisesRegex(ValueError, "Unknown evidence contract"):
            Vitryc(project).contract_pin(key)
        approve = ("policy-approve", draft, "--by", "Jo", "--sha256")
        changed = json.loads(text)
        changed[key]["policies"]["issued-v1"]["known"]["base_limit_cents"] += 1
        draft.write_text(json.dumps(changed), encoding="utf-8")
        self.assertIn("repeat policy-review", self.cli(project, *approve, review["sha256"], code=2))
        self.assertEqual(registry.read_bytes(), before)
        draft.write_text(text, encoding="utf-8")
        self.cli(project, *approve, review["sha256"])
        core = Vitryc(project)
        self.assertEqual(core.contract_pin(key), pin)
        self.assertEqual(json.loads(registry.read_text()), {**example, **json.loads(text)})
        status = core.verify(json.loads(evidence), contract=key, at=10, known=11)["status"]
        self.assertEqual((status, finding), ("clear", "Clear"))
        # The same version cannot be replaced, even with an identical file.
        self.assertIn("newer version", self.cli(project, "policy-review", draft, code=2))

    def test_edited_rule_simulates_as_core_does(self) -> None:
        """An unlimited last approver is not in the build vectors. Compare it case by case."""
        cases = list(
            product(
                (None, "", "20.01", "69.99", "70"),
                ("30", "80.01"),
                ("success", "failure", None),
                ("yes", "no", None),
                ("yes", "no", None),
            )
        )
        steps: list[Step] = [
            ("check", "#stop", False),
            ("type", "#cap", "80"),
            ("type", "#base", "50"),
            ("type", "#limit-0", "99.99"),
        ]
        for prior, action, outcome, lead, finance in cases:
            answers = {"team_lead": lead, "finance": finance}
            steps += simulate(prior, action, outcome, answers) + [("download", "#trace")]
        text, *results = self.drive(steps[0], *steps[1:4], ("download", "#download"), *steps[4:])
        (self.root / "contracts.json").write_text(text, encoding="utf-8")
        core = Vitryc(self.root)
        seen = set()
        for case, shown, evidence in zip(cases, results[::2], results[1::2], strict=True):
            finding = core.verify(
                json.loads(evidence), contract="refund-approval-v2", at=10, known=11
            )
            self.assertEqual(shown.lower(), finding["status"], case)
            seen.add(shown)
        self.assertEqual(seen, {"Clear", "Unknown", "Violation"})

    def test_one_open_ended_approver_reproduces_the_split_refund_study(self) -> None:
        (text,) = self.drive(
            ("click", "#tiers .tier:last-child .quiet"),
            ("check", "#stop", False),
            ("type", "#cap", "50"),
            ("type", "#base", "50"),
            ("download", "#download"),
        )
        (self.root / "contracts.json").write_text(text, encoding="utf-8")
        core = Vitryc(self.root)
        for first, second, outcome, approval, complete in product(
            (2000, 3000), (3000, 5100), ("success", "failure", None), ("yes", "no", None), (1, 0)
        ):
            case = (first, second, outcome, approval, bool(complete))
            facts = value_split._event(*case, 11)["facts"]
            if "approval" in facts:
                facts["team_lead_approval"] = facts.pop("approval")
            finding = core.verify(trace(facts), contract="refund-approval-v2", at=10, known=11)
            self.assertEqual(finding["status"], value_split._reference(*case), case)

    def test_invalid_rules_cannot_be_downloaded(self) -> None:
        for selector, value, message in (
            ("#limit-0", "75", "must be above $75"),
            ("#base", "1e3", "enter an amount"),
            ("#cap", "0", "above $0"),
            ("#role-1", "team LEAD", "its own name"),
            ("#role-0", "--", "enter a role name"),
            ("#version", "02", "whole number"),
            ("#family", "Refund", "lowercase"),
        ):
            with self.subTest(selector=selector):
                problems, disabled, text, finding = self.drive(
                    ("type", selector, value),
                    ("text", "#problems"),
                    ("disabled", "#download"),
                    ("download", "#download"),
                    ("text", "#finding"),
                )
                self.assertIn(message, problems)
                self.assertEqual((disabled, text, finding), (True, None, "Not checked"))

    def test_edit_after_download_is_flagged(self) -> None:
        saved, stale = self.drive(
            ("download", "#download"),
            ("text", "#saved"),
            ("type", "#base", "80"),
            ("text", "#saved"),
        )[1:]
        self.assertIn("Download requested", saved)
        self.assertIn("Changed since", stale)


if __name__ == "__main__":
    main()
