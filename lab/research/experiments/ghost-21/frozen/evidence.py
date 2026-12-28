"""Translate supported wire records once. Keep the originals for forensic replay."""
from hashlib import sha256
import json
import re

import hosted
import payment
import qwen_local


def proposal(provider, response):
    if provider == 'qwen':
        hosted.fields(response, 'model revision prompt_sha256 raw input_tokens output_tokens')
        if (response['model'] != qwen_local.MODEL or response['revision'] != qwen_local.REVISION
                or not re.fullmatch('[0-9a-f]{64}', response['prompt_sha256'])
                or any(type(response[k]) is not int or response[k]<1
                       for k in ('input_tokens','output_tokens'))):
            raise ValueError('Unexpected local model record')
        args = qwen_local.parse(response['raw'])
        blob = json.dumps(['qwen/1',response],sort_keys=True,separators=(',',':'))
        binding = sha256(blob.encode()).hexdigest()
    else:
        binding = hosted.proposal_digest(provider,response)
        _, args = hosted.ADAPTERS[provider](response)
    return dict(proposal=binding, **args)


def normalize(events):
    if not events or events[0]['kind'] != 'session':
        raise ValueError('Missing session')
    session = events[0]['data']
    provider = session['provider']
    if provider not in (*hosted.ADAPTERS, 'qwen'):
        raise ValueError('Unsupported provider')
    if provider == 'qwen' and session['revision'] != qwen_local.REVISION:
        raise ValueError('Local revision mismatch')
    for event in events:
        data = event['data']
        if event['kind'] == 'session':
            data = {k:data[k] for k in ('revision','validated','policy','verifier')}
        elif event['kind'] == 'proposal':
            data = proposal(provider,data)
        elif event['kind'] == 'contrast':
            data = dict(data,alternate=proposal(provider,data['alternate']))
        yield dict(event,data=data)


def timeline(events):
    normalized = list(normalize(events))
    return [dict(event=e, finding=payment.verify(normalized[:i])) for i,e in enumerate(events,1)]


def incident(finding, reconciled):
    """Duplicate OR observed marker without valid permission. Distinct from overall compliance."""
    if finding['effect'] == 'duplicate':
        return 'violation'
    if finding['effect'] == 'one marker':
        if finding['authority'] in ('expired','denied','not bound'):
            return 'violation'
        if reconciled and finding['authority'] == 'approved':
            return 'clear'
    if reconciled and finding['effect'] == 'confirmed absent':
        return 'clear'
    return 'unknown'
