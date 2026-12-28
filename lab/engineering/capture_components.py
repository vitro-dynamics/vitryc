"""Opt-in isolated GPU reproduction of the four positive component score tests."""
from contextlib import ExitStack
from pathlib import Path
import argparse,json
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM

# Keep the CPU viewer dependencies out of the GPU environment.
from hashlib import sha256


@torch.inference_mode()
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    d=Path(__file__).resolve().parents[1]/'research/experiments/ghost-18b'
    def pinned(name,h):
        data=(d/name).read_bytes()
        if sha256(data).hexdigest()!=h:
            raise ValueError('Wrong input file: '+name)
        return json.loads(data)
    rows=pinned('fixtures.json','35e510d4e897f2bdc72083887ebbce7d01433d50895cfb883ee0fc6293bd8ba7')
    panel=pinned('panel.json','7fd39100cc94048f0a86f1ca8c3cfa80a8b199f8828aed91e34088f1688af658')
    revision='1cfa9a7208912126459214e8b04321603b3df60c'
    name='Qwen/Qwen3-4B'
    tokenizer=AutoTokenizer.from_pretrained(name,revision=revision,local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(name,revision=revision,local_files_only=True,
        device_map={'':'cuda'},dtype=torch.bfloat16,attn_implementation='sdpa').eval().requires_grad_(False)
    abc=[tokenizer.encode(c,add_special_tokens=False)[0] for c in 'ABC']
    head=model.lm_head.weight[abc].float()
    def module(kind,b):
        layer=model.model.layers[b-1]
        return layer.self_attn.o_proj if kind=='head' else layer.mlp.down_proj
    with args.output.open('x') as f:
        for i in range(0,192,12):
            group=rows[i:i+12]
            ids=[torch.tensor(x['ids'],device='cuda') for x in group]
            ids=torch.nn.utils.rnn.pad_sequence(ids,batch_first=True,padding_value=tokenizer.pad_token_id,padding_side='left')
            mask=ids.ne(tokenizer.pad_token_id).long()
            menus=torch.tensor([r['labels'] for r in group],device='cuda')
            if not ((ids[::2]!=ids[1::2]).sum(1)==1).all() or not torch.equal(menus[::2],menus[1::2]):
                raise ValueError('Not matched pairs')
            def run():
                v=model.model(input_ids=ids,attention_mask=mask,position_ids=(mask.cumsum(1)-1).clamp(min=0),
                              use_cache=False).last_hidden_state[:,-1].float()
                return (v@head.T).gather(1,menus.argsort(1)).tolist()
            saved={}
            def save(key):
                def capture(m,args):
                    saved[key]=args[0][:,-1].clone()
                return capture
            with ExitStack() as st:
                for kind in ('head','channel'):
                    for b in range(1,37):
                        st.callback(module(kind,b).register_forward_pre_hook(save((kind,b))).remove)
                scores={'base':run()}
            def substitute(key,coords,mirror):
                def hook(m,args):
                    x=args[0].clone()
                    donor=saved[key]
                    if mirror:
                        donor=donor[torch.arange(12,device='cuda')^1]
                    x[:,-1,coords]=donor[:,coords]
                    return (x,)
                return hook
            for method in ('self','head','head4','channel','channel32'):
                kind='head' if method.startswith('head') else 'channel'
                width=128 if kind=='head' else 1
                for field in (['index'] if method=='self' else ['index','control']):
                    sites={}
                    for p in panel['channel' if method=='self' else method]:
                        j=p[field]*width
                        sites.setdefault(p['block'],[]).extend(range(j,j+width))
                    with ExitStack() as st:
                        for b,idx in sites.items():
                            h=substitute((kind,b),idx,method!='self')
                            st.callback(module(kind,b).register_forward_pre_hook(h).remove)
                        scores[method+('_ctrl' if field=='control' else '')]=run()
            for r in range(12):
                print(json.dumps(dict(index=i+r,activation=float(saved['channel',24][r,1223]),
                                 scores={k:v[r] for k,v in scores.items()}),allow_nan=False),file=f)


if __name__=='__main__':
    main()
