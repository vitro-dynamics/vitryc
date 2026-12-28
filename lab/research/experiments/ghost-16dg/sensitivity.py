"""Post-review sensitivity. Fixed order is a comparison, not a fitted recommendation."""
import d,e,f,g,json
from functools import cache
from pathlib import Path
from collections import Counter
rows=list(map(json.loads,(Path(__file__).resolve().parent.parent/'ghost-16/views.jsonl').read_text().splitlines()))
print('sessions shapes (word,bound) (ops,word,bound)',len(rows),
      len(set(tuple(z['ops']) for z in rows)),len(set((z['word'],z['bound']) for z in rows)),
      len(set((tuple(z['ops']),z['word'],z['bound']) for z in rows)))
@cache
def best(q):
    return [i for i,o in enumerate(q) if len(o)>1 and
            1+max(f.plan(f.setslot(q,i,x),True)[0] for x in o)==f.plan(q,True)[0]]
c=Counter()
for z in rows:
    w=z['word']
    for m in range(len(z['views'])):
        q=tuple(f.OPTIONS[o] if m>>i&1 else w[i] for i,o in enumerate(z['ops']))
        if not z['bound'] or f.verdict(q) is not None:
            c['predecided_reads']+=m.bit_count()
            continue
        c['singletons']+=sum(len(x)==1 and m>>i&1 for i,x in enumerate(q))
        c['useful']+=sum(len(x)>1 for x in q)
        c['tied_roots']+=len(best(q))>1
        early,y=f.run(q,w,True)
        n=0
        while f.verdict(q) is None:
            i=max(best(q))
            q=f.setslot(q,i,w[i])
            n+=1
        assert f.verdict(q)==y
        c['late']+=n
        c['early']+=len(early)
        c['late_better']+=n<len(early)
        c['late_worse']+=n>len(early)
print(dict(c))

def check(streams,policy,initial,step):
    c=Counter()
    prefixes=set()
    for sid,w,b in streams:
        entries=list(enumerate(w))
        pin=g.seal(policy,sid,b,entries)
        assert not g.admit(pin,policy,sid+'x',b,entries)
        assert not g.admit(pin,policy,sid,not b,entries)
        c['identity_controls']+=2
        s=initial
        for i in range(len(w)+1):
            prefixes.add(w[:i])
            if i:
                s=step(s,w[i-1])
            alt=(not s[0],s[1],s[2]) if policy=='time1' else (s+3)%6
            assert g.digest([pin,i,s])!=g.digest([pin,i,alt])
            c['state_controls']+=1
        for i,x in enumerate(w):
            changes=[w[:i]+w[i+1:],w[:i]+x+w[i:]]
            if i:
                if x!=w[i-1]:
                    changes.append(w[:i-1]+x+w[i-1]+w[i+1:])
                else:
                    c['equal_neighbors']+=1
            for modified in changes:
                assert not g.admit(pin,policy,sid,b,list(enumerate(modified)))
                c['reindexed_changes']+=1
    print(policy,'unique symbol prefixes',len(prefixes),dict(c))
check(((z['sid'],z['word'],z['bound']) for z in rows),'process1',0,d.step)
check(((str(i),w,True) for i,w in enumerate(e.words())),'time1',e.INITIAL,e.step)
