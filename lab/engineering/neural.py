"""Offline Qwen3 diagnostic. Single-owner model, no caching or generation."""
from contextlib import ExitStack
import torch


def paired_delta(x):
    # Adjacent rows must be a matched pair. Neither input row is modified.
    return x.float() - x.reshape(len(x)//2, 2, *x.shape[1:]).flip(1).reshape_as(x).float()


class NeuralTrace:
    """Record end-of-block vectors at aligned locations and final-position readouts."""

    def __init__(self, model, option_ids, source):
        if model.training or model.config.model_type != 'qwen3':
            raise ValueError("Use a dedicated Qwen3 model in evaluation mode")
        self.net = model.model
        self.weights = model.lm_head.weight[list(option_ids)].detach().float()
        self.source = source
        self.sites = {'prior':source-1, 'source':source, 'next':source+1, 'last':-1}
        self.saved = {}

    def _pass(self, ids):
        hidden = self.net(input_ids=ids, attention_mask=torch.ones_like(ids),
                          use_cache=False).last_hidden_state
        return hidden[:, -1].float() @ self.weights.T

    @torch.inference_mode()
    def baseline(self, ids):
        return self._pass(ids)

    @torch.inference_mode()
    def measure(self, ids):
        if (ids.ndim != 2 or len(ids)==0 or len(ids)%2 or
                not 0 < self.source < ids.shape[1]-2):
            raise ValueError("Expected aligned unpadded pairs with an interior changed token")
        diff = ids[::2]!=ids[1::2]
        if not (diff.sum(1)==1).all() or not diff[:,self.source].all():
            raise ValueError("Each pair must differ only at the nominated source")
        self.saved.clear()
        self.reference = ids.clone()
        heads, mlps, updates, saved = {}, {}, {}, {}

        def collect_input(store,i):
            def hook(module, args):
                store[i] = args[0][:,-1].detach().clone()
            return hook

        def collect_block(i):
            def hook(module, args, out):
                saved[i] = {k:out[:,idx].detach().clone() for k,idx in self.sites.items()}
                updates[i] = out[:,-1].float()-args[0][:,-1].float()
            return hook

        with ExitStack() as stack:
            for i,block in enumerate(self.net.layers,1):
                for module,store in ((block.self_attn.o_proj,heads),(block.mlp.down_proj,mlps)):
                    stack.callback(module.register_forward_pre_hook(collect_input(store,i)).remove)
                stack.callback(block.register_forward_hook(collect_block(i)).remove)
            scores = self._pass(ids)
        if len(saved)!=len(self.net.layers):
            raise RuntimeError('Incomplete trace')
        records = []
        for i,sites in sorted(saved.items()):
            x = sites['last']
            lens = self.net.norm(x).float() @ self.weights.T
            h = heads[i].reshape(len(ids),self.net.config.num_attention_heads,-1)
            delta = paired_delta(mlps[i])
            mag,channels = delta.abs().topk(5,dim=1)
            records.append(dict(block=i, lens=lens.tolist(),
                residual_delta=paired_delta(x).norm(dim=1).tolist(),
                update_norm=updates[i].norm(dim=1).tolist(),
                head_delta=paired_delta(h).norm(dim=-1).tolist(),
                mlp_delta=delta.norm(dim=1).tolist(),
                top_mlp_channels=channels.tolist(), top_mlp_abs_delta=mag.tolist()))
        self.saved = saved
        return scores,records

    @torch.inference_mode()
    def swap(self, ids, block, site):
        """Counterfactual only. One hook, removed even on failure. No weights changed."""
        if block not in self.saved or not torch.equal(ids,self.reference):
            raise ValueError('Measure the same batch first')
        key = 'last' if site=='self' else site
        pos = self.sites[key]
        donor = self.saved[block][key]
        if site!='self':
            donor = donor.reshape(len(ids)//2,2,-1).flip(1).reshape_as(donor)
        def hook(module,args,out):
            altered = out.clone()
            altered[:,pos] = donor
            return altered
        with self.net.layers[block-1].register_forward_hook(hook):
            return self._pass(ids)
