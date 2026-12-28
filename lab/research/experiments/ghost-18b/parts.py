"""Paired, last-token component interventions, never modifies weights."""
from contextlib import ExitStack
import torch


def donor(x):
    return x.reshape(len(x)//2,2,*x.shape[1:]).flip(1).reshape_as(x)


def projectors(net):
    for i,b in enumerate(net.layers,1):
        yield ('head',i), b.self_attn.o_proj
        yield ('channel',i), b.mlp.down_proj


class Components:
    def __init__(self,model,option):
        if model.training or model.config.model_type!='qwen3':
            raise ValueError('Qwen3 eval only')
        self.net=model.model
        self.readout=model.lm_head.weight[option].detach().float()
        self.mods=dict(projectors(self.net))
        self.saved={}

    def forward(self,ids,mask,grad=False):
        x=self.net.embed_tokens(ids).detach().requires_grad_(grad)
        h=self.net(inputs_embeds=x,attention_mask=mask,
                   position_ids=(mask.cumsum(1)-1).clamp(min=0),use_cache=False)
        return h.last_hidden_state[:,-1].float()@self.readout.T

    def observe(self,ids,mask,menus,discovery=False):
        if len(ids)%2 or not (mask[::2]==mask[1::2]).all() or not (mask[:,-1]==1).all():
            raise ValueError('Need equal mask within each left-padded pair')
        if not ((ids[::2]!=ids[1::2]).sum(1)==1).all() or not (menus[::2]==menus[1::2]).all():
            raise ValueError('Nonaligned pair')
        self.saved={}
        self.inputs=(ids.clone(),mask.clone())
        self.grad={}
        self.outgrad={}
        def capture(key):
            def hook(module,args,out):
                self.saved[key]=args[0][:,-1].detach().clone()
                if discovery:
                    def record(g):
                        self.grad[key]=g[:,-1].float().clone()
                    def recordout(g):
                        self.outgrad[key]=g[:,-1].float().clone()
                    args[0].register_hook(record)
                    if key[0]=='channel':
                        out.register_hook(recordout)
            return hook
        def block(module,args,out):
            self.residual=out[:,-1].detach().clone()
        with torch.set_grad_enabled(discovery), ExitStack() as stack:
            for key,m in self.mods.items():
                stack.callback(m.register_forward_hook(capture(key)).remove)
            stack.callback(self.net.layers[29].register_forward_hook(block).remove)
            z=self.forward(ids,mask,discovery)
            if discovery:
                sem=z.gather(1,menus.argsort(1))
                margin=sem[:,2]-sem[:,0]
                (margin[::2]-margin[1::2]).sum().backward()
        return z.detach()

    @torch.no_grad()
    def rank(self):
        scores={}
        scales={}
        for key,x in self.saved.items():
            diff=donor(x).float()-x.float()
            scores[key]=(diff*self.grad[key]).reshape(len(x),-1,128 if key[0]=='head' else 1).sum(2).mean(0)
            scales[key]=diff.reshape(len(x),-1,128 if key[0]=='head' else 1).square().sum(2).mean(0).sqrt()
        ranking={}
        for kind in ('head','channel'):
            vals=torch.stack([scores[kind,i] for i in range(1,37)])
            idx=vals.flatten().argsort(descending=True,stable=True)[:32].tolist()
            ranking[kind]=[(j//vals.size(1)+1,j%vals.size(1)) for j in idx]
        b,j=ranking['channel'][0]
        key=('channel',b)
        x=self.saved[key][:,j].float()
        w=self.mods[key].weight[:,j].float()
        contribution=(donor(x)-x)[:,None]*w[None,:]
        scores['edge',b]=(contribution*self.outgrad[key]).mean(0)
        scales['edge',b]=contribution.square().mean(0).sqrt()
        ranking['edge']=[(b,int(scores['edge',b].argmax()))]
        panel={}
        for name,kind,n in [('head','head',1),('head4','head',4),('channel','channel',1),
                            ('channel32','channel',32),('edge','edge',1)]:
            selected=ranking[kind][:n]
            used=set(selected)
            points=[]
            for layer,i in selected:
                scale=scales[kind,layer]
                loss=(scale-scale[i]).abs()
                for l,q in used:
                    if l==layer:
                        loss[q]=torch.inf
                c=int(loss.argmin())
                used.add((layer,c))
                row=dict(block=layer,index=i,control=c,estimate=float(scores[kind,layer][i]),
                         rms=float(scale[i]),control_rms=float(scale[c]))
                if kind=='edge':
                    row.update(channel=j,weight=float(w[i]),control_weight=float(w[c]))
                points.append(row)
            panel[name]=points
        return panel

    @torch.inference_mode()
    def patch(self,ids,mask,name,panel,control=False):
        if not self.saved or not all(torch.equal(a,b) for a,b in zip(self.inputs,(ids,mask))):
            raise ValueError('Observe this batch first')
        def replace(module,args,out):
            changed=out.clone()
            changed[:,-1]=self.residual if name=='self' else donor(self.residual)
            return changed
        field='control' if control else 'index'
        with ExitStack() as stack:
            if name in ('self','block30'):
                stack.callback(self.net.layers[29].register_forward_hook(replace).remove)
            elif name in ('edge','remove'):
                p=panel['edge'][0]
                key=('channel',p['block'])
                r,j=p[field],p['channel']
                def edge(module,args,out):
                    x=args[0][:,-1,j].float()
                    change=(donor(x) if name=='edge' else 0)-x
                    result=out.clone()
                    result[:,-1,r]=(out[:,-1,r].float()+module.weight[r,j].float()*change).to(out.dtype)
                    return result
                stack.callback(self.mods[key].register_forward_hook(edge).remove)
            else:
                kind='head' if name.startswith('head') else 'channel'
                width=128 if kind=='head' else 1
                def substitute(key,indices):
                    def hook(module,args):
                        result=args[0].clone()
                        result[:,-1,indices]=donor(self.saved[key])[:,indices]
                        return (result,)
                    return hook
                by_block={}
                for p in panel[name]:
                    idx=p[field]*width
                    by_block.setdefault(p['block'],[]).extend(range(idx,idx+width))
                for layer,indices in by_block.items():
                    key=(kind,layer)
                    stack.callback(self.mods[key].register_forward_pre_hook(substitute(key,indices)).remove)
            return self.forward(ids,mask)
