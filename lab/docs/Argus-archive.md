# Vitryc against the 15C archive

**Prediction before scoring:** every tool prefix matches its native-journal reference.
Removing the first reply leaves only attempt `1` pending at session end. Inverting
only the second result flag changes the outcome counts but not the pending IDs.
Both controls must differ from the intact final state in every session.

From the source root, run `python -m tools.check_vitryc_archive` (offline, CPU,
standard library). It exits on the first mismatch. No model, tool, archived code
or business action is executed.

## What is compared

[15C](../research/experiments/ghost-15c/README.md) retained local Qwen3 agent
runs against a synthetic invoice simulator. The checker verifies the four input
files against `sealed.sha256` and joins recorder and native rows by session ID.
It requires the same ordered requests and replies, with non-overlapping native
rounds. `ns` records generation completion and `finished` follows handoff;
these bracket the calls, not exact dispatch and response timestamps.

Each session and view gets a fresh observer. Recorder `request` supplies `op`
as tool name and the remaining fields as arguments. The decimal turn number is
the attempt ID within that session, so retries stay distinct. `response` supplies
the whole backend object. Only literal `status=ok` sets `ok=True` on intact
replay. `failed` counts **non-OK statuses**, not necessarily execution failures:
`none` can be a valid answer. No missing result is synthesized.

The batch reference uses the serial native rounds, not the recorder adapter.
At original tool cut *k*, the first ⌈*k*/2⌉ turns have started and the first
⌊*k*/2⌋ have replied, before applying the indicated control. Set differences
and a fresh status tally give pending IDs and counts. The checker compares
`calls`, `pending` (order ignored), `succeeded` and `failed` on both the event
return and `state()`. It also checks that replaying the exported prefix reproduces
that entire live state. The checkpoint comes from the same observer, not an
external witness. Empty states are checked outside the prefix counts.

## Results

| Model | Sessions | Calls | ok | timeout | missing | conflict | none |
|---|---:|---:|---:|---:|---:|---:|---:|
| 14B | 128 | 349 | 285 | 16 | 16 | 16 | 16 |
| 4B | 128 | 348 | 283 | 16 | 20 | 16 | 13 |

The live counts and pending IDs matched the native reference at **1,394/1,394
intact prefixes** and **2,532/2,532 control prefixes**. Exported replay matched
live state throughout. Each view covers the same 256 sessions and 697 calls.
Controls are edits in memory, not new agent runs or defects detected by Vitryc alone.

| View | Nonempty prefixes | Final pending | Succeeded | Failed | Finals different from intact |
|---|---:|---:|---:|---:|---:|
| Intact | 1,394 | 0 | 568 | 129 | 0 |
| Withhold first reply | 1,138 | 256 | 312 | 129 | 256 |
| Invert second flag, keep payload | 1,394 | 0 | 504 | 193 | 256 |

The 568 OK replies include 81 cached and 32 stale replies. In 32 cases handoff
failed; in another 32 the next context omitted the reply. None of those facts
is encoded by the OK bit. Inventory, model input/output, delivery, 254 proposals
and two refused seventh reads are not tool events. This checks bookkeeping,
not evidence quality, exposure, authorization, dispatch or model reasoning.
The two records share a host and runner; checksums are not independent
attestation. The intact archive has no concurrent calls or late results.
