"""Reconstruct exhaustive discovery, shortest passing ties and untouched replication."""

from argparse import ArgumentParser
from hashlib import sha256
import json

from lab.studies.localization import localize
from . import intervals as w
from .contrasts import batches
from .check_exchange import paired_rows
from .localize import MODEL, REV

g = w.g


def audit():
    raw = (w.ROOT / "intervals.jsonl").read_bytes()
    lines = iter(raw.splitlines())
    costs = {}

    def read(split, rows, names):
        plan = [(split + "/" + k, rows) for k in names]
        values, account = batches(
            b"\n".join(next(lines, b"") for _ in range(len(rows) * 2 * len(plan))), plan
        )
        costs.update(account)
        return {k.split("/")[1]: v for k, v in values.items()}

    rows = g.paired(g.SEED)
    discovery = read("discovery", rows, [*w.ENDPOINTS, *w.INTERVALS])
    g.check_endpoints(discovery, g.discovery_labels())
    shortest = w.finalists(discovery)
    discovery.update(read("discovery", rows, ["except-" + k for k in shortest]))
    replication = read("replication", g.paired(w.FRESH), [*w.ENDPOINTS, *w.tests(shortest)])
    g.check_endpoints(replication)
    if any(True for _ in lines):
        raise ValueError("Extra interval data")
    study = dict(
        format="vitryc-exchange-v1",
        model=MODEL,
        revision=REV,
        contrast="hold vs denial: shortest contiguous discovery intervals in 16–23",
        sites=shortest,
        discovery=paired_rows(discovery, g.SEED, shortest),
        replication=paired_rows(replication, w.FRESH, shortest),
    )
    return dict(
        sha256=sha256(raw).hexdigest(),
        accounting=costs,
        shortest=shortest,
        study=study,
        report=localize(study),
        discovery={k: g.stats(rows, discovery, k) for k in w.INTERVALS},
        fresh_reference={
            k: g.stats(g.paired(w.FRESH), replication, k) for k in ["b16-23", "except-b16-23"]
        },
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    data = audit()
    dest = w.ROOT / "summary.json"
    if parser.parse_args().write:
        with dest.open("x") as stream:
            print(json.dumps(data, indent=2, sort_keys=True), file=stream)
    if json.loads(dest.read_text()) != data:
        raise ValueError("Stale interval summary")
    print("36 contiguous windows, shortest ties and replication verified")
