# Reviewing a saved investigation

Select the **run and saved version** you investigated. Record your name or team alias (1–80 characters), a disposition and a nonblank note (up to 2,000 characters). Include the reason and next action. Keep secrets and personal data out of notes.

- **open** — work remains, or a previous resolution needs another look.
- **escalate** — another reviewer or owner needs to act. No notification is sent.
- **resolved** — review work is complete. This does **not** clear a violation or supply missing evidence.

Every submission appends an entry. Correct mistakes by appending another note. The last entry gives the current disposition for that version only. A new evidence version starts without reviews; you can still annotate older versions. Review timestamps are UTC wall-clock times, not evidence cutoffs.

## Reading an export

`doc` contains the full saved graph. For a contract-bound run, `finding` evaluates the pinned root using all observations in that version. `change` compares it with the immediately preceding saved version: `before` and `after` are verdicts; `added` and `revised` list event IDs, including context. The first version has no comparison. Graphs without a pinned root have `null` for both `finding` and `change`; choose a target in History instead. `reviews` lists entries in submission order, oldest first.

For example, suppose v1 was clear, then corrected evidence made v2 a violation. Recording “resolved — rollback confirmed” on v2 leaves `change.after` and `finding.status` at `violation`. The v1 export contains neither the correction nor that note.

## Local storage

The first review adds a table to the existing SQLite journal. Reads do not migrate older projects. Reviews are included in [project backups](Operations.md#back-up-and-recover). Exports contain plaintext evidence and notes, not a full project backup. Keep both private. SQLite guards reject edits and deletions, but a file owner can alter the database. Reviewer names are self-reported, not authenticated signatures.
