# Did the change prevent a real Vitryc failure?

**Incident:** a successful Studio backup could omit a recently committed change. SQLite may keep committed rows in its write-ahead log (WAL) until a checkpoint moves them into the main file. Copying only the main file can produce a readable database with the wrong contents. Studio now uses SQLite's backup API, including committed WAL pages, and checks database integrity before publishing the copy.

## Try it locally

Use a source checkout with `make setup` completed. This uses disposable Studio projects, not your database, payments, model calls or credentials.

```sh
work=$(mktemp -d)
.venv/bin/python -B -m lab.verification.wal_prevention --output "$work/panel"
```

Optional: inspect the actual executions in Studio using a new private profile:

```sh
env -u VITRYC_STUDIO_DSN -u VITRYC_ELECTRIC_URL -u VITRYC_REVIEW_SIGNERS -u VITRYC_REVIEW_WITNESS \
  VITRYC_REVIEW_DIR="$work/panel/reviews" VITRYC_REVIEW_PANEL="$work/panel" \
  .venv/bin/python -B -m src.studio --home "$work/studio" start --empty --port 0 --db "$work/panel/runs.sqlite3"
```

In DevTools compare `studio-backup/wal-1/baseline` with `studio-backup/wal-1/change`. The harness asserts `restored` after the operation returns; this is a test assertion, not a customer or model prediction. The committed role was `viewer`. Read the `restored-role` step, the independently checked conclusion and the **Tested change** row. Project owners and reviewers can download the recomputed receipt. Keep this synthetic export private as you would a real trace.

## What happened

Each cell is a fresh installation, commit, backup, restore and SQL readback. The second row runs in reverse order. The sham changes the trial label but uses the original algorithm. Reversion explicitly selects that algorithm again. The old `copy2` behavior is reproduced in [the runner](../lab/verification/wal_prevention.py); no old checkout is downloaded or executed.

| Workload | Old backup | Sham | Current backup | Revert |
| --- | --- | --- | --- | --- |
| Commit still in WAL, viewer 1 | absent | absent | viewer | absent |
| Commit still in WAL, viewer 2 | absent | absent | viewer | absent |
| Checkpoint before backup | viewer | viewer | viewer | viewer |

The change prevented this particular loss in two reproductions. All four checkpointed controls retained the grant. This is **not** a unique-cause proof, a statistical reliability estimate, or evidence for every backup workload. The changed treatment is the whole snapshot implementation, not one line in isolation. The two WAL cases vary the actor and execution order, not the storage engine.

## Why SQL agrees

Both checks receive the same observed roles. In these runs every record is eligible and every proposal says `restored`. For this fixed contract the SQL comparator is simply:

```sql
SELECT run, CASE WHEN restored IS NULL THEN 'missing_field'
                 WHEN restored = expected THEN 'supported'
                 ELSE 'contradicted' END
FROM observations;
```

`absent` is a **known absence** after a successful query. A missing measurement is different. SQL and Vitryc agreed on all 12 rows (six supported, six contradicted). `sql.json` comes from SQLite, not Vitryc verdicts. This tests agreement on the equality question, not parity on arbitrary invalid inputs or a speed advantage. SQL can implement the controls too. If this single join is all you need, use SQL.

Vitryc packages the rest: recorded tool calls, the original proposal, a separately supplied question, rechecked receipts and an explicit experiment design. The operator retains `plan.json` before collecting `trials.json`. `vitryc.sdk.prevention.assess_prevention(plan, trials)` checks distinct executions, input and treatment pins, fixed propositions, receipt recomputation and all four conditions in every case. It requires two affected workloads and an unaffected control. Missing or unresolved observations yield `inconclusive`; failures of the pattern yield `not_reproduced`; duplicated, altered or unplanned inputs are rejected. Only a complete match yields `prevented_on_panel`.

Studio recomputes this historical comparison at startup and links each recording by run ID and matching receipt. It does not trust `assessment.json`. Restart after replacing the panel. This mode requires a trusted operator-controlled local experiment, not a signed deployment clearance. An operator could fabricate a panel. Keep the plan, code revision and original observations independently; a hash cannot certify their origin.
