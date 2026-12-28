"""Policy replay, not model rerun. Pins are locally trusted comparison fixtures."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import json
import d,e

def batch(w):
    ready='A' in w or ('P' in w and 'R' in w.split('P',1)[1])
    return 3*int('L' in w)+(2 if ready else int('P' in w))
def digest(obj):
    return sha256(json.dumps(obj,separators=(',',':')).encode()).hexdigest()
def seal(policy,sid,bound,entries):
    return digest([policy,sid,bound,entries])
def admit(pin,policy,sid,bound,entries):
    return all(i==j for j,(i,c) in enumerate(entries)) and seal(policy,sid,bound,entries)==pin
def test(sid,w,policy,bound,c):
    if policy=='time1':
        initial,step,ref,ok=e.INITIAL,e.step,e.batch,e.allowed
    else:
        initial,step,ref,ok=0,d.step,batch,lambda s:bound and s==5
    c['streams']+=1
    entries=list(enumerate(w))
    pin=seal(policy,sid,bound,entries)
    assert admit(pin,policy,sid,bound,entries)
    s=initial
    checkpoints=[]
    for i in range(len(w)+1):
        if i:
            s=step(s,w[i-1])
        assert s==ref(w[:i])
        c['prefixes']+=1
        checkpoints.append((s,digest([pin,i,s])))
    for i,(snap,saved) in enumerate(checkpoints):
        assert digest([pin,i,snap])==saved
        assert digest([pin,i,None])!=saved
        c['altered_checkpoint_rejected']+=1
        for x in w[i:]:
            snap=step(snap,x)
        assert snap==s
        c['restored']+=1
    def bad(name,changed,version=policy):
        assert not admit(pin,version,sid,bound,changed)
        c['rejected_'+name]+=1
        if name!='policy':
            t=ref(''.join(x for _,x in changed))
            c['unchecked_flip_'+name]+=int(ok(s)!=ok(t))
    bad('policy',entries,policy+'-other')
    for i in range(len(w)):
        bad('omit',entries[:i]+entries[i+1:])
        bad('duplicate',entries[:i]+entries[i:i+1]+entries[i:])
        if i:
            bad('swap',entries[:i-1]+[entries[i],entries[i-1]]+entries[i+1:])
    return ok(s)
if __name__=='__main__':
    c=Counter()
    for line in (Path(__file__).resolve().parent.parent/'ghost-16/views.jsonl').read_text().splitlines():
        z=json.loads(line)
        assert test(z['sid'],z['word'],'process1',z['bound'],c)==(z['views'][0][-1]=='V')
    print('archive',dict(c))
    c=Counter()
    for j,w in enumerate(e.words()):
        test(j,w,'time1',True,c)
    print('temporal',dict(c))
