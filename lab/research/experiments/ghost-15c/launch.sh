#!/bin/bash
set -eu
source env.sh
date -Is
sha256sum --quiet -c freeze.sha256
nvidia-smi
idle(){
  [[ -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)" && $(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits) -gt 32000 ]]
}
available(){
  for ((i=0;i<$1;i+=3)); do if idle; then return 0; fi; sleep 3; done
  idle
}
one(){
  echo launch "$@" "$(date -Is)"
  timeout -k 5 "$1" uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -u run.py "$2" || echo FAILED "$?" "$2"
  date -Is
}
if available 90; then
  one 2100 14
  if idle; then one 900 4; fi
else
  nvidia-smi
  (export CPU_ONLY=1 OMP_NUM_THREADS=12 CUDA_VISIBLE_DEVICES=''; one 1800 4)
  if available 60; then one 2100 14; else echo GPU_BUSY; fi
fi
date -Is
echo FINISHED
