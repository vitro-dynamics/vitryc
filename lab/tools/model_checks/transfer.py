"""Study 97: one pinned checkpoint per fresh process. No model downloads."""

import argparse
from pathlib import Path

from neural_lab.capture import capture
from neural_lab.protocol import DEFAULT, read, validate
from .fetch import MODELS, prepare

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=tuple(MODELS))
    parser.add_argument("dest", type=Path)
    parser.add_argument("--full-pass", action="store_true")
    args = parser.parse_args()
    capture(
        prepare(args.key, offline=True),
        validate(read(DEFAULT)),
        args.dest / args.key,
        *MODELS[args.key],
        full_pass=args.full_pass,
    )
