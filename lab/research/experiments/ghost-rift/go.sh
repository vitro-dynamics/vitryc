set -eu
umask 077
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 PYTORCH_ALLOC_CONF=expandable_segments:True
uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -u run.py
uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -u rank.py
