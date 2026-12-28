"""No imports from writer. Reconstruct each prefix and count observations."""
import collections, itertools, json, sys
if not __debug__:
    raise SystemExit('run without -O')

cuts=['before','checked','spent','marked','committed','normal']
pending=set(itertools.product(['operation','decision'],'AB',['BA','AB'],cuts,['age','same','revoke']))
counts=collections.defaultdict(collections.Counter)
totals=collections.Counter()

def check(state,gap):
    # Independent expected fixture, ticket columns in schema order.
    fixture=[]
    for d,k in dict(A='X',B='X',C='Y',D='Z',E='Q',F='R',G='S',H='T').items():
        role={'F':None,'G':'test-review'}.get(d,'test-assent')
        when={'F':None,'H':0}.get(d,2)
        deadline={first:3,'D':2}.get(d,8)
        revoke=int(d=='E' or (d==first and gap=='revoke'))
        fixture.append([d,k,'test-review',1,role,when,deadline,revoke])
    assert state==dict(t=4 if gap=='age' else 3,tickets=fixture,spent=sorted(expected),
                       markers=sorted([d,k] for d,k in expected.items())),(case,state,expected)
    totals['snapshots']+=1

for line in open(sys.argv[1]):
    record=json.loads(line)
    case=tuple(record['case'])
    pending.remove(case)
    mode,first,order,cut,gap=case
    n=counts[mode]
    n['worlds']+=1
    expected={}
    check(record['before'],'same')
    a=record['initial']
    assert a['d']==first
    normal=cut=='normal'
    assert (a['exit'],a['diagnostic'],a['ack'])==((0,None,'added') if normal else (71,cut,None))
    if cut in ['committed','normal']:
        expected[first]='X'
    check(a['state'],'same')
    check(record['reopened'],gap)
    totals['first_'+('reply' if a['ack'] else 'silent')+'_'+str(len(a['state']['markers']))]+=1
    totals['attempts']+=1
    assert ''.join(r['d'] for r in record['retries'])==order+'CDEFGH'
    for r in record['retries']:
        d=r['d']
        totals['attempts']+=1
        if d in expected:
            result='historical'
        elif d not in 'ABC' or (d==first and gap!='same'):
            result='denied'
        elif d!='C' and mode=='operation' and 'X' in expected.values():
            result='occupied'
        else:
            result='added'
            expected[d]='Y' if d=='C' else 'X'
        assert (r['exit'],r['diagnostic'],r['ack'])==(0,None,result),(case,d,r)
        check(r['state'],gap)
        n['recovery_'+r['ack']]+=1
        if d==first and gap!='same':
            n['invalidated_'+r['ack']]+=1
        if d not in 'ABC':
            n['negative_'+r['ack']]+=1
    markers=r['state']['markers']
    x=[d for d,k in markers if k=='X']
    assert len(x)==1+int(mode=='decision' and (gap=='same' or cut in cuts[4:]))
    n['worlds_X'+str(len(x))]+=1
    n['final_markers']+=len(markers)
    if mode=='operation':
        winner=first if cut in cuts[4:] else order[0] if gap=='same' else ('AB'.replace(first,''))
        assert x==[winner]
        n['winner_'+x[0]]+=1
assert not pending
print(json.dumps({'per_mode':counts,'all':totals},indent=2,sort_keys=True))
