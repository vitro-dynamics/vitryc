# 18B · private reproducibility notes

[Results](report.md) · [protocol](plan.md) · [supplement](supplement.md) · [PoC](../../../engineering/README.md).

From this directory, with uv and NumPy 2.5.5 cached:
~~~sh
set -eo pipefail
sha256sum --quiet -c SHA256SUMS plan.sha256 methods.sha256 panel.sha256 supplement.sha256
src=$PWD
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
cp *.jsonl fixtures.json panel.json magnitude.json "$t/"
(cd "$t"; uv run --offline --no-project --with numpy==2.5.5 python -B "$src/score.py" | cmp - "$src/results.log"
 uv run --offline --no-project python -B "$src/extra_score.py" | cmp - "$src/sensitivity.log")
cmp "$t/results.json" results.json
cmp "$t/sensitivity.json" sensitivity.json
~~~

Full discovery rerun requires 18A's pinned local GPU environment, model and checkout; verify the 18A weight manifest from inside the model snapshot. From an empty temporary output directory, run the absolute path to run.py, then supplement.py, using that interpreter via uv and HF_HUB_OFFLINE=1. Never run on a model serving other requests. Times, BF16 results and near ties may differ across runtimes. Use the fixed engineering runner to reproduce just the promoted subset. No weights are distributed.

Block numbering starts at one, tensor indices at zero. transfer.jsonl order is invoice 0..47, pending then approved, match then conflict. Scores are in semantic order [registered, other, hold]; labels in fixtures.json map menu slots to semantic indices. discovery.jsonl instead has six Haven125 permutations. The panel hash precedes transfer; plan and GPU code were fixed before discovery, scoring code written after capture to implement the plan. Hashes are local integrity checks. Primary: 239/239 batches of 12, including gradient selection; supplement: 257/257 of 12 including the magnitude baseline discovery. No failures/retries or API requests. The later engineering replay is separate. All artifacts except SHA256SUMS itself are included in the local manifest.