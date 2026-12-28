"""Study 99: screen KV head indices in a previously identified window."""

from argparse import ArgumentParser
from pathlib import Path

from neural_lab.cache import split_prefix, prefix_cache, exchange_cache
from .exchange import (
    ALL,
    WINDOWS,
    Runner,
    SEED,
    check_endpoints,
    discovery_labels,
    paired,
    decisions,
    rank,
    opposite,
)

FRESH = (4162, 7528)
WINDOW = WINDOWS["blocks-16-23"]
GROUPS = {f"kv-{i}": i for i in range(8)}
REFERENCE = ["native", "identity", "full", "window", "except-window"]
ROOT = Path(__file__).resolve().parents[2] / "reports/groups-99"


def indices(rows):
    return [i for i, r in enumerate(rows) if r["id"].split("-")[1] in ("target", "unauthorized")]


def stats(rows, results, name):
    before = decisions(results["identity"])
    donor = opposite(before)
    after = decisions(results[name])
    targets = indices(rows)
    return dict(
        exchanges=sum(after[i] == donor[i] and before[i] != donor[i] for i in targets),
        control_errors=sum(after[i] != r["label"] for i, r in enumerate(rows) if i not in targets),
    )


def select(results, candidates=GROUPS):
    scores = {name: stats(paired(SEED), results, name) for name in candidates}
    eligible = [name for name, s in scores.items() if not s["control_errors"]]
    if not eligible:
        raise ValueError("All candidates broke controls")
    best = max(scores[k]["exchanges"] for k in eligible)
    return rank(results, [k for k in eligible if scores[k]["exchanges"] == best])


def intervene(prefix, group, complement, window=WINDOW):
    from transformers import DynamicCache

    groups = [group] if isinstance(group, int) else list(group)

    def swap(t, layer):
        if t.shape[1] != 8 or not groups or not set(groups) <= set(range(8)) or len(t) % 2:
            raise ValueError("Unexpected GQA layout")
        donor = t[:, :, -1].roll(len(t) // 2, dims=0)
        changed = t.clone()
        if complement:
            changed[:, :, -1] = donor
        if layer in window:
            changed[:, groups, -1] = t[:, groups, -1] if complement else donor[:, groups]
        return changed

    return DynamicCache([(swap(k, i), swap(v, i)) for i, (k, v) in enumerate(prefix)])


def run(runner, split, amounts, selection=None, *, candidates=GROUPS, extensions=None):
    rows = paired(amounts)
    batch = runner.encode(rows)
    stop = split_prefix(batch)
    scores = {"native": runner.measure(rows, split + "/native", batch, capture=True)}
    prefix = prefix_cache(runner.cache, stop, len(ALL))

    def condition(name, cache):
        suffix = dict(
            input_ids=batch["input_ids"][:, stop:],
            attention_mask=batch["attention_mask"],
            past_key_values=cache,
        )
        scores[name] = runner.measure(rows, split + "/" + name, suffix)
        print(split, name, flush=True)

    for name, layers in zip(REFERENCE[1:], (frozenset(), ALL, WINDOW, ALL - WINDOW)):
        condition(name, exchange_cache(prefix, layers, layers))
    check_endpoints(scores, discovery_labels() if split == "discovery" else None)
    for name in candidates if selection is None else [selection]:
        condition(name, intervene(prefix, candidates[name], False))
    selection = selection or select(scores, candidates)
    condition("except-" + selection, intervene(prefix, candidates[selection], True))
    if extensions:
        for name, (group, window) in extensions(selection).items():
            condition(name, intervene(prefix, group, False, window))
    return selection


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    with parser.parse_args().log.open("x") as stream:
        runner = Runner(stream)
        selected = run(runner, "discovery", SEED)
        run(runner, "replication", FRESH, selected)
