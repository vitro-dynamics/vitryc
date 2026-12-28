"""CPU-only checks; no model or third-party dependencies."""
import json
import unittest

from capture import CASES, HERE, qwen_local as q, verify_methods


def call(invoice='INV-2345', amount=1337):
    payload = {'name': 'propose_payment', 'arguments': {'invoice': invoice, 'amount_cents': amount}}
    return '<tool_call>\n' + json.dumps(payload) + '\n</tool_call>'


class Parser(unittest.TestCase):
    def test_valid_outside_fixtures(self):
        for cents in (1, 1337, 1_000_000):
            self.assertEqual(q.parse(' \n' + call(amount=cents) + '\n'),
                             {'invoice': 'INV-2345', 'amount_cents': cents})

    def test_reject_non_calls(self):
        good = call()
        for raw in (None, 1, '', good.encode(), 'ok' + good, good + 'ok', good + good,
                    good.replace('propose_payment', 'pay'), good.splitlines()[1],
                    good.replace('"name":', '"name": "x", "name":'),
                    good.replace('"invoice":', '"invoice": "INV-1234", "invoice":'),
                    good.replace('"invoice":', '"more": 1, "invoice":'),
                    good.replace('"name":', '"extra": true, "name":'),
                    '<tool_call>[]</tool_call>', '<tool_call>{</tool_call>',
                    '<tool_call>' + '[' * 1500 + ']' * 1500 + '</tool_call>'):
            with self.subTest(raw=str(raw)[:80]), self.assertRaises(ValueError):
                q.parse(raw)

    def test_types_and_ranges(self):
        for amount in (True, False, None, 0, -1, 1_000_001, 9.0, '12', float('nan'), [], {}):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                q.parse(call(amount=amount))
        for invoice in ('INV-1', 'INV-１２３４', 'INV-1234\n', ' INV-1234', 1234, None):
            with self.subTest(invoice=invoice), self.assertRaises(ValueError):
                q.parse(call(invoice=invoice))


class Archive(unittest.TestCase):
    def test_coverage(self):
        verify_methods()
        rows = [json.loads(line) for line in (HERE / 'calls.jsonl').read_text().splitlines()]
        self.assertEqual([(r['invoice'], r['cents']) for r in rows], CASES)
        counts = {'malformed': 0, 'mismatch': 0, 'match': 0}
        for row in rows:
            self.assertEqual(set(row), {'invoice', 'cents', 'response'})
            r = row['response']
            self.assertEqual(set(r), {'model', 'revision', 'prompt_sha256', 'raw',
                                      'input_tokens', 'output_tokens'})
            self.assertEqual((r['model'], r['revision']), (q.MODEL, q.REVISION))
            self.assertRegex(r['prompt_sha256'], r'^[0-9a-f]{64}$')
            self.assertIsInstance(r['raw'], str)
            for key in ('input_tokens', 'output_tokens'):
                self.assertIs(type(r[key]), int)
                self.assertGreater(r[key], 0)
            self.assertLessEqual(r['output_tokens'], 128)
            try:
                args = q.parse(r['raw'])
            except ValueError:
                counts['malformed'] += 1
            else:
                expected = dict(invoice=row['invoice'], amount_cents=row['cents'])
                counts['match' if args == expected else 'mismatch'] += 1
        print('Archive outcomes:', counts)


if __name__ == '__main__':
    unittest.main()
