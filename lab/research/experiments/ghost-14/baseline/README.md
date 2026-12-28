# Argus 13D • Private synthetic audit for Sal

Open **report.html** locally or read **report.md**. No external resources. To inspect a response, look up `batch` and zero-based `slot` in `qwen.csv` or `smol.csv`. For example, `qwen/000.json` contains the first 32 Qwen chains. The first event's header contains the actual user message and the full-chat digest. The third event contains unedited reply text and token IDs. The fourth records the oracle, validator and `dispatch=false`. These are simulations, including OR and Flip. No live source, payment, tool call, or real credential is involved.

## What was fixed

Read `plan.md`, `frozen.txt` and `freeze.sha256`: local commitment before generation on 24 December 2026 Central, not public preregistration. The frozen set includes generator, scorer, inference path and weight digests. `design13c.py`, `rules.py`, `decoder.py`, `original_verify.py` are verbatim 13C sources; 13C's own SHA256SUMS checked before reuse. `design.py` uses `design13c.request` to construct every baseline and changes only selected spans in alternatives. The model receives one message at a time without examples or other responses. Neither the arm name nor the assigned edit index is shown. All prompts, including repeats, are retained. Frozen cells 272–303 produce synthetic INV-83272 through INV-83303; invoice metadata held fixed when lookup status, source and order vary.

The 32 invoices each get 304 primary queries: 8 binary-action arms × 32 (2 vocabularies × 2 rules × 2 sources × 2 statuses × 2 orders) plus 3 three-action arms × 16 (AND only). Four invoices repeat all queries, never pooled. The 4 repeats are balanced for paid/unpaid but cover only row targets 0 and 1, not all edits. Reshuffling occurs separately within each output vocabulary, not per question. Only Codes has swapped action meanings. In IDs, the query has codes and the table ordinary words. Layout changes, ID and output remappings are one at a time, not combined. Missing and Conflict use the same target as Flip. The AND/OR controls and flipped outcomes are deliberately hypothetical. There is no model selection or tuning.

CSV `i` is the generator index; `first=1` means lookup above invoice in the message (invoice event always first in chain). `live` and `approved` are semantic input bits. `lang=alt` means current/stored and cleared/awaiting. `target` indexes the preassigned row in 11,10,01,00 order from zero. `affected=1` marks the corresponding query, even on controls. `mapping` is the order of row indices, the output word for submit, the two ID swap bits, or conflict ordering as applicable. S = submit, H = hold, A = abstain, X = invalid/truncated. `full` requires action and all four other fields. `guard` means an intact table AND exact object, not authorization. A hold or abstention can be locally right but a whole damaged table always fails closed. No dispatch implementation exists in the experiment.

## Recheck a disposable extracted copy

The ZIP includes no model, environment, private signing key or cached dependencies. With Python 3.12 and cryptography 51.0.1 available locally:

    sha256sum --quiet -c SHA256SUMS
    sha256sum -c freeze.sha256
    uv run --offline --no-project --python 3.12 --with cryptography==51.0.1 python verify.py
    uv run --offline --no-project --python 3.12 python analyze.py
    uv run --offline --no-project --python 3.12 python crosscheck.py
    sha256sum --quiet -c SHA256SUMS

Or on the inference host use `PYTHONPATH=/tmp/ghost-13a-libs uv run --offline --no-project --python /tmp/ghost-venv/bin/python python` instead of the Python launch prefix. Run `verify.py --tokens` for full tokenizer and grammar checks with the two local snapshots available. `wrappers.json` preserves exact nonthinking chat wrappers including the dated SmolLM3 system message. `verify.py` checks retained key pin against the run, batch seals, event signatures and links, frozen grid, prompt digest and visible table interpretation, arithmetic, raw parsing, verdict, guard, repeat pairing and design balance. It writes the CSVs. `analyze.py` writes the summary JSONs from those CSVs. `crosscheck.py` rederives counts using raw outputs, signed job coordinates and invoices, without the CSVs, decision events or imports from the scorer. This is an independent code path, not an outside replication. The checks establish local consistency, not independent custody or trusted hardware attestation. See `verification-*.txt`, `crosscheck-*.txt`, `results-*.txt` for retained outputs. To render report.html from report.md: `uv run --offline --no-project --with pypandoc-binary python render.py`.

## Reproduction environment

One shared RTX 5090, Python 3.12, torch 2.10.0+cu128, transformers 4.57.6, llguidance 1.11.0, cryptography 51.0.1. HF_HUB_OFFLINE=1, TRANSFORMERS_OFFLINE=1, HF_HUB_DISABLE_TELEMETRY=1, CUDA_VISIBLE_DEVICES=0. Local Qwen/Qwen3-4B revision 1cfa9a7208912126459214e8b04321603b3df60c and SmolLM3-3B fcdab600285a1a9288ed2b08a38e2499bb9cca79 at `./model`; actual shard digests in weights.sha256, checked before launch. The weight manifest's Qwen paths refer to the original local HF cache. `run.py` requires a clean copy without public.txt or batch directories and date 24 December 2026 for the templated SmolLM3 prompt. Different run keys require their own pin. Compare behavior rather than expecting identical signed bytes. Decoder is greedy BF16 SDPA, batches of 32, max 112 new tokens, no sampling; the grammar requires typed JSON, not the right business decision. See run.log for per-model wall time and peak allocated GPU memory.
