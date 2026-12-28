#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
src=$PWD
export PYTHONDONTWRITEBYTECODE=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
sha256sum --quiet -c SHA256SUMS plan.sha256 methods.sha256 predictions.sha256 inputs.sha256
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
py(){
    uv run --offline --no-project --python 3.13 --with numpy==2.5.5 --with scipy==1.18.1 \
        --with scikit-learn==1.10.0 python -B "$src/$1"
}
py predict.py
sha256sum --quiet -c "$src/predictions.sha256"
py score.py
cmp results.json "$src/results.json"
py check.py | cmp - "$src/check.log"
echo '17B: both archived queues, results and separate recount reproduced.'
