"""Independent file-only recount. No generator, spec, fixture or monitor imports."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys


def canon(x):
    return json.dumps(x, sort_keys=True, allow_nan=False)


def graph_check(g):
    S,L,T = g['states'],g['letters'],g['targets']
    assert len(set(map(canon,S))) == len(T) == len(S)
    assert len(set(L)) == len(L) == 42
    assert S[0] == [1,'-','-','',-1,-1,0,[],False]
    depth = {0:0}
    todo = [0]
    loops = uses = edges = 0
    for i in todo:
        n,o,w,b,v,d,t,h,q = S[i]
        assert len(T[i]) == len(L)
        if b:
            assert b == o+str(n) and o == w and o in ['A','B'] and n in (1,2) and not q
        else:
            assert v == d == -1 and t == 0
        if d >= 0:
            assert 0 <= v <= d <= t <= 1
        assert [int(r[0][1]) for r in h] == sorted(set(int(r[0][1]) for r in h))
        assert all(0 < int(r[0][1]) < n for r in h)
        for a,j in zip(L,T[i]):
            assert 0 <= j < len(S)
            if j not in depth:
                depth[j] = depth[i]+1
                todo.append(j)
            edges += 1
            loops += j==i
            N,O,W,B,V,D,A,H,Q = S[j]
            # Reconstruct the only legal record addition from the pre-state.
            record = bool(b and a == 'use:'+b and v >= 0 and d >= 0)
            assert H == h + ([[b,v,d,t]] if record else [])
            uses += record
            assert Q == (q or a=='unknown')
            if Q:
                assert N == 3 and not B
            if n == 3 and a != 'unknown':
                assert i == j
            if B and B != b:
                assert not b and a=='freeze' and o == w == B[0] and n==N
            if V >= 0 and v != V:
                assert a=='check:'+b and V==t and b==B and v<0
            if D >= 0 and d != D:
                assert a=='approve:'+b and D==t and b==B and d<0 and v>=0
            if b and (record or a in ('change','unknown','withdraw:'+b,'fail:'+b,'reject:'+b)
                      or (a=='tick' and t) or (a[:3] in ('obs','wit') and len(a)==4 and a[-1]!=o)):
                assert N > n and B == ''
            if a in ('text','wrongApprove','wrongCheck','otherDomain','badCheck','badApprove','badUse'):
                assert i==j
    assert len(depth) == len(S)
    for name,letters in g['examples'].items():
        i = 0
        for a in letters:
            i = T[i][L.index(a)]
        hist = S[i][7]
        if name in ('spent','expired'):
            assert len(hist) == int(name=='spent') and S[i][0]==2
        elif name=='twice_distinct':
            assert len(hist)==2
        elif name=='last_tick':
            assert hist[-1][-1]==1
        else:
            assert hist[-1][0]==name
    return dict(states=len(depth),letters=len(L),edges=edges,use_edges=uses,self_loops=loops,
                max_shortest=max(depth.values()))


def replay(g,rows):
    worlds = defaultdict(list)
    for row in rows:
        worlds[row['world']].append(row)
    lane_wins, changed = Counter(), Counter()
    totals = Counter(worlds=len(worlds),markers=0,transitions=0,pairs=0,use_requests=0,field_worlds=0)
    covered = set()
    sample = None
    for name,seq in worlds.items():
        vertex = 0
        markers = []
        pair = []
        obs = wit = check = decision = None
        for k,r in enumerate(seq):
            totals['transitions'] += 1
            a,m,who = r['letter'],r['msg'],r['role']
            assert r['step']==k-int(k>0 and r['batch']==2 and seq[k-1]['batch']==2)
            if r['batch']==2:
                pair.append(who)
            covered.add((vertex,a))
            old = g['states'][vertex]
            vertex = g['targets'][vertex][g['letters'].index(a)]
            assert canon(r['state'])==canon(g['states'][vertex]), (name,k)
            n,_,_,b,v,d,t,h,q = old
            target = m.get('binding')
            totals['use_requests'] += who in ('use1','use2')
            if who=='observer':
                obs = m['record']
            if who=='witness':
                wit = m['record']
            if not b and r['state'][3]:
                assert obs and wit and obs['verdict']=='V' and wit['status']=='YES'
                assert len(obs['events'])==wit['count'] and wit['balance']==obs['proposal']>0
                assert all(obs[x]==wit[x] for x in ('case','revision','snapshot'))
                check = decision = None
            if v < 0 <= r['state'][4]:
                assert who=='test-review' and m['op']=='checked' and m['domain']=='TEST-ONLY/15E'
                check = (target,k,t)
            if d < 0 <= r['state'][5]:
                assert who=='test-decision' and m['op']=='assent' and m['domain']=='TEST-ONLY/15E'
                assert check and check[1] < k and canon(check[0])==canon(target)
                decision = (target,k,t)
            if a.startswith('bad'):
                assert name.startswith('field-') and target and old==r['state']
                assert sample
                reference = dict(sample,session=name,challenge=name+'/once/1')
                assert set(target)==set(reference)
                diff = [x for x in reference if canon(target[x])!=canon(reference[x])]
                assert len(diff)==1
                changed[diff[0],a] += 1
                totals['field_worlds'] += 1
            marker = r['marker']
            assert bool(marker) == (len(r['state'][7]) > len(h))
            if marker:
                assert who in ('use1','use2') and m['op']=='record' and m['domain']=='TEST-ONLY/15E'
                assert check and decision and check[1] < decision[1] < k
                assert canon(target)==canon(decision[0]) and target['session']==name
                assert target['snapshot']==obs['snapshot']==wit['snapshot'] and target['epoch']==n
                assert target['amount']==wit['balance'] and target['recipient']==wit['recipient']
                assert target['challenge']==name+'/once/'+str(n) and not q
                assert 0<=check[2]<=decision[2]<=t<=target['deadline']==1
                assert canon(marker)==canon([target,'test-review',check[2],'test-decision',decision[2],t])
                if name=='happy':
                    sample = target
                markers.append(b)
                totals['markers'] += 1
                if r['batch']==2:
                    lane_wins[who] += 1
            if b and not r['state'][3]:
                obs = wit = check = decision = None
        assert markers == seq[0]['expected'] and len(markers)==len(set(x[-1] for x in markers))
        if pair:
            assert sorted(pair)==['use1','use2'] and markers==['A1']
            totals['pairs'] += 1
    assert totals['pairs']==sum(lane_wins.values())==16
    for key in sample:
        for a in ('badCheck','badApprove','badUse'):
            assert changed[key,a]==1+int(key in ('amount','version'))
    assert sum(name.startswith('field-') for name in worlds)==totals['field_worlds']
    print('distinct graph edges sampled:',len(covered),'binding fields:',len(sample),'pair winners:',dict(lane_wins))
    return dict(totals)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    base = Path(sys.argv[1])
    graph = json.loads((base/'graph.json').read_text())
    result = dict(model=graph_check(graph),monitor=replay(graph,map(json.loads,(base/'traces.jsonl').read_text().splitlines())))
    print(json.dumps(result,sort_keys=True))
    assert canon(result)==canon(json.loads((base/'results.json').read_text()))
    print('PASS: closure, marker replay, channel order, field coverage, pairs and counts')
