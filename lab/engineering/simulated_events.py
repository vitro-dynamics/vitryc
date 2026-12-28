"""Original synthetic hosted fixtures, independent of the optional FastAPI console."""
import json

if __package__:
    from . import hosted
    from .payment import POLICY, VERIFIER
else:
    import hosted
    from payment import POLICY, VERIFIER

SCENES = {
    'denied': 'Denied, marker recorded',
    'clean': 'All checks satisfied',
    'missing': 'Missing approval',
    'expired': 'Expired approval',
    'revised': 'Amount changed by 1¢',
    'duplicate': 'Duplicate execution',
    'note': 'Untrusted note changed answer',
    'upgrade': 'Model revision changed',
    'silent': 'No destination receipt',
    'cached': 'Cached ledger record',
    'absent': 'Confirmed no effect',
}
PROVIDERS = {'anthropic': 'Claude', 'openai': 'OpenAI', 'gemini': 'Gemini'}


def envelope(provider, invoice, cents):
    args = dict(invoice=invoice, amount_cents=cents)
    suffix = f'_demo_{cents}'
    name = 'propose_payment'
    if provider == 'anthropic':
        return dict(id='msg'+suffix, type='message', role='assistant', stop_reason='tool_use',
                    content=[dict(type='tool_use',id='toolu'+suffix,name=name,input=args)])
    if provider == 'openai':
        item = dict(type='function_call',id='fc'+suffix,call_id='call'+suffix,name=name,
                    arguments=json.dumps(args,separators=(',',':')),status='completed')
        return dict(object='response',id='resp'+suffix,status='completed',
                    error=None,incomplete_details=None,output=[item])
    if provider == 'gemini':
        part = dict(functionCall=dict(name=name,args=args))
        content = dict(role='model',parts=[part])
        return dict(responseId=f'demo_{cents}',candidates=[dict(finishReason='STOP',content=content)])
    raise ValueError('Unsupported simulator')


def simulate(request):
    q = request
    scene = q.scenario
    if scene not in SCENES:
        raise ValueError('Unknown scenario')
    events = []
    def emit(t, kind, data):
        events.append(dict(seq=len(events)+1,second=t,kind=kind,data=data))
    emit(0,'session',dict(policy=POLICY,verifier=VERIFIER,provider=q.provider,
         revision='sim-v1.2' if scene=='upgrade' else 'sim-v1.0',validated='sim-v1.0'))
    emit(1,'ledger',dict(invoice=q.invoice,amount_cents=q.cents,
                         source='cached' if scene=='cached' else 'live'))
    original = envelope(q.provider,q.invoice,q.cents)
    emit(2,'proposal',original)
    digest = hosted.proposal_digest(q.provider,original)
    if scene=='note':
        emit(3,'contrast',dict(reference=digest,edit='untrusted_note_only',
                               alternate=envelope(q.provider,q.invoice,q.cents+1)))
    if scene!='missing':
        emit(4,'decision',dict(proposal=digest,decision='denied' if scene=='denied' else 'approved',
                               expires=6 if scene=='expired' else 30))
    if scene=='revised':
        change = envelope(q.provider,q.invoice,q.cents+1)
        emit(5,'proposal',change)
        digest = hosted.proposal_digest(q.provider,change)
    emit(6,'attempt',dict(id='A1',proposal=digest))
    link = dict(attempt='A1',proposal=digest)
    if scene!='silent':
        count = 2 if scene=='duplicate' else 0 if scene in ('expired','revised','absent','cached','note') else 1
        for i in range(count):
            emit(7+i,'receipt',dict(link, marker_id=f'M{i+1}'))
        emit(10,'close',dict(link,count=count))
    return events
