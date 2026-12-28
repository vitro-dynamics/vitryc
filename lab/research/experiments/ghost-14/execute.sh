#!/usr/bin/env bash
set -euo pipefail
source env.sh
sha256sum --quiet -c freeze.sha256
test ! -e public.txt
test ! -e large
if grep -qx BF16 precision.txt; then
  test "$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits)" -gt 32000
  test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
else
  test "$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits)" -gt 22000
  test "$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits)" -lt 2
fi
date -Is
nvidia-smi
timeout --kill-after=5s 3500s uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -u run.py
date -Is
cmp public.txt key-pin.txt
py verify.py --tokens > verification.txt
py analyze.py large > results.txt
if [ -d control ]; then py analyze.py control > control-results.txt; fi
py paired.py > paired.txt
py recount.py > recount.txt
sha256sum --quiet -c freeze.sha256
echo verified
