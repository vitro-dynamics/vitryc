"""Fixed key vs value follow-up. No adaptive site selection."""

import argparse
from pathlib import Path

from .exchange import ALL, Runner, SEED, run_split

UNIVERSE = frozenset((i, kind) for i in ALL for kind in "kv")
REPEAT = (1468, 3572, 6843, 8926)
SITES = {
    f"{name}-{kinds}": frozenset((i, k) for i in blocks for k in kinds)
    for name, blocks, options in [
        ("16-23", range(16, 24), ("k", "v")),
        ("19-21", range(19, 22), ("kv", "k", "v")),
    ]
    for kinds in options
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    with parser.parse_args().log.open("x") as stream:
        runner = Runner(stream)
        for split, amounts in [("seed", SEED), ("fresh", REPEAT)]:
            run_split(runner, split, amounts, SITES, channels=UNIVERSE)
