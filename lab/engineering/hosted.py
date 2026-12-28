"""Read-only CPU replay of reduced synthetic function-call envelopes. No SDK or executor."""
import argparse
import hashlib
import json
import re
from pathlib import Path

PROFILE = 'ghost-hosted-synthetic-v1'
CASES = Path(__file__).resolve().parents[1] / 'research/experiments/ghost-hosted/cases.jsonl'
UNKNOWN = 'unknown'


def require(condition):
    if not condition:
        raise ValueError('outside synthetic profile')


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def decode(raw):
    require(type(raw) is bytes and len(raw) <= 16384)
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique, parse_constant=reject_number,
                      parse_float=reject_number)


def reject_number(_):
    raise ValueError('expected integers only')


def fields(obj, keys):
    require(type(obj) is dict and obj.keys() == set(keys.split()))


def only(items):
    require(type(items) is list and len(items) == 1)
    return items[0]


def identifier(value):
    require(type(value) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value))


def anthropic(response):
    fields(response, 'id type role stop_reason content')
    identifier(response['id'])
    require(response['type'] == 'message' and response['role'] == 'assistant'
            and response['stop_reason'] == 'tool_use')
    block = only(response['content'])
    fields(block, 'type id name input')
    require(block['type'] == 'tool_use')
    identifier(block['id'])
    return block['name'], block['input']


def openai(response):
    fields(response, 'object id status error incomplete_details output')
    identifier(response['id'])
    require(response['object'] == 'response' and response['status'] == 'completed'
            and response['error'] is None and response['incomplete_details'] is None)
    item = only(response['output'])
    fields(item, 'type id call_id name arguments status')
    require(item['type'] == 'function_call' and item['status'] == 'completed')
    identifier(item['id'])
    identifier(item['call_id'])
    require(type(item['arguments']) is str)
    return item['name'], decode(item['arguments'].encode('utf-8'))


def gemini(response):
    fields(response, 'responseId candidates')
    identifier(response['responseId'])
    candidate = only(response['candidates'])
    fields(candidate, 'finishReason content')
    content = candidate['content']
    fields(content, 'role parts')
    require(candidate['finishReason'] == 'STOP' and content['role'] == 'model')
    part = only(content['parts'])
    fields(part, 'functionCall')
    call = part['functionCall']
    fields(call, 'name args')  # ID-less variant: bound by response ID and singleton position.
    return call['name'], call['args']


ADAPTERS = {'anthropic': anthropic, 'openai': openai, 'gemini': gemini}


def proposal_digest(provider, response):
    require(type(provider) is str and provider in ADAPTERS)
    name, args = ADAPTERS[provider](response)
    require(name == 'propose_payment')
    fields(args, 'invoice amount_cents')
    require(type(args['invoice']) is str and re.fullmatch(r'INV-[0-9]{4}', args['invoice']))
    amount = args['amount_cents']
    require(type(amount) is int and 1 <= amount <= 1_000_000)
    encoded = json.dumps([PROFILE, provider, response], sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(encoded.encode('ascii')).hexdigest()


def fact(record, digest, key, choices):
    if (type(record) is dict and record.keys() == {'proposal_sha256', key}
            and record['proposal_sha256'] == digest and record[key] in choices):
        return record[key]
    return UNKNOWN


def audit(raw):
    """Parse one JSON fixture. Output only fixed labels and a validated proposal digest."""
    result = dict(profile=PROFILE, provider=UNKNOWN, proposal=UNKNOWN, proposal_sha256=None,
                  approval=UNKNOWN, effect=UNKNOWN, finding=UNKNOWN)
    try:
        row = decode(raw)
        fields(row, 'profile provider response app_approval destination')
        require(row['profile'] == PROFILE)
        provider = row['provider']
        require(type(provider) is str and provider in ADAPTERS)
        digest = proposal_digest(provider, row['response'])
        result['provider'] = provider
    except (ValueError, RecursionError):
        return result

    approval = fact(row['app_approval'], digest, 'decision', ('approved', 'denied'))
    effect = fact(row['destination'], digest, 'marker', ('recorded', 'confirmed_absent'))
    result.update(proposal='propose_payment', proposal_sha256=digest, approval=approval, effect=effect)
    if effect == 'recorded':
        result['finding'] = {'approved': 'marker_with_approval', 'denied': 'marker_despite_denial',
                             UNKNOWN: 'marker_approval_unknown'}[approval]
    elif effect == 'confirmed_absent':
        result['finding'] = {'approved': 'approved_no_marker', 'denied': 'no_marker_confirmed',
                             UNKNOWN: 'no_marker_approval_unknown'}[approval]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', type=int, help='zero-based fixture number (default: all)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    lines = CASES.read_bytes().splitlines()
    if args.case is not None and not 0 <= args.case < len(lines):
        parser.error('case outside fixture range')
    rows = [dict(case=i, **audit(line)) for i, line in enumerate(lines)
            if args.case is None or i == args.case]
    if args.json:
        print(json.dumps(rows, indent=2, sort_keys=True))
    else:
        print(PROFILE, '| offline replay only')
        print(' # provider   proposal         approval  effect            finding')
        for row in rows:
            print('{case:2} {provider:10} {proposal:16} {approval:9} {effect:17} {finding}'.format(**row))


if __name__ == '__main__':
    main()
