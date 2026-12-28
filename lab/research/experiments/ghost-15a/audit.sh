#!/bin/bash
set -euo pipefail
source env.sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=''
sha256sum --quiet -c freeze.sha256
for m in "$@"; do
    test "$(wc -l < "${m}test.jsonl")" = 5120
    py export.py "$m"
    py validator.py "$m" dev
    py poison.py "$m"
    date -Is
    py isolate.py "$m"
    date -Is
    sha256sum "${m}locked.sha256"
done
for m in "$@"; do
    py validator.py "$m" test
    py analyze.py "$m"
    py recount.py "$m"
    py tokens.py "$m" dev test
done
