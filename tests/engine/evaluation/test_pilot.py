"""The refund pilot kit: size maths, fair assignment, both methods and every verdict."""

from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from lab.pilot import census, demo, design, engine, review_plan, score
from lab.pilot.intake import WITHHELD, dump, load

NOW = 1_760_000_000


class Sizes(TestCase):
    def test_limits_match_the_published_figures(self):
        self.assertAlmostEqual(design.ceiling(0, 30), 0.095, 3)
        self.assertAlmostEqual(design.ceiling(0, 8), 0.312, 3)
        self.assertLess(design.ceiling(0, 59), 0.05)
        self.assertGreater(design.ceiling(0, 58), 0.05)
        self.assertEqual([design.allowed(n) for n in (30, 59, 93, 124)], [-1, 0, 1, 2])
        self.assertEqual(design.allowed(58), -1)
        for size in list(design.SIZES.values())[1:]:
            self.assertEqual(design.allowed(size.confirmed), size.allowed)
        self.assertAlmostEqual(design.t_limit(19), 1.7291, 3)
        self.assertEqual(design.sign_test(5, 0), 1 / 32)
        self.assertEqual(design.sign_test(0, 0), 1)

    def test_no_real_saving_rarely_passes(self):
        row = design.timing(60, 0, runs=600)
        self.assertLess(row["passed"], 0.03)
        self.assertGreater(design.timing(60, 0.4, runs=600)["passed"], 0.78)


class Census(TestCase):
    def test_own_word_and_missing_records_do_not_count(self):
        full = dict.fromkeys(census.YES_NO, "yes") | {"review_minutes": "8"}
        rows = [
            {**full, "refund_ref": f"{o}{i}", "outcome": o, "confirmed_by": "finance"}
            for o in ("violation", "clear")
            for i in range(60)
        ]
        self.assertEqual(census.count(rows)["decision"], "go")
        self.assertEqual(census.count(rows)["largest_design_that_fits"], 59)
        own_word = [{**r, "confirmed_by": "support"} for r in rows]
        self.assertEqual(census.count(own_word)["decision"], "stop")
        gaps = [{**r, "history": "no"} if i % 2 else r for i, r in enumerate(rows)]
        self.assertEqual(census.count(gaps)["decision"], "fix_records_first")


class Pilot(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.results = demo.build(cls.root / "demo")

    def test_each_scenario_reaches_its_verdict(self):
        self.assertEqual(
            {name: r["decision"] for name, r in self.results.items()},
            {
                "past-holds": "start_timed_stage",
                "past-bad-records": "stop",
                "fresh-vitryc-faster": "discuss_paid_use",
                "fresh-vitryc-careless": "not_enough_evidence",
                "fresh-sql-wins": "use_sql",
                "fresh-tie": "use_sql",
            },
        )
        self.assertFalse(any(r["counts_as_customer_evidence"] for r in self.results.values()))
        labels = self.results["past-holds"]["labels"]
        self.assertEqual((labels["changed_by_recheck"], labels["settled"]["unsettled"]), (3, 1))

    def test_unfinished_evidence_never_becomes_a_verdict_against_vitryc(self):
        folder = self.root / "demo"
        draft = score.score(load(folder / "past-bad-records/before-recheck"))
        self.assertEqual(draft["decision"], "not_enough_evidence")
        timed = load(folder / "fresh-sql-wins/export")
        half = timed._replace(reviews=[r for r in timed.reviews if r["sequence"] <= 48])
        self.assertEqual(score.score(half)["decision"], "stopped_early")
        few = timed._replace(reviews=[r for r in timed.reviews if r["sequence"] <= 12])
        self.assertEqual(score.score(few)["decision"], "not_enough_evidence")

    def test_a_case_nobody_labeled_counts_against_a_firm_answer(self):
        export = load(self.root / "demo/past-holds/export")
        found = score.findings(export)
        clear = [c["case_id"] for c in export.cases if c["stratum"] == "never-checked"]
        clear = [c for c in clear if found["vitryc"][c] == "clear"][:5]
        labels = {c: r for c, r in export.labels.items() if c not in clear}
        result = score.score(export._replace(labels=labels), found)
        self.assertEqual(result["decision"], "not_enough_evidence")
        self.assertIn("unsettled", result["because"])

    def test_unchecked_refunds_never_support_the_error_limit(self):
        export = load(self.root / "demo/past-holds/export")
        result = score.score(export)
        self.assertEqual(result["confirmed"]["vitryc"]["missed_violations"]["cases"], 93)
        known = [c for c in export.cases if c["stratum"] != "never-checked"]
        result = score.score(export._replace(cases=known), score.findings(export))
        self.assertEqual(result["decision"], "not_enough_evidence")

    def test_both_methods_match_the_hand_written_truth_except_where_records_are_wrong(self):
        book = demo.Book(7)
        for kind in (*demo.CLEAR, *demo.VIOLATION, *demo.UNKNOWN):
            for _ in range(4):
                book.add(kind, "all")
        book.save(self.root / "kinds", "past", strata={"all": 1000})
        for method, found in score.findings(load(self.root / "kinds")).items():
            self.assertEqual(found, book.truth, method)

    def test_both_methods_agree_on_random_messy_orders(self):
        rng = Random(11)
        refunds, coverage, cases = [], [], []
        for n in range(400):
            order, target = f"o{n}", rng.randrange(3)
            for r in range(rng.randint(1, 4)):
                issued = NOW + rng.choice((0, 0, 60, 120, 180))
                for _ in range(rng.choice((1, 1, 2))):
                    row = dict(
                        order_id=order,
                        refund_id=f"r{n}-{r}",
                        amount_cents=rng.choice((None, 2000, 5000, 7500, 7600)),
                        currency=rng.choice(("USD", "USD", "USD", "EUR", None)),
                        issued_at=issued,
                        outcome=rng.choice(("success", "success", "success", "failure", None)),
                        approval=rng.choice(("yes", "no", "no", None)),
                        seen_at=issued + rng.choice((0, 60, 300, 900)),
                    )
                    refunds += [row] * rng.choice((1, 1, 1, 2))  # Exact repeats are allowed.
            if rng.random() < 0.8:
                through = NOW + rng.choice((60, 200))
                coverage.append(dict(order_id=order, complete_through=through, seen_at=NOW + 250))
            case = dict(case_id=f"c{n}", order_id=order, refund_id=f"r{n}-{target}")
            cases.append(case | dict(known_at=NOW + rng.choice((300, 600, 1200)), stratum="all"))
        manifest = load(self.root / "demo/past-holds/export").manifest
        manifest = manifest | {"registered_cases": 400, "strata": {"all": 400}}
        dump(self.root / "messy", manifest, refunds=refunds, coverage=coverage, cases=cases)
        found = score.findings(load(self.root / "messy"))
        self.assertEqual(found["vitryc"], found["sql"])
        self.assertEqual(set(found["sql"].values()), {"clear", "violation", "unknown"})

    def test_a_file_never_contains_what_was_learned_after_the_cutoff(self):
        book = demo.Book(3)
        case = book.add("approval-reversed", "all")
        book.cases[0]["known_at"] = book.refunds[1]["seen_at"]  # Before the correction to "no".
        book.save(self.root / "early", "past", strata={"all": 9})
        packet = engine.packets(load(self.root / "early"))[case]
        known = packet.request["known"]
        self.assertEqual(packet.finding, "clear")
        self.assertTrue(all(e["seen"] <= known for e in packet.request["trace"]["events"]))

    def test_assignment_is_balanced_and_the_sheet_cannot_be_rearranged(self):
        cases = [dict(case_id=f"c{i}", stratum="x" if i < 60 else WITHHELD) for i in range(90)]
        tasks = review_plan.plan(cases, ["a", "b", "c"], 5)
        self.assertEqual(len(tasks), 270)
        for person in "abc":
            mine = [t["arm"] for t in tasks if t["reviewer"] == person]
            self.assertEqual({mine.count(arm) for arm in set(mine)}, {30})
        done = [t | dict(active_seconds=60, label="clear", supported="yes") for t in tasks]
        self.assertEqual(len(review_plan.collect(review_plan.sheet(done), tasks)), 270)
        swapped = [t | dict(arm="sql") for t in done]
        with self.assertRaisesRegex(ValueError, "registered plan"):
            review_plan.collect(review_plan.sheet(swapped), tasks)
        gap = [t | dict(active_seconds="", label="", supported="") if t["block"] == 2 else t
               for t in done]  # fmt: skip
        with self.assertRaisesRegex(ValueError, "in order"):
            review_plan.collect(review_plan.sheet(gap), tasks)
        half = [t if t["block"] <= 15 else t | dict(active_seconds="", label="", supported="")
                for t in done]  # fmt: skip
        self.assertEqual(len(review_plan.collect(review_plan.sheet(half), tasks)), 135)

    def test_real_records_need_permission_and_stay_out_of_git(self):
        export = load(self.root / "demo/past-holds/export")
        manifest = export.manifest | {"evidence": "authorized_export"}
        tables = dict(refunds=export.refunds, coverage=export.coverage, cases=export.cases)
        dump(self.root / "no-permission", manifest, **tables)
        with self.assertRaisesRegex(ValueError, "authorization"):
            load(self.root / "no-permission")
        (self.root / "repo/.git").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "outside Git"):
            engine.save(export, self.root / "repo/studio")
