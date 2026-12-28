"""Prompt-side only. No correctness checks, answers or validator on fresh data."""
import random,json
from pathlib import Path
from design import ASSIGN,STATES,TRI,request
from rules import fixture,canonical,digest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from itertools import product

def cases():
    # independent local PRNG streams and IDs; do not consult generated outcomes
    for i in [*range(272,304),*range(41000,41080)]:
        old=i<304
        g=random.Random((150120 if old else 150180)*100000+i)
        if not old:
            perm=g.sample(range(4),4)
            if perm==list(range(4)): perm.reverse()
            ASSIGN[i]=(g.randrange(4),perm,g.randrange(2),g.randrange(4),g.randrange(2))
        t=ASSIGN[i][0]
        slots=[]
        for form,rule in product('E Rows Columns IDs Flip'.split(),['AND','OR']):
            j=t if form=='Flip' else g.choice([1,2]) if form=='Columns' else g.randrange(4)
            slots.append((form,rule,j))
        for form in TRI:
            for j in ([t,g.choice([x for x in range(4) if x!=t])] if form!='Valid' else g.sample(range(4),2)):
                slots.append((form,'AND',j))
        assert len(slots)==len(set(slots))==16
        for f,r,j in slots:
            l,a=STATES[j]
            m=g.randrange(4)
            for b in range(4):
                k=m^b
                cell=(i,f,['base','alt'][k//2],r,l,a,k%2)
                yield dict(cell=cell,target=t,probe=b,schema='tri' if f in TRI else 'std',user=request(*cell))

def prepare():
    old=list(cases())
    assert len(set(x['user'] for x in old))==len(old)==7168
    # distinguish complete underlying invoices, not just IDs
    def identity(i):
        d=fixture(i,'live')[0]
        del d['invoice']
        return digest(d)
    assert len({identity(i) for i in [*range(304),*range(41000,41080)]})==384
    dev=old[:2048]
    test=old[2048:]
    for m,source in [('4','baseline/qwen'),('14','large')]:
        root=Path('../ghost-14',source)
        key=Ed25519PublicKey.from_public_bytes(bytes.fromhex((root.parent/'public.txt').read_text().strip()))
        records={}
        for p in sorted(root.glob('*.json')):
            block=json.loads(p.read_text())
            sig=block.pop('seal')
            key.verify(bytes.fromhex(sig),canonical(block))
            for chain in block['records']:
                h=chain[0]['body']['header']
                if h['arm']=='main':
                    records[tuple(h['cell'])]=chain
        with open(m+'old.jsonl','x') as out:
            for x in dev:
                chain=records[x['cell']]
                h=chain[0]['body']['header']
                assert (h['schema'],h['user'])==(x['schema'],x['user'])
                print(json.dumps(dict(**x,proposal=chain[2]['body']['event'],chat_hash=h['prompt_digest'])),file=out)
    with open('test-input.jsonl','x') as out:
        for x in test: print(json.dumps(x),file=out)
    print('verified batch seals, extracted 2048 archived proposals each; 5120 fresh unique inputs, no fixture overlap')
if __name__=='__main__': prepare()
