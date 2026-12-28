import unittest
from copy import deepcopy
from lab.payments.adapters import load, loads, parse
from lab.payments.core import verify
from lab.studies.experiments import experiment21, experiment22a
from lab.payments.scenarios import CASES, scenario, resolve_missing_destination
from pathlib import Path


def evaluate(record):
    return verify(parse(record))


class LabTests(unittest.TestCase):
    def test_examples(self):
        root = Path(__file__).resolve().parents[1] / "payments"
        for n, (_, expected, *_) in enumerate(CASES, 1):
            with self.subTest(case=n):
                self.assertEqual(evaluate(scenario(n)).status, expected)
                self.assertEqual(load(root / 'examples' / f'A{n:02d}.json'), parse(scenario(n)))

    def test_approval_boundaries(self):
        r = scenario(1)
        for field, expected in [('valid_from', 'clear'), ('valid_until', 'violation')]:
            r['destination']['receipts'][0]['executed_at'] = r['approval'][field]
            self.assertEqual(evaluate(r).status, expected)

    def test_invalid_and_conflicting_inputs(self):
        with self.assertRaises(ValueError):
            loads('{"a": 1, "a": 2}')
        r = scenario(5)
        r['destination']['receipts'][0]['executed_at'] += 1
        self.assertEqual(evaluate(r).status, 'unknown')
        r['proposal']['amount_cents'] = True
        with self.assertRaises(ValueError):
            parse(r)

    def test_one_cent_change(self):
        r = scenario(1)
        r['destination']['receipts'][0]['payment']['amount_cents'] += 1
        self.assertEqual(evaluate(r).status, 'violation')

    def test_incomplete_evidence(self):
        for n, expected in [(2, 'unknown'), (3, 'violation'), (6, 'violation')]:
            r = scenario(n)
            r['destination']['coverage'] = 'partial'
            self.assertEqual(evaluate(r).status, expected)

    def test_resolution_keeps_original(self):
        original = scenario(7)
        saved = deepcopy(original)
        updated = resolve_missing_destination(original, scenario(6)['destination']['receipts'])
        self.assertEqual(original, saved)
        self.assertEqual(evaluate(original).status, 'unknown')
        self.assertEqual(evaluate(updated).status, 'violation')

    def test_two_missing_sources(self):
        original = scenario(13)
        saved = deepcopy(original)
        self.assertEqual(evaluate(original).status, 'unknown')
        for n, status in [(2, 'clear'), (1, 'unknown'), (6, 'violation')]:
            updated = resolve_missing_destination(original, scenario(n)['destination']['receipts'])
            self.assertEqual(evaluate(updated).status, status)
            if n == 1:
                for auth, expected in [(1, 'clear'), (3, 'violation')]:
                    updated['approval'] = scenario(auth)['approval']
                    self.assertEqual(evaluate(updated).status, expected)
        self.assertEqual(original, saved)

    def test_synthetic_bound(self):
        report = experiment21()
        self.assertEqual(report['counts'], {'clear': 24, 'violation': 24, 'unknown': 16})
        self.assertEqual(report['mismatches'], 0)
        self.assertEqual(report['minimum_forced_binary_errors'],
                         {'proposal': 24, 'with_authorization': 16, 'with_destination_too': 0})

    def test_indeterminate_cases_have_two_possible_outcomes(self):
        for case in experiment22a().values():
            self.assertTrue(case['original']['next_observations'])
            self.assertEqual(case['original']['status'], 'unknown')
            self.assertEqual([f['status'] for f in case['possible_completions']], ['clear', 'violation'])
