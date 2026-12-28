# Vitryc Lab

Research, formal verification, and optional neural experimentation workspace for **Vitryc**.

The product (`src/engine/`, `src/studio/`) never imports from `lab/`. Historical experiment logs, raw model traces, and intermediate Argus v10–v14 artifacts from Studies 1–129 are preserved in git baseline commit `2e9737a` and summarized in [FINDINGS.md](FINDINGS.md).

## Contents

| Path | Purpose |
| --- | --- |
| [INDEX.md](INDEX.md) | Map of retained research assets and how to recover archived studies |
| [FINDINGS.md](FINDINGS.md) | Consolidated record of validated formal proofs, falsified hypotheses, and pilot/competitive benchmarks |
| [ELECTRIC.md](ELECTRIC.md) | Security boundaries, pgoutput/Shapes learnings, and integration gates for [electric.ax](https://electric.ax/) |
| [pilot/](pilot/) | The refund pilot kit: sizes, sampling, the SQL rival, Studio files and scoring. Guide: [docs/pilot.md](../docs/pilot.md) |
| [second_use/](second_use/) | First test beyond refunds: public AI customer-service runs. Vitryc tied a plain script |
| [verification/](verification/) | Bounded mathematical audits, mutation checks, and optional Z3 invariants for the policy & bitemporal engine |
| [neural/](neural/) | Optional local open-weight model inspection and intervention sandbox (`neural_lab`) |

## Running formal verification checks

From the repository root (with `vitryc` installed in `.venv`):

```sh
.venv/bin/python -m lab.verification.check_policy_math
.venv/bin/python -m lab.verification.check_policy_numeric
.venv/bin/python -m lab.verification.check_gate_math
.venv/bin/python -m lab.verification.check_replay_math   # about a minute
.venv/bin/python -m lab.verification.check_replay_live   # starts its own Studio
.venv/bin/python -m lab.verification.prove_integrity     # needs pip install -e ".[verify]"
```

To audit a Studio that is already running, pass its address and owner token. This adds fork
records to that Studio's database; write tools stay blocked.

```sh
VITRYC_TOKEN=... .venv/bin/python -m lab.verification.check_replay_live --url http://127.0.0.1:8129
```
