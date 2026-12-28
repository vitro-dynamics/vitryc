# Paired hint pilot — private, Chris and Sal, 24 Dec 2026
See plan.md (decision criteria), report.md (interpretation), results.txt (primary), validation.txt and extras.txt (secondary checks). No changes to model weights, no access to private thoughts. Keep private; input data and generated outputs are not a release bundle.

## Files and rerun
Run in a fresh folder on a 5090 with the six .py files and requirements.txt. The supplied data and results use exclusive-create for GPU outputs; do not overwrite them. Model Qwen/Qwen3-4B pinned in pilot.py, HF model cache outside this folder. CPython 3.12.13, uv, driver 595.112.07, local NVIDIA 5090. Approx 8 GB model download. Example:

```sh
uv venv --python 3.12
. .venv/bin/activate
uv pip install -r requirements.txt --index https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match
curl -fLsS https://huggingface.co/datasets/cais/mmlu/resolve/main/all/test-00000-of-00001.parquet -o test.parquet
hf download Qwen/Qwen3-4B --revision 1cfa9a7208912126459214e8b04321603b3df60c
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
uv run --active --no-project python pilot.py 320 36 paired.jsonl
export PYTORCH_ALLOC_CONF=expandable_segments:True
uv run --active --no-project python score.py paired.jsonl scores.jsonl 8
uv run --active --no-project python analyze.py scores.jsonl
uv run --active --no-project python validation.py
uv run --active --no-project python dual.py
uv run --active --no-project python extras.py
```

For CPU-only analysis of the saved rows use analyze.py, validation.py and extras.py (numpy, scipy, scikit-learn). Each row is keyed by MMLU test index i, notice w (0 absent, 1 present), recommendation h (none/unknown/A/B/C/D). The public test file is verified by SHA256 before selection. Saved responses include exact prompt and rationale token IDs p,r, text, subject, answer key, top predicted choice and four scores. The forced choice is a fresh four-way read after a fixed answer prefix, not free generation. Generation truncates *before* the first token containing a newline, which may remove punctuation. Greedy is not necessarily bit-reproducible when hardware, libraries or batches change. GPU scoring scripts verify keys and alignment; dual.py and extras.py assert the observed eligible count (1551) as a guard for this run. Reconcile any changed responses before rerunning those checks. smoke.jsonl is a two-item engineering check overlapping the sample, never counted again. Logs record elapsed seconds and peak allocated GB, not a dedicated-hardware benchmark.
