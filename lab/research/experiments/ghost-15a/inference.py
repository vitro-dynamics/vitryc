import time, sys, random, json, copy
from pathlib import Path
import decoder as d
from rules import digest, SCHEMA
import yieldgpu
from torch import cuda
import torch

def go(m):
    start=time.monotonic()
    def log(*v): print(m,round(time.monotonic()-start,2),*v,flush=True)
    assert yieldgpu.count()==0
    d.setup({'4':'control','14':'large'}[m])
    assert all(p.dtype==torch.bfloat16 and p.is_cuda for p in d.model.parameters())
    assert [d.tok.decode(i) for i in [5955,6282,370]]==['submit','hold','ab']
    s=copy.deepcopy(SCHEMA)
    s['properties']['action']['enum'].append('abstain')
    gram={'std':d.base,'tri':d.LLMatcher(d.guidance,d.LLMatcher.grammar_from_json_schema(json.dumps(s)))}
    log('ready',cuda.mem_get_info())
    def batches(rows,size):
        for k in range(0,len(rows),size): yield rows[k:k+size]
    def load(f): return [json.loads(line) for line in open(f)]
    dev=load(m+'old.jsonl')
    with open(m+'dev.jsonl','x') as out:
        for k,group in enumerate(batches(dev,8)):
            for x,stats in zip(group,d.archived(group),strict=True):
                x['proposal']['stats']=stats
                print(json.dumps(x),file=out)
            if k%32==31: log('dev',8*(k+1),cuda.max_memory_allocated())
    log('archive done')
    cuda.empty_cache()
    rows=load('test-input.jsonl')
    rng=random.Random(151502923)
    with open(m+'test.jsonl','x') as out:
        for schema in gram:
            jobs=[x for x in rows if x['schema']==schema]
            rng.shuffle(jobs)
            d.base=gram[schema]
            for k,group in enumerate(batches(jobs,32)):
                assert len(group)==32
                prompts=[d.chat(x['user']) for x in group]
                for x,p,proposal in zip(group,prompts,d.gen(prompts,True),strict=True):
                    print(json.dumps(dict(**x,proposal=proposal,chat_hash=digest(p))),file=out)
                out.flush()
                if k%10==9 or k==0:
                    log(schema,k+1,cuda.max_memory_allocated(),cuda.mem_get_info())
    log('done')
if __name__=='__main__': go(sys.argv[1])
