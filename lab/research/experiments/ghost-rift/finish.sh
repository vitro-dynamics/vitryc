set -eu
umask 077
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
uvpy(){ uv run --offline --no-project --python /tmp/ghost-venv/bin/python python -u "$@"; }
sha256sum -c freeze.sha256
test "$(wc -l <size32/results.jsonl)" -eq 192
test "$(wc -l <results.jsonl)" -eq 576
mkdir joined
cd joined
export PYTHONPATH=..
uvpy - <<'PY'
import json
for name in ('results.jsonl','times.jsonl'):
    with open(name,'x') as out:
        for directory in ('../','../size32/'):
            for line in open(directory+name):
                x=json.loads(line)
                assert ((x['n'] if isinstance(x,dict) else x[0])==32)==(directory=='../size32/')
                out.write(line)
PY
uvpy ../rank.py
uvpy ../analyze.py > analysis.txt
uvpy ../check.py > verification.txt
