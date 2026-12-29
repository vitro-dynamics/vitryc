"""Run with python -m examples.differential [--known 21|25|30]."""

import argparse
import json

from examples.release_agent import experiment
from vitryc.execution import ExecutionStore


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--known", type=int, default=30)
    args = parser.parse_args()
    store = ExecutionStore()
    try:
        print(json.dumps(experiment(store, known=args.known), indent=2))
    finally:
        store.close()
