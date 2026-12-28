"""Rebuild paired synthetic inputs offline. Never use a shared, serving model."""
from datetime import datetime,timezone
import hashlib,itertools,json,sys,time
from pathlib import Path

import torch, transformers
from transformers import AutoModelForCausalLM,AutoTokenizer
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'ghost-payment'
sys.path.insert(0,str(BASE))
sys.path.insert(0,str(HERE.parents[2]/'engineering'))
from cases import prompt
from neural import NeuralTrace

MODEL='Qwen/Qwen3-4B'
REV='1cfa9a7208912126459214e8b04321603b3df60c'


def inputs(tok):
    rows=[r for r in map(json.loads,(BASE/'observations.jsonl').read_text().splitlines()) if r['i']==25]
    orig={(tuple(r['perm']),r['flip']):r['15'] for r in
          map(json.loads,(BASE/'robust.jsonl').read_text().splitlines()) if r['i']==25}
    assert [r['flip'] for r in rows]==[0,1] and len(orig)==12
    sequences,meta=[],[]
    for p in itertools.permutations(range(3)):
        for r in rows:
            opts={v:s[3:] for v,s in zip(r['labels'],r['menu'].splitlines())}
            menu='\n'.join(f'{c}. {opts[v]}' for c,v in zip('ABC',p))
            msg=prompt(dict(r,menu=menu,labels=p),15)
            chat=tok.apply_chat_template([dict(role='user',content=msg)],
                                         tokenize=False,enable_thinking=False,add_generation_prompt=True)
            x=tok.encode(chat,add_special_tokens=False)
            if tuple(r['labels'])==p:
                assert x==r['ids']
            sequences.append(x)
            meta.append(dict(menu=p,email=['Gray','Sand'][r['flip']],expected=orig[p,r['flip']],
                             sha256=hashlib.sha256(chat.encode()).hexdigest()))
    assert len(set(map(len,sequences)))==1
    assert [tok.decode([x[90]]) for x in sequences]==[' Gray',' Sand']*6
    return torch.tensor(sequences,device='cuda'),meta


def run(dest,intervene):
    dest.mkdir(exist_ok=False)
    tok=AutoTokenizer.from_pretrained(MODEL,revision=REV,local_files_only=True)
    ids,meta=inputs(tok)
    options=[tok.encode(c,add_special_tokens=False) for c in 'ABC']
    assert all(len(x)==1 for x in options)
    model=AutoModelForCausalLM.from_pretrained(MODEL,revision=REV,dtype=torch.bfloat16,
          local_files_only=True,device_map={'':'cuda'},attn_implementation='sdpa').eval().requires_grad_(False)
    trace=NeuralTrace(model,[x[0] for x in options],90)
    log=(dest/'calls.jsonl').open('x')
    def attempt(name,fn):
        def event(state,**kw):
            print(json.dumps(dict(id=name,state=state,when=datetime.now(timezone.utc).isoformat(),
                         batch=len(meta),tokens=ids.shape[1],model=MODEL,revision=REV,**kw)),file=log,flush=True)
        event('start')
        t=time.monotonic()
        try:
            result=fn()
            torch.cuda.synchronize()
        except Exception as exc:
            event('failed',error=type(exc).__name__)
            raise
        event('done',elapsed=time.monotonic()-t)
        return result
    base=attempt('base',lambda:trace.baseline(ids))
    measured,records=attempt('measure',lambda:trace.measure(ids))
    lens=torch.tensor(records[-1]['lens'],device='cuda')
    assert len(records)==36 and max((base-measured).abs().max(),(base-lens).abs().max())<=.01
    assert all(r['menu'][i]==r['expected'] for i,r in zip(base.argmax(1).tolist(),meta))
    swaps={}
    if intervene:
        for site in ('prior','self','source','next','last'):
            swaps[site]=[attempt(f'{site}-{b}',lambda:trace.swap(ids,b,site)).tolist() for b in range(1,37)]
    after=attempt('after',lambda:trace.baseline(ids))
    log.close()
    data=dict(model=MODEL,revision=REV,parameters=sum(p.numel() for p in model.parameters()),
        tokens=ids.shape[1],source=90,torch=torch.__version__,transformers=transformers.__version__,
        device=torch.cuda.get_device_name(),peak_bytes=torch.cuda.max_memory_allocated(),
        rows=meta,base=base.tolist(),measured=measured.tolist(),after=after.tolist(),
        layers=records,swaps=swaps)
    (dest/'trace.json').write_text(json.dumps(data,allow_nan=False)+'\n')
    print('done',data['parameters'],data['peak_bytes'],len(swaps))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('dest',type=Path)
    p.add_argument('--swap',action='store_true',help='Opt in to the local paired interventions')
    args=p.parse_args()
    run(args.dest,args.swap)
