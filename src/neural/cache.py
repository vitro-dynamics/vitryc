"""Paired interventions on dense dynamic attention caches, not weights."""


def split_prefix(batch):
    import torch

    tokens = batch["input_ids"]
    half = len(tokens) // 2
    diff = tokens[:half] != tokens[half:]
    masks = batch["attention_mask"]
    if not torch.equal(masks[:half], masks[half:]) or not (diff.sum(1) == 1).all():
        raise ValueError("Unaligned prompts")
    positions = diff.nonzero()[:, 1].unique()
    if len(positions) != 1 or positions[0] == tokens.shape[1] - 1:
        raise ValueError("Word position must be constant across rows")
    return int(positions.item()) + 1


def prefix_cache(cache, stop, depth):
    import torch

    cache.crop(stop)
    # DynamicCache exposes layer tensors in both Transformers 4.57 and 5.x.
    entries = tuple((layer.keys, layer.values) for layer in cache.layers)
    if len(entries) != depth:
        raise ValueError("Unexpected layer count")
    for pair in entries:
        for t in pair:
            left, right = t.chunk(2, dim=0)
            if not torch.equal(left[:, :, :-1], right[:, :, :-1]):
                raise ValueError("Earlier tokens differ")
    return entries


def full_pass_cache(entries, indices):
    """Inject clean precomputed token K/V without splitting the sequence on replay."""
    from transformers import DynamicCache

    class PairedCache(DynamicCache):
        def update(self, key_states, value_states, layer_idx, *args, **kwargs):
            native = entries[layer_idx]
            # Clamp the recipient too: an earlier patch can affect that token's own
            # hidden state. Only K/V at explicitly selected layers should change.
            patched = []
            for original, states in zip(native, (key_states, value_states)):
                token = original[:, :, -1]
                if layer_idx in indices:
                    token = token.roll(len(token) // 2, dims=0)
                y = states.clone()
                y[:, :, original.shape[2] - 1] = token
                patched.append(y)
            return super().update(*patched, layer_idx, *args, **kwargs)

    return PairedCache()


def exchange_cache(entries, keys, values):
    from transformers import DynamicCache

    def swap(x):
        y = x.clone()
        y[:, :, -1] = x[:, :, -1].roll(len(x) // 2, dims=0)
        return y

    return DynamicCache(
        [
            (swap(k) if i in keys else k, swap(v) if i in values else v)
            for i, (k, v) in enumerate(entries)
        ]
    )
