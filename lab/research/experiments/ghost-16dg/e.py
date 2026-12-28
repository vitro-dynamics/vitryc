"""Local time rule. Age capped at expired (2); -1 denotes no authority event."""
from itertools import product
from collections import Counter
ALPH='LYNPWT'
INITIAL=(False,'-',-1)
def step(s,c):
    l,last,age=s
    if c=='L':
        return True,last,age
    if c=='T':
        return l,last,min(2,age+1) if age>=0 else -1
    assert c in 'YNPW'
    return l,c,0
def batch(w):
    i=max((j for j,x in enumerate(w) if x in 'YNPW'),default=-1)
    return ('L' in w,w[i] if i>=0 else '-',min(2,w[i+1:].count('T')) if i>=0 else -1)
def allowed(s):
    l,c,a=s
    return l and c=='Y' and 0<=a<=1
def words():
    for n in range(7):
        for p in product(ALPH,repeat=n):
            yield ''.join(p)
if __name__=='__main__':
    counts=Counter()
    witness={}
    for w in words():
        s=INITIAL
        for x in w:
            s=step(s,x)
        has='L' in w
        seen='Y' in w
        fresh=seen and w.rsplit('Y',1)[1].count('T')<=1
        latest=batch(w)[1]=='Y'
        ref=has and fresh and latest
        counts['words']+=1
        counts['eligible']+=ref
        for name,y in [('ever',has and seen),('any-fresh',has and fresh),
                       ('latest',has and latest),('state',allowed(s))]:
            if y!=ref:
                key=name+('-FP' if y else '-FN')
                counts[key]+=1
                witness.setdefault(key,w)
        assert allowed(s)==ref
    print(dict(counts))
    print(witness)
    for w in ['LYW','LYTT','LYP','LYN','LYWY','LYT','YTL']:
        print(w,batch(w),allowed(batch(w)))
