"""Full product table vs reachable factored state machine."""
from itertools import product
from collections import deque
ALPH='-LAPR'
# States: 3*ledger + approval(0 missing, 1 pending, 2 complete).
TABLE=((0,3,2,1,0),(1,4,2,1,2),(2,5,2,2,2),
       (3,3,5,4,3),(4,4,5,4,5),(5,5,5,5,5))
def step(s,c):
    l,a=divmod(s,3)
    if c=='A' or (a==1 and c=='R'):
        a=2
    elif c=='P' and not a:
        a=1
    return 3*int(l or c=='L')+a

def run(k,shared):
    letters=list(product(range(1 if shared else k),range(5)))
    full={s:[tuple(TABLE[x][j] if shared or i==r else x for i,x in enumerate(s))
             for r,j in letters] for s in product(range(6),repeat=k)}
    seen={(0,)*k}
    q=deque(seen)
    while q:
        s=q.popleft()
        for (r,j),want in zip(letters,full[s]):
            nxt=list(s)
            for i in (range(k) if shared else [r]):
                nxt[i]=step(nxt[i],ALPH[j])
            t=tuple(nxt)
            assert t==want
            if t not in seen:
                seen.add(t)
                q.append(t)
    cls={s:int(all(x==5 for x in s)) for s in seen}
    while True:
        ids={}
        refined={}
        for s in seen:
            key=cls[s],tuple(cls[t] for t in full[s])
            refined[s]=ids.setdefault(key,len(ids))
        if len(ids)==len(set(cls.values())):
            break
        cls=refined
    print(k,'shared' if shared else 'addressed',len(seen),len(ids),len(seen)*len(letters))
    assert len(seen)==len(ids)==(6 if shared else 6**k)
if __name__=='__main__':
    for k in range(1,5):
        run(k,False)
        run(k,True)
    # Same component marginals, different joint possibilities.
    for X in [[(0,1),(1,0)],[(0,0),(1,1)]]:
        assert all(set(xs)=={0,1} for xs in zip(*X))
        print(X,'joint AND outcomes',sorted(set(a*b for a,b in X)))
