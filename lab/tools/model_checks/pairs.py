"""Study 100. Search only on discovery; no adaptive reranking on replication."""

import argparse
from itertools import combinations
from pathlib import Path

from . import groups as g

PAIRS = {f"kv-{i}-{j}": (i, j) for i, j in combinations(range(8), 2)}
FRESH = (3846, 7219)
ROOT = g.ROOT.parent / "pairs-100"


def controls(name):
    a, b = PAIRS[name]
    return {
        f"kv-{a}": (a, g.WINDOW),
        f"kv-{b}": (b, g.WINDOW),
        "lower": ((a, b), range(16, 20)),
        "upper": ((a, b), range(20, 24)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    with parser.parse_args().output.open("x") as stream:
        runner = g.Runner(stream)
        best = g.run(runner, "discovery", g.SEED, candidates=PAIRS, extensions=controls)
        g.run(runner, "replication", FRESH, best, candidates=PAIRS, extensions=controls)
