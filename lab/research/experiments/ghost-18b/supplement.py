import json,time
from pathlib import Path
from contextlib import ExitStack
import torch,transformers
from parts import Components,donor
from run import HERE

@torch.inference_mode()
def main():
    f=json.loads((HERE.parents[2]/'engineering/haven125.json').read_text())
    model=transformers.AutoModelForCausalLM.from_pretrained('Qwen/Qwen3-4B',revision=f['revision'],
        local_files_only=True,dtype=torch.bfloat16,device_map={'':'cuda'},attn_implementation='sdpa').eval().requires_grad_(False)
    engine=Components(model,f['option_ids'])
    panel=json.loads(Path('panel.json').read_text())
    attempts=open('extra_calls.jsonl','x')
    def call(k,fn):
        for stage in ['start','done']:
            print(json.dumps(dict(tag=k,stage=stage,time=time.time(),n=12)),file=attempts,flush=True)
            if stage=='start':
                x=fn()
                torch.cuda.synchronize()
        return x
    x=torch.tensor(f['ids'],device='cuda')
    call('discovery',lambda:engine.observe(x,torch.ones_like(x),torch.tensor([r['menu'] for r in f['rows']],device='cuda')))
    mag=torch.stack([(donor(a.float())-a.float()).square().mean(0) for (k,b),a in engine.saved.items() if k=='channel'])
    panel['rms32']=[dict(block=j//9728+1,index=j%9728) for j in mag.flatten().argsort(descending=True,stable=True)[:32].tolist()]
    Path('magnitude.json').write_text(json.dumps(panel['rms32'])+'\n')
    e=panel['edge'][0]
    mod=engine.mods['channel',e['block']]
    original=mod.weight
    replacements={}
    for a in ['index','control']:
        w=original.clone()
        assert float(w[e[a],e['channel']])==e['weight']
        w[e[a],e['channel']]=0
        assert int((w!=original).sum())==1
        replacements[a]=w
    rows=json.loads(Path('fixtures.json').read_text())
    out=open('extra.jsonl','x')
    old=list(map(json.loads,Path('transfer.jsonl').read_text().splitlines()))
    for n in range(0,len(rows),12):
        group=rows[n:n+12]
        width=max(len(r['ids']) for r in group)
        ids=torch.tensor([[151643]*(width-len(r['ids']))+r['ids'] for r in group],device='cuda')
        mask=(ids!=151643).long()
        menus=torch.tensor([r['labels'] for r in group],device='cuda')
        scores={}
        def add(name,fn):
            scores[name]=call(f'{n}/{name}',fn).gather(1,menus.argsort(1)).tolist()
        add('base',lambda:engine.observe(ids,mask,menus))
        for name,w in replacements.items():
            # functional_call swaps this parameter for one pass and restores it.
            def replace():
                key=f"layers.{e['block']-1}.mlp.down_proj.weight"
                z=torch.func.functional_call(engine.net,{key:w},(),dict(input_ids=ids,attention_mask=mask,
                    position_ids=(mask.cumsum(1)-1).clamp(min=0),use_cache=False))
                return z.last_hidden_state[:,-1].float()@engine.readout.T
            add('zero_'+name,replace)
            assert mod.weight is original
        add('rms32',lambda:engine.patch(ids,mask,'rms32',panel))
        for kind in ('channel','channel32'):
            changes={}
            def watch(b):
                def hook(m,args,y):
                    # This hook follows the pre-hook substituting channels. Save unmodified
                    # inputs in an earlier hook instead of reconstructing from the donor.
                    changes[b]=y[:,-1].float()-unpatched[b]
                return hook
            def before(b):
                def hook(m,args):
                    unpatched[b]=m.forward(*args)[:,-1].float().clone()
                return hook
            unpatched={}
            with ExitStack() as stack:
                for b in sorted(set(r['block'] for r in panel[kind])):
                    layer=engine.mods['channel',b]
                    stack.callback(layer.register_forward_pre_hook(before(b)).remove)
                    stack.callback(layer.register_forward_hook(watch(b)).remove)
                add(kind,lambda:engine.patch(ids,mask,kind,panel))
            for seed in range(5):
                def perturb(b,delta):
                    gen=torch.Generator(device='cuda').manual_seed(180300+seed*100+b)
                    sign=torch.randint(0,2,(delta.shape[-1],),device='cuda',generator=gen)*2-1
                    def hook(m,args,y):
                        z=y.clone()
                        z[:,-1]=(y[:,-1].float()+sign*delta).to(y.dtype)
                        return z
                    return hook
                with ExitStack() as stack:
                    for b,delta in changes.items():
                        layer=engine.mods['channel',b]
                        stack.callback(layer.register_forward_hook(perturb(b,delta)).remove)
                    add(kind+'sign'+str(seed),lambda:engine.forward(ids,mask))
        for j in range(12):
            for k in ('base','channel','channel32'):
                assert old[n+j]['scores'][k]==scores[k][j]
            print(json.dumps(dict(index=n+j,scores={k:v[j] for k,v in scores.items()}),allow_nan=False),file=out,flush=True)
if __name__=='__main__':
    main()
