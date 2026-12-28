# Research Index

This index tracks the consolidated research workspace inside `lab/` after pruning raw trace dumps (`research/`, `reports/`) and superseded Argus simulators.

## Active Assets

1. **Formal Verification ([verification/](verification/))**
   - `check_policy_math.py`: Exhaustive 1–2 gate Boolean policy audit (709,344 formulas).
   - `check_policy_numeric.py`: Differential numeric-predicate soundness & `next`-field sufficiency check.
   - `check_gate_math.py`: Independent 15,000-case truth table for two-clock (`at` / `seen`) contract evaluation.
   - `assurance/`: Four-node graph gate checks (58,428 cases), integer-order checks (7,960 cases), and mutation controls.
   - `check_replay_math.py`: Every agent of up to three steps (plus sampled larger ones), forked at every step and compared with an independent model of Fork & Replay, including steps reached through threads, nested forks and captured contexts (119,016 forks, ten defect controls).
   - `check_replay_live.py`: The same guarantees judged over HTTP from a live Studio, through REST, GraphQL and SQLite.
   - `check_guard_removal.py`: Removes each fork guard from a copy of the source and requires the tests to notice.
   - `prove_integrity.py`: Optional Z3 checks on runtime call conservation and on the replay rules (guard inheritance, live-write precondition, step numbering). It proves the rules, not the code.
2. **Neural Experimentation ([neural/](neural/))**
   - Standalone local open-weight model inspection, KV-cache intervention, sensitivity, and canvas kit. Kept strictly optional and decoupled from core Vitryc product dependencies.
3. **Consolidated Findings ([FINDINGS.md](FINDINGS.md))**
   - High-signal summary of Studies 1–129: what held up, what failed predeclared gates, and why Vitryc pivoted to local-first **Developer Tools for AI Agents** (Inspect, Replay, Intervene, Compare, Verify).
4. **Electric Integration Reference ([ELECTRIC.md](ELECTRIC.md))**
   - Prior Postgres logical-replication + Electric Shapes live test findings and security boundaries informing the `electric.ax` (Durable Streams + Postgres Sync + TanStack DB + PGlite) architecture.

## Recovering Archived Studies

Every raw file from the original 129-study archive (including `lab/research/`, `lab/reports/`, `lab/docs/`, and `lab/studies/`) is preserved intact in git commit `2e9737a`:

```sh
git show 2e9737a:lab/EXPERIMENTS.md
git show 2e9737a:lab/docs/Market-analysis.md
```
