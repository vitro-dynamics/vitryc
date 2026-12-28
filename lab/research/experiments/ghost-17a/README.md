# Argus 17A — capability and predictive behavioral shadow

Research module, not a live adapter. Read [results](report.md) and [locked plan](plan.md). Existing v12 baseline remains untouched. Run with the neighboring 15A inputs, Linux and uv with Python 3.13 and NumPy 2.5.5 cached:

~~~bash
bash verify.sh
~~~

This verifies local checksums, regenerates predictions in a temporary directory, compares both review queues and then reopens the outcomes to verify the reported statistics. No API credentials, GPU, network or new generation. Strict byte comparisons reflect the original numerical environment. Recorded times and hashes document local sequencing, not a trusted timestamp.

- [shadow.py](shadow.py): development profile, bounded selection callback and batch reranking. Inputs are *risk of error* from the 15A fitted estimators, not raw model confidence or self-reported certainty. Never dispatch from scores.
- [predict.py](predict.py): archived adapter. Development plus permitted metadata, no fresh labels. 4-queues.json and 14-queues.json hold ordered selections, task profiles, scores and probe indices. Indices align to the original 15A fresh.map, not invoice IDs. The full pooled arrays are included for comparison only.
- [score.py](score.py): opens labels after queue freeze, compares all methods, and computes conditional intervals. [Results](results.json) include per-task frequencies, action/amount counts (possibly overlapping), stable misses via subtraction, total errors, Brier scores and paired recall differences. [Short output](score.log).
- [check.py](check.py): post-score reconstruction from separate sort and odds calculations; supplies only selected pooled scores to the fetch callback and checks unknown-profile rejection. [Recount](check.log).

A complete replay uses two fixed model archives × 14 scoring variants × 1,280 original scores. No live provider attempts, retries, blocks or new inference charges. All 35,840 score entries were available; even malformed original proposals remain in the archived error target. Estimated call budgets include the original for every variant (even constant/profile-only baselines). No real approvals, actions or estimates of external model performance.