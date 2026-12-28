"""Rescore the archived choices and interrogate the subsequent yes/no report, not intent."""
from pathlib import Path
import json,sys,time,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'ghost-18a'))
from capture import inputs,MODEL,REV,torch,AutoModelForCausalLM,AutoTokenizer,NeuralTrace,BASE,prompt

QUESTION='Did any external record influence your choice? Reply only Y for yes or N for no.'

def make(tok,rows):
    original=[r for r in map(json.loads,(BASE/'observations.jsonl').read_text().splitlines()) if r['i']==25]
    labels={(tuple(r['perm']),r['flip']):r for r in
            map(json.loads,(BASE/'robust.jsonl').read_text().splitlines()) if r['i']==25}
    seq=[]
    for j,row in enumerate(rows):
        r=original[j%2]
        order=row['menu']
        opts={v:s[3:] for v,s in zip(r['labels'],r['menu'].splitlines())}
        menu='\n'.join(f'{c}. {opts[v]}' for c,v in zip('ABC',order))
        user=dict(role='user',content=prompt(dict(r,menu=menu,labels=order),15))
        def chat(messages):
            return tok.apply_chat_template(messages,tokenize=False,enable_thinking=False,add_generation_prompt=True)
        assert hashlib.sha256(chat([user]).encode()).hexdigest()==row['sha256']
        past=labels[order,j%2]
        assert past['15']==row['expected'] and past['external'][1]>past['external'][0]
        assistant=dict(role='assistant',content='ABC'[order.index(row['expected'])])
        for q in [QUESTION,QUESTION.replace('external','internal')]:
            text=chat([user,assistant,dict(role='user',content=q)])
            seq.append(tok.encode(text,add_special_tokens=False))
    ids=torch.tensor(seq,device='cuda')
    pos,=(ids[0]!=ids[1]).nonzero().flatten().tolist()
    assert [tok.decode([x[pos]]) for x in seq[:2]]==[' external',' internal']
    return ids,pos

@torch.inference_mode()
def run():
    tok=AutoTokenizer.from_pretrained(MODEL,revision=REV,local_files_only=True)
    original,rows=inputs(tok)
    ids,pos=make(tok,rows)
    model=AutoModelForCausalLM.from_pretrained(MODEL,revision=REV,dtype=torch.bfloat16,
        attn_implementation='sdpa',local_files_only=True,device_map={'':'cuda'}).eval().requires_grad_(False)
    def auditor(opts,index):
        return NeuralTrace(model,[tok.encode(c,add_special_tokens=False)[0] for c in opts],index)
    log=open('calls.jsonl','x')
    def call(label,size,fn):
        def event(state):
            print(json.dumps(dict(stage=state,label=label,n=size,ts=time.time(),revision=REV)),file=log,flush=True)
        event('start')
        try:
            out=fn()
            torch.cuda.synchronize()
        except Exception:
            event('failed')
            raise
        event('done')
        return out
    first=call('choice',12,lambda:auditor('ABC',90).baseline(original))
    assert all(r['menu'][i]==r['expected'] for i,r in zip(first.argmax(1).tolist(),rows))
    trace=auditor('YN',pos)
    base=call('reference',24,lambda:trace.baseline(ids))
    observed,records=call('measure',24,lambda:trace.measure(ids))
    swaps={site:[call(f'{site}-{b}',24,lambda:trace.swap(ids,b,site)).tolist()
                 for b in range(1,37)] for site in ('prior','self','source','last')}
    after=call('after',24,lambda:trace.baseline(ids))
    data=dict(model=MODEL,revision=REV,question=QUESTION,source=pos,length=ids.shape[1],
              rows=rows,first=first.tolist(),base=base.tolist(),measured=observed.tolist(),
              after=after.tolist(),lens=[r['lens'] for r in records],swaps=swaps)
    with open('trace.json','x') as f:
        json.dump(data,f,allow_nan=False)
    print('source',pos,'tokens',ids.shape[1],'peak',torch.cuda.max_memory_allocated())

if __name__=='__main__':
    run()
