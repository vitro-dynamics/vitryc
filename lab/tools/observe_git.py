#!/usr/bin/env python3
"""Backward-compatible entry point for the packaged, read-only Git collector."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vitryc.integrations.git_evidence import _git, observe  # noqa: E402


def git(*args, ok=(0,)):
    return _git(".", *args, ok=ok)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head")
    args = parser.parse_args()
    try:
        print(json.dumps(observe(args.base, args.head), indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
