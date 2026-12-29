"""Generate a synthetic review exercise. Never send the whole directory to a reviewer."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from examples.release_agent import agent, baseline
from vitryc.execution import ExecutionStore, fork_run
from vitryc.sdk import Vitryc
from vitryc.sdk.receipt import issue


def create(folder):
    folder.mkdir(mode=0o700)
    client = Vitryc.init(folder / "project", use_case="publish")
    store = ExecutionStore()
    try:
        _, question, evidence, root = baseline(store)
        target = root.spans[0].id
        branch = fork_run(
            store,
            root.id,
            agent_fn=agent,
            from_span=target,
            overrides={target: {"output": "reviewed artifact differs"}},
        )
        data, pin = issue(client, question, evidence, root, branch)
    finally:
        store.close()
    (folder / "receipt.json").write_bytes(data)
    (folder / "question.json").write_text(json.dumps(asdict(question)), encoding="utf8")
    return pin


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(create(parser.parse_args().folder))
