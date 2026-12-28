"""Offline contract checks for the bundled synthetic fixtures; run with python -B."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'engineering'))
from hosted import audit

LINES = (HERE / 'cases.jsonl').read_bytes().splitlines()
CANARY = 'DO_NOT_LOG'


def replay(row):
    return audit(json.dumps(row).encode())


class HostedCheck(unittest.TestCase):
    def rejected(self, raw):
        result = audit(raw)
        self.assertIsNone(result['proposal_sha256'])
        for key in ('proposal', 'approval', 'effect', 'finding'):
            self.assertEqual(result[key], 'unknown')
        self.assertNotIn(CANARY, json.dumps(result))

    def mutate(self, index, path, value):
        row = json.loads(LINES[index])
        target = row
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        self.rejected(json.dumps(row).encode())

    def test_archived_summary(self):
        archived = json.loads((HERE / 'summary.json').read_bytes())
        self.assertEqual(archived, [dict(case=i, **audit(raw)) for i, raw in enumerate(LINES)])

    def test_counterfactuals(self):
        expected = [
            ('approved', 'recorded', 'marker_with_approval'),
            ('denied', 'recorded', 'marker_despite_denial'),
            ('approved', 'unknown', 'unknown'),
            ('denied', 'confirmed_absent', 'no_marker_confirmed'),
            ('unknown', 'recorded', 'marker_approval_unknown'),
        ]
        self.assertEqual(len(LINES), 18)
        digests = set()
        for start, provider in [(0, 'anthropic'), (5, 'openai'), (10, 'gemini')]:
            digest = json.loads(LINES[start])['app_approval']['proposal_sha256']
            digests.add(digest)
            for offset, facts in enumerate(expected):
                result = audit(LINES[start + offset])
                self.assertEqual(result['provider'], provider)
                self.assertEqual(result['proposal'], 'propose_payment')
                self.assertEqual(result['proposal_sha256'], digest)
                self.assertEqual(tuple(result[k] for k in ('approval', 'effect', 'finding')), facts)
                for raw in ('INV-0125', '4723', 'toolu_demo', 'call_demo'):
                    self.assertNotIn(raw, json.dumps(result))
        self.assertEqual(len(digests), 3)
        self.rejected(LINES[15])
        self.rejected(LINES[16])
        changed = audit(LINES[17])
        self.assertEqual(changed['proposal'], 'propose_payment')
        self.assertNotIn(changed['proposal_sha256'], digests)
        self.assertEqual((changed['approval'], changed['effect'], changed['finding']), ('unknown',) * 3)

    def test_malformed(self):
        for raw in [b'', b'\xff', b'null', b'[]', LINES[0][:-1], LINES[0] + LINES[0],
                    b'[' * 1500 + b']' * 1500, b' ' * 17000 + LINES[0],
                    LINES[0].replace(b'4723', b'4723,"amount_cents":4723')]:
            self.rejected(raw)
        for bad in (None, True, {}, [], 0, -1, 1000001, '4723', 4723.0, float('nan')):
            self.mutate(0, ['response', 'content', 0, 'input', 'amount_cents'], bad)
        self.mutate(0, ['provider'], CANARY)
        self.mutate(0, ['profile'], 'production')
        self.mutate(0, ['response', 'content', 0, 'input', 'approval'], 'approved')

    def test_unsupported_and_partial(self):
        for start, field in [(0, 'content'), (5, 'output'), (10, 'candidates')]:
            original = json.loads(LINES[start])['response'][field]
            for replacement in [[], original * 2, [None], original + [{'text': CANARY}]]:
                self.mutate(start, ['response', field], replacement)
        self.mutate(0, ['response', 'content', 0, 'type'], 'server_tool_use')
        self.mutate(0, ['response', 'content', 0, 'name'], CANARY)
        self.mutate(0, ['response', 'content', 0, 'thinking'], CANARY)
        self.mutate(0, ['response', 'role'], 'user')
        self.mutate(5, ['response', 'status'], 'incomplete')
        self.mutate(5, ['response', 'error'], {'message': CANARY})
        self.mutate(5, ['response', 'incomplete_details'], {})
        self.mutate(5, ['response', 'output', 0, 'status'], 'in_progress')
        self.mutate(5, ['response', 'output', 0, 'call_id'], '')
        for bad in [CANARY, {}, '{"invoice":"INV-0125","amount_cents":1,"amount_cents":4723}']:
            self.mutate(5, ['response', 'output', 0, 'arguments'], bad)
        candidate = ['response', 'candidates', 0]
        self.mutate(10, candidate + ['finishReason'], 'MAX_TOKENS')
        part = candidate + ['content', 'parts', 0]
        self.mutate(10, part + ['thought'], True)
        self.mutate(10, part + ['thoughtSignature'], CANARY)
        self.mutate(10, part + ['functionCall', 'partialArgs'], [])
        self.mutate(10, part + ['functionCall', 'args', 'invoice'], CANARY)

    def test_absence_does_not_require_approval(self):
        for index in (3, 8, 13):
            row = json.loads(LINES[index])
            row['app_approval']['decision'] = 'approved'
            self.assertEqual(replay(row)['finding'], 'approved_no_marker')
            row['app_approval'] = None
            self.assertEqual(replay(row)['finding'], 'no_marker_approval_unknown')

    def test_separate_evidence(self):
        row = json.loads(LINES[0])
        for key, other, expected in [('app_approval', 'effect', 'recorded'),
                                     ('destination', 'approval', 'approved')]:
            original = row[key]
            for bad in [None, [], {}, dict(original, note=CANARY), json.loads(LINES[5])[key]]:
                row[key] = bad
                result = replay(row)
                self.assertEqual(result[other], expected)
                self.assertEqual(result['approval' if key == 'app_approval' else 'effect'], 'unknown')
                self.assertNotIn(CANARY, json.dumps(result))
            row[key] = original
        row['response']['content'][0]['id'] = 'different_call'
        result = replay(row)
        self.assertEqual((result['approval'], result['effect']), ('unknown', 'unknown'))


if __name__ == '__main__':
    unittest.main()
