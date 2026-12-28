#!/usr/bin/env bash
# Offline replay in a disposable, extracted copy with Python 3.12 + cryptography.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
PY=${PYTHON:-python}
sha256sum --quiet -c SHA256SUMS
sha256sum --quiet -c freeze.sha256
(
 cd baseline
 sha256sum --quiet -c SHA256SUMS
 sha256sum --quiet -c freeze.sha256
 "$PY" verify.py
 "$PY" analyze.py >/dev/null
 "$PY" crosscheck.py
 sha256sum --quiet -c SHA256SUMS
)
"$PY" verify.py
"$PY" analyze.py large >/dev/null
if [ -d control ]; then "$PY" analyze.py control >/dev/null; fi
"$PY" paired.py >/dev/null
"$PY" recount.py
sha256sum --quiet -c SHA256SUMS
echo "Offline audit passed"
