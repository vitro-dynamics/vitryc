# Vitryc 0.27 RC2 • pilot guide

**Ready for a local, read-only pilot against one workflow. Not cleared to authorize production actions.** Start with a claim you can independently adjudicate. A release is useful: compare a reviewed artifact ID with the registry’s recorded ID. Keep the current review process in control. Vitryc need not change the model, prompts or weights.

## What each component does

| Name | Use it to | Interface |
| --- | --- | --- |
| Runtime capture | Record tool attempts, returns and response commitments | `Observer` |
| Run comparison | Find changed calls, results, diagnostics or responses | `trace-diff` |
| Model checks | Compare controlled runs across local models | `make audit-models` |
| Evidence format | Carry a versioned claim and supporting observations | `export-record` |
| Independent verifier | Recompute the supported claim without Python | `node portable/verify.mjs` |
| Policy engine | Check supplied facts under the chosen rules | `evaluate`, `claim`, `gate` |
| Evidence history | Save versions and replay the state at two cutoffs | `ingest`, `history`, `compare` |
| Evidence planner | Suggest what to collect next | `suggest` |

The independent format still covers **only the A17 tracking-code claim**. A generic gate receipt is not that format. Model measurements never count as authoritative external observations.

## One worked decision

Install the private wheel in a fresh environment, or substitute `python3 -B run.py` for `vitryc` in the source tree.

```sh
vitryc init shipment --use-case cold-chain
vitryc --project shipment doctor
vitryc --project shipment contract-pin cold-chain-v1
```

Inspect `shipment/contracts.json` before approving its digest. Supply the expected run and clock cutoffs from the host, not from the agent. This pin is for the shipped, unmodified cold-chain example only:

```sh
vitryc --project shipment gate shipment/trace.json \
  --contract cold-chain-v1 --run shipment-17 --at 20 --known 25 \
  --pin 93390a403b269d5692e6730dc7808d49ee08c6c3a137840eb44421868fb2524b
```

At knowledge tick 20 the measurement is absent (`unknown`, exit 3). At 25 the reading is 7°C under an 8°C limit (`clear`, exit 0). At 30 the corrected reading is 11°C (`violation`, exit 1). Invalid input, a wrong run, or a mismatched pin exits 2. Treat **every nonzero exit**, unparseable output and missing response as a stop, not permission. A valid `verify-record` check has different semantics: it can successfully reproduce a refutation.

The new `gate` reads a minimal `{run,model,events}` trace, not bundled policies. The CLI accepts UTF-8 JSON up to 1 MiB. No journal writes, model calls or action dispatch. The compact `vitryc-gate-v1` result includes IDs, both cutoffs, status, evidence state and digests, not event bodies. Use non-sensitive IDs. The detailed `claim` and its older `--gate` switch remain diagnostic interfaces; they do not require the pins.

- The contract pin is the SHA-256 of `['contract-v1', contract ID, installed definition]` in sorted, compact ASCII-escaped Python JSON. The trace digest covers the **entire** minimal input in the same encoding, including rows beyond the cutoffs. For an exact replay, retain both pins, the software version, run and cutoffs separately; supply the recorded `--trace-pin`. For new evidence the trace digest will change.
- Pins from the same untrusted party as the input are not authentication. The check does not prove who supplied a record, its completeness, or physical completion. Pin the reviewed deployment artifact separately. Do not refresh a contract pin automatically at decision time. The SDK reads the registry at client construction; create a new `Vitryc(project)` after updating the registry.

## How to test the math

From a source checkout run `make audit-math`, `make audit-models` (Node 18+), and `python -B tools/prove_integrity.py` with optional `z3-solver==4.13.3.0`. Run the SDK tests via `python -B -m unittest discover -s tests`.

| Evidence | Scope | Not established |
| --- | --- | --- |
| 709,344 Boolean cases, including 233,568 complete cases | Finite-world reference for standalone rule evaluation and missing-field requests | All numeric domains, arbitrary depth, or equivalence of the historical evaluator |
| 7,904 numeric inputs | Seeded bounded differential check | Universal arithmetic proof |
| 15,000 gate cases × two event orders | Separate cold-chain truth table: 44 clear, 732 violations, 14,224 unknown; zero disagreements | Every graph, policy and evidence source |
| 26 portable records | Python and standalone Node agreement on one exact-code contract | General custom-contract portability, provenance, or model accuracy |
| Z3 checks and weakened controls | Abstract runtime conservation, evidence conjunction and single-use conditions | Python, SQLite, process failures or issuer honesty |

`tools/check_gate_math.py` enumerates five possible original and corrected readings, two occurrence times, 25 release/identity/link states, three event cutoffs and four knowledge cutoffs. Reversing input order must not change the decision. A failure raises with the first differing input. This reference is independent of the evaluator logic but written in the same project, not an external audit.

## Before moving beyond observation

1. **Broaden the reference model.** Check generated multi-parent graphs against independent world enumeration, including conflicting sources, late corrections, unequal clocks and missing edges. Keep minimal counterexamples. Reject any unsupported `clear`; report needless holds separately. Test that removing each important check makes a known negative control fail.
2. **Validate a second implementation.** Extend the portable reader to developer-defined policies. Publish cross-language test vectors for integers, ordering, missing evidence, duplicate IDs, unsupported versions and corrections. Have another team reproduce the results without using the Python evaluator.
3. **Prove the data path operationally.** Bind authenticated source identity, run scope, freshness and coverage at the integration boundary. Exercise concurrent writers, process interruption, upgrades and recovery on a disposable journal. Keep project backups and authorization ledgers separate.
4. **Run a shadow pilot.** Use independently labeled cases and a fixed review budget. Compare against the existing process. Count unsupported passes, incorrect violations, unknowns, missed events, operator time and tail latency. Agree thresholds and rollback instructions before enabling enforcement. No customer evidence or production effects were used for these checks.
