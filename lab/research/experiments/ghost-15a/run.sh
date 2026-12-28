#!/bin/bash
set -eu
source env.sh
idle() {
    test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)" &&
    test "$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits)" -gt 32000
}
sha256sum --quiet -c freeze.sha256
test "$(grep -c ': OK$' weights-check.log)" = 18
date -Is
limit=$((SECONDS+900))
for m in 4 14; do
    until idle; do
        if (( SECONDS >= limit )); then nvidia-smi; exit 5; fi
        sleep 5
    done
    if [[ $m == 4 ]]; then limit=$((SECONDS+3450)); fi
    date -Is
    timeout -k 3 $((limit-SECONDS)) uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -u inference.py "$m"
    date -Is
done
