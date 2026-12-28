"""Offline engineering reproduction on a dedicated local GPU. Never issues tool calls."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import torch
import transformers
from neural import NeuralTrace, paired_delta


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path,help='New JSON file (must not exist)')
    parser.add_argument('--swap',action='store_true',help='Also run all paired interventions')
    args=parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    fixture=Path(__file__).with_name('haven125.json').read_bytes()
    if sha256(fixture).hexdigest()!='a7269529e3dd4add49aa50e8b849346b0cd165a3dd9f30a0b5ad382d2b4f2236':
        raise ValueError('Unexpected fixture')
    f=json.loads(fixture)
    ids=torch.tensor(f['ids'],device='cuda')
    name='Qwen/Qwen3-4B'
    model=transformers.AutoModelForCausalLM.from_pretrained(name,revision=f['revision'],
        local_files_only=True,device_map={'':'cuda'},dtype=torch.bfloat16,
        attn_implementation='sdpa').eval().requires_grad_(False)
    trace=NeuralTrace(model,f['option_ids'],90)
    base=trace.baseline(ids)
    # Supplemental read-only capture at the projected attention branch output.
    attention={}
    def collect(i):
        def save(module,args,out):
            attention[i]=out[:,-1].float().clone()
        return save
    with ExitStack() as stack:
        for b,block in enumerate(model.model.layers,1):
            stack.callback(block.self_attn.o_proj.register_forward_hook(collect(b)).remove)
        measured,layers=trace.measure(ids)
    for b,layer in enumerate(layers,1):
        layer['attention_update_norm']=attention[b].norm(dim=1).tolist()
        layer['attention_update_delta']=paired_delta(attention[b]).norm(dim=1).tolist()
    swaps={}
    if args.swap:
        for site in ('prior','self','source','next','last'):
            swaps[site]=[trace.swap(ids,b,site).tolist() for b in range(1,37)]
    after=trace.baseline(ids)
    data=dict(model=name,revision=f['revision'],parameters=sum(p.numel() for p in model.parameters()),
        tokens=ids.shape[1],source=90,torch=torch.__version__,transformers=transformers.__version__,
        device=torch.cuda.get_device_name(),peak_bytes=torch.cuda.max_memory_allocated(),
        rows=f['rows'],base=base.tolist(),measured=measured.tolist(),after=after.tolist(),
        layers=layers,swaps=swaps)
    with args.output.open('x') as stream:
        json.dump(data,stream,allow_nan=False)
        stream.write('\n')


if __name__=='__main__':
    main()
