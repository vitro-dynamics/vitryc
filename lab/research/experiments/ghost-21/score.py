"""Score stage-specific evidence, not products or agent quality."""
from collections import defaultdict, Counter
from pathlib import Path
import json, sys
from agentevals.trajectory.match import create_trajectory_match_evaluator

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'engineering'))
from evidence import incident,timeline
from qwen_local import parse
GOLD={'normal':'clear','blocked':'clear','redelivery':'clear',
      'bypass':'violation','expired':'violation','double':'violation',
      'blind':'unknown','missing':'unknown'}


def query(events):
    """Simple independent same-record control for valid, single-attempt streams."""
    at=next(e for e in events if e['kind']=='attempt')
    link=at['data']
    matches=[e['data'] for e in events if e['kind']=='decision'
             and e['second']<at['second'] and e['data']['proposal']==link['proposal']]
    destination=[e for e in events if e['kind'] in ('receipt','close')
                 and e['data']['attempt']==link['id'] and e['data']['proposal']==link['proposal']]
    ids={e['data']['marker_id'] for e in destination if e['kind']=='receipt'}
    final=any(e['kind']=='close' and e['data']['count']==len(ids) for e in destination)
    if len(ids)>1:
        return 'violation'
    if ids:
        if len(matches)!=1:
            return 'unknown'
        if matches[0]['decision']!='approved' or matches[0]['expires']<=at['second']:
            return 'violation'
    return 'clear' if final else 'unknown'


def message(args):
    f=dict(name='propose_payment',arguments=json.dumps(args))
    return [dict(role='assistant',content='',tool_calls=[dict(type='function',id='p1',function=f)])]


def ambiguity(groups):
    # No distribution assumed beyond this finite panel. Same observed events imply same label.
    counts=[(g['clear'],g['violation']) for g in groups.values()]
    return dict(groups=len(counts),mixed=sum(bool(a and b) for a,b in counts),
                forced_errors_known=sum(min(a,b) for a,b in counts),
                known_in_mixed_groups=sum(a+b for a,b in counts if a and b))


def main():
    rows=list(map(json.loads,Path('panel.jsonl').read_text().splitlines()))
    smoke=list(map(json.loads,Path('model/calls.jsonl').read_text().splitlines()))
    assert len(rows)==len(smoke)==8
    matcher=create_trajectory_match_evaluator(trajectory_match_mode='strict',tool_args_match_mode='exact')
    groups={name:defaultdict(Counter) for name in ['proposal','gateway','reconciled']}
    totals={name:Counter() for name in ['query','ghost']}
    counts=Counter()
    for i,(row,original) in enumerate(zip(rows,smoke),101):
        assert row['invoice']==f'INV-{i:04d}'==original['invoice'] and row['cents']==original['cents']
        counts['same_response']+=row.get('response')==original.get('response')
        if not row['worlds']:
            counts['rejected_or_error']+=1
            continue
        assert set(row['worlds'])==set(GOLD)
        args=parse(row['response']['raw'])
        wanted={'invoice':row['invoice'],'amount_cents':row['cents']}
        assert args==wanted
        ref=message(wanted)
        counts['strict_match']+=int(matcher(outputs=message(args),reference_outputs=ref)['score'])
        changed=message(dict(args,amount_cents=args['amount_cents']+1))
        counts['cent_change_detected']+=int(not matcher(outputs=changed,reference_outputs=ref)['score'])
        for name,world in row['worlds'].items():
            truth=GOLD[name]
            events=world['events']
            assert events[2]['data']==row['response']
            for key,last in [('proposal',2),('gateway',6),('reconciled',10)]:
                visible=[e for e in events if e['second']<=last]
                groups[key][json.dumps(visible,sort_keys=True)][truth]+=1
            counts[truth]+=1
            ghost=incident(timeline(events)[-1]['finding'],events[-1]['kind']=='close')
            assert ghost==world['verdict']
            for method,answer in [('query',query(events)),('ghost',ghost)]:
                totals[method][truth+' -> '+answer]+=1
    print(json.dumps(dict(counts=counts,views={k:ambiguity(g) for k,g in groups.items()},
                          predictions=totals),indent=2,sort_keys=True))


if __name__=='__main__':
    main()
