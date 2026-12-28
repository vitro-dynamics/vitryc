umask 077
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/ghost-13a-libs
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 CUDA_VISIBLE_DEVICES=0
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
export TRITON_CACHE_DIR="$PWD/.cache/triton" CUDA_CACHE_PATH="$PWD/.cache/cuda" TORCHINDUCTOR_CACHE_DIR="$PWD/.cache/torch"
py() { uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -u "$@"; }
