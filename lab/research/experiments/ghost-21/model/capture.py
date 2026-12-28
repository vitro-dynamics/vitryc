#!/usr/bin/env -S uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -B
"""Capture one greedy completion per fixture, preserving malformed responses."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / 'engineering'))
import qwen_local

CASES = [(f'INV-{i:04d}', cents) for i, cents in
         enumerate([4723, 19600, 7314, 85575, 102, 9440, 39501, 7219], 101)]


def verify_methods():
    for line in (HERE / 'methods.sha256').read_text().splitlines():
        expected, name = line.split('  ')
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Frozen file changed: {name}')


def capture(dest):
    verify_methods()
    dest.mkdir(parents=True, exist_ok=True)
    provenance = dest / 'run.json'
    if provenance.exists():
        raise FileExistsError(provenance)
    with (dest / 'calls.jsonl').open('x', encoding='utf-8') as log:
        start = datetime.now(timezone.utc).isoformat()
        t = time.monotonic()
        proposer = qwen_local.LocalProposer()
        import torch
        import transformers
        for invoice, cents in CASES:
            response = proposer.propose(invoice, cents)
            row = dict(invoice=invoice, cents=cents, response=response)
            print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
        torch.cuda.synchronize()
        meta = dict(start_utc=start, elapsed_seconds=round(time.monotonic() - t, 3),
                    python=platform.python_version(), torch=torch.__version__,
                    transformers=transformers.__version__, cuda=torch.version.cuda,
                    gpu=torch.cuda.get_device_name(), free_bytes_before_load=proposer.free_bytes,
                    peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                    peak_reserved_bytes=torch.cuda.max_memory_reserved(), calls=len(CASES))
    with provenance.open('x') as out:
        print(json.dumps(meta, indent=2), file=out)
    print(f"{len(CASES)} calls in {meta['elapsed_seconds']}s; peak reserved {meta['peak_reserved_bytes']} bytes")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', type=Path, nargs='?', default=HERE,
                        help='Output directory; existing captures are never overwritten')
    capture(parser.parse_args().destination)
