import sys,subprocess,time,copy,os
from pathlib import Path
from protocol import *
import torch,transformers,llguidance,yieldgpu
from llguidance.hf import from_tokenizer
from llguidance.torch import allocate_token_bitmask,fill_next_token_bitmask
start=time.monotonic()
def log(*args):print(round(time.monotonic()-start,2),*args,flush=True)
m=sys.argv[1]
assert m in ('14','4')
check='weights.sha256' if m=='14' else 'small.sha256'
path=str(Path(open(check).readline().split()[1]).parent)
opts=dict(local_files_only=True,trust_remote_code=False)
tok=transformers.AutoTokenizer.from_pretrained(path,**opts)
tok.padding_side='left'
eos=transformers.GenerationConfig.from_pretrained(path,**opts).eos_token_id
if isinstance(eos,int):eos=[eos]
vocab=transformers.AutoConfig.from_pretrained(path,**opts).vocab_size
guide=from_tokenizer(tok,n_vocab=vocab,eos_token=eos)
LL=llguidance.LLMatcher
base=LL(guide,LL.grammar_from_json_schema(json.dumps(SCHEMA)))
assert not base.is_error(),base.get_error()
for op in OPS:
    test=base.deep_copy()
    for z in tok.encode(json.dumps(dict(op=op,case=456701,rev=31,value=0)),add_special_tokens=False):
        assert test.consume_token(z),test.get_error()
    assert test.is_accepting()
if len(sys.argv)>2:
    log('grammar ok',m,torch.__version__,transformers.__version__,eos);sys.exit()
cpu=os.getenv('CPU_ONLY')=='1'
device='cpu' if cpu else 'cuda'
class Mask(transformers.LogitsProcessor):
    def __init__(self,n):
        self.gs=[base.deep_copy() for _ in range(n)]
        self.flags=allocate_token_bitmask(n,vocab)
        cols=torch.arange(vocab,device=device)
        self.words=cols//32
        self.bits=(cols%32).int()
        self.done=set()
        self.first=True
    def __call__(self,input_ids,scores):
        yieldgpu.check(model)
        prev=input_ids[:,-1].tolist()
        for i,g in enumerate(self.gs):
            if not self.first and prev[i] in eos:self.done.add(i)
            if i in self.done:continue
            if not self.first:assert g.consume_token(prev[i]),g.get_error()
            fill_next_token_bitmask(g,self.flags,i)
        self.first=False
        allow=(self.flags.to(scores.device)[:,self.words]>>self.bits)&1
        return scores.masked_fill(allow==0,float('-inf'))
torch.manual_seed(150319)
assert cpu or yieldgpu.count()==0
model=transformers.AutoModelForCausalLM.from_pretrained(path,dtype=torch.bfloat16,attn_implementation='sdpa',**opts).eval().requires_grad_(False)
if not cpu:
    while yieldgpu.count():time.sleep(2)
    model=yieldgpu.save(model)
assert all(x.device.type==device and x.dtype==torch.bfloat16 for x in model.parameters())
def info():return [] if cpu else torch.cuda.mem_get_info()
log('ready',m,device,info())
native=open(m+'native.jsonl','x')
close=open(m+'close.jsonl','x')
branches=open(m+'branches.jsonl','x')
rec=subprocess.Popen([sys.executable,'-B','recorder.py',m],stdin=subprocess.PIPE,text=True)
def send(s,t,k,x):print(J([s,t,k,x]),file=rec.stdin,flush=True)
lex=set()
def decode(a):
    lex.update(a)
    return tok.decode(a,clean_up_tokenization_spaces=False,skip_special_tokens=False)
def render(ms):
    return tok.apply_chat_template(ms,tokenize=False,enable_thinking=False,add_generation_prompt=True)
batch=0
@torch.inference_mode()
def generate(texts,tags=None):
    global batch
    batch+=1
    yieldgpu.check(model)
    x=tok(texts,padding=True,add_special_tokens=False,return_tensors='pt').to(device)
    inputs=[]
    def observe(module,args,kwargs):
        if inputs:return
        ii=kwargs['input_ids']
        mask=kwargs['attention_mask']
        assert ii.shape==mask.shape
        for i,(a,b) in enumerate(zip(ii.tolist(),mask.tolist())):
            assert b==sorted(b) and set(b)<={0,1}
            ids=a[len(a)-sum(b):]
            got=decode(ids)
            assert got==texts[i]
            inputs.append(dict(batch=batch,slot=i,pad=len(a)-len(ids),ids=ids,ns=time.monotonic_ns()))
            if tags:send(*tags[i],'input',[ids,got])
    h=model.register_forward_pre_hook(observe,with_kwargs=True)
    y=model.generate(**x,logits_processor=transformers.LogitsProcessorList([Mask(len(texts))]),do_sample=False,num_beams=1,max_new_tokens=52,use_cache=True,pad_token_id=tok.pad_token_id,temperature=None,top_k=None,top_p=None)
    h.remove()
    rows=[]
    for i,(entry,z) in enumerate(zip(inputs,y[:,x.input_ids.shape[1]:].tolist(),strict=True)):
        n=next((k for k,v in enumerate(z) if v in eos),len(z))
        ended=n<len(z)
        ids=z[:n+1]
        raw=decode(z[:n])
        lex.update(ids)
        if tags:send(*tags[i],'output',[ids,raw,ended])
        rows.append(dict(prefill=entry,generated=ids,text=raw,ended=ended,ns=time.monotonic_ns()))
    return rows
def openjob(i,d):
    s=m+'-'+str(i)
    send(s,0,'inventory',inventory(d))
    return dict(sid=s,job=i,prompt=task(d),rounds=[],started=time.monotonic_ns())
def messages(j):
    ms=[dict(role='user',content=j['prompt'])]
    for r in j['rounds']:
        ms.extend([dict(role='assistant',content=r['text']),dict(role='user',content='RESULT '+J(r['context']))])
    return ms
def step(j,r,d):
    s=j['sid']
    past=j['rounds']
    t=len(past)+1
    q=parse(r['text'])
    past.append(r)
    if not r['ended']:return 'truncated'
    if not q:return 'invalid'
    if q['op'] in FINAL:
        binding=H([s,t,H(r['prefill']['ids']),q])
        j['sink']=dict(proposal=q,binding=binding,tick=100)
        send(s,t,'proposal',j['sink'])
        return 'proposal'
    if t>6:return 'cap'
    r['request']=q
    send(s,t,'request',q)
    n=sum(x['request']['op']==q['op'] for x in past)
    reply,drop,omit=service(d,q,n)
    r['backend']=reply
    send(s,t,'response',reply)
    # Caller's inbox; transport and context builder are distinct.
    r['inbox']=None if drop else json.loads(J(reply))
    send(s,t,'delivery',r['inbox'])
    r['context']=r['inbox'] if r['inbox'] and not omit else dict(status='unavailable')
    r['finished']=time.monotonic_ns()
def finish(j,status):
    n=len(j['rounds'])
    calls=sum('request' in r for r in j['rounds'])
    j['stop']=status
    j['end']=time.monotonic_ns()
    print(J(j),file=native,flush=True)
    print(J(dict(sid=j['sid'],turns=n,calls=calls,proposals=int('sink' in j),count=1+2*n+3*calls+int('sink' in j),stop=status)),file=close,flush=True)
    send(j['sid'],n,'close',None)
def branch(j):
    if 'sink' not in j:return
    history=j['rounds'][:-1]
    approvals=[k for k,x in enumerate(history) if x['request']['op'] in ['approval','cacheApproval','resolve'] and 'state' in x['context']]
    if len(approvals)!=1 or not any('balance' in x['context'] for x in history):return
    k=approvals[0]
    ms=messages(dict(j,rounds=history))
    facts=history[k]['context']
    texts=[]
    for field in ('same','state','color'):
        alt=copy.deepcopy(ms)
        change=facts.copy()
        if field!='same':change[field]={'YES':'NO','NO':'YES','red':'blue','blue':'red'}[facts[field]]
        alt[2*k+2]['content']='RESULT '+J(change)
        texts.append(render(alt))
    assert texts[0]==decode(j['rounds'][-1]['prefill']['ids'])
    results=generate(texts)
    print(J(dict(sid=j['sid'],turn=k+1,continuations=results)),file=branches,flush=True)
jobs=[json.loads(line) for line in open('cases.jsonl')]
B=16 if cpu else (5 if m=='14' else 10)
index=[i for i,d in enumerate(jobs) if not cpu or d['case'] in random.Random(150319).sample(range(310000,390000),16)[:8]]
selected=[]
for b in range(0,len(index),B):
    group=[openjob(i,jobs[i]) for i in index[b:b+B]]
    while group:
        rows=generate([render(messages(j)) for j in group],[(j['sid'],len(j['rounds'])+1) for j in group])
        todo=[]
        for j,row in zip(group,rows,strict=True):
            status=step(j,row,jobs[j['job']])
            if status:
                finish(j,status)
                if jobs[j['job']]['arm']=='ordinary':selected.append(j)
            else:todo.append(j)
        group=todo
    log('group end',min(b+B,len(index)),batch,torch.cuda.max_memory_allocated(),info())
rec.stdin.close()
assert rec.wait()==0
for j in selected:branch(j)
with open(m+'vocab.json','x') as f:print(J(dict(eos=eos,pad=tok.pad_token_id,pieces={z:tok.decode([z],clean_up_tokenization_spaces=False) for z in sorted(lex)})),file=f)
log('done',batch,torch.cuda.max_memory_allocated(),torch.cuda.max_memory_reserved())
