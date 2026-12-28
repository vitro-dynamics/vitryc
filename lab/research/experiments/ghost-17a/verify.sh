#!/usr/bin/env bash
# Run from a checkout, not in the sealed archive's source directories.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
sha256sum --quiet -c SHA256SUMS methods.sha256 predictions.sha256 plan.sha256
sha256sum --quiet -c inputs.sha256
src=$PWD
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
py(){ uv run --offline --no-project --with numpy==2.5.5 python -B "$src/$1"; }
py predict.py
for m in 4 14; do cmp "$m-queues.json" "$src/$m-queues.json"; done
py score.py | cmp - "$src/score.log"
cmp results.json "$src/results.json"
py check.py | cmp - "$src/check.log"
echo "17A: both models reproduced; scores, queues, sensitivity to profile removal and restricted lookups match."
