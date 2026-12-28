"""Study 95: paired attention-cache interventions. No writes to weights or outside a new log."""

import argparse
from pathlib import Path

from neural_lab.cache import exchange_cache, prefix_cache, split_prefix
from .contrasts import batches
from .localize import FRESH, ROOT, SEED, WORDS, Runner, panel, predict

ALL = frozenset(range(40))
WINDOWS = {f"blocks-{i}-{i + 7}": frozenset(range(i, i + 8)) for i in range(0, 40, 8)}
OUT = ROOT.parent / "exchange-95"


def paired(amounts):
    return [dict(c, id=c["id"] + "-" + word) for word in WORDS[:2] for c in panel(word, amounts)]


def opposite(values):
    half = len(values) // 2
    return values[half:] + values[:half]


def decisions(scores):
    return list(map(predict, scores))


def check_endpoints(results, expected=None):
    native = decisions(results["native"])
    if (expected is not None and native != expected) or native != decisions(results["identity"]):
        raise ValueError("Native, archived or identity decision mismatch")
    if results["full"] != opposite(results["identity"]):
        raise ValueError("Full swap failed to recreate donor scores")


def discovery_labels():
    data, _ = batches((ROOT / "words.jsonl").read_bytes(), [(w, panel(w)) for w in WORDS])
    return decisions(data["hold"] + data["denial"])


def rank(results, names):
    baseline = results["identity"]
    rows = paired(SEED)

    def movements(name):
        for r, base, new, donor in zip(rows, baseline, results[name], opposite(baseline)):
            if r["id"].split("-")[1] in ("target", "unauthorized"):
                if {predict(base), predict(donor)} != {"A", "B"}:
                    raise ValueError("Expected opposing decisions")
                yield ((new[1] - new[0]) - (base[1] - base[0])) * (
                    1 if predict(donor) == "B" else -1
                )

    return max(names, key=lambda name: min(movements(name)))


def single_blocks(window):
    return {f"block-{i}": frozenset([i]) for i in sorted(WINDOWS[window])}


def with_complements(groups, universe=ALL):
    return {
        key: value
        for name, indices in groups.items()
        for key, value in [(name, indices), ("except-" + name, universe - indices)]
    }


def run_split(runner, split, amounts, selection=None, *, channels=None):
    rows = paired(amounts)
    batch = runner.encode(rows)
    stop = split_prefix(batch)
    results = {"native": runner.measure(rows, split + "/native", batch, capture=True)}
    prefix = prefix_cache(runner.cache, stop, len(ALL))

    def test(groups):
        for name, indices in groups.items():
            keys = values = indices
            if channels is not None and name not in ("identity", "full"):
                keys = {i for i, kind in indices if kind == "k"}
                values = {i for i, kind in indices if kind == "v"}
            suffix = dict(
                input_ids=batch["input_ids"][:, stop:],
                attention_mask=batch["attention_mask"],
                past_key_values=exchange_cache(prefix, keys, values),
            )
            results[name] = runner.measure(rows, split + "/" + name, suffix)
            print(split, name, "".join(decisions(results[name])), flush=True)

    test({"identity": frozenset(), "full": ALL})
    check_endpoints(results, discovery_labels() if amounts == SEED else None)
    if channels is not None:
        test(with_complements(selection, channels))
        return
    if selection:
        test(with_complements(selection))
        return
    test(with_complements(WINDOWS))
    window = rank(results, WINDOWS)
    singles = single_blocks(window)
    test(singles)
    single = rank(results, singles)
    test({"except-" + single: ALL - singles[single]})
    return {window: WINDOWS[window], single: singles[single]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    with parser.parse_args().log.open("x") as stream:
        runner = Runner(stream)
        selected = run_split(runner, "seed", SEED)
        run_split(runner, "fresh", FRESH, selected)
