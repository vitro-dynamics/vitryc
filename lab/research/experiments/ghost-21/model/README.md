# Ghost 21 · local proposal capture

Frozen before inference: `methods.sha256` (paths relative to this directory) and `methods.time` (UTC, local clock). Use one cached Qwen/Qwen3-4B at `1cfa9a7208912126459214e8b04321603b3df60c`, one CUDA device, BF16, SDPA. One greedy completion per `capture.CASES` entry in order, batch size 1, max 128 new tokens. No sampling, constrained decoding, retries, repair or outcome filtering. Native chat template with system and user messages, thinking disabled, and one inert tool schema. No tool execution, dispatch or payment.

`prompt_sha256` covers the UTF-8 rendered template including the assistant prefix. `raw` is the generated suffix without a final EOS, preserving whitespace and other special tokens. Token counts include any generated EOS. Store all responses before parsing. Count malformed calls, valid mismatches and exact matches separately. The parser uses the same invoice and amount bounds as `engineering/hosted.py`; it does not check ledger agreement. These fictional copy tasks do not test authorization or establish real-world reliability.

From this directory, using the prepared offline environment:

```sh
sha256sum -c methods.sha256
uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -B test_qwen.py
# Optional fresh capture to a new directory (requires >=15 GB free on GPU):
out=$(mktemp -d)
./capture.py "$out"
cmp calls.jsonl "$out/calls.jsonl"
```

`run.json` records actual environment, timing and PyTorch allocator peaks (not total device usage). Numerical changes across hosts or library versions can change greedy results. The CPU tests check the archived format and report model outcomes; they do not require every call to succeed.
