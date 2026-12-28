# Argus · research reading copies

These working copies use current terminology. Original documents, registry attribution, checksums and renderings remain in the frozen [source snapshot](../docs/Migration.md). Use that snapshot for historical verification commands below, not the rebranded files. The current top-level inventory describes this checkout only.

## Historical private review · v12

**Requested by Salvatore Argentieri · 24 Dec 2026 · Human review pending.** These are synthetic research records. Reading, checking or accepting a research change is not verification or authorization of any transaction. There is no operational action to approve.

## Start here · no PDF needed

- **[Theory v12](documents/thesis-v12.md)** · [phone reader](documents/thesis-v12.html) · [related work and value test](documents/related-work-v12.md).
- **[16A–C](experiments/ghost-16/report.md)** · [16D–G](experiments/ghost-16dg/report.md) · [audit the complete 16 package](review_v12.sh).
- First check: in 15C compare 14-1 and 14-126. Then compare historical evidence with current authority in 16E, and authorization identity with obligation identity in 16A. Decide whether an existing gateway plus a ledger query is already sufficient before funding a PoC.

## Earlier work

1. **[Thesis v11](documents/thesis-v11.md)**. Pages 8–9 separate the conditional safety argument from the finite model check and the prototype.
2. **[15E findings](experiments/ghost-15e/report.md)** · [walkthrough](experiments/ghost-15e/walkthrough.md) · [protocol](experiments/ghost-15e/protocol.md) · [executable specification](experiments/ghost-15e/spec.py) · [monitor](experiments/ghost-15e/monitor.py) · [checks](experiments/ghost-15e/check.py).
3. **[15D human review packet](experiments/ghost-15d/review-packet.md)** · [conditional proof](experiments/ghost-15d/assurance.md). Compare with [15C sessions](experiments/ghost-15c/paths.tsv). 15E uses distinct synthetic fixtures; it did not authenticate, authorize or execute 15D’s proposed actions.
4. [Source and findings by study](SOURCES.md) · [v11 spot checks](review_v11.py) · [recorded output](verification-v11.txt).
5. [v10 source](documents/thesis-v10.md) · [01–12 source](documents/experiment-record.md) · [historical implementation brief](documents/implementation-brief.md). Preserved from commit 80d7eee7. Earlier proposed next steps are historical, not authorizations.

## Questions for Chris

- Compare 14-1 to 14-126. Does the audit prove the source reached the next input, or just that a lookup was attempted? Which shared component could omit evidence from both records?
- Check where a lost approval belongs in 14-56 versus 14-115. Unknown, demonstrated violation and human refusal must remain distinct.
- In 15E, compare the two uses in the “happy” trace with two separately reviewed cycles. The unit protected against reuse is one decision, not an invoice. Check the trusted launcher, two ticks, fixed snapshots and in-memory lifetime against the broader 15D assumptions.
- Decide whether further work on independent identity, durable state and human comprehension is justified. No human usability study or operational sign-off has occurred.

## Offline review

Inspect the scripts first. From argus/ on Linux with uv and a cached Python 3.13, these read-only checks do not load a model, request a credential or run a live service:

~~~sh
sha256sum --quiet -c SHA256SUMS
(cd experiments/ghost-15e && uv run --offline --no-project python -B recount.py evidence)
(cd experiments/ghost-15e && uv run --offline --no-project python -B recount.py repeat)
~~~

Optional with cached NumPy and cryptography:

~~~sh
bash review_v12.sh
uv run --offline --no-project --with numpy python -B review_v11.py
uv run --offline --no-project --with numpy python -B review.py
(cd experiments/ghost-15d && uv run --offline --no-project --with cryptography==51.0.1 python -B recount.py --pin d2a4ea6c4e9efc44ef272ccbf2ff56d200b341c31395d00df95623b3aeb16bf2)
~~~

To rerun 15E in a disposable copy, use its [README](experiments/ghost-15e/README.md). Compare the abstract graph and monitor results. The observed queue order is not guaranteed on a different machine. A bundled pin or checksum verifies consistency only against a separately trusted original.

## Scope

Experiments 01–12 plus 13A–D, 14, 15A–E and 16A–G. The registry is a project-only snapshot, not the main research ledger. The later folders contain the files from the study manifests, including earlier material copied into the 14 baseline. No downloadable pretrained weights, cache links or private signing keys are required for the primary review. Some authoring paths in study logs refer to the original offline host. The pilot contains third-party benchmark material. Keep this package private. No submission, external sharing or deployment is authorized.