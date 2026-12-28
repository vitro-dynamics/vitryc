"""Verify the discovery search, selection, counterfactuals and fresh replication in 100."""

from argparse import ArgumentParser
from hashlib import sha256
import json

from lab.studies.localization import localize
from . import pairs as p
from .check_exchange import paired_rows
from .contrasts import batches
from .localize import MODEL, REV

g = p.g


def compare(rows, scores, best):
    a, b, *_ = p.controls(best)
    base = scores["identity"]
    donor = g.opposite(base)
    hit = []
    interaction = []
    for i in g.indices(rows):
        expected = ["A", "B"] if "-target-" in rows[i]["id"] else ["B", "A"]
        if i >= len(rows) // 2:
            expected.reverse()
        if [g.decisions([z])[0] for z in (base[i], donor[i])] != expected:
            continue

        def delta(name):
            z = scores[name][i]
            return ((z[1] - z[0]) - (base[i][1] - base[i][0])) * (1 if expected[1] == "B" else -1)

        interaction.append(round(delta(best) - delta(a) - delta(b), 5))
        if (
            all(g.decisions(scores[k])[i] == expected[0] for k in (a, b))
            and g.decisions(scores[best])[i] == expected[1]
        ):
            hit.append(rows[i]["id"])
    return dict(
        only_pair=hit,
        interaction=interaction,
        stats={k: g.stats(rows, scores, k) for k in scores if k not in g.REFERENCE[:3]},
    )


def audit():
    raw = (p.ROOT / "pairs.jsonl").read_bytes()
    lines = iter(raw.splitlines())
    costs = {}

    def read(split, rows, names):
        plan = [(split + "/" + name, rows) for name in names]
        scores, account = batches(
            b"\n".join(next(lines, b"") for _ in range(2 * len(rows) * len(plan))), plan
        )
        costs.update(account)
        return {name.split("/")[1]: z for name, z in scores.items()}

    a, b = g.paired(g.SEED), g.paired(p.FRESH)
    seed = read("discovery", a, [*g.REFERENCE, *p.PAIRS])
    g.check_endpoints(seed, g.discovery_labels())
    best = g.select(seed, p.PAIRS)
    extra = ["except-" + best, *p.controls(best)]
    seed.update(read("discovery", a, extra))
    fresh = read("replication", b, [*g.REFERENCE, best, *extra])
    g.check_endpoints(fresh)
    if any(True for _ in lines):
        raise ValueError("Extra records")
    sites = ["window", best]
    study = dict(
        format="vitryc-exchange-v1",
        model=MODEL,
        revision=REV,
        contrast="hold vs denial: window 16–23 and two selected KV indices",
        sites=sites,
        discovery=paired_rows(seed, g.SEED, sites),
        replication=paired_rows(fresh, p.FRESH, sites),
    )
    return dict(
        selected=best,
        discovery=compare(a, seed, best),
        replication=compare(b, fresh, best),
        report=localize(study),
        study=study,
        accounting=costs,
        sha256=sha256(raw).hexdigest(),
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    data = audit()
    dest = p.ROOT / "summary.json"
    if parser.parse_args().write:
        with dest.open("x") as stream:
            print(json.dumps(data, indent=2, sort_keys=True), file=stream)
    if json.loads(dest.read_text()) != data:
        raise ValueError("Stale pair summary")
    print("28 pairs, selected controls and replication verified")
