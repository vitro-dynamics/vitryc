"""Six synthetic workflows inside Studio; chat inference on the operator's host only."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .outcome_review import chat_agent, local_generate, run


# The container owns tasks and outcomes. The only model-supplied data is text.
def _read_line(stream):
    line = stream.readline(8193)
    if not line.endswith("\n") or len(line) > 8192:
        raise ValueError("Missing or oversized chat message")
    value = json.loads(line)
    if not isinstance(value, str) or len(value) > 1024:
        raise ValueError("Expected a short text message")
    return value


def worker(model):
    """Run inside the private service with the same storage as DevTools."""

    def ask(*, messages):
        print(json.dumps(messages[0]["content"]), flush=True)
        return _read_line(sys.stdin)

    os.umask(0o077)
    # Keep workflow reports separate from the line-oriented prompt channel.
    run(Path("/data"), chat_agent(ask, model), report=sys.stderr)


def exchange(command, generate):
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf8", bufsize=1
    ) as process:
        try:
            for _ in range(6):
                task = _read_line(process.stdout)
                answer = generate(messages=[{"role": "user", "content": task}])
                print(json.dumps(answer), file=process.stdin, flush=True)
            process.stdin.close()
            if process.wait(timeout=30):
                raise RuntimeError("Studio did not finish the six workflows")
        finally:
            if process.poll() is None:
                process.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--checkpoint", type=Path, help="Operator-owned local safetensors chat model")
    mode.add_argument("--worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker is not None:
        return worker(args.worker)
    os.environ["HF_HUB_OFFLINE"] = "1"
    model = args.checkpoint.resolve(strict=True)
    label = (
        model.name if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", model.name) else "local-chat"
    )
    command = [
        "docker",
        "compose",
        "-f",
        "compose.private.yaml",
        "exec",
        "-T",
        "studio",
        "python",
        "-B",
        "-m",
        "examples.integrations.self_host_ai",
        "--worker",
        label,
    ]
    exchange(command, local_generate(model))
    print("Six observations recorded. In Studio, refresh DevTools and inspect local.chat.")


if __name__ == "__main__":
    main()
